"""Controls for the timing protocol. These use synthetic durations and no provider."""
import unittest


class JournalComparisonTests(unittest.TestCase):
    def test_medians_are_paired_and_incomplete_samples_are_not_replaced(self):
        from benchmark.journal_cost import summarize

        pairs = [[10, 20], [20, 100], [100, 110]] * 4
        self.assertEqual(summarize(pairs), {"before_ms": 20, "journal_ms": 100, "paired_ms": 10, "paired_pct": 100})
        for bad in (pairs[:-1], pairs + pairs[:1], [[0, 5]] * 12, [[1, -5]] * 12, [[1, True]] * 12):
            with self.subTest(sample=bad[0]), self.assertRaises(ValueError):
                summarize(bad)

    def test_wrong_binary_never_reaches_the_measurement(self):
        from pathlib import Path
        from benchmark.journal_cost import pinned

        with self.assertRaisesRegex(ValueError, "digest"):
            pinned(Path(__file__), "0" * 64)
