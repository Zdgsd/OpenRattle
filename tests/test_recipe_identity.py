"""Python changes, repairs and reviews need current recipes; replay uses saved decisions."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

from openrattle_cli import runner
from openrattle_cli.candidate import Candidate
from openrattle_cli.policy import GATE, Policy
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.repair import Repair
from openrattle_cli.session import Session
from openrattle_cli.state import Project
from openrattle_cli.terminal import command
from openrattle_cli.workspace import Refused, Workspace


EDIT = envelope("", [function_call("edit", "edit", '{"path":"app.py","old":"","new":"def value(): return 1"}')])
TEST = envelope("", [function_call("test", "test", "{}")])
ANSWER = envelope("Finished.", [])
PASS = (0, f".\n{'-' * 70}\nRan 1 test in 0.001s\n\nOK\n")
PASS_TWO = (0, f"..\n{'-' * 70}\nRan 2 tests in 0.001s\n\nOK\n")


def failed(name):
    return (1, f".F\n{'=' * 70}\nFAIL: test_{name} (test_app.T)\n{'-' * 70}\n"
            f"AssertionError\n\n{'-' * 70}\nRan 2 tests in 0.001s\n\nFAILED (failures=1)\n")


@unittest.skipUnless(GATE.is_file(), "build //:gate for Python change checks")
class RecipeIdentityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "work"
        self.root.mkdir()
        (self.root / "test_app.py").write_text("import unittest, app\nclass T(unittest.TestCase):\n"
                                               "    def test_value(self): self.assertEqual(app.value(), 1)\n")
        self.approve = Mock(return_value=True)
        installed = patch.object(runner, "BWRAP", Path(os.environ.get("OPENRATTLE_TEST_BWRAP", "/usr/bin/true")))
        installed.start()
        self.addCleanup(installed.stop)

    def session(self, replies=()):
        policy = Policy(Project(self.base), Mock())
        work = Workspace(self.root, policy, policy.tell, self.approve)
        return Session(work, Mock(side_effect=replies), 12)

    def assert_replays(self, decision):
        restarted = self.session()
        summary = restarted.workspace.journal.summary()
        self.assertIn(f"historical only · python-change · {decision}", summary)
        self.assertIn("Historical decision replayed", summary)
        self.assertNotIn("CandidateReady", restarted.status())

    def fixture_tool(self, name):
        path = self.base / name
        path.write_bytes(b"fixture A")
        path.chmod(0o700)
        return path

    def test_each_recipe_binds_its_purpose_and_exact_executables(self):
        bwrap, prlimit, local, probe = [self.fixture_tool(name) for name in ("bwrap", "prlimit", "local", "probe")]
        with patch.multiple(runner, BWRAP=bwrap, PRLIMIT=prlimit, RECIPE=(str(local), *runner.RECIPE[1:]),
                            PROBE=(str(probe), *runner.PROBE[1:])):
            before = runner.recipe_id(), runner.recipe_id(probe=True)
            self.assertNotIn(None, before)
            with patch.object(runner, "PROBE", runner.RECIPE):
                self.assertNotEqual(runner.recipe_id(), runner.recipe_id(probe=True))
            for path in (bwrap, prlimit, local, probe):
                with self.subTest(tool=path.name):
                    old = path.stat()
                    path.write_bytes(b"fixture B")
                    os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns))
                    for private, prior in zip((False, True), before):
                        used = path in (bwrap, prlimit, probe if private else local)
                        self.assertEqual(str(path) in runner.sandbox_argv("<snapshot>", probe=private), used)
                        self.assertEqual(runner.recipe_id(probe=private) != prior, used)
                    path.write_bytes(b"fixture A")
                    self.assertEqual((runner.recipe_id(), runner.recipe_id(probe=True)), before)

    def test_tool_replaced_during_other_executable_read_invalidates_identity(self):
        tool = self.fixture_tool("bwrap")
        replacement = self.fixture_tool("replacement")
        replacement.write_bytes(b"fixture B")
        original_open = os.open

        def replace(path, flags):
            if path == Path(runner.RECIPE[0]):
                replacement.replace(tool)
            return original_open(path, flags)

        with patch.object(runner, "BWRAP", tool), patch.object(os, "open", replace):
            self.assertIsNone(runner.recipe_id())

    def test_unavailable_tools_never_receive_a_permit(self):
        work = self.session().workspace
        unreadable, disabled, empty, huge = [self.fixture_tool(name) for name in ("unreadable", "disabled", "empty", "huge")]
        unreadable.chmod(0o100)
        disabled.chmod(0o600)
        empty.write_bytes(b"")
        with huge.open("wb") as stream:
            stream.truncate(runner.MAX_EXECUTABLE + 1)
        pipe, loop = self.base / "pipe", self.base / "loop"
        os.mkfifo(pipe, 0o700)
        loop.symlink_to(loop)
        with patch.object(runner, "sandbox", return_value=PASS) as run:
            for tool in (self.base / "absent", unreadable, disabled, empty, huge, pipe, loop, self.root, Path("bwrap")):
                with self.subTest(tool=tool.name), patch.object(runner, "BWRAP", tool):
                    self.assertFalse(runner.test_tools_installed())
                    self.assertIsNone(runner.recipe_id())
                    self.assertIsNone(runner.recipe_id(probe=True))
                    with self.assertRaisesRegex(Refused, "unavailable"):
                        runner.run_tests(work)
            self.approve.assert_not_called()
            run.assert_not_called()
            self.assertFalse(work.journal.requests)

    def test_executable_change_during_approval_requires_fresh_review(self):
        tool = self.fixture_tool("bwrap")
        work = self.session().workspace

        def replace(_):
            tool.write_bytes(b"fixture B")
            return True

        with patch.object(runner, "BWRAP", tool), patch.object(runner, "sandbox", return_value=PASS) as run:
            self.approve.side_effect = replace
            with self.assertRaisesRegex(Refused, "changed"):
                runner.run_tests(work)
            stale = work.journal.requests[-1]["calls"][-1]
            self.assertNotIn("started", stale["events"])
            self.approve.side_effect = None
            self.approve.return_value = False
            with self.assertRaisesRegex(Refused, "declined"):
                runner.run_tests(work)
            self.assertEqual(work.journal.requests[-1]["calls"][-1]["events"], ["proposal", "declined"])
            run.assert_not_called()
            self.approve.return_value = True
            receipt, _ = runner.run_tests(work)
            self.assertNotEqual(stale["target"]["recipe"], receipt.recipe)
            self.assertEqual(receipt.recipe, runner.recipe_id())
            self.assertEqual(self.approve.call_count, 3)
            run.assert_called_once()

    def test_executable_change_while_persisting_start_does_not_launch(self):
        tool = self.fixture_tool("bwrap")
        work = self.session().workspace
        start = work.journal.start

        def replace(ticket, target):
            start(ticket, target)
            tool.write_bytes(b"fixture B")

        with patch.object(runner, "BWRAP", tool), patch.object(work.journal, "start", replace), \
                patch.object(runner, "sandbox", return_value=PASS) as run:
            with self.assertRaisesRegex(Refused, "changed"):
                runner.run_tests(work)
            run.assert_not_called()
        reopened = self.session().workspace.journal
        self.assertIsNone(reopened.pending)
        self.assertEqual(reopened.requests[-1]["calls"][-1]["result"], {"outcome": "no-report"})

    def test_approval_expiring_during_final_recipe_check_does_not_launch(self):
        work = self.session().workspace
        identify = runner.recipe_id

        def delayed_identity():
            result = identify()
            if work.journal.pending:
                clock.return_value = work.journal.pending["expires"]
            return result

        with patch("openrattle_cli.journal.clock", return_value=1) as clock, \
                patch.object(runner, "recipe_id", delayed_identity), patch.object(runner, "sandbox", return_value=PASS) as run:
            with self.assertRaisesRegex(Refused, "expired"):
                runner.run_tests(work)
            run.assert_not_called()
        self.assertEqual(self.session().workspace.journal.requests[-1]["calls"][-1]["result"], {"outcome": "no-report"})

    def test_python_drift_after_report_withholds_live_credit_and_preserves_replay(self):
        for when in ("before answer", "after answer", "missing after answer"):
            tool = self.fixture_tool("python")

            def replies():
                yield EDIT
                yield TEST
                if when == "before answer":
                    tool.write_bytes(b"fixture B")
                yield ANSWER

            session = self.session(replies())
            with self.subTest(when=when), patch.object(runner, "RECIPE", (str(tool), *runner.RECIPE[1:])), \
                    patch.object(runner, "sandbox", return_value=PASS) as run:
                decision = "VerificationIncomplete" if when == "before answer" else "CandidateReady"
                self.assertEqual(session.turn("fix", python_change=True), decision)
                if when == "after answer":
                    tool.write_bytes(b"fixture B")
                elif when == "missing after answer":
                    tool.unlink()
                self.assertIn("VerificationIncomplete", session.status())
                self.assertIn("recipe", session.status())
                with patch.object(runner, "recipe_id", side_effect=AssertionError("live identity lookup")):
                    self.assert_replays(decision)
                run.assert_called_once()
            (self.root / "app.py").unlink()

    def test_recipe_changes_between_test_and_answer(self):
        def replies():
            yield EDIT
            yield TEST
            runner.SECONDS = 8
            yield ANSWER

        session = self.session(replies())
        with patch.object(runner, "SECONDS", runner.SECONDS), patch.object(runner, "sandbox", return_value=PASS):
            self.assertEqual(session.turn("fix", python_change=True), "VerificationIncomplete")
            self.assertIn("recipe", session.status())
            self.assertNotIn("edit-test", session.state.skills)
            self.assert_replays("VerificationIncomplete")
        self.assert_replays("VerificationIncomplete")

    def test_recipe_changes_after_answer_only_invalidate_live_status(self):
        session = self.session([EDIT, TEST, ANSWER])
        with patch.object(runner, "sandbox", return_value=PASS):
            self.assertEqual(session.turn("fix", python_change=True), "CandidateReady")
        self.assertIn("CandidateReady", session.status())
        with patch.object(runner, "SECONDS", 8):
            self.assertIn("VerificationIncomplete", session.status())
            self.assertIn("recipe", session.status())
            self.assert_replays("CandidateReady")
        self.assertIn("VerificationIncomplete", session.status())
        self.assert_replays("CandidateReady")

    def test_receipt_keeps_the_reviewed_recipe_even_if_it_changes_during_execution(self):
        def run(_):
            runner.LIMIT -= 1
            return PASS

        work = self.session().workspace
        reviewed = runner.recipe_id()
        with patch.object(runner, "LIMIT", runner.LIMIT), patch.object(runner, "sandbox", side_effect=run):
            receipt, _ = runner.run_tests(work)
        self.assertEqual(receipt.recipe, reviewed)
        self.assertEqual(work.journal.requests[-1]["calls"][-1]["target"],
                         {"snapshot": receipt.snapshot, "recipe": receipt.recipe})

    @unittest.skipUnless(os.environ.get("OPENRATTLE_TEST_BWRAP"), "set a trusted OPENRATTLE_TEST_BWRAP")
    def test_unchanged_approved_recipe_remains_ready(self):
        session = self.session([EDIT, TEST, ANSWER])
        self.assertEqual(session.turn("fix", python_change=True), "CandidateReady")
        self.assertIn("CandidateReady", session.status())
        self.assert_replays("CandidateReady")
        self.assertEqual(self.approve.call_args_list, [call("Apply this exact change?"),
                                                       call("Run this project's Python code in Bubblewrap?")])

    def stage_for_review(self):
        with patch.object(runner, "sandbox", return_value=PASS):
            self.assertEqual(self.session([EDIT, TEST, ANSWER]).stage("fix"), "CandidateReady")
        plan = self.base / "checks.json"
        plan.write_text(json.dumps({"schema": "openrattle/python-checks-v1", "task": "fix", "paths": ["app.py"],
                                    "cases": [{"module": "app", "function": "value", "args": [], "expected": 1}]}))
        plan.chmod(0o600)
        return f"/review-python {plan}"

    def test_missing_private_interpreter_blocks_review_before_approval(self):
        with patch.object(runner, "PROBE", (str(self.base / "missing"), *runner.PROBE[1:])):
            review = self.stage_for_review()
            self.approve.reset_mock()
            with patch.object(runner, "sandbox", return_value=(0, "[1]\n")) as run, self.assertRaises(Refused):
                command(self.session(), review)
            self.approve.assert_not_called()
            run.assert_not_called()
            self.assertEqual(len(self.session().workspace.journal.requests), 1)

    def test_private_interpreter_changed_at_start_needs_a_fresh_grade(self):
        review = self.stage_for_review()
        self.approve.reset_mock()
        session = self.session()
        journal = session.workspace.journal
        start = journal.start
        tool = self.fixture_tool("private-python")

        def replace(ticket, target):
            start(ticket, target)
            tool.write_bytes(b"fixture B")

        with patch.object(runner, "PROBE", (str(tool), *runner.PROBE[1:])), \
                patch.object(runner, "sandbox", return_value=(0, "[1]\n")) as run:
            with patch.object(journal, "start", replace), self.assertRaisesRegex(Refused, "changed"):
                command(session, review)
            run.assert_not_called()
            self.assertFalse((self.root / "app.py").exists())
            self.assertEqual(journal.requests[-1]["calls"][0]["result"], {"outcome": "no-report"})
            command(session, review)
            self.assertIn("Accepted", session.status())
            self.assertEqual(self.approve.call_count, 3)  # Old grade, fresh grade, promotion.
            tool.unlink()
            self.assertIn("VerificationIncomplete", session.status())
            self.assertIn("Historical review replayed", self.session().workspace.journal.summary())
            run.assert_called_once()
            session.provider.assert_not_called()

    def test_recipe_changes_during_check_approval_grading_or_promotion(self):
        review = self.stage_for_review()
        cases = (("approval", "[1]\n"), ("grading", "[1]\n"), ("grading", "[0]\n"), ("promotion", "[1]\n"))
        for name in ("RECIPE", "PROBE"):
            original = getattr(runner, name)
            for when, output in cases:
                def change(phase):
                    if phase == when:
                        setattr(runner, name, (*original, "-v"))

                def approve(question):
                    change("approval" if question.startswith("Run") else "promotion")
                    return True

                def grade(_, *, probe):
                    self.assertTrue(probe)
                    change("grading")
                    return 0, output

                self.approve = Mock(side_effect=approve)
                session = self.session()
                with self.subTest(recipe=name, when=when, output=output), patch.object(runner, name, original), \
                        patch.object(runner, "sandbox", side_effect=grade) as run:
                    with self.assertRaisesRegex(Refused, "changed"):
                        command(session, review)
                    self.assertEqual(run.call_count, int(when != "approval"))
                    self.assertEqual(self.approve.call_count, 2 if when == "promotion" else 1)
                    self.assertFalse((self.root / "app.py").exists())
                    self.assertIn("Blocked", self.session().workspace.journal.summary())
                    session.provider.assert_not_called()

    def test_accepted_status_expires_on_either_recipe_change_without_regrading(self):
        for name in ("RECIPE", "PROBE"):
            review = self.stage_for_review()
            session = self.session()
            with self.subTest(recipe=name), patch.object(runner, "sandbox", return_value=(0, "[1]\n")) as run:
                command(session, review)
                self.assertIn("Accepted", session.status())
                with patch.object(runner, name, (*getattr(runner, name), "-v")):
                    self.assertIn("VerificationIncomplete", session.status())
                    summary = self.session().workspace.journal.summary()
                    self.assertIn("historical only · review-python · Accepted", summary)
                    self.assertIn("Historical review replayed", summary)
                self.assertNotIn("Accepted", session.status())
                run.assert_called_once()
            command(session, "/rollback-candidate")
            command(session, "/discard-candidate")

    def test_failed_review_status_expires_without_regrading_or_reviving(self):
        review = self.stage_for_review()
        for name in ("RECIPE", "PROBE"):
            session = self.session([ANSWER])
            with self.subTest(recipe=name), patch.object(runner, "sandbox", return_value=(0, "[0]\n")) as run:
                command(session, review)
                self.assertIn("VerificationFailed", session.status())
                self.assertIsNone(session.accepted)
                with patch.object(runner, name, (*getattr(runner, name), "-v")):
                    self.assertIn("VerificationIncomplete", session.status())
                    self.assertIn("historical only · review-python · VerificationFailed", self.session().workspace.journal.summary())
                self.assertNotIn("VerificationFailed", session.status())
                self.assertEqual(session.turn("new question"), "answered")
                self.assertNotIn("VerificationIncomplete", session.status())
                run.assert_called_once()
        session = self.session()
        with patch.object(runner, "sandbox", return_value=(0, "[0]\n")):
            command(session, review)
        command(session, "/discard-candidate")
        self.assertIn("VerificationIncomplete", session.status())
        self.assertFalse((self.root / "app.py").exists())

    def test_loop_in_private_plan_path_expires_live_review(self):
        review = self.stage_for_review()
        plan = self.base / "checks.json"
        for result, verdict in [("[0]\n", "VerificationFailed"), ("[1]\n", "Accepted")]:
            session = self.session()
            with self.subTest(result=result), patch.object(runner, "sandbox", return_value=(0, result)) as run:
                command(session, review)
                self.assertIn(verdict, session.status())
                backup = plan.rename(plan.with_suffix(".old"))
                try:
                    plan.symlink_to(plan)
                    self.assertIn("VerificationIncomplete", session.status())
                    self.assertIn(verdict, self.session().workspace.journal.summary())
                    run.assert_called_once()
                finally:
                    backup.replace(plan)

    def test_recipe_change_during_repair_baseline_stops_before_inference(self):
        def baseline(_):
            runner.SECONDS = 8
            return failed("value")

        session = self.session([ANSWER])
        with patch.object(runner, "SECONDS", runner.SECONDS), patch.object(runner, "sandbox", side_effect=baseline):
            self.assertEqual(session.stage("fix", repair=True), "Blocked")
        session.provider.assert_not_called()
        self.assertIn("recipe", session.status())

    def repair_with_recipe_change(self, result):
        def replies():
            yield EDIT
            runner.SECONDS = 8
            yield TEST
            yield ANSWER

        session = self.session(replies())
        with patch.object(runner, "sandbox", side_effect=[failed("value"), result]):
            verdict = session.stage("fix", repair=True)
        return session, verdict

    def test_repair_cannot_credit_a_pass_or_partial_fix_from_a_different_recipe(self):
        for result in (PASS_TWO, failed("other")):
            with self.subTest(code=result[0]), patch.object(runner, "SECONDS", runner.SECONDS):
                session, verdict = self.repair_with_recipe_change(result)
                self.assertEqual(verdict, "Blocked")
                self.assertEqual(session.provider.call_count, 2)
                self.assertIn("recipe", session.status())
                self.assertFalse(Candidate(self.session().workspace).partial)
            command(session, "/discard-candidate")

    def test_older_mixed_recipe_repair_replays_but_is_ineligible_for_promotion(self):
        # Simulate the former repair path that allowed a new recipe with the same count.
        with patch.object(runner, "SECONDS", runner.SECONDS):
            with patch.object(Repair, "checked", return_value="Passed."):
                _, verdict = self.repair_with_recipe_change(PASS_TWO)
            self.assertEqual(verdict, "CandidateReady")
            restarted = self.session()
            summary = restarted.workspace.journal.summary()
            self.assertIn("historical only · stage-python · CandidateReady", summary)
            self.assertIn("Historical decision replayed", summary)
            self.assertIn("VerificationIncomplete", Candidate(restarted.workspace).decision())
            with self.assertRaisesRegex(Refused, "current CandidateReady"):
                command(restarted, f"/review-python {self.base / 'missing.json'}")

    def test_ordinary_stage_can_retest_under_the_current_recipe(self):
        def replies():
            yield EDIT
            yield TEST
            runner.SECONDS = 8
            yield TEST
            yield ANSWER

        with patch.object(runner, "SECONDS", runner.SECONDS), patch.object(runner, "sandbox", return_value=PASS):
            self.assertEqual(self.session(replies()).stage("fix"), "CandidateReady")
            self.assertEqual(Candidate(self.session().workspace).decision(), "CandidateReady")
        self.assertEqual(self.approve.call_count, 3)

    def test_retry_rechecks_recipe_during_restore_approval(self):
        with patch.object(runner, "sandbox", side_effect=[failed("value"), failed("other")]):
            self.assertEqual(self.session([EDIT, TEST, ANSWER]).stage("fix", repair=True), "VerificationFailed")
        path = self.base / "candidate.json"
        before = path.read_bytes()

        def approve(question):
            if question.startswith("Restore"):
                runner.SECONDS = 8
            return True

        self.approve = Mock(side_effect=approve)
        retry = self.session()
        with patch.object(runner, "SECONDS", runner.SECONDS), \
                patch.object(runner, "sandbox", return_value=failed("value")) as run:
            self.assertEqual(retry.stage("fix", retry=True), "Blocked")
        self.assertEqual(self.approve.call_count, 2)
        run.assert_called_once()
        retry.provider.assert_not_called()
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse((self.root / "app.py").exists())
