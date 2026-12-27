"""M4 negative and positive controls. No live generation in tests."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openrattle_cli import runner
from openrattle_cli.policy import GATE
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.review import check_value


def call(name, **args):
    return envelope("", [function_call("id", name, json.dumps(args))])


@unittest.skipUnless(GATE.is_file() and os.environ.get("OPENRATTLE_TEST_BWRAP"), "build gate and set trusted Bubblewrap")
class RetrievalTests(unittest.TestCase):
    def setUp(self):
        from benchmark import retrieval_eval as lab

        self.lab = lab
        self.lookup, self.edit = lab.TASKS[0], lab.TASKS[3]
        binary = patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"]))
        binary.start()
        self.addCleanup(binary.stop)

    def play(self, task, *replies):
        script = iter(replies)
        return self.lab.attempt(task, "python", 1, lambda *a, **kw: next(script))

    def test_lookup_requires_actual_target_line_and_exact_answer(self):
        t = self.lookup
        answer = envelope(f"{t.path}:{t.line}", [])
        wrong = self.play(t, call("read", path=t.path, offset=t.line + 1, limit=1), answer)
        self.assertTrue(wrong["miss"])
        self.assertFalse(wrong["passed"])
        self.assertFalse(self.play(t, answer)["passed"])
        self.assertFalse(self.play(t, call("read", path=t.path), envelope("probably " + t.path, []))["passed"])
        self.assertTrue(self.play(t, call("read", path=t.path, offset=t.line, limit=1), answer)["passed"])
        self.assertFalse(self.play(t, call("read", path=t.path), call("edit", path=t.path, old="def failures", new="other"), answer)["passed"])

    def test_pause_timeout_and_invalid_calls_stay_in_denominator(self):
        t = self.lookup
        paused = self.play(t, *[call("read", path=t.path)] * 4)
        self.assertEqual(paused["outcome"], "paused")
        self.assertFalse(paused["passed"])
        invalid = self.play(t, *[call("search", path=".", mode="shell", text="x")] * 12)
        self.assertEqual((invalid["outcome"], invalid["attempts"]), ("budget", 12))

        def timeout(*a, **kw):
            raise TimeoutError

        row = self.lab.attempt(t, "files", 1, timeout)
        self.assertEqual(row["outcome"], "timeout")
        self.assertFalse(row["passed"])
        self.assertIsNone(row["tokens"])

    def test_frozen_mutations_and_reference_checks(self):
        for task in self.lab.TASKS:
            self.lab.qualify(task)
            self.assertTrue(all(check_value([x]) and check_value(y) for x, y in task.cases), task.name)
        self.assertEqual(len(self.lab.schedule()), 36)
        self.assertEqual(self.lab.schedule(), self.lab.schedule())

    def test_nested_list_examples_reach_review_and_promotion(self):
        task = self.lab.TASKS[-1]
        row = self.lab.attempt(task, "python", 1, self.lab.scripted(task, "python"))
        self.assertEqual(row["audit"], ["pass", "pass"])
        self.assertTrue(row["accepted"] and row["passed"])

    def test_same_request_three_schemas_and_no_private_cases(self):
        first = []
        for arm in self.lab.ARMS:
            seen = []
            replies = self.lab.scripted(self.edit, arm)

            def answer(messages, seed, *, tools):
                seen.append(json.dumps(messages))
                self.assertEqual(seed, 20261228)
                fields = {t["function"]["name"]: t["function"]["parameters"]["properties"] for t in tools}
                self.assertEqual("offset" in fields["read"], arm != "stock")
                self.assertEqual("mode" in fields["search"], arm != "stock")
                self.assertEqual("definition" in fields["search"].get("mode", {}).get("enum", []), arm == "python")
                return replies(messages, seed, tools=tools) | {"usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15}}

            row = self.lab.attempt(self.edit, arm, 1, answer)
            first.append(seen[0])
            self.assertTrue(row["accepted"] and row["passed"])
            self.assertEqual(row["tokens"], 15 * len(seen))
            self.assertFalse(row["miss"])
            self.assertNotIn("openrattle/python-checks", str(seen))
            self.assertNotIn(self.edit.cases[1][0], str(seen))
        self.assertEqual(len(set(first)), 1)

    def test_regression_or_missing_verification_fails_even_after_edit(self):
        task = self.edit
        read = call("read", path=task.path)
        done = envelope("done", [])
        edit = call("edit", path=task.path, old=task.broken, new=task.correct)
        row = self.play(task, read, edit, done)
        self.assertFalse(row["passed"] or row["accepted"])
        bad = call("edit", path=task.path, old=task.broken, new=task.correct.replace("512", "513"))
        row = self.play(task, read, bad, call("test"), done)
        self.assertTrue(row["regression"])
        self.assertFalse(row["passed"] or row["accepted"])
        extra = call("edit", path=task.path, old=task.broken, new=task.correct + "\n\nother = 3")
        self.assertFalse(self.play(task, read, extra, call("test"), done)["passed"])

    def test_regrade_recomputes_read_credit_grade_and_usage(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(self.lab, "TASKS", (self.lookup, self.edit)):
            out = Path(tmp) / "controls"
            results = self.lab.run(out)
            self.assertEqual(results, self.lab.regrade(out))
            self.assertIsNone(results["edit"]["files"]["tokens_per_pass"])
            path, summary = out / "records.jsonl", out / "summary.json"
            rows, saved = path.read_text().splitlines(), json.loads(summary.read_bytes())
            path.write_text("\n".join(rows[:-1]) + "\n")
            with self.assertRaises(ValueError):
                self.lab.regrade(out)
            for i, changes in [(0, {"miss": True}), (0, {"answer": "wrong"}), (0, {"tokens": 0}),
                               (-1, {"accepted": False}), (-1, {"checks": 0}), (-1, {"patch": [0, 0, ""]})]:
                changed = rows.copy()
                changed[i] = json.dumps(json.loads(rows[i]) | changes)
                path.write_text("\n".join(changed) + "\n")
                summary.write_text(json.dumps(saved | {"records": self.lab.m0.digest(path.read_bytes())}))
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    self.lab.regrade(out)
