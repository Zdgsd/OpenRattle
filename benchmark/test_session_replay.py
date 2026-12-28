"""Optional integration check with a local scripted provider and disposable files."""
import json
import os
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from replay import from_response, replay


class FixtureServer(HTTPServer):
    first: dict
    requests: list[dict]


class Script(BaseHTTPRequestHandler):
    def log_message(self, format, *_):
        pass

    def do_POST(self):
        assert isinstance(self.server, FixtureServer)
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.requests.append(json.loads(body))
        response = self.server.first if len(self.server.requests) == 1 else {
            "choices": [{"message": {"role": "assistant", "content": "done"}}]
        }
        data = json.dumps(response | {"usage": {"prompt_tokens": 2, "completion_tokens": 1,
                                                "total_tokens": 3}}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def run_session(first, arm, budget):
    binary = Path(os.environ["OPENRATTLE_TEST_REPL"]).resolve()
    with tempfile.TemporaryDirectory() as tmp, FixtureServer(("127.0.0.1", 0), Script) as server:
        server.requests = []
        server.first = first
        path = Path(tmp)
        (path / "one").write_text("first marker")
        (path / "two").write_text("second marker")
        env = {"PATH": "/usr/bin:/bin", "OPENRATTLE_CONTROL": arm,
               "OPENRATTLE_URL": f"http://127.0.0.1:{server.server_port}",
               "OPENRATTLE_TRACE": "trace.jsonl", "OPENRATTLE_BUDGET": str(budget)}
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        try:
            subprocess.run([binary], env=env, cwd=path, check=True, timeout=10,
                           text=True, input="fixture\n/quit\n", capture_output=True)
        finally:
            server.shutdown()
            thread.join()
        result = replay((path / "trace.jsonl").read_bytes(), arm, budget)
        return result, server.requests


@unittest.skipUnless(os.environ.get("OPENRATTLE_TEST_REPL"), "set OPENRATTLE_TEST_REPL to a trusted REPL")
class SessionTest(unittest.TestCase):
    def test_identical_batch_in_both_arms(self):
        # The provider fixture only ever requests `read` on these two files.
        for second, cap, reason in [("a", 3, "duplicate"), ("", 3, "empty_id"),
                                    ("b", 1, "cut"), ("b", 3, None)]:
            with self.subTest(reason=reason):
                calls = [{"type": "function", "id": key,
                          "function": {"name": "read", "arguments": filename}}
                         for key, filename in [("a", "one"), (second, "two")]]
                first = {"choices": [{"finish_reason": "tool_calls", "message": {
                    "role": "assistant", "content": "", "tool_calls": calls,
                }}]}
                expected = from_response(json.dumps(first), ["read", "run"], cap)
                self.assertEqual(expected.reason, reason)
                baseline, left = run_session(first, "conventional", cap)
                controlled, right = run_session(first, "controlled", cap)
                self.assertEqual(left[0], right[0])
                self.assertEqual(left[0]["model"], "qwen4-35b")
                self.assertEqual(baseline.witness, expected)
                self.assertEqual(controlled.witness, expected)
                self.assertEqual(baseline.dispatches, 2)
                self.assertEqual(controlled.dispatches, 1 if reason else 2)
                if reason == "cut":
                    self.assertEqual((len(left), len(right)), (1, 1))
                else:
                    self.assertIn("second marker", json.dumps(left[1]))
                    self.assertIn("first marker", json.dumps(right[1]))
                    self.assertEqual("second marker" in json.dumps(right[1]), reason is None)
