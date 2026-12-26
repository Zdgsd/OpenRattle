"""Local HTTP fixtures only. No account, network service or external model required."""
import base64
import io
import json
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from openrattle_cli import provider
from openrattle_cli.policy import GATE, ROOT


class ProviderTests(unittest.TestCase):
    def test_stream_previews_only_text_and_waits_for_complete_calls(self):
        def event(delta, end=None):
            return b'data: ' + json.dumps({'choices': [{'index': 0, 'delta': delta, 'finish_reason': end}]}).encode() + b'\r\n\r\n'

        chunks = (event({'role': 'assistant', 'content': 'Looking'}) + event({'content': ' now'}) +
                  event({'tool_calls': [{'index': 0, 'type': 'function', 'id': 'first',
                                         'function': {'name': 'read', 'arguments': '{"path":'}}]}) +
                  event({'tool_calls': [{'index': 0, 'function': {'arguments': '"a.py"}'}}]}, 'tool_calls'))
        done = b'data: [DONE]\n\n'
        preview = []
        usage = b'data: {"choices":[],"usage":{"total_tokens":30}}\n\n'
        raw = provider.read_stream(io.BytesIO(chunks + usage + done), preview.append)
        text, calls = provider.parse_reply(raw)
        self.assertEqual(text, 'Looking now')
        self.assertEqual(preview, ['Looking', ' now'])
        self.assertEqual(provider.arguments(calls[0]['function']), {'path': 'a.py'})
        self.assertEqual(raw['usage']['total_tokens'], 30)
        for partial in (chunks, chunks + event({'content': 'late'}) + done, event({'content': 'hi'}) + done,
                        chunks.replace(b'"index": 0', b'"index": 2') + done,
                        chunks.replace(b'"tool_calls"}', b'"length"}') + done, b'x' * 524289):
            with self.assertRaises(ValueError):
                provider.parse_reply(provider.read_stream(io.BytesIO(partial), preview.append))

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.work = self.folder / "work"
        self.work.mkdir()
        self.replies, self.sent = [], []
        sent, replies = self.sent, self.replies

        class Local(BaseHTTPRequestHandler):
            def do_POST(self):
                sent.append((self.path, self.headers.get("Authorization"),
                             json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                reply = replies.pop(0)
                if isinstance(reply, threading.Event):
                    reply.set()
                    self.connection.settimeout(4)
                    try:
                        self.rfile.read(1)
                    except TimeoutError:
                        pass
                    return
                if isinstance(reply, bytes):
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/event-stream')
                    self.end_headers()
                    self.wfile.write(reply)
                    return
                raw = json.dumps(reply).encode()
                self.send_response(reply.get("http", 200))
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, format, *_):
                pass

        server = HTTPServer(("127.0.0.1", 0), Local)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"
        self.registration = self.folder / "opencode/service.json"
        self.registration.parent.mkdir()
        self.registration.write_text(json.dumps({"url": self.url, "password": "local-fixture", "version": "2.6.7"}))
        self.registration.chmod(0o600)

    def test_cancel_closes_the_live_request_and_allows_another_stream(self):
        api = provider.Provider(self.url, 'fixture', '', stream=True)
        started = threading.Event()
        self.replies.extend([started, b'data: {"choices":[{"index":0,"delta":{"content":"ok"},'
                             b'"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n'])
        stopped = []

        def first():
            try:
                api([])
            except ValueError:
                stopped.append(True)

        thread = threading.Thread(target=first, daemon=True)
        thread.start()
        self.assertTrue(started.wait(timeout=2))
        api.cancel()
        thread.join(timeout=2)
        self.assertEqual(stopped, [True])
        text = []
        self.assertEqual(provider.parse_reply(api([], text.append)), ('ok', []))
        self.assertEqual(text, ['ok'])
        self.assertTrue(all(body['stream'] for _, _, body in self.sent))

    def test_responses_translates_function_calls_and_results(self):
        api = provider.Provider(self.url + "/v1/responses", "fixture", "example")
        usage = {"input_tokens": 11, "output_tokens": 2, "total_tokens": 13}
        action = {"type": "function_call", "id": "item1", "call_id": "ref1", "name": "read",
                  "arguments": '{"path":"sample.py"}', "status": "completed"}
        self.replies.extend([{"status": "completed", "output": [{"type": "reasoning"}, action], "usage": usage},
                             {"status": "completed", "output": [{"type": "message", "role": "assistant",
                              "content": [{"type": "output_text", "text": "Done"}]}]},
                             {"status": "incomplete", "output": [action]},
                             {"status": "completed", "output": [action, {"type": "custom_tool_call"}]}])
        messages = [{"role": "system", "content": "instructions"}, {"role": "user", "content": "read"}]
        reply = api(messages)
        _, calls = provider.parse_reply(reply)
        self.assertEqual(calls[0]["id"], "ref1")
        self.assertEqual(reply["usage"]["total_tokens"], 13)
        messages += [{"role": "assistant", "content": "", "tool_calls": calls},
                     {"role": "tool", "tool_call_id": "ref1", "content": "file data"}]
        self.assertEqual(provider.parse_reply(api(messages)), ("Done", []))
        path, auth, request = self.sent[1]
        self.assertEqual((path, auth), ("/v1/responses", "Bearer example"))
        self.assertEqual(request["instructions"], "instructions")
        self.assertIs(request["store"], False)
        self.assertEqual(request["input"][-2]["call_id"], "ref1")
        self.assertEqual(request["input"][-1], {"type": "function_call_output", "call_id": "ref1", "output": "file data"})
        for _ in range(2):
            with self.assertRaises(ValueError):
                api(messages)

    def test_astra_requires_exact_envelope_and_private_loopback(self):
        for obj in ('Here is an answer', '{"calls":[]}', '{"calls":[],"answer":"ok"}',
                    '{"answer":"a","answer":"b"}', '{"calls":[{"name":"edit","arguments":{}}]}',
                    '{"calls":[{"id":"1","name":"read","arguments":{},"extra":1}]}'):
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                provider.astra_reply(obj)
        answer = provider.astra_reply('{"answer":"/undo"}')
        self.assertEqual(provider.parse_reply(answer), ("/undo", []))
        self.registration.chmod(0o644)
        with self.assertRaises(ValueError):
            provider.Astra(self.registration)
        self.registration.chmod(0o600)
        for url in ("http://example.com", "https://example.org", self.url + "/override", "http://x@127.0.0.1"):
            self.registration.write_text(json.dumps({"url": url, "password": "local-fixture"}))
            with self.assertRaises(ValueError):
                provider.Astra(self.registration)
        self.assertFalse(self.sent)

    @unittest.skipUnless(GATE.is_file(), "build //:gate for the end-to-end session")
    def test_astra_once_runs_only_the_local_gate_and_never_approves_piped_input(self):
        (self.work / "a.py").write_text("sample = 1")
        calls = [{"id": "id1", "name": "read", "arguments": {"path": "a.py"}},
                 {"id": "id1", "name": "edit", "arguments": {"path": "extra", "old": "", "new": "x"}}]
        self.replies.extend([{"data": {"text": json.dumps({"calls": calls})}},
                             {"data": {"text": '{"answer":"checked"}'}},
                             {"data": {"text": json.dumps({"calls": calls[1:]})}}])
        env = {"PATH": "/usr/bin:/bin", "XDG_STATE_HOME": str(self.folder), "OPENRATTLE_KEY": "other-fixture"}
        cmd = [ROOT / "openrattle", "--astra", "--ask", "look"]
        for code in (0, 1):
            result = subprocess.run(cmd, env=env, cwd=self.work, input="yes\n", text=True,
                                    capture_output=True, timeout=12)
            self.assertEqual(result.returncode, code, result.stderr)
            self.assertFalse((self.work / "extra").exists())
            self.assertNotIn("local-fixture", result.stdout + result.stderr)
        self.assertEqual(len(self.sent), 3)
        for path, auth, body in self.sent:
            self.assertEqual(path, "/api/experimental/generate/text")
            self.assertEqual(auth, "Basic " + base64.b64encode(b"opencode:local-fixture").decode())
            self.assertEqual(body["model"], {"providerID": "xingchiapi", "id": "gpt-6.3-astra", "variant": "low"})
            self.assertNotIn("fixture", body["prompt"])
        self.assertIn("sample = 1", self.sent[1][2]["prompt"])
        self.assertIn("Repeated", self.sent[1][2]["prompt"])
