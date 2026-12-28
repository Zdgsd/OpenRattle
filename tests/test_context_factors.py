"""Offline controls for retirement and finish guidance on the same staged Python task."""
import json
import os
import tempfile
import unittest
from copy import deepcopy
from functools import partial
from pathlib import Path
from unittest.mock import patch

from benchmark.context_factors import ARMS, NOTE, PRIVATE, PUBLIC, SOURCE, TASK
from openrattle_cli import runner, terminal
from openrattle_cli.candidate import Candidate
from openrattle_cli.policy import GATE, Policy
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.review import review
from openrattle_cli.session import Session
from openrattle_cli.state import project
from openrattle_cli.workspace import Workspace


def call(name, **args):
    return envelope("", [function_call(name, name, json.dumps(args))])


READ = call("read", path="bounds.py")
LOWER = call("edit", path="bounds.py", old="return x", new="return max(0, x)")
UPPER = call("edit", path="bounds.py", old="max(0, x)", new="min(5, max(0, x))")
REVERT = call("edit", path="bounds.py", old="max(0, x)", new="x")
TEST = call("test")
ANSWER = envelope("Finished.", [])
PASS = (0, f".\n{'-' * 70}\nRan 1 test in 0.001s\n\nOK\n")
EMPTY = (0, f"\n{'-' * 70}\nRan 0 tests in 0.001s\n\nOK\n")
REPEAT = "Identical output repeated later in this request."
PRE_EDIT = "Pre-edit read omitted. Read again for current content."
HINT = "\nIf the requested work is complete, report the test result now. Further edits require a new test."


@unittest.skipUnless(GATE.is_file(), "build //:gate for staging")
class ContextFactorTests(unittest.TestCase):
    def setUp(self):
        # The only test without a scripted sandbox requires the trusted binary below.
        binary = patch.object(runner, "BWRAP", Path(os.environ.get("OPENRATTLE_TEST_BWRAP", "/usr/bin/true")))
        binary.start()
        self.addCleanup(binary.stop)

    def stage(self, arm, *replies, source=SOURCE, budget=12, reserve=False, approvals=(True, True),
              outcome="answered", decision="CandidateReady"):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "project"
        root.mkdir()
        self.file = root / "bounds.py"
        self.file.write_text(source)
        (root / "test_bounds.py").write_text(PUBLIC)
        argv = ["openrattle", "--workspace", str(root), "--stage-python", TASK, "--budget", str(budget)]
        if arm[0] == "1":
            argv.append("--compact-context")
        # The two CLI contrasts exercise the unmodified constructor and parser.
        factory = Session if arm in ("00", "11") else partial(Session, finish_hint=arm[1] == "1")
        if reserve:
            argv.append("--reserve-verification")
        requests, log = [], []
        script = iter(replies)

        def respond(messages):
            requests.append(deepcopy(messages))  # Later rounds mutate this transcript.
            return next(script)

        with patch.dict(os.environ, {"XDG_STATE_HOME": tmp.name}, clear=True), patch("sys.argv", argv), \
                patch.object(terminal, "Session", factory), \
                patch.object(terminal, "Provider") as provider, patch.object(terminal, "tell", log.append), \
                patch.object(terminal, "confirm", side_effect=approvals) as approve:
            with project(root) as state:
                state.notes.append(NOTE)
                state.save()
            provider.return_value.side_effect = respond
            code = terminal.main()
            with project(root) as state:
                self.work = Workspace(root, Policy(state, log.append), log.append, approve)

        self.assertEqual(code, 130 if outcome == "interrupted" else int(decision != "CandidateReady"))
        self.assertEqual("Model · Finished." in log, outcome == "answered")
        self.assertEqual(approve.call_count, len(approvals))
        self.assertEqual(self.file.read_text(), source)
        record, = self.work.journal.requests
        self.assertEqual((record["end"]["outcome"], record["end"]["decision"]), (outcome, decision))
        self.assertEqual(record["budget"], budget)
        self.assertEqual(len(record["calls"]), len(requests) - int(outcome == "answered"))
        self.assertEqual(Candidate(self.work).decision().split(" · ")[0], decision)
        return requests

    def test_only_retired_outputs_and_finish_hint_change_between_arms(self):
        for source in (SOURCE[:-1], SOURCE):
            with self.subTest(length=len(source)), patch.object(runner, "sandbox", return_value=PASS):
                script = (LOWER, READ, READ, LOWER, TEST, ANSWER)
                stock = self.stage("00", *script, source=source)
                self.assertEqual(len(stock), len(script))
                system = stock[0][0]["content"]
                self.assertTrue(system.endswith(NOTE))
                self.assertNotIn(HINT, system)
                tools = [m for m in stock[-1] if m["role"] == "tool"]
                self.assertEqual([m["tool_call_id"] for m in tools], ["edit", "read", "read", "edit", "test"])
                self.assertIn("Read this file before editing", tools[0]["content"])
                self.assertEqual([m["content"] for m in tools[1:3]], [source, source])
                self.assertIn(PASS[1], tools[-1]["content"])
                for i, original in enumerate(stock):
                    self.assertEqual(original[0]["content"], system)
                    self.assertEqual(original[1], {"role": "user", "content": TASK})
                    self.assertEqual([m for m in original if m["role"] == "tool"], tools[:i])
                for arm in ARMS[1:]:
                    with self.subTest(arm=arm):
                        seen = self.stage(arm, *script, source=source)
                        expected = deepcopy(stock)
                        if arm[0] == "1" and len(source) == 256:
                            for i in range(3, len(script)):
                                outputs = [m for m in expected[i] if m["role"] == "tool"]
                                outputs[1]["content"] = REPEAT
                                if i >= 4:
                                    outputs[2]["content"] = PRE_EDIT
                        if arm[1] == "1":
                            expected[-1][0]["content"] += HINT
                        self.assertEqual(json.dumps(seen), json.dumps(expected))

    @unittest.skipUnless(os.environ.get("OPENRATTLE_TEST_BWRAP"), "set a trusted OPENRATTLE_TEST_BWRAP")
    def test_public_pass_still_needs_second_edit_and_separate_review(self):
        for arm in ARMS:
            for complete in (False, True):
                with self.subTest(arm=arm, complete=complete):
                    extra = (UPPER, TEST, READ) if complete else ()
                    seen = self.stage(arm, READ, LOWER, TEST, READ, *extra, ANSWER,
                                      approvals=(True,) * (4 if complete else 2))
                    self.assertEqual(seen[4][-1]["content"], SOURCE.replace("return x", "return max(0, x)"))
                    eligible = [3, 4, 6, 7] if complete else [3, 4]
                    for i, request in enumerate(seen):
                        hint = HINT if arm[1] == "1" and i in eligible else ""
                        self.assertEqual(request[0]["content"], seen[0][0]["content"] + hint)
                    if complete:
                        self.assertEqual(seen[5][-3]["content"], PRE_EDIT if arm[0] == "1" else seen[4][-1]["content"])
                        self.assertIn("Ran 1 test", seen[6][-1]["content"])
                    plan = self.file.parent.parent / "checks.json"
                    plan.write_text(json.dumps(PRIVATE))
                    plan.chmod(0o600)
                    reviews = [True, True] if complete else [True]
                    with patch.object(self.work, "confirm", side_effect=reviews) as approve:
                        verdict, receipt = review(self.work, plan)
                    self.assertEqual(approve.call_count, len(reviews))
                    self.assertEqual(verdict.split(" · ")[0], "Accepted" if complete else "VerificationFailed")
                    self.assertEqual(receipt is not None, complete)
                    fixed = SOURCE.replace("return x", "return min(5, max(0, x))")
                    self.assertEqual(self.file.read_text(), fixed if complete else SOURCE)

    def test_edit_invalidates_pass_and_hint_until_retested(self):
        for arm in ARMS:
            with self.subTest(arm=arm), patch.object(runner, "sandbox", return_value=PASS) as run:
                seen = self.stage(arm, READ, LOWER, TEST, READ, UPPER, ANSWER,
                                  approvals=(True,) * 3, decision="VerificationIncomplete")
                self.assertEqual(HINT in seen[3][0]["content"], arm[1] == "1")
                self.assertEqual(seen[-1][0], seen[0][0])
                self.assertIn(seen[3][-1], seen[-1])
                run.assert_called_once()

    def test_pass_after_reverting_the_edit_cannot_prompt_for_completion(self):
        for arm in ARMS:
            with self.subTest(arm=arm), patch.object(runner, "sandbox", return_value=PASS):
                seen = self.stage(arm, READ, LOWER, TEST, READ, REVERT, TEST, ANSWER,
                                  approvals=(True,) * 4, decision="VerificationIncomplete")
                self.assertIn("Ran 1 test", seen[-1][-1]["content"])
                self.assertEqual(seen[-1][0], seen[0][0])

    def test_external_change_during_test_withholds_readiness_despite_passing_report(self):
        def drift(_):
            self.file.with_name("test_bounds.py").write_text("# changed externally\n")
            return PASS

        for arm in ARMS:
            with self.subTest(arm=arm), patch.object(runner, "sandbox", side_effect=drift):
                seen = self.stage(arm, READ, LOWER, TEST, ANSWER, decision="VerificationIncomplete")
                self.assertIn("Ran 1 test", seen[-1][-1]["content"])
                # The hint sees a passing report. Assessment rechecks the snapshot after the answer.
                self.assertEqual(HINT in seen[-1][0]["content"], arm[1] == "1")
                self.assertIn("stale", Candidate(self.work).decision())

    def test_unsuccessful_recheck_cannot_reuse_pass(self):
        for arm in ARMS:
            for outcome, decision, reports in (
                ("answered", "VerificationIncomplete", [PASS, EMPTY]),
                ("answered", "VerificationFailed", [PASS, (1, PASS[1])]),
                ("declined", "Blocked", [PASS]),
                ("interrupted", "Blocked", [PASS, KeyboardInterrupt()]),
            ):
                with self.subTest(arm=arm, outcome=outcome, decision=decision), \
                        patch.object(runner, "sandbox", side_effect=reports) as run:
                    seen = self.stage(arm, READ, LOWER, TEST, TEST, ANSWER, outcome=outcome,
                                      approvals=(True, True, outcome != "declined"), decision=decision)
                    self.assertEqual(HINT in seen[3][0]["content"], arm[1] == "1")
                    self.assertEqual(run.call_count, len(reports))
                    if outcome == "answered":
                        self.assertIn("Ran 0 tests" if reports[-1] == EMPTY else "exit 1", seen[-1][-1]["content"])
                        self.assertEqual(seen[-1][0], seen[0][0])
                    else:
                        self.assertEqual(len(seen), 4)

    def test_exhaustion_stops_before_answer_and_reservation_takes_precedence(self):
        for arm in ARMS:
            with self.subTest(arm=arm), patch.object(runner, "sandbox", return_value=PASS):
                script = (READ, LOWER, TEST, ANSWER)
                stopped = self.stage(arm, *script, budget=3, outcome="budget", decision="Blocked")
                self.assertEqual(len(stopped), 3)
                reserved = self.stage(arm, *script, budget=4, reserve=True)
                self.assertEqual(len(reserved), 4)
                self.assertIn("No more tools. Give the final answer", reserved[-1][0]["content"])
                self.assertNotIn(HINT, reserved[-1][0]["content"])
