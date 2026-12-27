"""Bounded repairs on disposable public tests. Private grading is a separate user action."""
import itertools
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from openrattle_cli import runner
from openrattle_cli.policy import GATE, Policy
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.session import Session
from openrattle_cli.state import Project
from openrattle_cli.terminal import command
from openrattle_cli.workspace import Workspace


def call(name, **args):
    return envelope("", [function_call(name, name, json.dumps(args))])


def edit(old, new):
    return call("edit", path="bounds.py", old=old, new=new)


def failed(name):
    return (1, f".F\n{'=' * 70}\nFAIL: test_{name} (test_bounds.Case)\n{'-' * 70}\n"
            f"AssertionError: example\n\n{'-' * 70}\nRan 2 tests in 0.001s\n\nFAILED (failures=1)\n")


READ = call("read", path="bounds.py")
TEST = call("test")
ANSWER = envelope("Accepted.", [])
SOURCE = "def clamp(x): return max(0, x)\n"
BREAK = edit("max(0, x)", "min(5, x)")
FIX = edit("min(5, x)", "min(5, max(0, x))")
TASK = "Clamp x between 0 and 5"
PUBLIC = """import unittest, bounds
class Case(unittest.TestCase):
    def test_lower(self): self.assertEqual(bounds.clamp(-1), 0)
    def test_upper(self): self.assertEqual(bounds.clamp(8), 5)
"""
PASS = (0, f"..\n{'-' * 70}\nRan 2 tests in 0.001s\n\nOK\n")


@unittest.skipUnless(GATE.is_file(), "build //:gate")
class RepairTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "project"
        self.root.mkdir()
        self.file = self.root / "bounds.py"
        self.file.write_text(SOURCE)
        (self.root / "test_bounds.py").write_text(PUBLIC)
        self.log = []
        installed = patch.object(runner, "BWRAP", Path("/usr/bin/true"))
        installed.start()
        self.addCleanup(installed.stop)

    def session(self, *replies, budget: int | None = 12, confirm=lambda _: True):
        policy = Policy(Project(self.base), self.log.append)
        return Session(Workspace(self.root, policy, policy.tell, confirm), Mock(side_effect=list(replies)), budget)

    def repair(self, session):
        command(session, "/repair-python " + TASK)
        self.assertEqual(self.file.read_text(), SOURCE)
        self.assertFalse(session.history)

    def test_native_matrix(self):
        rows = list(itertools.product(range(4), range(2), range(2)))
        text = "".join(f"repair {n} {fresh} {room}\n" for n, fresh, room in rows)
        proc = subprocess.run([GATE], input=text, capture_output=True, text=True, timeout=5)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), ["allow" if n < 2 and f and r else "deny" for n, f, r in rows])
        for invalid in ("1 1", "0 1 1 1", "2 0 x", "-1 1 1"):
            proc = subprocess.run([GATE], input=f"repair {invalid}\n", capture_output=True, text=True, timeout=5)
            self.assertNotEqual(proc.returncode, 0)
            self.assertNotIn("allow", proc.stdout)

    def test_original_must_exhibit_one_failure_and_a_pass_before_inference(self):
        for report in (PASS, (1, "setup failed"), (0, ""), (1, failed("x")[1].replace(".F", "F"))):
            session = self.session()
            with self.subTest(report=report), patch.object(runner, "sandbox", return_value=report):
                self.repair(session)
                session.provider.assert_not_called()
                self.assertIn("Blocked", session.status())
        self.assertFalse((self.base / "candidate.json").exists())

    def test_repair_after_regression_rechecks_both_and_reopens_for_review(self):
        session = self.session(READ, BREAK, TEST, READ, FIX, TEST, ANSWER)
        with patch.object(runner, "sandbox", side_effect=[failed("upper"), failed("lower"), PASS]):
            self.repair(session)
        self.assertIn("CandidateReady", session.status())
        self.assertIn("Repair 1/2", str(session.provider.call_args_list[3]))
        self.assertIn("test_upper", str(session.provider.call_args_list[3]))
        self.assertEqual((session.attempts, session.edits, session.checks), (7, 2, 3))
        restored = self.session()
        command(restored, "/candidate")
        self.assertIn("CandidateReady", self.log[-1])
        self.assertIn("min(5, max(0, x))", self.log[-1])
        self.assertEqual(restored.workspace.journal.check(), 1)

    def test_same_budget_even_on_refusals_and_no_room_for_recheck(self):
        bad = call("edit", path="test_bounds.py", old="8", new="2")
        session = self.session(call("read", path="test_bounds.py"), bad, READ, BREAK, TEST, budget=8)
        with patch.object(runner, "sandbox", side_effect=[failed("upper"), failed("lower")]):
            self.repair(session)
        self.assertIn("Blocked", session.status())
        self.assertEqual((session.attempts, session.edits), (6, 1))
        self.assertIn("budget", "\n".join(self.log).lower())
        command(self.session(), "/candidate")
        self.assertNotIn("Edit test_bounds.py", self.log[-1])

    def test_repeat_stops_before_another_repair(self):
        session = self.session(READ, BREAK, TEST, TEST, READ, FIX)
        with patch.object(runner, "sandbox", side_effect=[failed("upper"), failed("lower"), failed("lower")]):
            self.repair(session)
        self.assertEqual(session.edits, 1)
        self.assertIn("Blocked", session.status())
        self.assertIn("repeated", "\n".join(self.log).lower())
        self.assertNotIn("test_lower", (self.base / "journal.json").read_text())

    def test_no_effect_after_a_check_in_the_same_batch_or_a_pass_in_a_later_batch(self):
        batch = envelope("", [function_call("check", "test", "{}"),
                              function_call("write", "edit", json.dumps({"path": "bad.py", "old": "", "new": "pass"}))])
        for replies, result in (([batch], failed("lower")), ([TEST, READ, FIX], PASS)):
            session = self.session(READ, BREAK, *replies)
            with patch.object(runner, "sandbox", side_effect=[failed("upper"), result]):
                self.repair(session)
            self.assertIn("Blocked", session.status())
            self.assertEqual(session.edits, 1)
            command(self.session(), "/discard-candidate")

    def test_original_check_spends_last_attempt_without_requesting_inference(self):
        session = self.session(budget=1)
        with patch.object(runner, "sandbox", return_value=failed("upper")):
            self.repair(session)
        session.provider.assert_not_called()
        self.assertIn("1/1 tool", session.status())
        self.assertIn("Blocked", session.status())

    def test_read_and_recheck_after_a_pass_needs_a_new_approval_and_new_result(self):
        for repeat, expected in ((PASS, "CandidateReady"), (failed("lower"), "Blocked"), (None, "Blocked")):
            with self.subTest(expected=expected, declined=repeat is None):
                approvals = Mock(side_effect=[True] * 5 + [repeat is not None])
                session = self.session(READ, BREAK, TEST, READ, FIX, TEST, READ, TEST, ANSWER, confirm=approvals)
                with patch.object(runner, "sandbox", side_effect=[failed("upper"), failed("lower"), PASS, repeat]) as run:
                    self.repair(session)
                status = session.status()
                command(self.session(), "/candidate")
                summary = self.log[-1]
                command(self.session(), "/discard-candidate")
                self.assertEqual(approvals.call_count, 6)
                self.assertEqual(run.call_count, 3 if repeat is None else 4)
                self.assertEqual(session.attempts, 9)
                self.assertIn(expected, status)
                self.assertIn(expected, summary)
                self.assertNotIn("CandidateReady", session.status())

    def test_rechecks_cannot_exceed_the_four_run_limit(self):
        session = self.session(READ, BREAK, TEST, READ, FIX, TEST, TEST, TEST, ANSWER, budget=None)
        with patch.object(runner, "sandbox", side_effect=[failed("upper"), failed("lower"), PASS, PASS]) as run:
            self.repair(session)
        self.assertEqual(run.call_count, 4)
        self.assertIn("Blocked", session.status())

    def test_two_repairs_max_even_with_unlimited_tools_and_lost_fix_displayed(self):
        lose = edit("min(5, x)", "max(x, 0)")
        retry = edit("max(x, 0)", "max(x, 1)")
        session = self.session(READ, BREAK, TEST, READ, lose, TEST, READ, retry, TEST, READ, budget=None)
        with patch.object(runner, "sandbox", side_effect=[failed("upper"), failed("lower"), failed("upper"), failed("upper")]):
            self.repair(session)
        self.assertEqual((session.edits, session.checks, session.requests), (3, 4, 9))
        self.assertIn("Blocked", session.status())
        self.assertIn("lost", "\n".join(self.log).lower())
        self.assertIn("min(5, x)", session.status())
        self.assertIn("test_lower", session.status())
        self.assertFalse(self.session().workspace.journal.pending)

    def test_smaller_green_suite_cannot_replace_the_original(self):
        smaller = (0, PASS[1].replace("..\n", ".\n").replace("2 tests", "1 test"))
        session = self.session(READ, BREAK, TEST, ANSWER)
        with patch.object(runner, "sandbox", side_effect=[failed("upper"), smaller]):
            self.repair(session)
        self.assertIn("Blocked", session.status())
        command(self.session(), "/candidate")
        self.assertNotIn("CandidateReady", self.log[-1])

    def test_denial_and_interrupt_do_not_retry(self):
        session = self.session(confirm=lambda _: False)
        with patch.object(runner, "sandbox") as run:
            self.repair(session)
            run.assert_not_called()
            session.provider.assert_not_called()
        self.assertIn("Blocked", session.status())
        session = self.session(READ, BREAK, TEST, READ)
        with patch.object(runner, "sandbox", side_effect=[failed("upper"), KeyboardInterrupt()]), \
                self.assertRaises(KeyboardInterrupt):
            self.repair(session)
        self.assertEqual(session.requests, 3)
        self.assertIn("Blocked", session.status())
        self.assertEqual(self.file.read_text(), SOURCE)

    @unittest.skipUnless(os.environ.get("OPENRATTLE_TEST_BWRAP"), "set a trusted OPENRATTLE_TEST_BWRAP")
    def test_real_repair_and_separate_private_review(self):
        plan = self.base / "review.json"
        plan.write_text(json.dumps({"schema": "openrattle/python-checks-v1", "task": TASK, "paths": ["bounds.py"],
                                    "cases": [{"module": "bounds", "function": "clamp", "args": [x], "expected": y}
                                              for x, y in [(-765, 0), (987, 5), (3, 3)]]}))
        plan.chmod(0o600)
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])):
            session = self.session(READ, BREAK, TEST, READ, FIX, TEST, ANSWER)
            self.repair(session)
            self.assertIn("CandidateReady", session.status())
            reviewer = self.session()
            command(reviewer, f"/review-python {plan}")
            self.assertIn("Accepted", reviewer.status())
            self.assertNotIn("987", str(session.provider.call_args_list))
            self.assertEqual(self.session().workspace.journal.check(), 2)
            command(reviewer, "/rollback-candidate")
            self.assertEqual(self.file.read_text(), SOURCE)
