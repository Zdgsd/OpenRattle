"""Controls for the fixed partial-fix comparison; no live inference."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openrattle_cli import runner
from openrattle_cli.policy import GATE
from openrattle_cli.provider import envelope, function_call


@unittest.skipUnless(GATE.is_file() and os.environ.get("OPENRATTLE_TEST_BWRAP"), "build gate and set trusted Bubblewrap")
class RecoveryTests(unittest.TestCase):
    def setUp(self):
        from benchmark import repair_eval

        self.lab = repair_eval
        binary = patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"]))
        binary.start()
        self.addCleanup(binary.stop)
        self.task = repair_eval.TASKS[0]

    def test_all_seeded_states_qualify_and_wrong_seed_fails(self):
        for task in self.lab.TASKS:
            self.lab.qualify(task)
        with patch.dict(self.lab.PARTIAL, {self.task.name: self.task.fixed}), self.assertRaises(ValueError):
            self.lab.qualify(self.task)

    def test_identical_budget_and_only_targeted_arm_receives_reminder(self):
        for arm in ("ordinary", "targeted"):
            inputs = []
            scripted = self.lab.solution(self.task)

            def answer(messages, seed):
                inputs.append(str(messages))
                usage = {"prompt_tokens": 6, "completion_tokens": 4, "total_tokens": 10}
                return scripted(messages, seed) | {"usage": usage}

            row = self.lab.attempt(self.task, arm, 1, answer)
            self.assertTrue(row["accepted"])
            self.assertTrue(row["recovered"])
            self.assertEqual(row["attempts"], 7)
            self.assertEqual(row["tokens"], 40)
            self.assertEqual(row["repairs"], 1)
            self.assertEqual(row["public_results"], [[0, 2]])
            self.assertEqual(row["confirmations"], 0)
            self.assertIn("FAIL: test_previous", inputs[0])
            self.assertEqual("Repair 1/2" in inputs[0], arm == "targeted")
            self.assertNotIn("-7, -4, 2", str(inputs))
            self.assertNotIn("openrattle/python-checks", str(inputs))

    def test_unfinished_and_lost_fix_are_counted_even_when_earlier_tests_passed(self):
        def tool(name, **args):
            return envelope("", [function_call("same", name, json.dumps(args))])

        first = self.lab.PARTIAL["clamp"]
        script = iter([tool("read", path="solution.py"), tool("edit", path="solution.py", old=first,
                       new=self.task.source + "\n"), tool("test"), envelope("Done", [])])
        row = self.lab.attempt(self.task, "targeted", 1, lambda *_: next(script))
        self.assertTrue(row["lost"])
        self.assertFalse(row["recovered"])
        self.assertTrue(row["previous"])
        self.assertFalse(row["target"])
        self.assertIsNone(row["tokens"])

        def timeout(*args):
            raise TimeoutError

        row = self.lab.attempt(self.task, "ordinary", 1, timeout)
        self.assertEqual(row["outcome"], "timeout")
        self.assertFalse(row["recovered"])
        self.assertTrue(row["target"])
        self.assertFalse(row["previous"])

    def test_independent_audit_can_disagree_in_either_direction(self):
        good = self.task.fixed
        bad = good.replace("return min", "return 0 if x == -7 else min")
        self.assertTrue(self.lab.audit(self.task, bad, [], True)["false_accept"])
        self.assertTrue(self.lab.audit(self.task, good, [], False)["false_reject"])
        self.assertTrue(self.lab.audit(self.task, good, [self.task.source, good], True)["lost"])

    def test_blocked_trial_records_the_last_attempt_without_its_arguments(self):
        script = self.lab.solution(self.task)

        def answer(messages, seed):
            reply = script(messages, seed)
            if not reply["choices"][0]["message"]["tool_calls"]:
                return envelope("", [function_call("private-id", "edit", '{"new":"private-value"}')])
            return reply

        row = self.lab.attempt(self.task, "targeted", 1, answer)
        self.assertEqual(row["outcome"], "Blocked")
        self.assertTrue(row["false_reject"])
        self.assertEqual(row["last_attempt"], ["edit", "refused"])
        self.assertIn("Public checks passed", row["stop_reason"])
        self.assertNotIn("private-", json.dumps(row))

    def test_confirmation_is_a_new_completed_test_after_a_pass(self):
        scripted = self.lab.solution(self.task)
        replies = iter([*(scripted([], 0) for _ in range(3)),
                        envelope("", [function_call("again", "test", "{}")]), envelope("done", [])])
        row = self.lab.attempt(self.task, "targeted", 1, lambda *_: next(replies))
        self.assertTrue(row["recovered"])
        self.assertEqual(row["public_results"], [[0, 2], [0, 2]])
        self.assertEqual(row["confirmations"], 1)
        self.assertEqual(row["checked"], [self.task.fixed] * 2)
        self.assertEqual(row["attempts"], 8)

    def test_scripted_roundtrip_and_changed_records(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(self.lab, "TASKS", (self.task,)):
            out = Path(tmp) / "series"
            result = self.lab.run(out)
            self.assertEqual(result, self.lab.regrade(out))
            self.assertEqual(result["targeted"]["recovered"], 2)
            self.assertIsNone(result["ordinary"]["tokens_per_recovery"])
            path = out / "records.jsonl"
            rows = path.read_text().splitlines()
            path.write_text("\n".join(rows[:-1]) + "\n")
            with self.assertRaises(ValueError):
                self.lab.regrade(out)
            first = json.loads(rows[0])
            first["confirmations"] = 1
            path.write_text("\n".join([json.dumps(first), *rows[1:]]) + "\n")
            summary = out / "summary.json"
            data = json.loads(summary.read_text())
            data["records"] = self.lab.m0.digest(path.read_bytes())
            summary.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "confirmation"):
                self.lab.regrade(out)
