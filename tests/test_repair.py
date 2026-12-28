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
from openrattle_cli.state import Project, digest
from openrattle_cli.terminal import command
from openrattle_cli.workspace import Refused, Workspace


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
RETRY = "/retry-repair " + TASK
LOSE = edit("min(5, x)", "max(x, 0)")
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

    def session(self, *replies, budget: int | None = 12, confirm=lambda _: True, reserve_verification=False):
        policy = Policy(Project(self.base), self.log.append)
        return Session(Workspace(self.root, policy, policy.tell, confirm), Mock(side_effect=list(replies)), budget,
                       reserve_verification=reserve_verification)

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

    def test_reserve_counts_the_baseline_and_requires_another_edit_after_failure(self):
        session = self.session(READ, BREAK, TEST, call("list", path="."), ANSWER, budget=8, reserve_verification=True)
        with patch.object(runner, "sandbox", side_effect=[failed("upper"), failed("lower")]):
            self.repair(session)
        self.assertIn("verification budget", session.status())
        self.assertEqual((session.attempts, session.requests, session.checks), (5, 4, 2))
        first = session.workspace.journal.requests[-1]["end"]["inference"]
        self.assertEqual(first["stop"], "verification_budget")
        self.assertEqual([(r["phase"], r["requests"]) for r in first["phases"]],
                         [("initial", 2), ("after_edit", 1), ("repair", 1)])
        self.assertIn("read with path only", session.provider.call_args.args[0][0]["content"])
        retry = self.session(READ, FIX, TEST, ANSWER, budget=7, reserve_verification=True)
        with patch.object(runner, "sandbox", side_effect=[failed("upper"), failed("lower"), PASS]):
            command(retry, RETRY)
        self.assertEqual((retry.attempts, retry.requests, retry.edits, retry.checks), (6, 4, 2, 3))
        resumed = self.session().workspace.journal.requests[-1]["end"]["inference"]
        self.assertEqual([(r["phase"], r["outcome"], r["requests"]) for r in resumed["phases"]],
                         [("repair", "tools", 3), ("after_test", "answer", 1)])
        self.assertIn("CandidateReady", retry.status())
        self.assertEqual(self.file.read_text(), SOURCE)

    def test_reserve_does_not_start_a_repair_prefix_that_cannot_leave_an_answer(self):
        path = self.lost_partial()
        raw = path.read_bytes()
        approve = Mock(return_value=True)
        session = self.session(budget=3, confirm=approve, reserve_verification=True)
        with patch.object(runner, "sandbox") as run:
            command(session, RETRY)
        self.assertIn("Blocked", session.status())
        self.assertEqual((session.attempts, session.requests), (0, 0))
        self.assertEqual(path.read_bytes(), raw)
        approve.assert_not_called()
        run.assert_not_called()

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
        retry = edit("max(x, 0)", "max(x, 1)")
        session = self.session(READ, BREAK, TEST, READ, LOSE, TEST, READ, retry, TEST, READ, budget=None)
        with patch.object(runner, "sandbox", side_effect=[failed("upper"), failed("lower"), failed("upper"), failed("upper")]):
            self.repair(session)
        self.assertEqual((session.edits, session.checks, session.requests), (3, 4, 9))
        self.assertIn("Blocked", session.status())
        self.assertIn("lost", "\n".join(self.log).lower())
        self.assertIn("min(5, x)", session.status())
        self.assertIn("test_lower", session.status())
        self.assertFalse(self.session().workspace.journal.pending)

    def lost_partial(self):
        session = self.session(READ, BREAK, TEST, READ, LOSE, TEST, ANSWER)
        with patch.object(runner, "sandbox", side_effect=[failed("upper"), failed("private_name"), failed("upper")]):
            self.repair(session)
        self.assertIn("VerificationFailed", session.status())
        return self.base / "candidate.json"

    def test_restart_rechecks_partial_before_inference_and_replays_fresh_review(self):
        path = self.lost_partial()
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("private_name", path.read_text() + (self.base / "journal.json").read_text())
        approvals = Mock(return_value=True)
        fresh = self.session(READ, FIX, TEST, ANSWER, confirm=approvals)
        command(fresh, "/candidate")
        self.assertIn("max(x, 0)", self.log[-1])
        self.assertIn("/retry-repair", self.log[-1])
        self.assertIn("min(5, x)", self.log[-1])
        tested = []

        def check(folder):
            tested.append((Path(folder) / "bounds.py").read_text())
            return [failed("upper"), failed("lower"), PASS][len(tested) - 1]

        with patch.object(runner, "sandbox", side_effect=check):
            command(fresh, RETRY)
        self.assertEqual(tested, [SOURCE, SOURCE.replace("max(0, x)", "min(5, x)"),
                                  SOURCE.replace("max(0, x)", "min(5, max(0, x))")])
        self.assertIn("CandidateReady", fresh.status())
        self.assertEqual((approvals.call_count, fresh.attempts, fresh.checks), (5, 6, 3))
        self.assertIn("Repair 1/2", str(fresh.provider.call_args_list[0]))
        self.assertNotIn("private_name", str(fresh.provider.call_args_list))
        self.assertFalse(fresh.history)
        self.assertEqual(self.file.read_text(), SOURCE)
        restored = self.session()
        command(restored, "/candidate")
        self.assertIn("CandidateReady", self.log[-1])
        self.assertEqual(restored.workspace.journal.check(), 2)
        with self.assertRaises(Refused):
            command(restored, RETRY)
        restored.provider.assert_not_called()

    def test_retry_requires_retained_failure_and_same_objective_recipe_and_base(self):
        path = self.lost_partial()
        raw = path.read_bytes()
        approve = Mock(return_value=True)
        session = self.session(confirm=approve)
        with self.assertRaises(Refused):
            command(session, RETRY + " changed")
        with patch.object(runner, "SECONDS", 1), self.assertRaises(Refused):
            command(session, RETRY)
        self.file.write_text(SOURCE + "\n")
        with self.assertRaises(Refused):
            command(session, RETRY)
        self.file.write_text(SOURCE)
        stage = session.workspace.journal.requests[-1]
        stage["omitted"] = 1
        with self.assertRaises(Refused):
            command(session, RETRY)
        stage["omitted"] = 0
        stage["calls"][3]["result"]["code"] = 9
        with self.assertRaises(Refused):
            command(session, RETRY)
        self.assertEqual(raw, path.read_bytes())
        approve.assert_not_called()
        session.provider.assert_not_called()

    def test_retry_refusal_budget_or_baseline_failure_keeps_latest_checkpoint(self):
        path = self.lost_partial()
        raw = path.read_bytes()
        for budget, answers, result in ((12, [False], PASS), (12, [True], PASS),
                                        (12, [True, False], failed("upper")), (2, [True], failed("upper"))):
            with self.subTest(budget=budget, answers=answers):
                fresh = self.session(budget=budget, confirm=Mock(side_effect=answers))
                with patch.object(runner, "sandbox", return_value=result):
                    command(fresh, RETRY)
                self.assertIn("Blocked", fresh.status())
                self.assertEqual(raw, path.read_bytes())
                self.assertEqual(self.file.read_text(), SOURCE)
                fresh.provider.assert_not_called()

    def test_retry_rechecks_checkpoint_and_project_at_restore_approval(self):
        path = self.lost_partial()
        for changed in (path, self.file):
            raw = changed.read_bytes()

            def approve(question):
                if "Restore" in question:
                    self.assertIn("max(x, 0)", self.log[-1])
                    self.assertIn("min(5, x)", self.log[-1])
                    changed.write_bytes(b"{}")
                return True

            fresh = self.session(confirm=approve)
            with patch.object(runner, "sandbox", return_value=failed("upper")):
                command(fresh, RETRY)
            self.assertEqual(changed.read_bytes(), b"{}")
            self.assertIn("Blocked", fresh.status())
            fresh.provider.assert_not_called()
            changed.write_bytes(raw)

    def test_retry_interrupted_after_private_replacement_never_replays_effect(self):
        self.lost_partial()
        fresh = self.session()
        journal = fresh.workspace.journal
        result = journal.result

        def stop(ticket, value):
            if value == {"outcome": "applied"}:
                raise KeyboardInterrupt
            result(ticket, value)

        with patch.object(runner, "sandbox", return_value=failed("upper")), \
                patch.object(journal, "result", side_effect=stop), self.assertRaises(KeyboardInterrupt):
            command(fresh, RETRY)
        restored = self.session()
        self.assertTrue(restored.workspace.journal.pending)
        with self.assertRaises(Refused):
            command(restored, RETRY)
        command(restored, "/recover")
        self.assertIn("observed-after", self.log[-2])
        command(restored, "/candidate")
        self.assertIn("min(5, x)", self.log[-1])
        self.assertNotIn("CandidateReady", self.log[-1])
        self.assertEqual(self.file.read_text(), SOURCE)
        restored.provider.assert_not_called()
        retry = self.session(confirm=Mock(return_value=False))
        command(retry, RETRY)
        self.assertIn("declined", retry.status())
        retry.provider.assert_not_called()

    def test_retest_decline_preserves_partial_without_carrying_any_test_credit(self):
        self.lost_partial()
        fresh = self.session(confirm=Mock(side_effect=[True, True, False]))
        with patch.object(runner, "sandbox", return_value=failed("upper")) as run:
            command(fresh, RETRY)
        self.assertEqual(run.call_count, 1)
        fresh.provider.assert_not_called()
        self.assertIn("Blocked", fresh.status())
        retry = self.session(READ, FIX, TEST, ANSWER)
        with self.assertRaises(Refused):
            command(retry, "/review-python /absent")
        with patch.object(runner, "sandbox", side_effect=[failed("upper"), failed("lower"), PASS]):
            command(retry, RETRY)
        self.assertIn("CandidateReady", retry.status())
        self.assertEqual(retry.checks, 3)

    def test_partial_with_changed_bytes_even_with_new_checksum_cannot_be_retried(self):
        path = self.lost_partial()
        data = json.loads(path.read_text())
        data["record"]["partial"]["bounds.py"] = "pass\n"
        data["checksum"] = digest(data["record"])
        path.write_text(json.dumps(data))
        confirm = Mock(return_value=True)
        with self.assertRaises(Refused):
            command(self.session(confirm=confirm), RETRY)
        confirm.assert_not_called()

    @unittest.skipUnless(os.environ.get("OPENRATTLE_TEST_BWRAP"), "set a trusted OPENRATTLE_TEST_BWRAP")
    def test_real_best_of_two_partial_fixes_restores_all_paths_and_replays_promotion(self):
        (self.root / "test_bounds.py").write_text(PUBLIC + "    def test_middle(self): self.assertEqual(bounds.clamp(2), 2)\n")
        extra = call("edit", path="helper.py", old="", new="limit = 5\n")
        wrong = edit("max(0, x)", "5")
        improve = edit("return 5", "import helper; return min(helper.limit, x)")
        lose = edit("min(helper.limit, x)", "max(x, 0)")
        fix = edit("min(helper.limit, x)", "min(helper.limit, max(0, x))")
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])):
            first = self.session(READ, wrong, TEST, extra, READ, improve, TEST, READ, lose, TEST)
            self.repair(first)
            self.assertIn("Blocked", first.status())
            self.assertFalse((self.root / "helper.py").exists())
            retry = self.session(READ, fix, TEST, ANSWER)
            command(retry, RETRY)
            self.assertIn("CandidateReady", retry.status())
            self.assertFalse((self.root / "helper.py").exists())
            plan = self.base / "checks.json"
            plan.write_text(json.dumps({"schema": "openrattle/python-checks-v1", "task": TASK,
                                       "paths": ["bounds.py", "helper.py"],
                                       "cases": [{"module": "bounds", "function": "clamp", "args": [x], "expected": y}
                                                 for x, y in [(-987, 0), (765, 5), (3, 3)]]}))
            plan.chmod(0o600)
            command(self.session(), f"/review-python {plan}")
            self.assertEqual((self.root / "helper.py").read_text(), "limit = 5\n")
            self.assertNotIn("-987", str(retry.provider.call_args_list))
            restored = self.session()
            self.assertEqual(restored.workspace.journal.check(), 2)
            command(restored, "/journal")
            self.assertIn("Accepted", self.log[-1])
            command(restored, "/rollback-candidate")
            self.assertEqual(self.file.read_text(), SOURCE)
            self.assertFalse((self.root / "helper.py").exists())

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
