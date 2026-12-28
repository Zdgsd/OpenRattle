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

from openrattle_cli import journal, runner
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
        self.plan = self.base / "review.json"
        self.cases = {"schema": "openrattle/python-checks-v1", "task": "change two files",
                      "paths": ["app.py", "lib.py"],
                      "cases": [{"module": "app", "function": "value", "args": [], "expected": 1}]}
        self.plan.write_text(json.dumps(self.cases))
        self.plan.chmod(0o600)
        installed = patch.object(runner, "BWRAP", Path("/usr/bin/true"))
        installed.start()
        self.addCleanup(installed.stop)

    def session(self, *replies, approve=lambda _: True, budget: int | None = 24, **options):
        policy = Policy(Project(self.state), self.log.append)
        return Session(Workspace(self.root, policy, policy.tell, approve), Mock(side_effect=list(replies)), budget, **options)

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

    def review(self, session):
        return command(session, f"/review-python {self.plan}")

    def test_independent_values_stay_out_of_the_sandbox_transcript_and_journal(self):
        self.stage()
        self.cases["cases"][0]["expected"] = "private sentinel"
        self.plan.write_text(json.dumps(self.cases))
        session = self.session()

        def probe(folder, *, probe):
            self.assertTrue(probe)
            self.unchanged()
            for path in Path(folder).iterdir():
                self.assertNotIn("private sentinel", path.read_text())
            return 0, "[1]\n"

        with patch.object(runner, "sandbox", side_effect=probe) as run:
            self.review(session)
        run.assert_called_once()
        self.assertIn("VerificationFailed", self.log[-1])
        self.unchanged()
        self.assertNotIn("private sentinel", "\n".join(self.log) + (self.state / "journal.json").read_text())
        session.provider.assert_not_called()

    def test_review_checks_scope_objective_current_evidence_and_private_plan_before_approval(self):
        with self.assertRaises(Refused):
            self.review(self.session())
        self.stage()
        confirm = Mock(return_value=True)
        session = self.session(approve=confirm)
        with patch.object(runner, "sandbox") as run:
            for invalid in ({"task": "another task"}, {"cases": []}, {"paths": ["app.py"]},
                            {"paths": ["../app.py", "lib.py"]}, {"extra": "unexpected"},
                            {"cases": [dict(self.cases["cases"][0], function="x()")]}):
                self.plan.write_text(json.dumps(self.cases | invalid))
                with self.subTest(invalid=invalid), self.assertRaises(Refused):
                    self.review(session)
            self.plan.write_text(json.dumps(self.cases))
            self.plan.chmod(0o644)
            with self.assertRaises(Refused):
                self.review(session)
            self.plan.chmod(0o600)
            inside = self.root / "checks.json"
            inside.write_bytes(self.plan.read_bytes())
            inside.chmod(0o600)
            with self.assertRaises(Refused):
                command(session, f"/review-python {inside}")
            (self.root / "external.py").write_text("pass")
            with self.assertRaises(Refused):
                self.review(session)
            confirm.assert_not_called()
            run.assert_not_called()
        self.unchanged()

    def test_probe_rechecks_recipe_and_expiry_after_persisting_start(self):
        self.stage()
        for drift in ("recipe", "expiry"):
            session = self.session()
            history = session.workspace.journal
            start = history.start

            def persist(ticket, target):
                start(ticket, target)
                if drift == "recipe":
                    runner.PROBE = (*runner.PROBE, "-v")
                else:
                    clock.return_value = ticket.expires

            with self.subTest(drift=drift), patch.object(journal, "clock", return_value=1) as clock, \
                    patch.object(history, "start", side_effect=persist), patch.object(runner, "PROBE", runner.PROBE), \
                    patch.object(runner, "sandbox", return_value=(0, "[0]\n")) as probe:
                with self.assertRaisesRegex(Refused, "expired|changed"):
                    self.review(session)
                probe.assert_not_called()
                self.assertEqual(history.requests[-1]["calls"][-1]["result"], {"outcome": "no-report"})
                self.assertIsNone(self.session().workspace.journal.pending)
                self.unchanged()

    def test_review_displays_the_recipe_identifiers_before_approval(self):
        def approve(_):
            operation = session.workspace.journal.requests[-1]["calls"][-1]
            if operation["tool"] in ("test", "grade"):
                self.assertIn(operation["target"]["recipe"], self.log[-1])
                if operation["tool"] == "grade":
                    self.assertIn(operation["target"]["local_recipe"], self.log[-1])
            return True

        session = self.session(READ, EDIT, CREATE, TEST, ANSWER, approve=approve)
        with patch.object(runner, "sandbox", side_effect=[PASS, (0, "[1]\n")]):
            self.assertEqual(session.stage("change two files"), "CandidateReady")
            self.review(session)
        self.assertIn("Accepted", session.status())

    def test_refusal_at_either_review_never_promotes_or_reuses_a_grade(self):
        self.stage()
        for approve, runs in (([False], 0), ([True, False], 1), ([True, False], 1)):
            session = self.session(approve=Mock(side_effect=approve))
            with patch.object(runner, "sandbox", return_value=(0, "[1]\n")) as run:
                with self.assertRaisesRegex(Refused, "declined"):
                    self.review(session)
            self.assertEqual(run.call_count, runs)
            self.unchanged()
            self.assertFalse(session.workspace.journal.pending)
            self.assertNotIn("Accepted", self.session().workspace.journal.summary())

    def test_changed_plan_or_project_at_final_review_invalidates_grade(self):
        self.stage()
        for change in (self.plan, self.root / "dep.py"):
            def approve(question):
                if question.startswith("Apply "):
                    change.write_text("{}")
                return True

            self.plan.write_text(json.dumps(self.cases))
            with patch.object(runner, "sandbox", return_value=(0, "[1]\n")), self.assertRaises(Refused):
                self.review(self.session(approve=approve))
            self.unchanged()
            self.assertNotIn("Accepted", self.session().workspace.journal.summary())

    def test_changed_plan_during_probe_and_ambiguous_or_failed_output_cannot_grant_review(self):
        self.stage()
        for result in [(0, "[True]\n"), (0, "[1]\nnoise"), (1, "[1]\n"), (0, "")]:
            confirm = Mock(return_value=True)
            with patch.object(runner, "sandbox", return_value=result):
                self.review(self.session(approve=confirm))
            self.assertEqual(confirm.call_count, 1)
            self.assertIn("VerificationFailed", self.log[-1])
            self.unchanged()

        def drift(*args, **kwargs):
            self.plan.write_text("{}")
            return 0, "[1]\n"

        with patch.object(runner, "sandbox", side_effect=drift), self.assertRaises(Refused):
            self.review(self.session())
        self.unchanged()

    def test_promote_after_restart_replay_receipt_and_review_full_rollback(self):
        self.stage()
        previews = []

        def confirm(question):
            previews.append((question, self.log[-1]))
            self.unchanged()
            return True

        session = self.session(approve=confirm)
        with patch.object(runner, "sandbox", return_value=(0, "[1]\n")):
            self.review(session)
        self.assertIn("Accepted", self.log[-1])
        self.assertEqual(len(previews), 2)
        self.assertIn("Edit app.py", previews[1][1])
        self.assertIn("Create lib.py", previews[1][1])
        self.assertEqual(self.file.read_text(), BASE.replace("0", "1"))
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o640)
        self.assertEqual(self.new.read_text(), "value = 1\n")
        self.assertTrue(self.path.exists())
        session.provider.assert_not_called()
        with patch.object(Workspace, "load", side_effect=AssertionError("project read")), \
                patch.object(runner, "sandbox", side_effect=AssertionError("sandbox")):
            restored = self.session()
            command(restored, "/journal")
            self.assertIn("Accepted", self.log[-1])
            self.assertIn("replayed", self.log[-1])
        review = restored.workspace.journal.requests[-1]
        self.assertEqual(review["scope"], "review-python")
        grade, promote = review["calls"]
        self.assertEqual((grade["tool"], promote["tool"]), ("grade", "promote"))
        self.assertEqual(grade["target"]["checks"], digest(self.cases))
        self.assertEqual(grade["target"], promote["target"])
        self.assertEqual(promote["result"]["snapshot"], runner.snapshot_id(runner.sources(restored.workspace)))
        with self.assertRaises(Refused):
            self.review(restored)
        command(restored, "/rollback-candidate")
        self.unchanged()
        self.assertTrue(self.path.exists())
        with self.assertRaises(Refused):
            command(self.session(), "/rollback-candidate")

    def test_replay_rejects_forged_acceptance_even_with_recomputed_checksum(self):
        self.stage()
        with patch.object(runner, "sandbox", return_value=(0, "[1]\n")):
            self.review(self.session())
        path = self.state / "journal.json"
        raw = path.read_text()
        for fault in ("missing", "mismatch", "failed", "reversed", "stale"):
            data = json.loads(raw)
            request = data["requests"][-1]
            self.assertEqual(request["end"]["decision"], "Accepted")
            calls = request["calls"]
            if fault == "missing":
                del calls[0]
            elif fault == "mismatch":
                calls[0]["result"]["matched"] = False
            elif fault == "failed":
                calls[0]["result"]["code"] = 1
            elif fault == "reversed":
                calls.reverse()
            else:
                calls[1]["result"]["snapshot"] = "0" * 64
            data["checksum"] = digest(data["requests"])
            path.write_text(json.dumps(data))
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                self.session()

    def test_failed_review_replays_the_mismatch_and_detects_contradictory_grades(self):
        self.stage()
        with patch.object(runner, "sandbox", return_value=(0, "[0]\n")):
            self.review(self.session())
        with patch.object(runner, "sandbox", side_effect=AssertionError("unexpected regrade")):
            restored = self.session()
            self.assertEqual(restored.workspace.journal.check(), 2)
            command(restored, "/journal")
            self.assertIn("VerificationFailed", self.log[-1])
            self.assertIn("replayed", self.log[-1])
        path = self.state / "journal.json"
        raw = path.read_text()
        for fault in ("matched", "missing", "decision", "staging expired"):
            data = json.loads(raw)
            review = data["requests"][-1]
            if fault == "matched":
                review["calls"][0]["result"]["matched"] = True
            elif fault == "missing":
                review["calls"] = []
            elif fault == "decision":
                review["end"]["decision"] = "CandidateReady"
            else:
                data["requests"].pop(0)
            data["checksum"] = digest(data["requests"])
            path.write_text(json.dumps(data))
            with self.subTest(fault=fault):
                if fault == "staging expired":
                    self.assertIn("Staging history missing", self.session().workspace.journal.summary())
                else:
                    with self.assertRaises(ValueError):
                        self.session()
        self.unchanged()

    def test_interrupted_promotion_acknowledges_partial_without_repeating_then_rolls_back(self):
        self.stage()
        session = self.session()
        commit = session.workspace._commit

        def stop(*args):
            commit(*args)
            raise KeyboardInterrupt

        with patch.object(runner, "sandbox", return_value=(0, "[1]\n")), \
                patch.object(session.workspace, "_commit", side_effect=stop), self.assertRaises(KeyboardInterrupt):
            self.review(session)
        self.assertEqual(self.file.read_text(), BASE.replace("0", "1"))
        self.assertFalse(self.new.exists())
        restored = self.session()
        self.assertTrue(restored.workspace.journal.pending)
        self.assertEqual(restored.turn("retry"), "paused")
        restored.provider.assert_not_called()
        with patch.object(restored.workspace, "_commit", side_effect=AssertionError("replayed")):
            command(restored, "/recover")
        self.assertIn("partial", self.log[-2].lower())
        self.assertFalse(restored.workspace.journal.pending)
        self.assertNotIn("Accepted", restored.workspace.journal.summary())
        command(self.session(), "/rollback-candidate")
        self.unchanged()

    def test_rollback_rejects_unrelated_changed_bytes_and_unpromoted_checkpoint(self):
        self.stage()
        self.file.write_text(BASE.replace("0", "1"))
        with self.assertRaises(Refused):
            command(self.session(), "/rollback-candidate")
        self.file.write_text(BASE)
        with patch.object(runner, "sandbox", return_value=(0, "[1]\n")):
            self.review(self.session())
        self.file.write_text("someone else's change")
        with self.assertRaises(Refused):
            command(self.session(), "/rollback-candidate")
        self.assertEqual(self.file.read_text(), "someone else's change")
        self.assertTrue(self.new.exists())

    def test_live_status_expires_on_plan_or_project_drift_journal_remains_historical(self):
        self.stage()
        for drift in (self.plan, self.file):
            session = self.session()
            with patch.object(runner, "sandbox", return_value=(0, "[1]\n")):
                self.review(session)
            self.assertIn("Accepted", session.status())
            original = drift.read_bytes()
            drift.write_text("{}")
            self.assertIn("VerificationIncomplete", session.status())
            drift.write_bytes(original)
            self.assertNotIn("Accepted", session.status())
            command(self.session(), "/journal")
            self.assertIn("Accepted", self.log[-1])
            command(session, "/rollback-candidate")
            self.unchanged()
            if drift == self.plan:
                command(session, "/discard-candidate")
                self.stage()

    def test_plan_change_while_writing_cannot_be_reported_as_accepted(self):
        session = self.stage()
        write = session.workspace._commit

        def drift(*args):
            write(*args)
            self.plan.write_text("{}")

        with patch.object(runner, "sandbox", return_value=(0, "[1]\n")), \
                patch.object(session.workspace, "_commit", side_effect=drift), self.assertRaises(Refused):
            self.review(session)
        self.assertTrue(session.workspace.journal.pending)
        self.assertFalse(self.new.exists())
        self.assertNotIn("Accepted", session.status())
        restored = self.session()
        command(restored, "/recover")
        command(restored, "/rollback-candidate")
        self.unchanged()

    def test_lost_rollback_result_needs_acknowledgment_and_fresh_reverse_review(self):
        session = self.stage()
        with patch.object(runner, "sandbox", return_value=(0, "[1]\n")):
            self.review(session)
        write = session.workspace._commit

        def interrupt(*args):
            write(*args)
            raise KeyboardInterrupt

        with patch.object(session.workspace, "_commit", side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            command(session, "/rollback-candidate")
        restored = self.session()
        self.assertTrue(restored.workspace.journal.pending)
        self.assertFalse(self.new.exists())
        self.assertEqual(self.file.read_text(), BASE.replace("0", "1"))
        command(restored, "/recover")
        with self.assertRaises(Refused):
            command(self.session(approve=lambda _: False), "/rollback-candidate")
        self.assertEqual(self.file.read_text(), BASE.replace("0", "1"))
        command(self.session(), "/rollback-candidate")
        self.unchanged()
        with self.assertRaises(Refused):
            self.review(self.session())

    def test_corrupt_but_retained_stage_cannot_pass_as_omitted_history(self):
        session = self.stage()
        with patch.object(runner, "sandbox", return_value=(0, "[1]\n")):
            self.review(session)
        path = self.state / "journal.json"
        data = json.loads(path.read_text())
        data["requests"][0]["objective"] = digest("other task")
        data["checksum"] = digest(data["requests"])
        path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            self.session()

    def test_changed_recipe_removes_readiness_in_status_as_well_as_checkpoint(self):
        session = self.stage()
        with patch.object(runner, "SECONDS", 8):
            command(self.session(), "/candidate")
            self.assertIn("stale", self.log[-1])
            self.assertIn("VerificationIncomplete", session.status())

    def test_command_only_recipe_replays_after_upgrade_but_cannot_authorize_grading(self):
        prior = digest([runner.sandbox_argv("<snapshot>"), runner.SECONDS, runner.LIMIT])
        with patch.object(runner, "recipe_id", return_value=prior):
            self.stage()
        saved = self.path.read_bytes()
        approve = Mock(return_value=True)
        session = self.session(approve=approve)
        self.assertIn("historical only · stage-python · CandidateReady", session.workspace.journal.summary())
        command(session, "/candidate")
        self.assertIn("VerificationIncomplete", self.log[-1])
        self.assertIn("return 1", self.log[-1])
        with patch.object(runner, "sandbox") as run, self.assertRaisesRegex(Refused, "current CandidateReady"):
            self.review(session)
        run.assert_not_called()
        approve.assert_not_called()
        self.assertEqual(self.path.read_bytes(), saved)
        self.unchanged()

    def test_modified_project_tests_do_not_qualify_for_the_external_review(self):
        session = self.session(call("edit", path="test_fake.py", old="", new="pass"), TEST, ANSWER)
        with patch.object(runner, "sandbox", return_value=PASS):
            command(session, "/stage-python change two files")
        self.plan.write_text(json.dumps(self.cases | {"paths": ["test_fake.py"]}))
        with self.assertRaisesRegex(Refused, "test files"):
            self.review(session)
        self.assertFalse((self.root / "test_fake.py").exists())

    @unittest.skipUnless(os.environ.get("OPENRATTLE_TEST_BWRAP"), "set a trusted OPENRATTLE_TEST_BWRAP")
    def test_probe_cannot_credit_a_preloaded_module_of_the_same_name(self):
        (self.root / "json.py").write_text("def dumps(n): return 'wrong'\n")
        self.cases["cases"] = [{"module": "json", "function": "dumps", "args": [1], "expected": "1"}]
        self.plan.write_text(json.dumps(self.cases))
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])):
            self.stage()
            self.review(self.session())
        self.assertIn("VerificationFailed", self.log[-1])
        self.unchanged()

    @unittest.skipUnless(os.environ.get("OPENRATTLE_TEST_BWRAP"), "set a trusted OPENRATTLE_TEST_BWRAP")
    def test_external_function_checks_in_real_sandbox_can_override_local_success(self):
        (self.root / "test_public.py").write_text("import unittest, app, lib\nclass Case(unittest.TestCase):\n"
                                                 "    def test_value(self): self.assertEqual((app.value(), lib.value), (1, 1))\n")
        steps = [reply | {"usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}}
                 for reply in (READ, EDIT, CREATE, TEST)]
        answer = ANSWER | {"usage": {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13}}
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])):
            for final, usage, counts in [(ANSWER, "tokens unknown", (None, None)), (answer, "41 tokens", (41, 11))]:
                approve = Mock(return_value=True)
                session = self.session(*steps, final, approve=approve)
                command(session, "/stage-python change two files")
                self.assertEqual((session.attempts, session.edits, session.checks, approve.call_count), (4, 2, 1, 3))
                status = session.status()
                self.assertIn("CandidateReady", status)
                self.assertIn("answered · 5 model requests", status)
                self.assertIn(usage, status)
                end = self.session().workspace.journal.requests[-1]["end"]
                self.assertEqual((end["outcome"], end["decision"]), ("answered", "CandidateReady"))
                self.assertEqual((end["tokens"], end["output"]), counts)
                self.unchanged()
                if counts[0] is None:
                    self.assertNotIn("tok/s", status)
                    command(self.session(), "/discard-candidate")
            for expected, verdict in [(0, "VerificationFailed"), (1, "Accepted")]:
                self.cases["cases"][0]["expected"] = expected
                self.plan.write_text(json.dumps(self.cases))
                self.review(self.session())
                self.assertIn(verdict, self.log[-1])
                if not expected:
                    self.unchanged()
        self.assertEqual(self.new.read_text(), "value = 1\n")

    def test_discovery_sees_the_private_candidate_and_new_files(self):
        from openrattle_cli.candidate import Candidate

        work = Candidate(self.stage().workspace)
        self.assertIn("lib.py", work.search(".", "*.py", mode="glob"))
        self.assertEqual(work.search(".", "value", mode="reference"), "lib.py:1: value = 1")
        self.assertEqual(work.search(".", "value", mode="definition"), "app.py:1: def value():")
        self.assertFalse(work.seen)
        self.unchanged()

    def page_retry(self, repeated):
        page = call("read", path="app.py", offset=1, limit=2)
        other = call("read", path="helper.py")
        (self.root / "helper.py").write_text("from app import value\n")
        steps = [call("search", path=".", text="value"), page, call("search", path=".", text="value", mode="reference"),
                 call("list", path="."), other, other, EDIT]
        if repeated:
            steps.extend([page, EDIT])
        session = self.session(*steps, READ, EDIT, TEST, ANSWER, budget=12, read_pages=True, repo_search="python")
        with patch.object(runner, "sandbox", return_value=PASS):
            verdict = session.stage("change value")
        self.unchanged()
        self.assertEqual((session.edits, session.checks), (1, 1))
        results = [m["content"] for m in session.provider.call_args.args[0] if m["role"] == "tool"]
        self.assertIn("Omit offset and limit", results[6])
        self.assertIn("5 tool attempts left after this call", results[6])
        self.assertIn("final answer", results[6])
        return session, verdict

    def test_repeating_a_page_still_blocks_after_passing_on_the_last_attempt(self):
        session, verdict = self.page_retry(True)
        self.assertEqual((verdict, session.decision), ("Blocked", ("Blocked", "budget")))
        self.assertEqual((session.attempts, session.requests), (12, 12))
        self.assertIn("budget · 12 model requests", session.status())
        self.assertEqual(self.session().workspace.journal.requests[-1]["end"]["outcome"], "budget")
        self.assertIsNone(session.accepted)
        with self.assertRaisesRegex(Refused, "CandidateReady"):
            self.review(session)

    def test_full_read_after_first_refusal_leaves_room_for_verification(self):
        session, verdict = self.page_retry(False)
        self.assertEqual((verdict, session.attempts, session.requests), ("CandidateReady", 10, 11))
        self.assertIsNone(session.accepted)

    def test_native_reserve_matrix_and_invalid_commands(self):
        # Minimum attempts left after: exploration, full Python read, edit, test.
        minimum = ((4, 3, 2, 4), (2, 2, 2, 1), (1, 1, 2, 1))
        rows = list(itertools.product(range(5), range(3), range(4)))
        lines = "".join(f"reserve {n} {phase} {action}\n" for n, phase, action in rows)
        proc = subprocess.run([GATE], input=lines, capture_output=True, text=True, timeout=5)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), ["allow" if n >= minimum[p][a] else "deny" for n, p, a in rows])
        for fields in ("2 1", "2 1 3 extra", "4 3 0", "3 0 4", "-1 0 1"):
            proc = subprocess.run([GATE], input=f"reserve {fields}\n", capture_output=True, text=True, timeout=5)
            self.assertNotEqual(proc.returncode, 0)
            self.assertNotIn("allow", proc.stdout)

    def test_reserve_guides_a_full_read_after_refusal_then_edit_test_and_answer(self):
        page = call("read", path="app.py", offset=1, limit=2)
        approvals = Mock(return_value=True)
        session = self.session(budget=6, reserve_verification=True, read_pages=True, approve=approvals)
        prompts = []
        replies = iter([page, EDIT, READ, EDIT, TEST, ANSWER])

        def respond(messages):
            prompts.append(messages[0]["content"])
            return next(replies)

        session.provider.side_effect = respond
        with patch.object(runner, "sandbox", return_value=PASS):
            self.assertEqual(session.stage("change value"), "CandidateReady")
        self.assertEqual((session.attempts, session.requests, approvals.call_count), (5, 6, 2))
        for n, step in zip((4, 3, 2, 1), ("read with path only", "edit", "test", "final answer"), strict=True):
            prompt = prompts[-n].splitlines()[-1]
            self.assertIn(f"{n} tool attempt", prompt)
            self.assertIn(step, prompt)
        self.assertNotIn("attempts left", prompts[0])
        self.assertIn("Request test alone", prompts[-2])
        self.assertIsNone(session.accepted)
        self.assertEqual(self.session().workspace.journal.check(), 1)
        self.unchanged()

    def test_reserve_stops_before_using_the_full_read_or_edit_slot_for_exploration(self):
        for budget, request in [(4, call("read", path="app.py", limit=1)), (4, call("read", path="notes.txt")),
                                (4, call("search", path=".", text="value")), (4, TEST), (3, READ), (2, CREATE)]:
            approve = Mock(return_value=True)
            session = self.session(request, ANSWER, budget=budget, read_pages=True, reserve_verification=True, approve=approve)
            with self.subTest(request=request), patch.object(runner, "sandbox") as run:
                self.assertEqual(session.stage("fix"), "Blocked")
                self.assertIn("verification budget", session.status())
                self.assertEqual((session.requests, session.attempts), (1, 1))
                self.assertEqual(session.workspace.journal.requests[-1]["calls"][0]["events"], ["refused"])
                approve.assert_not_called()
                run.assert_not_called()
                self.assertFalse(self.path.exists())
        self.unchanged()

    def test_reserve_rechecks_each_batch_member_and_charges_identity_refusals(self):
        batch = envelope("", [function_call("a", "read", '{"path":"app.py"}'),
                              function_call("b", "edit", json.dumps(dict(path="app.py", old="0", new="1"))),
                              function_call("b", "test", "{}"), function_call("c", "test", "{}"),
                              function_call("d", "test", "{}")])
        approve = Mock(return_value=True)
        session = self.session(batch, ANSWER, budget=4, reserve_verification=True, approve=approve)
        with patch.object(runner, "sandbox") as run:
            self.assertEqual(session.stage("fix"), "Blocked")
        self.assertEqual((session.requests, session.attempts, session.edits, session.checks), (1, 4, 1, 0))
        self.assertEqual([op["events"][-1] for op in session.workspace.journal.requests[-1]["calls"]],
                         ["read-only", "completed", "refused-duplicate", "refused"])
        approve.assert_called_once()
        run.assert_not_called()
        self.assertEqual(self.session().workspace.journal.check(), 0)
        self.unchanged()

    def test_reserve_keeps_a_test_after_every_edit_and_stops_the_batch_on_conflict(self):
        batch = envelope("", [function_call("a", "list", '{"path":"."}'), function_call("b", "test", "{}")])
        session = self.session(READ, EDIT, TEST, CREATE, batch, ANSWER, budget=6, reserve_verification=True)
        with patch.object(runner, "sandbox", return_value=PASS) as run:
            self.assertEqual(session.stage("fix"), "Blocked")
        self.assertEqual((session.attempts, session.requests, session.edits), (5, 5, 2))
        run.assert_called_once()
        self.assertIsNone(session.evidence.receipt)
        self.assertIn("verification budget", session.status())
        self.unchanged()

    def test_reserve_allows_a_checked_read_but_no_late_edit_or_final_slot_tool(self):
        for extra in ([CREATE], [READ, TEST]):
            approve = Mock(return_value=True)
            session = self.session(READ, EDIT, TEST, *extra, ANSWER, budget=5, reserve_verification=True, approve=approve)
            with self.subTest(extra=extra), patch.object(runner, "sandbox", return_value=PASS) as run:
                self.assertEqual(session.stage("fix"), "Blocked")
                self.assertEqual((session.attempts, session.edits, approve.call_count), (3 + len(extra), 1, 2))
                run.assert_called_once()
                self.assertIn("verification budget", session.status())
                with self.assertRaisesRegex(Refused, "CandidateReady"):
                    self.review(session)
                command(self.session(), "/discard-candidate")
        self.unchanged()

    def test_parallel_reads_use_private_overlay_and_keep_reserved_batches_serial(self):
        from openrattle_cli import parallel

        self.new.write_text("value = 2\n")
        read = envelope("", [function_call("a", "read", '{"path":"app.py"}'),
                             function_call("b", "read", '{"path":"lib.py"}')])
        for reserved in (True, False):
            s = self.session(read, EDIT, read, TEST, ANSWER, budget=9, reserve_verification=reserved, parallel_reads=True)
            with patch.object(parallel, "ordered", wraps=parallel.ordered) as groups, patch.object(runner, "sandbox", return_value=PASS):
                self.assertEqual(s.stage("change"), "CandidateReady")
                self.assertEqual(groups.call_count, 0 if reserved else 2)
                self.assertEqual(s.provider.call_args[0][0][-4]["content"], BASE.replace("0", "1"))
                self.assertEqual(self.file.read_text(), BASE)
                self.assertEqual(s.attempts, 6)
            command(self.session(), "/discard-candidate")

    def test_map_and_plan_refresh_dependencies_and_label_scopes_without_granting_reads(self):
        self.new.write_text("def value(): return 1\n")
        self.file.write_text("from lib import value\ndef f(): return value()\ndef g(value): return value\n")
        (self.root / ".private.py").write_text("hidden = value\n")
        (self.root / "link.py").symlink_to(self.new)
        s = self.session(budget=5)
        command(s, "/map")
        self.assertIn("app.py <- lib.py", self.log[-1])
        self.assertNotIn("link.py", self.log[-1])
        command(s, "/map value")
        self.assertIn("app.py:2 f · global", self.log[-1])
        self.assertIn("app.py:3 g · parameter", self.log[-1])
        self.assertNotIn("private", self.log[-1])
        command(s, "/plan app.py lib.py")
        self.assertLess(self.log[-1].index("[ ] lib.py"), self.log[-1].index("[ ] app.py"))
        self.assertIn("need at least 6", self.log[-1])
        with self.assertRaisesRegex(Refused, "budget"):
            command(s, "/stage-plan fix")
        self.new.write_text("import app\n")
        with self.assertRaisesRegex(Refused, "cycle"):
            command(s, "/plan")
        self.assertFalse(s.workspace.seen)
        s.provider.assert_not_called()

    def test_plan_limits_private_edits_and_rechecks_checkpoint(self):
        self.new.write_text("import app\nvalue = 0\n")
        new_edit = call("edit", path="lib.py", old="0", new="1")
        approve = Mock(return_value=True)
        s = self.session(call("edit", path="other.py", old="", new="x"), READ, EDIT,
                         call("read", path="lib.py"), new_edit, TEST, ANSWER, approve=approve)
        command(s, "/plan lib.py app.py")
        with patch.object(runner, "sandbox", return_value=PASS):
            command(s, "/stage-plan change two files")
        self.assertIn('"app.py", "lib.py"', s.provider.call_args[0][0][1]["content"])
        self.assertEqual(approve.call_count, 3)
        self.assertEqual(s.workspace.journal.requests[-1]["calls"][0]["events"], ["refused"])
        self.assertEqual(s.workspace.journal.requests[-1]["objective"], digest("change two files"))
        self.assertEqual((s.edits, s.checks, s.attempts), (2, 1, 6))
        command(s, "/plan")
        self.assertIn("[x] app.py", self.log[-1])
        self.assertIn("[x] lib.py", self.log[-1])
        self.assertIn("CandidateReady", self.log[-1])
        self.assertFalse((self.root / "other.py").exists())
        self.assertEqual(self.file.read_text(), BASE)
        self.file.write_text("drift = 1\n")
        with self.assertRaisesRegex(Refused, "snapshot changed"):
            command(s, "/plan")

    def test_plan_nested_packages_and_refresh_before_use(self):
        package = self.root / "pkg"
        package.mkdir()
        (package / "m.py").write_text("from . import helpers\n")
        (package / "helpers.py").write_text("def run(): pass\n")
        s = self.session(ANSWER)
        command(s, "/plan pkg/m.py pkg/helpers.py")
        self.assertIn("pkg/m.py after pkg/helpers.py", self.log[-1])
        (package / "helpers.py").write_text("from pkg import m\n")
        with self.assertRaisesRegex(Refused, "cycle"):
            command(s, "/stage-plan fix")
        command(s, "/clear")
        with self.assertRaises(Refused):
            command(s, "/stage-plan fix")
        s.provider.assert_not_called()

    def test_plan_refuses_unavailable_unsafe_or_ambiguous_requests_before_inference(self):
        s = self.session()
        (self.root / "test_app.py").write_text("pass\n")
        for request in ("/stage-plan fix", "/plan ../app.py", "/plan app.py app.py", "/plan missing.py",
                        "/plan test_app.py", "/map a.b", '/plan "app.py'):
            with self.subTest(request=request), self.assertRaises(Refused):
                command(s, request)
        command(s, "/plan app.py")
        with patch.object(runner, "BWRAP", self.root / "missing"), self.assertRaises(Refused):
            command(s, "/stage-plan fix")
        self.file.write_text("def invalid(:\n")
        command(s, "/map")
        self.assertIn("unparsed", self.log[-1])
        with self.assertRaises(Refused):
            command(s, "/stage-plan fix")
        s.provider.assert_not_called()

    def test_compact_context_keeps_calls_fresh_reads_and_evidence(self):
        source = BASE + '# ' + 'x' * 512 + '\n'
        self.file.write_text(source)
        self.new.write_text(source)
        for compact in (False, True):
            requests = []
            script = iter([READ, READ, call('read', path='lib.py'), EDIT, TEST, READ, ANSWER])

            def respond(messages):
                requests.append([m.copy() for m in messages])
                return next(script)

            approvals = Mock(return_value=True)
            s = self.session(approve=approvals, compact_context=compact)
            s.provider.side_effect = respond
            with self.subTest(compact=compact), patch.object(runner, 'sandbox', return_value=PASS):
                self.assertEqual(s.stage('fix the first file'), 'CandidateReady')
                self.assertEqual((s.attempts, s.requests, approvals.call_count), (6, 7, 2))
                self.assertEqual(requests[2][-1]['content'], source)
                self.assertEqual(requests[2][3]['content'] == source, not compact)
                self.assertEqual(requests[3][5]['content'], source)
                self.assertEqual(requests[4][5]['content'] == source, not compact)
                self.assertIn('report the test result now' if compact else 'Python change request', requests[5][0]['content'])
                self.assertNotIn('report the test result now', requests[4][0]['content'])
                self.assertEqual(requests[-1][1]['content'], 'fix the first file')
                tools = [m for m in requests[-1] if m['role'] == 'tool']
                self.assertEqual([m['tool_call_id'] for m in tools], ['same'] * 6)
                self.assertEqual(tools[2]['content'], source)
                self.assertIn('privately', tools[3]['content'])
                self.assertIn('Ran 1 test', tools[4]['content'])
                self.assertEqual(tools[5]['content'], source.replace('return 0', 'return 1'))
                self.assertIsNone(s.accepted)
                self.assertEqual(self.file.read_text(), source)
            command(self.session(), '/discard-candidate')

    def test_compaction_cannot_hide_stalls_or_grant_an_edit_after_a_page(self):
        self.file.write_text(BASE + '# ' + 'x' * 512)
        page = call('read', path='app.py', limit=3)
        s = self.session(page, EDIT, page, page, page, page, ANSWER, read_pages=True, compact_context=True,
                         approve=Mock(side_effect=AssertionError))
        self.assertEqual(s.stage('fix'), 'Blocked')
        self.assertEqual((s.attempts, s.requests, s.edits), (6, 6, 0))
        self.assertIn('4 identical', '\n'.join(self.log))
        self.assertIn('Omit offset and limit', str(s.provider.call_args))
        self.assertFalse(self.path.exists())

    def test_compaction_never_finishes_in_place_of_an_answer(self):
        s = self.session(READ, EDIT, TEST, ANSWER, budget=3, compact_context=True)
        with patch.object(runner, 'sandbox', return_value=PASS):
            self.assertEqual(s.stage('fix'), 'Blocked')
        self.assertEqual((s.requests, s.checks), (3, 1))
        self.unchanged()

    def test_reserve_explains_the_last_optional_call_and_stops_a_two_call_batch(self):
        listing = function_call("l", "list", '{"path":"."}')
        search = function_call("s", "search", '{"path":".","text":"value"}')
        for batch, expected, attempts, requests in (([listing], "CandidateReady", 4, 5),
                                                     ([listing, search], "Blocked", 5, 4)):
            prompts = []
            script = iter([READ, EDIT, TEST, envelope("", batch), ANSWER])

            def respond(messages):
                prompts.append(messages[0]["content"].splitlines()[-1])
                return next(script)

            session = self.session(budget=5, reserve_verification=True)
            session.provider.side_effect = respond
            with self.subTest(expected=expected), patch.object(runner, "sandbox", return_value=PASS):
                self.assertEqual(session.stage("fix"), expected)
                self.assertEqual((session.attempts, session.requests, session.edits, session.checks),
                                 (attempts, requests, 1, 1))
                self.assertIn("2 tool attempts left", prompts[3])
                self.assertIn("At most one tool", prompts[3])
                self.assertIn("no edits or batches", prompts[3])
                calls = session.workspace.journal.requests[-1]["calls"]
                self.assertEqual(calls[3]["events"], ["read-only"])
                if expected == "Blocked":
                    self.assertEqual(calls[4]["events"], ["refused"])
                    self.assertIn("before search", session.status())
                self.assertIsNone(session.accepted)
            command(self.session(), "/discard-candidate")
            self.unchanged()

    def test_reserve_leaves_chat_unlimited_and_default_python_requests_alone(self):
        for change, budget in ((True, None), (False, 4)):
            prompts = []
            for enabled in (False, True):
                session = self.session(call("list", path="."), ANSWER, budget=budget, reserve_verification=enabled)
                outcome = session.turn("look", python_change=change)
                self.assertEqual(outcome, "VerificationIncomplete" if change else "answered")
                prompts.append(session.provider.call_args.args[0])
            self.assertEqual(prompts[0], prompts[1])
        session = self.session(call("list", path="."), ANSWER, budget=4)
        self.assertEqual(session.stage("look"), "VerificationIncomplete")
        self.assertNotIn("attempts left", session.provider.call_args.args[0][0]["content"])

    def test_reserve_cli_direct_change_needs_room_for_test_and_answer(self):
        argv = ["openrattle", "--workspace", str(self.root), "--reserve-verification", "--python-change", "add lib"]
        with patch.dict(os.environ, {"XDG_STATE_HOME": str(self.state)}, clear=True), \
                patch("openrattle_cli.terminal.Provider") as provider, redirect_stdout(io.StringIO()) as output, \
                patch("openrattle_cli.terminal.confirm", return_value=True) as approve, \
                patch.object(runner, "sandbox", return_value=PASS):
            provider.return_value.side_effect = [CREATE, CREATE, TEST, ANSWER]
            with patch("sys.argv", [*argv, "--budget", "2"]):
                self.assertEqual(main(), 1)
                approve.assert_not_called()
                self.unchanged()
            with patch("sys.argv", [*argv, "--budget", "3"]):
                self.assertEqual(main(), 0)
                self.assertEqual(approve.call_count, 2)
                self.assertEqual(self.new.read_text(), "value = 1\n")
        self.assertIn("CandidateReady", output.getvalue())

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
