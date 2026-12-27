"""Local HTTP fixtures only. No account, network service or external model required."""
import base64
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
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.work = self.folder / "work"
        self.work.mkdir()
        self.replies, self.sent, self.headers = [], [], []
        headers = self.headers
        sent, replies = self.sent, self.replies

        class Local(BaseHTTPRequestHandler):
            def do_POST(self):
                headers.append(self.headers)
                sent.append((self.path, self.headers.get("Authorization"),
                             json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                reply = replies.pop(0)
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

    def test_messages_groups_tool_results_and_preserves_cache_usage(self):
        api = provider.Provider(self.url + "/v1/messages", "fixture", "example", read_pages=True, repo_search="files")
        blocks = [{"type": "tool_use", "name": "read", "id": k, "input": {"path": k}} for k in ("a", "b")]
        first = {"type": "message", "role": "assistant", "stop_reason": "tool_use", "content": blocks,
                 "usage": {"input_tokens": 20, "output_tokens": 10, "cache_read_input_tokens": 5,
                           "cache_creation_input_tokens": 2}}
        final = first | {"stop_reason": "end_turn", "content": [{"type": "text", "text": "done"}]}
        self.replies.extend([first, final, first | {"stop_reason": "max_tokens"}, first | {"content": []},
                             first | {"stop_reason": "end_turn"}, final | {"content": [{"type": "unknown"}]}])
        messages: list[dict] = [{"role": "system", "content": "instructions"}, {"role": "user", "content": "look"}]
        reply = api(messages)
        _, calls = provider.parse_reply(reply)
        self.assertEqual(reply["usage"]["total_tokens"], 37)
        self.assertEqual([provider.arguments(c["function"]) for c in calls], [{"path": "a"}, {"path": "b"}])
        messages.append({"role": "assistant", "content": "", "tool_calls": calls})
        messages.extend({"role": "tool", "tool_call_id": k, "content": "data"} for k in ("a", "b"))
        self.assertEqual(provider.parse_reply(api(messages)), ("done", []))
        path, auth, body = self.sent[1]
        self.assertEqual((path, auth, body["system"]), ("/v1/messages", None, "instructions"))
        self.assertEqual(self.headers[1]["x-api-key"], "example")
        self.assertEqual(self.headers[1]["anthropic-version"], "2023-06-01")
        self.assertEqual(body["messages"][1]["content"], blocks)
        self.assertEqual(body["messages"][2], {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": k, "content": "data"} for k in ("a", "b")]})
        self.assertIn("input_schema", body["tools"][0])
        schema = next(t["input_schema"] for t in body["tools"] if t["name"] == "read")
        self.assertEqual(schema["required"], ["path"])
        self.assertEqual(schema["properties"]["limit"], {"type": "integer", "minimum": 1, "maximum": 200})
        search = next(t["input_schema"] for t in body["tools"] if t["name"] == "search")
        self.assertEqual(search["properties"]["mode"]["enum"], ["literal", "glob"])
        self.assertGreater(body["max_tokens"], 0)
        for _ in range(4):
            with self.assertRaises(ValueError):
                api(messages)

    def test_nim_style_chat_preserves_model_name_and_bearer_auth(self):
        api = provider.Provider(self.url + "/v1", "vendor/model", "example")
        self.replies.append(provider.envelope("done", []))
        self.assertEqual(provider.parse_reply(api([{"role": "user", "content": "hello"}])), ("done", []))
        path, auth, body = self.sent[0]
        self.assertEqual((path, auth, body["model"]), ("/v1/chat/completions", "Bearer example", "vendor/model"))
        self.assertNotIn("x-api-key", self.headers[0])
        read = next(t["function"] for t in body["tools"] if t["function"]["name"] == "read")
        self.assertEqual(read["parameters"]["properties"], {"path": {"type": "string"}})

    @unittest.skipUnless(GATE.is_file(), "build //:gate for the end-to-end session")
    def test_read_pages_are_opt_in_for_both_schema_and_execution(self):
        (self.work / "sample.py").write_text("first\nsecond\nthird\n")
        env = {"PATH": "/usr/bin:/bin", "XDG_STATE_HOME": str(self.folder), "OPENRATTLE_URL": self.url}
        for flags in ([], ["--read-pages"]):
            read = provider.function_call("r", "read", '{"path":"sample.py","offset":2,"limit":1}')
            self.replies.extend([provider.envelope("", [read]), provider.envelope("done", [])])
            result = subprocess.run([ROOT / "openrattle", "--ask", "inspect", *flags], env=env, cwd=self.work,
                                    text=True, capture_output=True, timeout=12)
            self.assertEqual(result.returncode, 0, result.stderr)
            body = self.sent[-1][2]
            spec = next(t["function"] for t in body["tools"] if t["function"]["name"] == "read")
            self.assertEqual("offset" in spec["parameters"]["properties"], bool(flags))
            self.assertEqual(body["messages"][-1]["content"], "Lines 2-2 of 3:\nsecond\n" if flags else
                             "Invalid arguments. Follow the tool schema.")

    @unittest.skipUnless(GATE.is_file(), "build //:gate for the end-to-end session")
    def test_search_schema_and_execution_match_cli_permissions(self):
        (self.work / "sample.py").write_text("def sample(): pass\n")
        env = {"PATH": "/usr/bin:/bin", "XDG_STATE_HOME": str(self.folder), "OPENRATTLE_URL": self.url}
        for setting in (None, "files", "python"):
            flags = ["--repo-search", setting] if setting else []
            calls = [provider.function_call(mode, "search", json.dumps({"path": ".", "text": text, "mode": mode}))
                     for mode, text in [("glob", "*.py"), ("definition", "sample")]]
            self.replies.extend([provider.envelope("", calls), provider.envelope("done", [])])
            result = subprocess.run([ROOT / "openrattle", "--ask", "find", "--read-pages", *flags], env=env,
                                    cwd=self.work, text=True, capture_output=True, timeout=12)
            self.assertEqual(result.returncode, 0, result.stderr)
            body = self.sent[-1][2]
            spec = next(t["function"] for t in body["tools"] if t["function"]["name"] == "search")
            self.assertEqual(spec["parameters"]["required"], ["path", "text"])
            self.assertEqual("mode" in spec["parameters"]["properties"], bool(setting))
            denied = "Invalid arguments. Follow the tool schema."
            self.assertEqual(body["messages"][-2]["content"], "sample.py" if setting else denied)
            self.assertEqual(body["messages"][-1]["content"], "sample.py:1: def sample(): pass" if setting == "python" else denied)

    @unittest.skipUnless(GATE.is_file(), "build //:gate for the end-to-end session")
    def test_local_model_defaults_to_qwen4_and_respects_explicit_choices(self):
        env = {"PATH": "/usr/bin:/bin", "XDG_STATE_HOME": str(self.folder), "OPENRATTLE_URL": self.url}
        for settings, flags, expected in [({}, [], "qwen4-35b"), ({"OPENRATTLE_MODEL": "custom"}, [], "custom"),
                                           ({"OPENRATTLE_MODEL": "custom"}, ["--model", "chosen"], "chosen")]:
            self.replies.append(provider.envelope("done", []))
            result = subprocess.run([ROOT / "openrattle", "--ask", "hello", *flags], env=env | settings,
                                    cwd=self.work, text=True, capture_output=True, timeout=12)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.sent[-1][2]["model"], expected)

    def test_incomplete_messages_usage_does_not_count_as_zero(self):
        final = {"type": "message", "role": "assistant", "stop_reason": "end_turn",
                 "content": [{"type": "text", "text": "done"}]}
        for usage in [None, {"input_tokens": 5}, {"input_tokens": 5, "output_tokens": True},
                      {"input_tokens": 5, "output_tokens": 1, "cache_read_input_tokens": -1}]:
            self.assertIsNone(provider.messages_reply(final | {"usage": usage})["usage"])

    def test_responses_translates_function_calls_and_results(self):
        api = provider.Provider(self.url + "/v1/responses", "fixture", "example", read_pages=True, repo_search="python")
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
        read = next(t for t in request["tools"] if t["name"] == "read")
        self.assertIs(read["strict"], False)
        self.assertEqual(read["parameters"]["properties"]["offset"]["type"], "integer")
        search = next(t for t in request["tools"] if t["name"] == "search")
        self.assertIs(search["strict"], False)
        self.assertIn("reference", search["parameters"]["properties"]["mode"]["enum"])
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
        cmd = [ROOT / "openrattle", "--astra", "--ask", "look", "--repo-search", "python"]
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
            self.assertIn("definition", body["prompt"])
        self.assertIn("sample = 1", self.sent[1][2]["prompt"])
        self.assertIn("Repeated", self.sent[1][2]["prompt"])
