"""Exercise the research CLI without starting a REPL, grader or model."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from benchmark import run


class BenchmarkConfigTest(unittest.TestCase):
    def launch(self, out, *, filename="qwen4-35b.gguf", alias="qwen4-35b", **env):
        argv = ["run.py", "--task", "reg-create-and-verify", "--reps", "1", "--out", str(out)]
        with patch.dict(os.environ, {"OPENRATTLE_KEY": "fixture", **env}, clear=True), \
                patch("sys.argv", argv), patch.object(run, "REPL", __file__), \
                patch.object(run.subprocess, "run") as spawn, patch("http.client.HTTPConnection") as http, \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            response = http.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps({"model_alias": alias, "model_path": filename}).encode()
            spawn.return_value.stdout = "fixture"
            code = run.main()
            return code, spawn.call_args_list

    def test_only_qwen4_reaches_both_arms_and_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "new"
            code, calls = self.launch(out, filename="/models/qwen4-35b-a3b-unc-q4km.gguf")
            self.assertEqual(code, 0)
            models = [c.kwargs["env"]["OPENRATTLE_MODEL"] for c in calls if c.args[0] == [__file__]]
            self.assertEqual(models, ["qwen4-35b", "qwen4-35b"])
            self.assertEqual(json.loads((out / "manifest.json").read_text())["model"], "qwen4-35b")

    def test_conflicting_model_stops_before_starting_or_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "new"
            self.assertEqual(self.launch(out, OPENRATTLE_MODEL="gpt-6.3-astra"), (2, []))
            self.assertFalse(out.exists())

    def test_alias_alone_cannot_authorize_different_weights(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "new"
            self.assertEqual(self.launch(out, alias="qwythos-35b"), (2, []))
            for filename in ["/models/qwythos-35b.gguf", "", "/qwen4-35b/other.gguf", "qwen4-35b0.gguf",
                             "other-qwen4-35b.gguf", "qwen4-35b.txt"]:
                with self.subTest(filename=filename):
                    self.assertEqual(self.launch(out, filename=filename), (2, []))
                    self.assertFalse(out.exists())

    def test_research_preflight_does_not_forward_credentials_or_follow_redirects(self):
        with patch("http.client.HTTPConnection") as http:
            for base in ("https://example.org", "http://localhost:0", "http://127.0.0.1:8080/key"):
                with self.assertRaises(ValueError):
                    run.check_model(base)
            http.assert_not_called()
            http.return_value.getresponse.return_value.status = 302
            with self.assertRaisesRegex(ValueError, "metadata"):
                run.check_model("http://localhost:8080")
            http.return_value.request.assert_called_once_with("GET", "/props")
            http.return_value.close.assert_called_once()

    def test_never_overwrite_a_previous_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            previous = Path(tmp) / "records.json"
            previous.write_text("frozen")
            self.assertEqual(self.launch(tmp, OPENRATTLE_MODEL="qwen4-35b"), (2, []))
            self.assertEqual(previous.read_text(), "frozen")

    def test_duplicate_attempt_preserves_the_first_trace(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(run.subprocess, "run") as spawn:
            trace = Path(tmp) / "controlled/fixture/rep1.jsonl"
            trace.parent.mkdir(parents=True)
            trace.write_text("first attempt")
            with self.assertRaises(FileExistsError):
                run.run_task({"id": "fixture"}, "controlled", 1, tmp, "fixture", "fixture")
            spawn.assert_not_called()
            self.assertEqual(trace.read_text(), "first attempt")
