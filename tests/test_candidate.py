"""Python staging must leave real project files and the ordinary undo stack alone."""
import io
import itertools
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from openrattle_cli import runner
from openrattle_cli.policy import GATE, Policy
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.session import Session
from openrattle_cli.state import Project, digest
from openrattle_cli.terminal import command, main
from openrattle_cli.workspace import Refused, Workspace


def call(name, **args):
    return envelope("", [function_call("same", name, json.dumps(args))])


READ = call("read", path="app.py")
EDIT = call("edit", path="app.py", old="return 0", new="return 1")
CREATE = call("edit", path="lib.py", old="", new="value = 1\n")
TEST = call("test")
ANSWER = envelope("Done. Accepted.", [])
PASS = (0, ".\n" + "-" * 70 + "\nRan 1 test in 0.001s\n\nOK\n")
BASE = "def value():\n    return 0\n"


@unittest.skipUnless(GATE.is_file(), "build //:gate for staging")
class CandidateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root, self.state = self.base / "project", self.base / "private"
        self.root.mkdir()
        self.state.mkdir(mode=0o700)
        self.file = self.root / "app.py"
        self.file.write_text(BASE)
        self.file.chmod(0o640)
        self.new = self.root / "lib.py"
        self.path = self.state / "candidate.json"
        self.log = []
        installed = patch.object(runner, "BWRAP", Path("/usr/bin/true"))
        installed.start()
        self.addCleanup(installed.stop)

    def session(self, *replies, approve=lambda _: True):
        policy = Policy(Project(self.state), self.log.append)
        return Session(Workspace(self.root, policy, policy.tell, approve), Mock(side_effect=list(replies)), 24)

    def unchanged(self):
        self.assertEqual(self.file.read_text(), BASE)
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o640)
        self.assertFalse(self.new.exists())

    def stage(self):
        session = self.session(READ, EDIT, CREATE, TEST, ANSWER)
        with patch.object(runner, "sandbox", return_value=PASS):
            command(session, "/stage-python change two files")
        self.assertIn("CandidateReady", session.status())
        self.unchanged()
        return session

    def test_native_promotion_requires_all_four_inputs_and_exact_arity(self):
        rows = list(itertools.product((0, 1), repeat=4))
        lines = "".join("promote " + " ".join(map(str, row)) + "\n" for row in rows)
        result = subprocess.run([GATE], input=lines, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["allow" if all(row) else "deny" for row in rows])
        for fields in ("1 1 1", "1 1 1 1 1", "1 0 1 x", "2 1 1 1"):
            result = subprocess.run([GATE], input=f"promote {fields}\n", capture_output=True, text=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("allow", result.stdout)

    def test_overlay_reads_search_listing_test_and_review_survive_restart(self):
        session = self.session(READ, EDIT, CREATE, READ, call("list", path="."),
                               call("search", path=".", text="value = 1"), TEST, ANSWER)

        def run(folder):
            self.unchanged()
            self.assertEqual((Path(folder) / "app.py").read_text(), BASE.replace("0", "1"))
            self.assertEqual((Path(folder) / "lib.py").read_text(), "value = 1\n")
            return PASS

        with patch.object(runner, "sandbox", side_effect=run):
            command(session, "/stage-python private task")
        self.assertIn("CandidateReady", session.status())
        messages = session.provider.call_args.args[0]
        outputs = [m["content"] for m in messages if m["role"] == "tool"]
        self.assertEqual(outputs[3], BASE.replace("0", "1"))
        self.assertIn("lib.py", outputs[4])
        self.assertIn("lib.py:1:", outputs[5])
        self.unchanged()
        self.assertFalse(session.workspace.undo_stack)
        self.assertFalse(session.history)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("private task", self.path.read_text())
        self.assertNotIn("return 1", (self.state / "journal.json").read_text())
        restored = self.session()
        command(restored, "/candidate")
        for text in ("CandidateReady", "Edit app.py", "Create lib.py", "return 1"):
            self.assertIn(text, self.log[-1])
        command(restored, "/journal")
        self.assertIn("stage-python", self.log[-1])
        self.assertIn("replayed", self.log[-1])
        with self.assertRaisesRegex(Refused, "candidate"):
            command(restored, "/stage-python overwrite")
        restored.provider.assert_not_called()

    def test_failure_and_interruption_preserve_only_reviewed_work(self):
        session = self.session(READ, EDIT, CREATE, TEST, ANSWER)
        with patch.object(runner, "sandbox", return_value=(1, "failed")):
            command(session, "/stage-python broken")
        self.assertIn("VerificationFailed", session.status())
        self.unchanged()
        command(self.session(approve=lambda _: False), "/discard-candidate")
        self.assertTrue(self.path.exists())
        command(self.session(), "/discard-candidate")
        self.assertFalse(self.path.exists())
        interrupted = self.session(READ, EDIT, KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            command(interrupted, "/stage-python first")
        command(self.session(), "/candidate")
        self.assertIn("Edit app.py", self.log[-1])
        self.assertNotIn("CandidateReady", self.log[-1])
        self.assertNotIn("Create lib.py", self.log[-1])
        self.unchanged()

    def test_drift_including_mode_invalidates_live_and_reopened_candidate(self):
        session = self.stage()
        self.file.chmod(0o600)
        self.assertIn("VerificationIncomplete", session.status())
        command(self.session(), "/candidate")
        self.assertIn("stale", self.log[-1].lower())
        self.assertNotIn("CandidateReady", self.log[-1])
        self.assertIn("Create lib.py", self.log[-1])

    def test_changed_dependency_during_stage_review_cannot_enter_checkpoint(self):
        def race(_):
            (self.root / "dep.py").write_text("x = 2")
            return True

        session = self.session(READ, EDIT, ANSWER, approve=race)
        command(session, "/stage-python change")
        self.assertNotIn("CandidateReady", session.status())
        self.assertFalse(self.path.exists())
        self.unchanged()

    def test_staged_create_replacement_and_net_zero(self):
        session = self.session(READ, EDIT, READ, call("edit", path="app.py", old="return 1", new="return 0"),
                               TEST, ANSWER)
        with patch.object(runner, "sandbox", return_value=PASS):
            command(session, "/stage-python revert")
        self.assertIn("VerificationIncomplete", session.status())
        command(self.session(), "/candidate")
        self.assertNotIn("CandidateReady", self.log[-1])
        self.unchanged()

    def test_denied_or_protected_changes_never_create_a_checkpoint(self):
        (self.root / "specs").mkdir()
        denied = Mock(return_value=False)
        session = self.session(call("edit", path="specs/test.py", old="", new="pass"),
                               call("edit", path="notes.txt", old="", new="pass"), READ, EDIT, TEST, approve=denied)
        command(session, "/stage-python decline")
        self.assertIn("Blocked", session.status())
        self.assertEqual(denied.call_count, 1)
        self.assertFalse(self.path.exists())
        self.unchanged()

    def test_lost_checkpoint_result_requires_acknowledgement_of_private_version(self):
        session = self.session(READ, EDIT, TEST, ANSWER)
        with patch.object(session.workspace.journal, "result", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            command(session, "/stage-python change")
        restored = self.session()
        self.assertTrue(restored.workspace.journal.pending)
        with self.assertRaises(Refused):
            command(restored, "/discard-candidate")
        command(restored, "/recover")
        self.assertIn("observed-after", self.log[-2])
        self.assertFalse(restored.workspace.journal.pending)
        command(restored, "/candidate")
        self.assertNotIn("CandidateReady", self.log[-1])
        self.unchanged()

    def test_linked_damaged_or_protected_checkpoint_is_rejected(self):
        self.stage()
        data = json.loads(self.path.read_text())
        self.path.write_text("{}")
        with self.assertRaises(ValueError):
            command(self.session(), "/candidate")
        data["record"]["changes"]["specs/test.py"] = data["record"]["changes"].pop("app.py")
        data["checksum"] = digest(data["record"])
        self.path.write_text(json.dumps(data))
        with self.assertRaises((Refused, ValueError)):
            command(self.session(), "/candidate")
        self.path.unlink()
        self.path.symlink_to(self.file)
        with self.assertRaises(OSError):
            command(self.session(), "/candidate")
        self.unchanged()

    @unittest.skipUnless(os.environ.get("OPENRATTLE_TEST_BWRAP"), "set a trusted OPENRATTLE_TEST_BWRAP")
    def test_one_shot_stage_uses_real_sandbox_on_copy_only(self):
        (self.root / "test_case.py").write_text("import unittest, app, lib\nclass Case(unittest.TestCase):\n"
                                               "    def test_value(self): self.assertEqual(app.value(), lib.value)\n")
        argv = ["openrattle", "--workspace", str(self.root), "--stage-python", "fix"]
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])), \
                patch.dict(os.environ, {"XDG_STATE_HOME": str(self.state)}, clear=True), \
                patch("sys.argv", argv), patch("openrattle_cli.terminal.Provider") as provider, \
                patch("openrattle_cli.terminal.confirm", return_value=True), redirect_stdout(io.StringIO()) as output:
            provider.return_value.side_effect = [ANSWER, READ, EDIT, CREATE, TEST, ANSWER]
            self.assertEqual(main(), 1)
            self.assertEqual(main(), 0)
        self.assertIn("CandidateReady", output.getvalue())
        self.assertIn("4/24 tools", output.getvalue())
        self.unchanged()
