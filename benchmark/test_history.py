"""Bounded conformance checks for recorded groups, lost writes and precedence."""
import os
import unittest
from pathlib import Path

from benchmark import conformance as lab
from openrattle_cli.policy import GATE


class HistoryTests(unittest.TestCase):
    def test_linearization_needs_client_order_real_time_and_all_observations(self):
        from benchmark.history import check

        write = [1, 0, 0, 0, 2, "write", 1]
        for client, start, want in ((1, 2, "consistent"), (1, 3, "violated"), (0, 2, "violated")):
            with self.subTest(client=client, start=start):
                self.assertEqual(check([write, [2, client, 0, start, 4, "read", 0]]), want)
        self.assertEqual(check([write, [2, 1, 1, 3, 4, "read", 0]]), "consistent")
        self.assertEqual(check([[1, 0, 0, 1, None, "write", 1], [2, 1, 0, 2, 3, "read", 1]]), "inconclusive")
        self.assertEqual(check([[1, 0, 0, 3, None, "write", 1], [2, 1, 0, 1, 2, "read", 1]]), "violated")
        self.assertEqual(check([write, [2, 0, 0, 3, 4, "write", 1]]), "violated")

    def test_malformed_histories_cannot_generate_checks(self):
        from benchmark.history import check

        row = [1, 0, 0, 1, 2, "write", 1]
        for bad in ([], [row, row], [row] * 9, [[1, 0, 0, 3, 2, "write", 1]], [[1, 0, 0, 1, None, "read", 0]],
                    [[1, 0, 0, 1, 2, "drop", 0]], [[True, 0, 0, 1, 2, "read", 0]], [[1, 0, 0, 1, 2, "read", "bad"]]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check(bad)

    def test_saved_suite_replays_without_a_gate(self):
        from benchmark import history

        saved = history.saved_suite()
        self.assertEqual(history.replay(saved), {"consistent": 4, "violated": 5, "inconclusive": 2})
        for bad in (None, {}, saved | {"schema": "other"}, saved | {"cases": []}, saved | {"cases": {}}):
            with self.assertRaises(ValueError):
                history.replay(bad)
        saved["cases"]["reverse"][1][-1] = 0
        with self.assertRaises(ValueError):
            history.replay(saved)

    @unittest.skipUnless(GATE.is_file(), "build gate for observed histories")
    def test_recorded_histories_reproduce_with_reordering_and_restart(self):
        from benchmark import history

        self.assertEqual(history.record(), history.saved_suite())

    @unittest.skipUnless(GATE.is_file() and os.getenv("BLOOD_SOURCE") and os.getenv("BLOOD_BIN"), "set pinned Blood tools")
    def test_blood_history_progress_and_native_gate(self):
        from benchmark import history

        tests = history.blood_tests(history.saved_suite())
        self.assertEqual(len(tests), 45)
        lab.run_blood(Path(os.environ["BLOOD_BIN"]), Path(os.environ["BLOOD_SOURCE"]),
                      os.environ.get("BLOOD_ENGINE", "vm"), "history.blood", tests)
