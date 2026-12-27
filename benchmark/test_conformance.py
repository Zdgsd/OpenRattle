"""Offline conformance controls. No workspace, model server or tool execution."""
import os
import tempfile
import unittest
from pathlib import Path

from benchmark import conformance as lab
from benchmark.replay import Step


class ProtocolTests(unittest.TestCase):
    def test_unknown_history_and_pending_ids_reset_on_a_batch_boundary(self):
        steps = [Step(True, 1, False), Step(False, 1, True), Step(False, 1, False),
                 Step(True, 1, True), Step(False, 0, False)]
        self.assertEqual(lab.dispatch_cells(4, steps), {(2, "fresh", False), (2, "unknown-only", True),
                         (2, "pending", False), (1, "fresh", True), (0, "empty", False)})

    def test_coverage_counts_only_the_frozen_prefix_and_actual_startup_proposals(self):
        baseline = lab.existing_coverage()
        self.assertEqual(baseline, {"pilot_prefixes": 9, "startup": 5, "union": 10})

    def test_conflicting_observations_of_the_same_history_do_not_overwrite(self):
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            lab.observations(["1b", "1b"], "1 1 1 Run\n1 1 1 Duplicate\n")

    def test_repeated_ids_and_completion_are_distinct_inputs(self):
        cases = lab.histories(3)
        self.assertEqual(len(cases), sum(12**i for i in range(5)))
        self.assertEqual(len(cases), len(set(cases)))
        for case in ("3", "3bb", "3hb", "3bkb", "3bkk", "3bl", "3bckl", "3bclk"):
            self.assertIn(case, cases)

    def test_incomplete_ambiguous_or_non_numeric_observations_fail_closed(self):
        inputs = ["1", "1b", "1bk"]
        valid = "1 0 0 Reset\n1 1 1 Run\n1 1 0 Done\n"
        self.assertEqual(lab.observations(inputs, valid)["1bk"], ((1, 1, 0), "Done"))
        for raw in (valid[:-14], valid + "1 1 0 Done\n", valid.replace("Run", "Run,extra"),
                    valid.replace("1 1 1", "1 1 -1"), valid.replace("Reset", "Run"), valid.replace("Run", "Reset")):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                lab.observations(inputs, raw)

    def test_same_state_and_action_cannot_have_two_observed_results(self):
        data = lab.observations(["1", "1b", "1e", "1bk", "1ek"],
                                "1 0 0 Reset\n1 1 1 Run\n1 1 1 Run\n1 1 0 Done\n1 1 0 Missing\n")
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            lab.transitions(data)

    def test_mutation_must_match_exactly_once(self):
        for text in ("", "before before"):
            with self.assertRaises(ValueError):
                lab.mutate(text, "before", "after")
        self.assertEqual(lab.mutate("before", "before", "after"), "after")

    def test_wrong_or_incomplete_blood_results_are_never_detection_credit(self):
        valid = {"ok": True, "target": lab.TARGET, "passed": 2, "executed": 2, "picked": 2,
                 "skipped": 0, "failed": 0, "refused": 0, "choices": [
                     {"name": f"openrattle.loop.{name}", "engine": "vm"} for name in ("ok", "mutant")]}
        lab.check_report(valid, ["ok", "mutant"], "vm")
        for change in ({"ok": False}, {"skipped": 1}, {"refused": 1}, {"executed": 0}, {"target": "other"},
                       {"choices": [valid["choices"][0]] * 2}):
            with self.assertRaises(ValueError):
                lab.check_report(valid | change, ["ok", "mutant"], "vm")

    def test_unpinned_verify_sources_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "package.blood").write_text("changed")
            with self.assertRaisesRegex(ValueError, "verify"):
                lab.copy_verify(folder, folder / "copy")


@unittest.skipUnless(all(os.environ.get(k) for k in ("BLOOD_BIN", "BLOOD_SOURCE", "RATTLE_KIT")),
                     "set BLOOD_BIN, BLOOD_SOURCE and RATTLE_KIT for the independent offline comparison")
class ComparisonTests(unittest.TestCase):
    def test_compiled_transition_table_matches_the_independent_model(self):
        report = lab.run(Path(os.environ["BLOOD_BIN"]), Path(os.environ["BLOOD_SOURCE"]),
                         Path(os.environ["RATTLE_KIT"]), "vm")
        self.assertEqual(report["states"], [1, 4, 9, 14])
        self.assertEqual(report["edges"], 336)
        self.assertEqual(report["histories"], 90484)
        self.assertEqual(report["conditions"], 24)
        self.assertEqual(report["long_histories"], 64)
        self.assertEqual(report["existing_conditions"]["union"], 10)
        self.assertEqual(len(report["caught"]), 8)
