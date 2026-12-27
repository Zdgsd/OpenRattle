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
    def launch(self, out, **env):
        argv = ["run.py", "--task", "reg-create-and-verify", "--reps", "1", "--out", str(out)]
        with patch.dict(os.environ, {"OPENRATTLE_KEY": "fixture", **env}, clear=True), \
                patch("sys.argv", argv), patch.object(run, "REPL", __file__), \
                patch.object(run.subprocess, "run") as spawn, \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            spawn.return_value.stdout = "fixture"
            code = run.main()
            return code, spawn.call_args_list

    def test_only_qwythos_reaches_both_arms_and_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "new"
            code, calls = self.launch(out)
            self.assertEqual(code, 0)
            models = [c.kwargs["env"]["OPENRATTLE_MODEL"] for c in calls if c.args[0] == [__file__]]
            self.assertEqual(models, ["qwythos-35b", "qwythos-35b"])
            self.assertEqual(json.loads((out / "manifest.json").read_text())["model"], "qwythos-35b")

    def test_conflicting_model_stops_before_starting_or_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "new"
            self.assertEqual(self.launch(out, OPENRATTLE_MODEL="gpt-6.3-astra"), (2, []))
            self.assertFalse(out.exists())

    def test_never_overwrite_a_previous_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            previous = Path(tmp) / "records.json"
            previous.write_text("frozen")
            self.assertEqual(self.launch(tmp, OPENRATTLE_MODEL="qwythos-35b"), (2, []))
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
