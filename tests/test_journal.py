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

from openrattle_cli import journal, runner, usage
from openrattle_cli.evidence import ChangeEvidence
from openrattle_cli.policy import GATE, ROOT, Policy
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.session import Deadline, Session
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

    def test_uncertain_undo_clears_prior_readiness_even_if_file_unchanged(self):
        session = self.session(EDIT, TEST, ANSWER)
        with patch.object(runner, "sandbox", return_value=(0, ONE_TEST)):
            self.assertEqual(session.turn("fix", python_change=True), "CandidateReady")
        with patch.object(session.workspace, "_commit", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            command(session, "/undo")
        self.assertIn("Blocked", session.status())
        command(session, "/recover")
        self.assertNotIn("CandidateReady", session.status())

    def test_lost_result_or_end_write_cannot_publish_readiness_or_replay(self):
        for stage in ("result", "end"):
            session = self.session(EDIT, TEST, ANSWER)
            save = journal.save_private

            def fail(path, record):
                request = record["requests"][-1]
                ops = request["calls"]
                if (stage == "end" and request["end"]) or (stage == "result" and ops and ops[0]["events"][-1] == "result"):
                    raise OSError("no space")
                save(path, record)

            with self.subTest(stage=stage), patch.object(journal, "save_private", side_effect=fail), \
                    patch.object(runner, "sandbox", return_value=(0, ONE_TEST)), self.assertRaises(RuntimeError):
                session.turn("fix", python_change=True)
            self.assertTrue(self.file.exists())
            self.assertNotIn("CandidateReady", session.status())
            self.assertNotIn("edit-test", session.state.skills)
            restart = self.session(ANSWER)
            self.assertEqual(bool(restart.workspace.journal.pending), stage == "result")
            command(restart, "/recover")
            self.assertEqual(restart.turn("fresh", python_change=True), "VerificationIncomplete")
            self.file.unlink()

    def test_read_and_refusal_history_does_not_claim_an_execution(self):
        session = self.session(call("list", path="."), call("edit", path="missing"), call("run"), ANSWER)
        self.assertEqual(session.turn("inspect"), "answered")
        calls = self.latest()["calls"]
        self.assertEqual([op["events"][-1] for op in calls], ["read-only", "invalid", "refused-unknown"])
        self.assertFalse(self.session().workspace.journal.pending)

    def test_inference_is_historical_private_and_optional_on_legacy_requests(self):
        raw = {"total_tokens": 9, "completion_tokens": 2, "detail": "private payload"}
        question = self.session(call("list", path=".") | {"usage": raw}, ANSWER)
        self.assertEqual(question.turn("private question"), "answered")
        saved = self.path.read_text()
        self.assertNotIn("private", saved)
        reopened = self.session()
        command(reopened, "/journal")
        for label in ("answered", "2 model requests", "initial · tools", "9 tokens", "initial · answer", "12 tokens"):
            self.assertIn(label, self.log[-1])
        self.assertEqual(reopened.status(), "No requests yet.")
        data = json.loads(saved)
        del data["requests"][0]["end"]["inference"]
        data["checksum"] = journal.digest(data["requests"])
        self.path.write_text(json.dumps(data))
        self.assertEqual(self.session(ANSWER).turn("new"), "answered")
        legacy, new = self.session().workspace.journal.requests
        self.assertEqual(legacy, data["requests"][0])
        self.assertEqual(new["end"]["inference"]["requests"], 1)

    def test_inference_rejects_inconsistent_or_unbounded_summaries_on_restart(self):
        self.assertEqual(self.session(ANSWER).turn("question"), "answered")
        text = self.path.read_text()
        for section, key, replacement in [
                ("end", "tokens", 1), ("end", "output", None), ("end", "inference", None),
                ("inference", "requests", 2), ("inference", "stop", "budget"), ("inference", "phases", []),
                ("row", "phase", "untrusted"), ("row", "phase", "repair"), ("row", "phase", "after_edit"),
                ("row", "phase", "after_test"), ("row", "outcome", "tools"), ("row", "provider_us", -1),
                ("row", "missing", 1), ("row", "requests", True), ("counts", "output_tokens", False),
                ("counts", "reasoning_tokens", 4), ("counts", "input_tokens", 12), ("counts", "cached_tokens", 2),
                ("counts", "private", 1)]:
            data = json.loads(text)
            end = data["requests"][0]["end"]
            row = end["inference"]["phases"][0]
            target = {"end": end, "inference": end["inference"], "row": row, "counts": row["counts"]}[section]
            target[key] = replacement
            data["checksum"] = journal.digest(data["requests"])
            self.path.write_text(json.dumps(data))
            with self.subTest(section=section, key=key), self.assertRaises(ValueError):
                self.session()

    def test_inference_distinguishes_no_call_from_a_missing_result(self):
        session = self.session(ANSWER)
        with patch.object(runner, "BWRAP", self.base / "missing"):
            self.assertEqual(session.turn("no sandbox", python_change=True), "Blocked")
        session.provider.assert_not_called()
        end = self.latest()["end"]
        self.assertEqual(end["inference"], {"stop": "unavailable", "requests": 0, "phases": []})
        self.assertEqual((end["tokens"], end["output"]), (None, None))
        self.assertIn("0 model requests", self.session().workspace.journal.summary())

    def test_inference_interrupted_while_recording_answer_keeps_history_readable(self):
        session = self.session(EDIT, TEST, ANSWER)
        record = usage.record

        def interrupt(phases, phase, outcome, elapsed, counts):
            if outcome == "answer":
                raise KeyboardInterrupt
            return record(phases, phase, outcome, elapsed, counts)

        with patch.object(runner, "sandbox", return_value=(0, ONE_TEST)), patch.object(usage, "record", side_effect=interrupt), \
                self.assertRaises(KeyboardInterrupt):
            session.turn("fix", python_change=True)
        self.assertEqual(self.file.read_text(), "private_source = 1\n")
        end = self.session().workspace.journal.requests[-1]["end"]
        self.assertEqual((end["outcome"], end["decision"], end["tokens"]), ("interrupted", "Blocked", None))
        data = end["inference"]
        self.assertEqual(data["requests"], session.provider.call_count)
        last = data["phases"][-1]
        self.assertEqual((last["phase"], last["outcome"], last["missing"]), ("after_test", "interrupted", 1))

    def test_inference_interrupt_supersedes_a_pending_pause(self):
        session = self.session(*([call("list", path=".")] * 4))
        turn = session._turn

        def interrupt(prompt):
            self.assertEqual(turn(prompt), "paused")
            raise KeyboardInterrupt

        with patch.object(session, "_turn", side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            session.turn("inspect")
        end = self.session().workspace.journal.requests[-1]["end"]
        self.assertEqual((end["outcome"], end["inference"]["stop"]), ("interrupted", "interrupted"))

    def test_inference_interrupt_while_displaying_provider_timeout(self):
        error = ValueError("connection failed")
        error.__cause__ = TimeoutError()
        session = self.session(error)
        with patch.object(session, "tell", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            session.turn("inspect")
        end = self.session().workspace.journal.requests[-1]["end"]
        self.assertEqual(end["inference"]["stop"], "interrupted")
        self.assertEqual(end["inference"]["phases"][0]["outcome"], "timeout")
        self.assertIsNone(end["tokens"])

    def test_inference_deadline_while_returning_a_decision_cancels_readiness(self):
        counts = {"usage": {"total_tokens": 7, "output_tokens": 2}}
        session = self.session(EDIT | counts, TEST | counts, ANSWER)

        assess = ChangeEvidence.assess

        class ExpiringDecision(tuple):
            expired = False

            def __bool__(self):
                if not self.expired:
                    self.expired = True
                    raise Deadline
                return True

        with patch.object(runner, "sandbox", return_value=(0, ONE_TEST)), \
                patch.object(ChangeEvidence, "assess", lambda e, w: ExpiringDecision(assess(e, w))), \
                self.assertRaises(Deadline):
            session.turn("fix", python_change=True)
        end = self.session().workspace.journal.requests[-1]["end"]
        self.assertEqual((end["outcome"], end["decision"], end["inference"]["stop"]), ("interrupted", "Blocked", "timeout"))
        self.assertEqual((end["tokens"], end["output"]), (None, None))
        self.assertNotIn("CandidateReady", session.status())

    def test_inference_test_recorded_but_receipt_not_delivered(self):
        session = self.session(EDIT, TEST, call("list", path="."), ANSWER)
        cleanup = tempfile.TemporaryDirectory.cleanup

        def failed_cleanup(tmp):
            cleanup(tmp)
            raise OSError("temporary directory cleanup failed")

        with patch.object(runner, "sandbox", return_value=(0, ONE_TEST)), \
                patch.object(tempfile.TemporaryDirectory, "cleanup", failed_cleanup):
            self.assertEqual(session.turn("fix", python_change=True), "VerificationIncomplete")
        self.assertIsNone(session.evidence.receipt)
        saved = self.session().workspace.journal.requests[-1]
        self.assertEqual(saved["calls"][1]["result"], {"code": 0, "tests": 1})
        self.assertIsNone(saved["end"]["observed"])
        self.assertEqual([r["phase"] for r in saved["end"]["inference"]["phases"]], ["initial", "after_edit", "after_edit"])

    def test_inference_tool_batch_counts_must_fit_the_charged_attempts(self):
        pair = envelope("", [function_call(str(i), "list", '{"path":"."}') for i in range(2)])
        self.assertEqual(self.session(pair, ANSWER).turn("two calls in one batch"), "answered")
        text = self.path.read_text()
        for batches in (0, 3):
            data = json.loads(text)
            usage = data["requests"][0]["end"]["inference"]
            usage["requests"] = batches + 1
            if batches:
                usage["phases"][0].update(requests=batches, missing=batches)
            else:
                usage["phases"].pop(0)
                data["requests"][0]["end"].update(tokens=12, output=3)
            data["checksum"] = journal.digest(data["requests"])
            self.path.write_text(json.dumps(data))
            with self.subTest(batches=batches), self.assertRaises(ValueError):
                self.session()

    def test_bounded_history_does_not_impose_a_tool_cap_or_drop_pending(self):
        replies = [call("read", path=f"missing{i}") for i in range(3)]
        session = self.session(*([*replies, call("list", path=".")] * 34), EDIT)
        with patch.object(session.workspace, "_commit", side_effect=OSError):
            self.assertEqual(session.turn("long"), "paused")
        self.assertEqual(session.attempts, 137)
        self.assertEqual(self.latest()["omitted"], 9)
        self.assertEqual(len(self.latest()["calls"]), 128)
        usage = self.latest()["end"]["inference"]
        self.assertEqual((usage["requests"], usage["stop"]), (137, "unknown_edit"))
        row, = usage["phases"]
        self.assertEqual((row["requests"], row["missing"], row["counts"]), (137, 137, {}))
        saved = self.path.read_text()
        data = json.loads(saved)
        short = data["requests"][-1]["end"]["inference"]
        short["requests"] = 2
        short["phases"][0].update(requests=2, missing=2)
        data["checksum"] = journal.digest(data["requests"])
        self.path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "tool batch"):
            self.session()
        self.path.write_text(saved)
        session = self.session(*([ANSWER] * 17))
        command(session, "/journal")
        self.assertIn("9 earlier", self.log[-1])
        self.assertIn("app.py", self.log[-1])
        self.assertIn("/recover", self.log[-1])
        command(session, "/recover")
        for _ in range(17):
            session.turn("fresh")
        self.assertEqual(len(json.loads(self.path.read_text())["requests"]), 16)

    def test_malformed_or_forged_phase_cannot_hide_an_unresolved_write(self):
        session = self.session(EDIT)
        with patch.object(session.workspace, "_commit", side_effect=OSError):
            self.assertEqual(session.turn("edit"), "paused")
        saved = self.path.read_text()
        for events in (["approved", "completed"], ["started", "completed"], ["invalid", "unknown"], [1]):
            data = json.loads(saved)
            data["requests"][-1]["calls"][0]["events"] = events
            data["checksum"] = journal.digest(data["requests"])
            self.path.write_text(json.dumps(data))
            with self.subTest(events=events), self.assertRaises(ValueError):
                self.session()
        self.path.write_text(saved)
        self.path.chmod(0o644)
        with self.assertRaises(ValueError):
            self.session()
        self.path.chmod(0o600)
        self.root.rename(self.base / "old")
        self.root.mkdir()
        with self.assertRaisesRegex(Refused, "original"):
            command(self.session(), "/recover")

    def test_exit_at_each_durable_phase_never_reexecutes_an_effect(self):
        code = '''
import os, sys
from pathlib import Path
from openrattle_cli import journal, runner
from openrattle_cli.policy import Policy
from openrattle_cli.state import Project
from openrattle_cli.workspace import Workspace
phase, tool = sys.argv[3:]
save = journal.save_private
def stop(path, record):
    save(path, record)
    calls = record["requests"][-1]["calls"]
    if calls and calls[-1]["events"][-1] == phase:
        os._exit(73)
journal.save_private = stop
work = Workspace(Path(sys.argv[1]), Policy(Project(Path(sys.argv[2])), print), print, lambda _: True)
if tool == "edit":
    work.edit("app.py", "", "original")
else:
    runner.BWRAP = Path("/usr/bin/true")
    runner.sandbox = lambda _: os._exit(74)
    runner.run_tests(work)
'''
        for phase in ("proposal", "approved", "reserved", "started", "result", "completed", "test"):
            with self.subTest(phase=phase):
                tool = "test" if phase == "test" else "edit"
                if tool == "test":
                    self.file.write_text("pass")
                proc = subprocess.run([sys.executable, "-B", "-c", code, self.root, self.private, phase, tool],
                                      cwd=ROOT, capture_output=True, text=True, timeout=10)
                self.assertEqual(proc.returncode, 74 if tool == "test" else 73, proc.stderr)
                pending = phase in ("started", "test")
                confirm = Mock(return_value=True)
                restart = self.session(ANSWER, confirm=confirm)
                self.assertEqual(bool(restart.workspace.journal.pending), pending)
                with patch.object(restart.workspace, "_commit") as write, patch.object(runner, "sandbox") as run:
                    if pending:
                        self.assertEqual(restart.turn("retry", python_change=True), "Blocked")
                        restart.provider.assert_not_called()
                        command(restart, "/recover")
                        self.assertIn(self.latest()["calls"][-1]["events"][-1], ("observed-before", "discarded"))
                    self.assertEqual(restart.turn("fresh", python_change=True), "VerificationIncomplete")
                    self.assertEqual(confirm.call_count, int(pending))
                    write.assert_not_called()
                    run.assert_not_called()
                self.assertEqual(self.file.exists(), phase in ("result", "completed", "test"))
                self.file.unlink(missing_ok=True)

    def test_cli_offline_check_catches_journal_damage(self):
        home = self.base / "state"
        env = {"XDG_STATE_HOME": str(home), "PATH": "/usr/bin:/bin"}
        with patch.dict(os.environ, env):
            from openrattle_cli.state import project

            with project(self.root) as state:
                path = state.directory / "journal.json"
                path.write_text("{}")
                path.chmod(0o600)
        proc = subprocess.run([ROOT / "openrattle", "--check"], env=env, cwd=self.root,
                              text=True, capture_output=True, timeout=10)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("journal", proc.stderr)

    def test_replay_rejects_inconsistent_saved_evidence_without_reading_or_running_project(self):
        with patch.object(runner, "sandbox", return_value=(0, ONE_TEST)):
            self.assertEqual(self.session(EDIT, TEST, ANSWER).turn("fix", python_change=True), "CandidateReady")
        self.file.unlink()
        raw = self.path.read_text()
        with patch.object(Workspace, "load", side_effect=AssertionError("read")), \
                patch.object(runner, "sandbox", side_effect=AssertionError("spawn")):
            session = self.session()
            command(session, "/journal")
            self.assertIn("replayed", self.log[-1])
            for mutation in ("failed", "empty", "stale", "unreviewed", "claim", "decision", "policy", "out-of-order"):
                data = json.loads(raw)
                request = data["requests"][-1]
                edit, test = request["calls"]
                if mutation == "failed":
                    test["result"]["code"] = 1
                elif mutation == "empty":
                    test["result"]["tests"] = 0
                elif mutation == "stale":
                    request["end"]["observed"]["snapshot"] = "0" * 64
                elif mutation == "unreviewed":
                    request["end"]["observed"]["reviewed"] = "0" * 64
                elif mutation == "claim":
                    request["calls"] = []
                elif mutation == "decision":
                    request["end"]["decision"] = "Accepted"
                elif mutation == "policy":
                    request["requires"] = []
                else:
                    request["calls"] = [test, edit]
                data["checksum"] = journal.digest(data["requests"])
                self.path.write_text(json.dumps(data))
                with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                    self.session()

    def test_historical_replay_recognizes_stale_files_failed_retry_and_omissions(self):
        def stale(_):
            self.file.chmod(0o700)
            return 0, ONE_TEST

        for script, result in (([EDIT, TEST, ANSWER], "VerificationIncomplete"),
                               ([EDIT, TEST, TEST, ANSWER], "VerificationFailed"),
                               ([EDIT, TEST, call("test", extra="bad"), ANSWER], "VerificationIncomplete")):
            with patch.object(runner, "sandbox", side_effect=stale if len(script) == 3 else [(0, ONE_TEST), (1, "failed")]):
                self.assertEqual(self.session(*script).turn("fix", python_change=True), result)
            restored = self.session()
            command(restored, "/journal")
            self.assertIn("replayed", self.log[-1])
            self.assertIn(result, self.log[-1])
            self.file.unlink()
        with patch.object(journal, "MAX_BYTES", 2600), patch.object(runner, "sandbox", return_value=(0, ONE_TEST)):
            session = self.session(EDIT, TEST, *([call("read", path="app.py"), call("list", path=".")] * 10), ANSWER)
            self.assertEqual(session.turn("fix", python_change=True), "CandidateReady")
        command(self.session(), "/journal")
        self.assertIn("incomplete history", self.log[-1])
        self.assertNotIn("replayed", self.log[-1])

    def test_external_changes_between_approved_edits_or_before_tests_break_the_candidate(self):
        for second_edit in (False, True):
            def script():
                yield EDIT
                (self.root / "lib.py").write_text("changed = True\n")
                if second_edit:
                    yield call("edit", path="another.py", old="", new="pass\n")
                yield TEST
                yield ANSWER

            session = self.session()
            session.provider.side_effect = script()
            with self.subTest(second_edit=second_edit), patch.object(runner, "sandbox", return_value=(0, ONE_TEST)):
                self.assertEqual(session.turn("change", python_change=True), "VerificationIncomplete")
                self.assertIn("snapshot", session.status())
                self.assertNotIn("edit-test", session.state.skills)
                command(self.session(), "/journal")
                self.assertIn("replayed", self.log[-1])
            self.file.unlink()
            (self.root / "lib.py").unlink()

    def test_test_receipt_retains_recipe_identity_without_local_install_path(self):
        binary = self.private / "fixture-bwrap"
        binary.write_bytes(b"fixture")
        binary.chmod(0o700)
        with patch.object(runner, "BWRAP", binary), patch.object(runner, "sandbox", return_value=(0, ONE_TEST)):
            session = self.session(EDIT, TEST, ANSWER)
            self.assertEqual(session.turn("fix", python_change=True), "CandidateReady")
        self.assertNotIn(str(self.base), self.path.read_text())
        self.assertEqual(len(self.latest()["calls"][-1]["target"]["recipe"]), 64)

    def test_late_ticket_after_empty_turn_and_journal_reopen_is_refused(self):
        session = self.session(EDIT, ANSWER, ANSWER)
        with patch.object(session.workspace.journal, "result", wraps=session.workspace.journal.result) as record:
            session.turn("edit")
            ticket, result = record.call_args.args
        session.turn("question")
        for work in (session.workspace, self.session().workspace):
            with self.assertRaises(RuntimeError):
                work.journal.result(ticket, result)

    def test_clock_failure_after_start_stops_the_turn_and_allows_recovery(self):
        for staged, sample in itertools.product((False, True), (1, 2)):
            session = self.session(EDIT, TEST, ANSWER)
            history = session.workspace.journal
            reads = 0

            def fail_clock():
                nonlocal reads
                if history.pending and history.pending["tool"] == "test":
                    reads += 1
                    if reads == sample:
                        raise OSError("clock unavailable")
                return 100

            with self.subTest(staged=staged, sample=sample), patch.object(journal, "clock", fail_clock), \
                    patch.object(runner, "sandbox", return_value=(0, ONE_TEST)) as run:
                with self.assertRaisesRegex(RuntimeError, "clock"):
                    if staged:
                        session.stage("fix")
                    else:
                        session.turn("fix", python_change=True)
                run.assert_not_called()
                self.assertEqual(session.provider.call_count, 2)
                self.assertEqual(self.latest()["end"]["decision"], "Blocked")
                restored = self.session(ANSWER)
                self.assertIsNotNone(restored.workspace.journal.pending)
                self.assertEqual(restored.turn("next"), "paused")
                restored.provider.assert_not_called()
                command(restored, "/recover")
                self.assertIsNone(self.session().workspace.journal.pending)
                run.assert_not_called()
            if staged:
                command(self.session(), "/discard-candidate")
            else:
                self.file.unlink()

    def test_gate_io_failure_reporting_a_test_stops_before_any_more_requests(self):
        for action in (2, 3):
            session = self.session(EDIT, TEST, ANSWER)
            advance = session.policy.may_advance

            def fault(phase, step, same, live):
                if session.edits and step == action:
                    raise OSError("gate unavailable")
                return advance(phase, step, same, live)

            with self.subTest(action=action), patch.object(session.policy, "may_advance", side_effect=fault), \
                    patch.object(runner, "sandbox", return_value=(0, ONE_TEST)):
                with self.assertRaisesRegex(RuntimeError, "gate"):
                    session.turn("fix", python_change=True)
                self.assertEqual(session.requests, 2)
                self.assertIn("Blocked", session.status())
                self.assertNotIn("edit-test", session.state.skills)
                restored = self.session()
                self.assertEqual(bool(restored.workspace.journal.pending), action == 2)
                command(restored, "/recover")
            self.file.unlink()

    def test_cli_recovery_is_offline_and_piped_yes_cannot_clear_uncertainty(self):
        from openrattle_cli.state import project

        env = {"XDG_STATE_HOME": str(self.base / "state"), "PATH": "/usr/bin:/bin"}
        with patch.dict(os.environ, env), project(self.root) as state:
            work = Workspace(self.root, Policy(state, self.log.append), self.log.append, lambda _: True)
            with patch.object(work, "_commit", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                work.edit("app.py", "", "pass")
        for args, status, message in ((["--check"], 1, "/recover"), (["--ask", "check"], 1, "unknown outcome"),
                                      (["--plain"], 0, "Recovery declined"), (["--check"], 1, "/recover")):
            proc = subprocess.run([ROOT / "openrattle", *args], cwd=self.root, env=env, text=True,
                                  input="/recover\nyes\n/quit\n", capture_output=True, timeout=10)
            self.assertEqual(proc.returncode, status, proc.stderr)
            self.assertIn(message, proc.stdout)
            self.assertNotIn("Model request", proc.stdout)
        self.assertFalse(self.file.exists())
