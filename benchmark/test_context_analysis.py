"""Offline arithmetic controls for the M9 draft. All outcomes here are invented."""
import json
import random
import unittest
from dataclasses import replace
from itertools import product

from benchmark import context_analysis as lab


def charges(total):
    # Include a separate answer charge. Cache and reasoning are subsets.
    return (lab.Usage(total - 20, 10, 3, 2), lab.Usage(8, 2, 0, 0))


def fixture():
    rows = []
    blocks = product(range(12), (1, 2, 3), ("cold", "returning"))
    for block, (i, rep, stratum) in enumerate(blocks, 1):
        costs = {"00": 100, "10": 80, "01": 100, "11": 50 if stratum == "cold" else 80}
        for arm, cost in costs.items():
            blocked = arm == "00" and stratum == "cold" and i % 2 == 1
            rows.append(lab.Attempt(
                block=block, task=f"t{i:02}", project=f"p{i // 2}", rep=rep, stratum=stratum, arm=arm,
                workspace="blocked" if blocked else "accepted", checks=True, review="clean", critical=False,
                retired=arm[0] == "1", hinted=arm[1] == "1", usage=charges(cost),
                later_edit=rep == 3, checkpoints=((True, False), (True, True)) if rep == 3 else ((True, True),),
                wall_seconds=i * 3 + rep, provider_seconds=1, grading_seconds=2,
            ))
    return rows


def ledger(rows):
    return [lab.ProviderReceipt(r.project, r.task, r.block, r.rep, r.stratum, r.arm, n, u)
            for r in rows for n, u in enumerate(r.usage, 1)]


class AnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = fixture()
        cls.ledger = ledger(cls.rows)
        cls.report = lab.analyze(cls.rows, cls.ledger)

    def test_no_provider_ledger_withholds_savings(self):
        report = lab.analyze(self.rows)
        for stratum in report["strata"].values():
            self.assertIsNone(stratum["primary"]["savings_pct"]["estimate"])
            self.assertFalse(stratum["criteria"]["complete_accounting"])
            for arm in stratum["arms"].values():
                self.assertEqual(arm["missing_provider_usage"], arm["requests"])
        self.assertFalse(report["synthetic_criteria_met"])

    def test_equal_totals_hide_offsetting_errors_and_a_moved_answer(self):
        first, answer = self.rows[0].usage
        shifted = first._replace(input=first.input - 1), answer._replace(input=answer.input + 1)
        for pair in (shifted, (answer, first)):
            self.assertEqual(list(map(sum, zip(*pair))), list(map(sum, zip(first, answer))))
            with self.subTest(pair=pair), self.assertRaisesRegex(ValueError, "provider usage mismatch"):
                lab.analyze([replace(self.rows[0], usage=pair), *self.rows[1:]], self.ledger)

    def test_counts_cannot_validate_a_relabelled_block(self):
        for field, swap in (("stratum", {"cold": "returning", "returning": "cold"}),
                            ("rep", {1: 2, 2: 1}), ("project", {"p0": "p1", "p1": "p0"})):
            rows = [replace(r, **{field: swap.get(getattr(r, field), getattr(r, field))}) for r in self.rows]
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "provider receipt"):
                lab.analyze(rows, self.ledger)

    def test_acceptance_requires_output_for_both_tools_and_answer(self):
        rows = self.rows.copy()
        first, answer = charges(82)
        for bad in ((first, answer._replace(output=0)), (first._replace(output=0, reasoning=0), answer),
                    (first, answer._replace(reasoning=2))):
            rows[7] = replace(rows[7], usage=bad)
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "tool and answer"):
                lab.analyze(rows, ledger(rows))
        # An input-only failed request is still chargeable.
        rows[7] = replace(rows[7], workspace="failed", usage=(first, answer._replace(output=0)))
        arm = lab.analyze(rows, ledger(rows))["strata"]["returning"]["arms"]["11"]
        self.assertEqual((arm["tokens"], arm["accepted"]), (2880, 35))

        # Local usage can be unknown. A separate ledger record can still contradict acceptance.
        rows = self.rows.copy()
        row = rows[7]
        rows[7] = replace(row, usage=(row.usage[0], None))
        unknown = rows[7]
        receipts = ledger(rows)
        index = next(i for i, receipt in enumerate(receipts)
                     if receipt.block == unknown.block and receipt.arm == unknown.arm and receipt.request == 2)
        receipts[index] = replace(receipts[index], usage=lab.Usage(8, 0, 0, 0))
        with self.assertRaisesRegex(ValueError, "provider records contradict"):
            lab.analyze(rows, receipts)

    def test_missing_provider_receipts_in_exploratory_arms_withhold_stratum_savings(self):
        receipts = self.ledger.copy()
        receipts[3] = replace(receipts[3], usage=None)  # 10: answer without counts
        del receipts[4]  # 01: no first receipt; the answer is still request 2
        report = lab.analyze(self.rows, receipts)
        cold = report["strata"]["cold"]
        for arm, total in (("10", 2880), ("01", 3600)):
            counts = cold["arms"][arm]
            self.assertEqual(counts["missing_provider_usage"], 1)
            self.assertEqual(counts["missing_usage"], 0)
            self.assertEqual(counts["reported_tokens"], total)
            self.assertIsNone(counts["tokens"])
            self.assertIsNone(counts["efficiency"]["estimate"])
        self.assertEqual(cold["primary"]["efficiency_ratio"]["estimate"], 4)
        self.assertIsNone(cold["primary"]["savings_pct"]["estimate"])
        self.assertIsNone(cold["primary"]["savings_pct"]["ci95"])
        self.assertFalse(cold["criteria"]["complete_accounting"])
        self.assertFalse(report["synthetic_criteria_met"])
        self.assertEqual(report["strata"]["returning"], self.report["strata"]["returning"])

    def test_reject_duplicate_extra_or_invalid_provider_ids(self):
        first = self.ledger[0]
        for extra in (first, replace(first, usage=None), replace(first, request=3, usage=None)):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                lab.analyze(self.rows, [*self.ledger, extra])
        for field, bad in (("block", True), ("block", 1.0), ("block", 0), ("task", "t01"), ("arm", "other"),
                           ("rep", True), ("rep", 1.0), ("rep", 2), ("stratum", "returning"), ("project", "p1"),
                           ("request", 0), ("request", True), ("request", 1.0), ("request", "1")):
            with self.subTest(field=field, bad=bad), self.assertRaises(ValueError):
                lab.analyze(self.rows, [replace(first, **{field: bad}), *self.ledger[1:]])

    def test_reject_mismatched_or_invalid_provider_answer_details(self):
        first, answer, *rest = self.ledger
        for bad in (lab.Usage(9, 1, 0, 0), lab.Usage(8, 2, 1, 0), lab.Usage(8, 2, 0, 1), lab.Usage(8, 2),
                    lab.Usage(8, 2, False, 0), lab.Usage._make((8.0, 2, 0, 0)), (8, 2, 0, 0)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                lab.analyze(self.rows, [first, replace(answer, usage=bad), *rest])
        unknown = replace(self.rows[0], usage=(first.usage, None))
        with self.assertRaisesRegex(ValueError, "invalid request usage"):
            lab.analyze([unknown, *self.rows[1:]], [replace(answer, usage=lab.Usage(0, 0))])

    def test_hand_computed_contrasts_and_threshold_inclusive_only_for_point_estimate(self):
        cold = self.report["strata"]["cold"]
        for arm, efficiency in zip(("00", "10", "01", "11"), (5000, 12500, 10000, 20000)):
            self.assertEqual(cold["arms"][arm]["efficiency"]["estimate"], efficiency)
        for name, efficiency, acceptance in (
            ("primary", 15000, .5), ("10-00", 7500, .5), ("11-01", 10000, 0),
            ("01-00", 5000, .5), ("11-10", 7500, 0), ("interaction", 2500, -.5),
        ):
            contrast = cold["primary"] if name == "primary" else cold["exploratory"][name]
            for key, value in (("efficiency_difference", efficiency), ("acceptance_difference", acceptance)):
                self.assertEqual(contrast[key], {"estimate": value, "ci95": [value, value], "undefined_draws": 0})
        self.assertEqual(cold["primary"]["efficiency_ratio"]["estimate"], 4)
        self.assertEqual(cold["primary"]["savings_pct"]["ci95"], [75, 75])
        returning = self.report["strata"]["returning"]["primary"]
        self.assertEqual(returning["savings_pct"]["estimate"], 20)
        self.assertEqual(returning["acceptance_difference"]["ci95"], [0, 0])
        self.assertTrue(self.report["synthetic_criteria_met"])

    def test_descriptive_denominators_and_known_subsets(self):
        cold = self.report["strata"]["cold"]
        stock = cold["arms"]["00"]
        self.assertEqual(cold["paired"]["attempts"], {"gains": 18, "losses": 0, "ties": 18})
        self.assertEqual(cold["paired"]["all_three"]["gains"], 6)
        self.assertEqual(stock["acceptance_rate"]["estimate"], .5)
        for key, expected in {
            "attempts": 36, "accepted": 18, "first_accepted": 6, "tasks_any": 6, "tasks_all_three": 6,
            "accepted_with_later_edit": 6, "accepted_without_later_edit": 12, "correct_but_blocked": 18,
            "tokens": 3600, "input": 3168, "output": 432, "cached": 108, "fresh": 3060, "reasoning": 72,
            "tokens_per_accepted": 200, "tokens_per_all_three": 600, "requests": 72,
            "provider_seconds": 36, "grading_seconds": 72, "p50_seconds": 18, "p95_seconds": 35,
            "clean_reviews_per_attempt": 1, "rerun_pairs": 36,
            "human_minutes": None, "energy_wh": None, "cost_usd": None, "rework": None,
        }.items():
            self.assertEqual(stock[key], expected, key)
        self.assertEqual(stock["checkpoints"][0]["retained_unrepaired"], 12)
        self.assertEqual(stock["checkpoints"][1]["retained_repaired"], 12)

    def test_quality_and_blocking_are_separate_from_workspace_acceptance(self):
        changes = {(0, 1): dict(review="blocking"), (1, 2): dict(checks=False), (2, 3): dict(review="minor"),
                   (3, 1): dict(review=None), (4, 2): dict(checks=None), (5, 3): dict(workspace="blocked")}
        rows = [replace(r, **changes.get((int(r.task[1:]), r.rep), {}))
                if (r.stratum, r.arm) == ("cold", "11") else r for r in self.rows]
        report = lab.analyze(rows, self.ledger)
        cold = report["strata"]["cold"]
        arm = cold["arms"]["11"]
        self.assertEqual(arm["accepted"], 31)
        self.assertEqual(arm["first_accepted"], 10)
        self.assertEqual(arm["tasks_all_three"], 7)
        self.assertEqual(arm["tasks_any"], 12)
        self.assertEqual(arm["rerun_disagreements"], 10)  # five split tasks, two unequal pairs each
        self.assertEqual(arm["accepted_but_wrong"], 1)
        self.assertEqual(arm["correct_but_blocked"], 1)
        self.assertEqual(arm["reviews"], {"clean": 33, "minor": 1, "blocking": 1, "unknown": 1})
        self.assertIsNone(arm["clean_reviews_per_attempt"])
        self.assertIsNone(cold["criteria"]["no_clean_review_decline"])
        self.assertEqual(arm["critical_failures"], 2)  # promoted despite failed checks or a blocking review
        self.assertEqual(arm["unknown_checks"], 1)
        self.assertEqual(cold["paired"]["attempts"], {"gains": 15, "losses": 2, "ties": 19})
        self.assertFalse(cold["criteria"]["no_critical_failures"])
        self.assertFalse(report["synthetic_criteria_met"])

    def test_zero_denominators_and_missing_exploratory_receipts_do_not_earn_savings(self):
        totals = {arm: (3, 3, 0 if arm == "11" else 300) for arm in lab.ARMS}
        estimates = {(name, metric): value for name, metric, value in lab._estimates([totals])}
        self.assertIsNone(estimates["11", "efficiency"])
        self.assertIsNone(estimates["11-00", "efficiency_ratio"])
        self.assertIsNone(estimates["11-00", "savings_pct"])
        rows = []
        for r in self.rows:
            if (r.stratum, r.arm) == ("cold", "11"):
                r = replace(r, usage=(None, None))
            if (r.stratum, r.arm) == ("returning", "01"):
                r = replace(r, usage=(None, None))
            rows.append(r)
        report = lab.analyze(rows, self.ledger)
        cold, returning = (report["strata"][name] for name in ("cold", "returning"))
        self.assertIsNone(cold["arms"]["11"]["tokens"])
        self.assertIsNone(cold["arms"]["11"]["efficiency"]["estimate"])
        self.assertIsNone(cold["primary"]["efficiency_ratio"]["estimate"])
        self.assertIsNone(returning["arms"]["01"]["reported_tokens"])
        self.assertEqual(returning["primary"]["efficiency_ratio"]["estimate"], 1.25)
        for s in (cold, returning):
            self.assertEqual(s["primary"]["savings_pct"], {"estimate": None, "ci95": None, "undefined_draws": 10000})
            self.assertIsNone(s["criteria"]["positive_savings_bound"])
        self.assertFalse(report["synthetic_criteria_met"])

    def test_adverse_criteria_in_one_stratum_veto_the_pair(self):
        rows = [replace(r, retired=False, review="minor", critical=True, usage=charges(100))
                if (r.arm, r.stratum) == ("11", "returning") else r for r in self.rows]
        report = lab.analyze(rows, ledger(rows))
        criteria = report["strata"]["returning"]["criteria"]
        for name in ("both_exposed", "no_critical_failures", "no_clean_review_decline",
                     "positive_savings_bound", "savings_at_least_20_pct"):
            self.assertFalse(criteria[name], name)
        self.assertTrue(all(report["strata"]["cold"]["criteria"].values()))
        self.assertFalse(report["synthetic_criteria_met"])

    def test_blocking_review_of_a_promotion_in_any_arm_vetoes_advancement(self):
        rows = self.rows.copy()
        rows[1] = replace(rows[1], review="blocking")
        report = lab.analyze(rows, self.ledger)
        self.assertFalse(report["strata"]["cold"]["criteria"]["no_critical_failures"])
        self.assertFalse(report["synthetic_criteria_met"])

    def test_exact_savings_threshold_survives_display_rounding(self):
        rows = [replace(r, usage=charges(10**17 if r.arm == "00" else 8 * 10**16 + 1))
                if r.stratum == "returning" else r for r in self.rows]
        report = lab.analyze(rows, ledger(rows))
        self.assertFalse(report["strata"]["returning"]["criteria"]["savings_at_least_20_pct"])
        self.assertFalse(report["synthetic_criteria_met"])

    def test_omitted_or_invalid_charge_and_contradictory_checkpoint(self):
        first, _ = charges(81)
        for changes in ({"usage": (first,)}, {"usage": (first, lab.Usage(0, 0))},
                        {"usage": (first, lab.Usage(2**63 - 1, 1))},
                        {"workspace": "blocked", "usage": (first,)},
                        {"workspace": "blocked", "checkpoints": ()},
                        {"workspace": "blocked", "hinted": False, "checkpoints": (), "later_edit": True},
                        {"checkpoints": ((False, True),)}, {"checkpoints": ((True, False),)}):
            rows = self.rows.copy()
            rows[7] = replace(rows[7], **changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                lab.analyze(rows)

    def test_project_draws_retain_unequal_cluster_sizes_and_both_strata(self):
        # Five double-task and two single-task projects. Compute the tails directly from task counts.
        sizes = [2, 2, 2, 2, 2, 1, 1]
        rows = []
        for row in self.rows:
            project = 6 if row.task == "t11" else int(row.project[1:])
            trial = replace(row, project=f"p{project}", workspace="accepted")
            if row.arm == "11":
                trial = replace(trial, usage=charges(40 + project ** 3),
                                workspace="blocked" if row.rep <= project % 3 else "accepted")
            rows.append(trial)
        rng = random.Random(20261228)
        savings = []
        for _ in range(10_000):
            sample = rng.choices(range(7), k=7)
            tokens = sum(sizes[i] * 3 * (40 + i ** 3) for i in sample)
            accepted = sum(sizes[i] * (3 - i % 3) for i in sample)
            savings.append(100 - tokens / accepted)
        savings.sort()
        receipts = ledger(rows)
        report = lab.analyze(rows, receipts)
        for stratum in report["strata"].values():
            low, high = stratum["primary"]["savings_pct"]["ci95"]
            self.assertAlmostEqual(low, savings[249])
            self.assertAlmostEqual(high, savings[9749])
        random.Random(5).shuffle(rows)
        self.assertEqual(lab.analyze(rows, reversed(receipts)), report)

    def test_undefined_draws_are_counted_even_outside_the_percentile_tails(self):
        rows = [replace(r, workspace="blocked") if (
            (r.arm == "11" and r.project in ("p0", "p1") and r.stratum == "cold") or
            (r.arm == "00" and r.stratum == "returning")) else r for r in self.rows]
        report = lab.analyze(rows, self.ledger)
        cold = report["strata"]["cold"]["primary"]
        rng = random.Random(20261228)
        undefined = sum(max(rng.choices(range(6), k=6)) < 2 for _ in range(10_000))
        self.assertTrue(0 < undefined < 250)
        self.assertEqual(cold["savings_pct"]["undefined_draws"], undefined)
        self.assertIsNotNone(cold["savings_pct"]["estimate"])
        self.assertIsNone(cold["savings_pct"]["ci95"])
        self.assertIsNotNone(cold["efficiency_ratio"]["ci95"])  # a zero numerator is defined
        self.assertIsNotNone(cold["acceptance_difference"]["ci95"])
        returning = report["strata"]["returning"]
        self.assertEqual(returning["arms"]["00"]["efficiency"]["estimate"], 0)
        self.assertIsNone(returning["arms"]["00"]["tokens_per_accepted"])
        self.assertIsNone(returning["arms"]["00"]["tokens_per_all_three"])
        for metric in ("efficiency_ratio", "savings_pct"):
            self.assertEqual(returning["primary"][metric], {"estimate": None, "ci95": None, "undefined_draws": 10000})
        self.assertFalse(report["synthetic_criteria_met"])

    def test_missing_answer_charge_timeout_and_unknown_details(self):
        rows = self.rows.copy()
        rows[0] = replace(rows[0], usage=(rows[0].usage[0], None))
        rows[1] = replace(rows[1], usage=(lab.Usage(62, 8), lab.Usage(8, 2)), wall_seconds=None)
        rows[2] = replace(rows[2], checkpoints=None, later_edit=None)
        rows[7] = replace(rows[7], workspace="timeout")  # even with reported counts
        report = lab.analyze(rows, ledger(rows))
        cold = report["strata"]["cold"]["arms"]
        self.assertEqual(cold["00"]["missing_usage"], 1)
        self.assertIsNone(cold["00"]["tokens"])
        self.assertEqual(cold["00"]["reported_tokens"], 3590)
        self.assertEqual(cold["10"]["tokens"], 2880)
        self.assertIsNone(cold["10"]["fresh"])
        self.assertIsNone(cold["10"]["p95_seconds"])
        self.assertEqual(cold["01"]["unknown_checkpoints"], 1)
        self.assertEqual(cold["01"]["accepted_unknown_later_edit"], 1)
        timeout = report["strata"]["returning"]["arms"]["11"]
        self.assertEqual(timeout["timeouts"], 1)
        self.assertEqual(timeout["accepted"], 35)
        self.assertIsNone(timeout["tokens"])
        for s in report["strata"].values():
            self.assertIsNone(s["primary"]["savings_pct"]["estimate"])
            self.assertIsNone(s["primary"]["efficiency_ratio"]["ci95"])
            self.assertIsNone(s["exploratory"]["interaction"]["efficiency_difference"]["estimate"])
            self.assertIsNotNone(s["primary"]["acceptance_difference"]["ci95"])
            self.assertFalse(s["criteria"]["complete_accounting"])
        self.assertFalse(report["synthetic_criteria_met"])

    def test_reject_incomplete_duplicate_misaligned_or_malformed_rows(self):
        rows = self.rows
        for bad in ([], rows[:-1], rows[24:], rows + rows[:1], rows[:-1] + rows[:1],
                    [{"schema": "openrattle/scripted-context-v2"}] * 288,
                    [replace(r, project="one") for r in rows],
                    [replace(r, project="other") if r.block == 2 else r for r in rows],
                    [replace(r, task="other") if r.stratum == "returning" and r.task == "t01" else r for r in rows]):
            with self.assertRaises(ValueError):
                lab.analyze(bad)
        for field, invalid in (
            ("task", " "), ("project", ""), ("block", 2), ("rep", True), ("rep", 4), ("stratum", "warm"),
            ("stratum", "returning"), ("arm", "10"), ("arm", 0), ("hinted", True), ("retired", True),
            ("workspace", "pass"), ("checks", 1), ("review", "ok"), ("critical", 0), ("later_edit", 1),
            ("checkpoints", ()), ("checkpoints", ((1, True),)), ("usage", ()),
            ("cost_usd", float("nan")), ("energy_wh", -1), ("human_minutes", False), ("wall_seconds", float("inf")),
        ):
            with self.subTest(field=field, invalid=invalid), self.assertRaises(ValueError):
                lab.analyze([replace(rows[0], **{field: invalid}), *rows[1:]])
        for bad_usage in (lab.Usage(-1, 5), lab.Usage(5, True), lab.Usage(5, 2, 6), lab.Usage(5, 2, 1, 3)):
            with self.subTest(bad_usage=bad_usage), self.assertRaisesRegex(ValueError, "invalid request usage"):
                lab.analyze([replace(rows[0], usage=(bad_usage, lab.Usage(8, 2))), *rows[1:]])

    def test_demo_is_synthetic_and_reproducible(self):
        report = lab.analyze(lab.synthetic_rows(), lab.synthetic_ledger())
        self.assertEqual(report["source"], "synthetic-only")
        self.assertEqual((report["attempts"], report["tasks"], report["draws"]), (288, 12, 10000))
        self.assertGreaterEqual(report["projects"], 6)
        for stratum in report["strata"].values():
            self.assertTrue(stratum["criteria"]["complete_accounting"])
        for key in ("nonnegative_acceptance_bound", "no_acceptance_decline", "no_all_three_decline"):
            self.assertFalse(report["strata"]["returning"]["criteria"][key])
        self.assertEqual(json.loads(json.dumps(report, allow_nan=False)), report)
        self.assertEqual(lab.synthetic_rows(), lab.synthetic_rows())
