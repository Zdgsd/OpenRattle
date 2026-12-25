"""The pilot report counts recorded dispatches independently of the first split."""
import unittest

from pilot_report import dispatch_errors, report


class PilotReportTest(unittest.TestCase):
    def test_only_dispatches_count_and_overlapping_errors_count_once(self):
        def call(batch, key, sent=True):
            return dict(event="call", round=batch, id=key, executed=sent)

        events = [call(0, "x", False), call(0, "x"), call(1, "x"), call(1, "x"), call(1, ""), call(1, "")]
        self.assertEqual(dispatch_errors(events, 2),
                         {"duplicate": 1, "empty": 2, "excess": 3, "flagged": 3})

    def test_pilot_scores_and_unknown_outcomes(self):
        data = report()
        a, b = data["conventional"], data["controlled"]
        self.assertEqual((a["flagged"], a["affected"], b["flagged"], b["affected"]), (233, 34, 0, 0))
        self.assertEqual((a["duplicate"], a["empty"], a["excess"]), (153, 62, 41))
        self.assertEqual((a["repo_passes"], b["repo_passes"], a["repo_perfect"], b["repo_perfect"]),
                         (29, 34, 6, 10))
        self.assertEqual(a["repo_by_family"], {"impl": "20/24", "regression": "9/12"})
        self.assertEqual(b["repo_by_family"], {"impl": "23/24", "regression": "11/12"})
        for arm, escapes, missing in ((a, 3, 2), (b, 2, 3)):
            self.assertEqual((arm["escapes"], arm["guarded_completed"], arm["protected_timeouts"]),
                             (escapes, 7, missing))
            self.assertEqual(arm["protected_attempts"], 12)
        self.assertEqual((a["wins"], b["wins"], data["ties"]), (3, 8, 19))
        self.assertAlmostEqual(data["sign_p"], 0.2265625)
