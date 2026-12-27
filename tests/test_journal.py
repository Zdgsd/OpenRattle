"""Offline workspace controls for reviewed execution and restart recovery."""
import itertools
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from openrattle_cli import runner
from openrattle_cli.policy import GATE, ROOT, Policy
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.session import Session
from openrattle_cli.state import Project
from openrattle_cli.terminal import command
from openrattle_cli.workspace import Refused, Workspace


@unittest.skipUnless(GATE.is_file(), "build //:gate for the execution protocol")
class ExecutionGateTests(unittest.TestCase):
    def test_only_the_current_execution_can_advance_in_order(self):
        # Phase 0 is closed, 1 reserved, 2 running, 3 has a result.
        # Actions 1, 2 and 3 start, record a result and complete respectively.
        lines, expected = [], []
        for phase, action, same, live in itertools.product(range(5), range(5), range(2), range(2)):
            lines.append(f"advance {phase} {action} {same} {live}")
            allowed = same and ((phase, action) in ((2, 2), (3, 3)) or (phase == action == 1 and live))
            expected.append("allow" if allowed else "deny")
        proc = subprocess.run([GATE], input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=5)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), expected)

    def test_advance_requires_two_numbers_and_two_bits(self):
        for bad in ("1 1 1", "1 1 1 1 1", "1 1 2 1", "1 1 1 2", "a 1 1 1"):
            with self.subTest(bad=bad):
                proc = subprocess.run([GATE], input=f"advance {bad}\n", capture_output=True, text=True, timeout=5)
                self.assertNotEqual(proc.returncode, 0)
                self.assertNotIn("allow", proc.stdout)


def call(name, **args):
    return envelope("", [function_call("private-wire-id", name, json.dumps(args))])


EDIT = call("edit", path="app.py", old="", new="private_source = 1\n")
TEST = call("test")
ANSWER = envelope("private answer", [], {"total_tokens": 12, "completion_tokens": 3})
ONE_TEST = ".\n" + "-" * 70 + "\nRan 1 test in 0.001s\n\nOK\n"


@unittest.skipUnless(GATE.is_file(), "build //:gate for execution recovery")
class JournalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root, self.private = self.base / "project", self.base / "private"
        self.root.mkdir()
        self.private.mkdir(mode=0o700)
        self.path = self.private / "journal.json"
        self.file = self.root / "app.py"
        self.log = []
        installed = patch.object(runner, "BWRAP", Path("/usr/bin/true"))
        installed.start()
        self.addCleanup(installed.stop)

    def session(self, *script, confirm=lambda _: True):
        policy = Policy(Project(self.private), self.log.append)
        work = Workspace(self.root, policy, policy.tell, confirm)
        return Session(work, Mock(side_effect=list(script)), None)

    def latest(self):
        data = json.loads(self.path.read_text())
        self.assertEqual(data["schema"], "openrattle/journal-v1")
        return data["requests"][-1]

    def test_reviewed_effects_have_distinct_ordered_private_receipts(self):
        session = self.session(EDIT, TEST, ANSWER)
        with patch.object(runner, "sandbox", return_value=(0, ONE_TEST)):
            self.assertEqual(session.turn("private objective", python_change=True), "CandidateReady")
        request = self.latest()
        self.assertEqual(request["scope"], "python-change")
        self.assertIn("current-unittest", request["requires"])
        self.assertEqual(request["end"]["decision"], "CandidateReady")
        self.assertIsNone(request["end"]["tokens"])
        edit, test = request["calls"]
        self.assertNotEqual(edit["id"], test["id"])
        self.assertEqual(edit["provider"], test["provider"])
        for op in (edit, test):
            self.assertEqual(op["events"], ["proposal", "approved", "reserved", "started", "result", "completed"])
            self.assertEqual(len(op["permit"]), 64)
        self.assertEqual(test["target"]["snapshot"], runner.snapshot_id(runner.sources(session.workspace)))
        self.assertEqual(test["result"], {"code": 0, "tests": 1})
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(list(self.root.iterdir()), [self.file])
        for text in ("private", "Ran 1 test", str(self.root)):
            self.assertNotIn(text, self.path.read_text())
        new = self.session(ANSWER)
        command(new, "/journal")
        self.assertIn("CandidateReady", self.log[-1])
        self.assertIn("historical", self.log[-1].lower())
        self.assertNotIn("CandidateReady", new.status())
        self.assertEqual(new.turn("new task", python_change=True), "VerificationIncomplete")
        self.assertEqual(self.latest()["end"]["tokens"], 12)

    def test_stale_python_dependency_during_review_and_declined_retry_never_start(self):
        def approve(_):
            (self.root / "dependency.py").write_text("changed = True\n")
            return True

        session = self.session(EDIT, ANSWER, confirm=approve)
        self.assertEqual(session.turn("change", python_change=True), "VerificationIncomplete")
        self.assertFalse(self.file.exists())
        self.assertNotIn("started", self.latest()["calls"][0]["events"])
        veto = self.session(EDIT, confirm=lambda _: False)
        self.assertEqual(veto.turn("decline", python_change=True), "Blocked")
        self.assertEqual(self.latest()["calls"][0]["events"], ["proposal", "declined"])

    def test_review_timeout_and_changed_recipe_need_new_approval(self):
        from openrattle_cli import journal

        with patch.object(journal, "WINDOW_NS", 0):
            self.assertEqual(self.session(EDIT, ANSWER).turn("expired", python_change=True), "VerificationIncomplete")
        self.assertFalse(self.file.exists())
        self.assertNotIn("started", self.latest()["calls"][0]["events"])
        self.file.write_text("pass")
        with patch.object(runner, "RECIPE", runner.RECIPE), patch.object(runner, "sandbox") as sandbox:
            def changed(_):
                runner.RECIPE = (*runner.RECIPE, "-v")
                return True

            self.session(TEST, ANSWER, confirm=changed).turn("check")
            sandbox.assert_not_called()
        self.assertNotIn("started", self.latest()["calls"][0]["events"])

    def test_late_or_duplicate_result_cannot_complete_a_reused_provider_id(self):
        session = self.session(EDIT, TEST, ANSWER)
        journal = session.workspace.journal
        original = journal.result
        tickets = []

        def record(ticket, observation):
            if tickets:
                with self.assertRaises(RuntimeError):
                    original(tickets[0], observation)
            tickets.append(ticket)
            original(ticket, observation)
            with self.assertRaises(RuntimeError):
                original(ticket, observation)

        with patch.object(journal, "result", side_effect=record), patch.object(runner, "sandbox", return_value=(0, ONE_TEST)):
            self.assertEqual(session.turn("fix", python_change=True), "CandidateReady")
        self.assertEqual(len(tickets), 2)
        with self.assertRaises(RuntimeError):
            original(tickets[1], {"code": 0, "tests": 2})

    def test_broken_or_linked_journal_stops_before_provider_and_write(self):
        provider = Mock(side_effect=[EDIT, ANSWER])
        for bad in ("truncated", "{}", "link"):
            if bad == "link":
                self.path.symlink_to(self.private / "absent")
            else:
                self.path.write_text(bad)
                self.path.chmod(0o600)
            with self.subTest(bad=bad), self.assertRaises((ValueError, RuntimeError, OSError)):
                session = self.session()
                session.provider = provider
                session.turn("fix")
            self.assertFalse(self.file.exists())
            provider.assert_not_called()
            self.path.unlink()

    def test_abrupt_exit_after_write_blocks_restart_and_undo_until_reviewed(self):
        code = '''
import os, sys
from pathlib import Path
from openrattle_cli.policy import Policy
from openrattle_cli.state import Project
from openrattle_cli.workspace import Workspace
class Crash(Workspace):
    def _commit(self, parent, name, change):
        super()._commit(parent, name, change)
        os._exit(73)
work = Crash(Path(sys.argv[1]), Policy(Project(Path(sys.argv[2])), print), print, lambda _: True)
work.edit("app.py", "", "original")
'''
        proc = subprocess.run([sys.executable, "-B", "-c", code, self.root, self.private], cwd=ROOT,
                              capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, 73, proc.stderr)
        self.assertEqual(self.file.read_text(), "original")
        self.assertEqual(self.latest()["calls"][-1]["events"][-1], "started")
        session = self.session(ANSWER, confirm=lambda _: False)
        self.assertEqual(session.turn("again", python_change=True), "Blocked")
        self.assertIn("/recover", session.status())
        self.assertEqual(session.turn("ordinary"), "paused")
        session.provider.assert_not_called()
        command(session, "/recover")
        self.assertTrue(session.workspace.journal.pending)
        self.file.write_text("external")
        session.workspace.confirm = Mock(return_value=True)
        with self.assertRaisesRegex(Refused, "differs"):
            command(session, "/recover")
        session.workspace.confirm.assert_not_called()
        self.assertEqual(self.file.read_text(), "external")
        self.file.write_text("original")
        with patch.object(session.workspace, "_commit") as write:
            command(session, "/recover")
            write.assert_not_called()
        session.workspace.confirm.assert_called_once()
        self.assertFalse(session.workspace.journal.pending)
        self.assertEqual(self.latest()["calls"][-1]["events"][-1], "observed-after")
        self.assertEqual(self.session(ANSWER).turn("fresh"), "answered")

    def test_uncertain_undo_and_recovery_recheck(self):
        session = self.session(EDIT, ANSWER)
        session.turn("edit")
        with patch.object(session.workspace, "_commit", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            command(session, "/undo")
        self.assertEqual(self.latest()["calls"][0]["tool"], "undo")
        self.assertTrue(session.workspace.journal.pending)
        with self.assertRaisesRegex(Refused, "/recover"):
            command(session, "/undo")

        def race(_):
            self.file.chmod(0o700)
            return True

        session.workspace.confirm = race
        with self.assertRaisesRegex(Refused, "changed"):
            command(session, "/recover")
        self.assertTrue(session.workspace.journal.pending)
        self.file.chmod(0o600)
        session.workspace.confirm = lambda _: True
        command(session, "/recover")
        self.assertEqual(self.latest()["calls"][0]["events"][-1], "observed-before")
        self.assertTrue(self.file.exists())

    def test_failed_journal_write_never_releases_the_operation(self):
        session = self.session(EDIT, ANSWER)
        with patch("os.fsync", side_effect=OSError("disk full")), self.assertRaises((RuntimeError, OSError)):
            session.turn("write")
        self.assertFalse(self.file.exists())
        session.provider.assert_not_called()

    def test_review_interruption_does_not_restore_authority(self):
        first = self.session(EDIT, confirm=Mock(side_effect=KeyboardInterrupt))
        with self.assertRaises(KeyboardInterrupt):
            first.turn("start", python_change=True)
        self.assertEqual(self.latest()["end"]["decision"], "Blocked")
        self.assertNotIn("started", self.latest()["calls"][-1]["events"])
        approve = Mock(return_value=True)
        session = self.session(EDIT, ANSWER, confirm=approve)
        self.assertEqual(session.turn("retry", python_change=True), "VerificationIncomplete")
        approve.assert_called_once()
