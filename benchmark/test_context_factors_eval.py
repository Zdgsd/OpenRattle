"""Scripted M9 controls. These exercise the harness, not model performance."""
import hashlib
import io
import json
import os
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from benchmark import context_factors as lab
from openrattle_cli import runner
from openrattle_cli.journal import Journal
from openrattle_cli.policy import GATE


class FactorControls(unittest.TestCase):
    def test_paired_schedule_is_stable_and_complete(self):
        tasks = [f"fixture-{i:02}" for i in range(12)]
        order = lab.schedule(tasks)
        self.assertEqual(order, lab.schedule(tasks[::-1]))
        self.assertEqual(len(order), 288)
        self.assertEqual(len(set(order)), 288)
        self.assertEqual(hashlib.sha256(json.dumps(order).encode()).hexdigest(),
                         "1becca370869dbb872fef4fbfff2b4ce3488f0fc7a6180bcb52ce84e151beee1")
        for invalid in (tasks[:-1], tasks + ["extra"], tasks[:-1] + tasks[:1]):
            with self.assertRaises(ValueError):
                lab.schedule(invalid)

    def test_offline_regrade_rejects_invented_evidence_and_incomplete_schedules(self):
        rows = [lab.expected(*cell) for cell in lab.schedule(lab.CONTROLS)]
        self.assertEqual(lab.regrade(rows), 288)
        for bad in (rows[:-1], rows + rows[:1], rows[::-1]):
            with self.assertRaises(ValueError):
                lab.regrade(bad)
        for name, field, value in (("partial", "review", "Accepted"), ("missing", "tokens", 28),
                                   ("untested", "snapshot", "0" * 64), ("partial", "audit", {"target": True}),
                                   ("missing", "usage", [7, 7, 7, 7]), ("empty", "tests", [{"code": 0, "tests": 1}]),
                                   ("budget", "tests", [{"code": 1, "tests": 1}]), ("partial", "probe", "failed"),
                                   ("second", "approvals", ["edit", "test", "grade", "promote"]),
                                   ("budget", "attempts", 13), ("mixed", "pre_edit", [2]),
                                   ("repeat", "repeat", []), ("second", "hints", [4, 5, 6, 7]),
                                   ("early", "attempts", False), ("timeout", "stop", "answered")):
            with self.subTest(name=name, field=field):
                index = next(i for i, r in enumerate(rows) if r["control"] == name and r["arm"] == "11")
                changed = rows.copy()
                changed[index] = rows[index] | {field: value}
                with self.assertRaises(ValueError):
                    lab.regrade(changed)

    def test_repeated_audit_checks_the_whole_schedule_before_running_fixture_code(self):
        rows = [lab.expected(*cell) for cell in lab.schedule(lab.CONTROLS)]
        with patch.object(lab, "audit", return_value={}) as audit:
            with self.assertRaises(ValueError):
                lab.regrade(rows[:-1], repeat_audit=True)
            audit.assert_not_called()
            with self.assertRaisesRegex(ValueError, "audit"):
                lab.regrade(rows, repeat_audit=True)
            audit.assert_called_once()

    def test_one_overlong_line_cannot_supply_two_records(self):
        records = [json.dumps(lab.expected(*cell)) for cell in lab.schedule(lab.CONTROLS)]
        first = records.pop(0).ljust(4096)
        with patch("sys.stdin", io.StringIO(first + "\n".join(records))), \
                patch("sys.argv", ["context_factors", "--regrade"]), self.assertRaisesRegex(ValueError, "too long"):
            lab.main()

    def test_v1_can_only_replay_as_unaudited_history(self):
        rows = [lab.expected(*cell) for cell in lab.schedule(lab.CONTROLS)]
        for row in rows:
            row.pop("snapshot")
            row.pop("audit")
            row["schema"] = "openrattle/scripted-context-v1"
        with patch.object(lab, "audit") as audit:
            self.assertEqual(lab.regrade(rows, legacy=True), 288)
            with self.assertRaises(ValueError):
                lab.regrade(rows)
            with self.assertRaises(ValueError):
                lab.regrade(rows, legacy=True, repeat_audit=True)
            rows[-1]["usage"] = [42]
            with self.assertRaises(ValueError):
                lab.regrade(rows, legacy=True)
            audit.assert_not_called()

    @unittest.skipUnless(GATE.is_file() and os.environ.get("OPENRATTLE_TEST_BWRAP"), "build gate and set trusted Bubblewrap")
    def test_unfinished_edit_is_audited_as_submitted(self):
        # A different but still plausible second edit must not inherit the expected audit.
        cell = "untested", 1, "cold", "00"
        wrong = lab.call("edit", path="bounds.py", old="max(0, x)", new="min(4, max(0, x))")
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])), \
                patch.dict(lab.UPPER, wrong), patch.object(lab, "review") as grade:
            row = lab.attempt(*cell)
            self.assertFalse(row["audit"]["target"])
            self.assertNotEqual(row["snapshot"], lab.expected(*cell)["snapshot"])
            self.assertEqual(row["decision"], "VerificationIncomplete")
            with self.assertRaises(ValueError):
                lab.check_row(cell, row)
            grade.assert_not_called()

    @unittest.skipUnless(GATE.is_file() and os.environ.get("OPENRATTLE_TEST_BWRAP"), "build gate and set trusted Bubblewrap")
    def test_unrelated_intermediate_statement_and_changed_public_test_stop_before_approval(self):
        extra = "\nunrelated = 1"
        lower = lab.call("edit", path="bounds.py", old="return x", new="return max(0, x)" + extra)
        upper = lab.call("edit", path="bounds.py", old="max(0, x)" + extra, new="min(5, max(0, x))")
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])), \
                patch.object(runner, "sandbox", wraps=runner.sandbox) as run, \
                patch.object(Journal, "approve", autospec=True, side_effect=Journal.approve) as approve:
            with patch.dict(lab.LOWER, lower), patch.dict(lab.UPPER, upper), self.assertRaisesRegex(ValueError, "body"):
                lab.attempt("second", 1, "cold", "11")
            with patch.object(lab, "PUBLIC", lab.PUBLIC + "\n"), self.assertRaisesRegex(ValueError, "fixture"):
                lab.attempt("correct", 1, "cold", "11")
            run.assert_not_called()
            approve.assert_not_called()

    @unittest.skipUnless(GATE.is_file() and os.environ.get("OPENRATTLE_TEST_BWRAP"), "build gate and set trusted Bubblewrap")
    def test_malformed_public_and_private_replies_cannot_reach_promotion(self):
        real = runner.sandbox
        for private in (True, False):
            for kind in ("list", "bool", "float"):
                def broken(folder, *, probe=False):
                    result = real(folder, probe=probe)
                    if probe != private or (probe and len(json.loads((Path(folder) / ".inputs").read_text())) != 2):
                        return result
                    return list(result) if kind == "list" else (False if kind == "bool" else 0.0, result[1])

                with self.subTest(private=private, kind=kind), \
                        patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])), \
                        patch.object(runner, "sandbox", broken), \
                        patch("openrattle_cli.review.write_group", side_effect=AssertionError("promotion")) as promote:
                    with self.assertRaisesRegex(ValueError, "reply"):
                        lab.attempt("correct", 1, "cold", "00")
                    promote.assert_not_called()

    @unittest.skipUnless(GATE.is_file() and os.environ.get("OPENRATTLE_TEST_BWRAP"), "build gate and set trusted Bubblewrap")
    def test_bad_final_accounting_stops_before_review(self):
        end = Journal.end
        for field in ("tokens", "output", "missing"):
            def alter(journal, *args, **kwargs):
                end(journal, *args, **kwargs)
                if field != "missing" and journal.requests[-1]["scope"] == "stage-python":
                    journal.requests[-1]["end"][field] += 1

            with self.subTest(field=field), patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])), \
                    patch.object(Journal, "end", alter), patch.object(lab, "review", wraps=lab.review) as grade, \
                    patch.dict(lab.COUNTS, total_tokens=None if field == "missing" else 7):
                with self.assertRaises(ValueError):
                    lab.attempt("mixed", 1, "cold", "00")
                grade.assert_not_called()

    @unittest.skipUnless(GATE.is_file() and os.environ.get("OPENRATTLE_TEST_BWRAP"), "build gate and set trusted Bubblewrap")
    def test_changed_private_inputs_cannot_pass_with_the_expected_output(self):
        cell = "correct", 1, "cold", "00"
        # 5 is already in range. The fixed version returns the same output for both plans.
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])), \
                patch.dict(lab.PRIVATE["cases"][0], args=[5]), patch.object(lab, "review", wraps=lab.review) as grade:
            with self.assertRaisesRegex(ValueError, "private checks"):
                lab.attempt(*cell)
            grade.assert_not_called()

    @unittest.skipUnless(GATE.is_file() and os.environ.get("OPENRATTLE_TEST_BWRAP"), "build gate and set trusted Bubblewrap")
    def test_offsetting_count_errors_are_detected_before_review(self):
        # Both replies are in one initial tool phase. Even the final phase totals agree.
        counts = [{"input_tokens": n, "output_tokens": 2, "total_tokens": n + 2} for n in (4, 6, 5, 5, 5)]
        cell = "correct", 1, "cold", "00"
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])), \
                patch("openrattle_cli.session.normalize_usage", side_effect=counts), \
                patch.object(lab, "review", wraps=lab.review) as grade:
            with self.assertRaisesRegex(ValueError, "accounting"):
                lab.attempt(*cell)
            grade.assert_not_called()

    @unittest.skipUnless(GATE.is_file() and os.environ.get("OPENRATTLE_TEST_BWRAP"), "build gate and set trusted Bubblewrap")
    def test_broken_grader_cannot_supply_the_expected_private_mismatch(self):
        real = runner.sandbox
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])):
            for result in ((1, "[7, 3]\n"), (0, ""), (0, "not a grade"), (0, "[7, 4]\n")):
                def broken(folder, *, probe=False):
                    if probe and json.loads((Path(folder) / ".inputs").read_text()) == [
                            ["bounds", "clamp", [7]], ["bounds", "clamp", [3]]]:
                        return result
                    return real(folder, probe=probe)

                cell = "partial", 1, "cold", "11"
                with self.subTest(result=result), patch.object(runner, "sandbox", broken), self.assertRaises(ValueError):
                    lab.check_row(cell, lab.attempt(*cell))

    @unittest.skipUnless(GATE.is_file() and os.environ.get("OPENRATTLE_TEST_BWRAP"), "build gate and set trusted Bubblewrap")
    def test_wrong_intermediate_result_stops_before_review(self):
        real = runner.sandbox
        cell = "second", 1, "cold", "00"
        for code, count in ((1, 1), (0, 0), (0, 2)):
            def fail_first(folder, *, probe=False):
                if run.call_count == 1:
                    return code, f"{'.' * count}\n{'-' * 70}\nRan {count} test{'s' if count != 1 else ''} in 0.001s\n\nOK\n"
                return real(folder, probe=probe)

            with self.subTest(code=code, count=count), \
                    patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])), \
                    patch.object(runner, "sandbox", side_effect=fail_first) as run, \
                    patch.object(lab, "review", wraps=lab.review) as grade:
                row = lab.attempt(*cell)
                self.assertEqual(row["tests"], [{"code": code, "tests": count}, {"code": 0, "tests": 1}])
                grade.assert_not_called()
                with self.assertRaises(ValueError):
                    lab.check_row(cell, row)

    @unittest.skipUnless(GATE.is_file() and os.environ.get("OPENRATTLE_TEST_BWRAP"), "build gate and set trusted Bubblewrap")
    def test_scripted_stage_and_review_match_the_independent_expectations(self):
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])):
            seen = Counter()
            for i, name in enumerate(lab.CONTROLS):
                for arm in ("00", "10", "01", "11") if name == "repeat" else ("11",):
                    with self.subTest(control=name, arm=arm):
                        cell = name, 1, ("cold", "returning")[i % 2], arm
                        row = lab.attempt(*cell)
                        self.assertEqual(row, lab.expected(*cell))
                        self.assertEqual(row["audit"]["changed"], name != "early")
                        self.assertEqual(row["audit"]["target"], name not in ("early", "partial"))
                        self.assertTrue(row["audit"]["preserved"])
                        if name == "second":
                            self.assertEqual(row["approvals"], ["edit", "test", "edit", "test", "grade", "promote"])
                            self.assertEqual(row["tests"], [{"code": 0, "tests": 1}] * 2)
                        if name in ("missing", "timeout"):
                            self.assertEqual(row["usage"], [7, 7, 7, None])
                            self.assertIsNone(row["tokens"])
                        self.assertNotIn("bounds.py", json.dumps(row))
                        seen[row["review"]] += 1
            self.assertTrue(all(seen[value] for value in (None, "Accepted", "VerificationFailed")))
