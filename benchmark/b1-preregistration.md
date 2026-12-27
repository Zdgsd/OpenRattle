# B1 Pre-registered Analysis Plan

Written BEFORE the powered benchmark runs, per the frozen plan. Nothing here
may change after the primary run completes; the expansion rule is decided
from the primary numbers alone.

## Data (pilot, 2026-12-23)

30 tasks x 3 reps, arms `controlled` vs `conventional`, model qwythos-35b,
commit 7b60807. Task-level aggregation (pass rate per arm across reps;
discordant = one arm's rate strictly higher):

- b (controlled-only wins) = 8
- c (conventional-only wins) = 3
- ties = 19 of 30
- exact two-sided McNemar p = 0.2266 (not significant)

Pilot effect estimates used for the power calculation:
- pi_b = P(controlled wins | discordant) = 8/11 = 0.727
- pi_d = P(task discordant) = 11/30 = 0.367

## Unit of analysis and test

- Task-level outcome: each arm's majority pass across 5 reps (3+ of 5).
  Ties (both arms 2/5, 1/5, or equal outcomes) are excluded from McNemar,
  as is standard for paired binary data.
- Test: exact two-sided McNemar, alpha = 0.05. No interim looks, no
  stopping rule, one confirmatory decision.
- Reported regardless of p: the odds ratio of discordant pairs with a
  95% Wilson interval, and the pass-rate difference with its interval.

## Power (simulation, seed 42, 20 000 sims per cell)

| N tasks | power at pi_b = 0.727 | power at pi_b = 0.65 (conservative) |
|---|---|---|
| 30 | 0.22 | 0.10 |
| 50 | 0.42 | 0.19 |
| 80 | 0.64 | 0.30 |
| 100 | 0.76 | — |
| 110 | 0.80 | — |
| 150 | 0.92 | — |

The frozen 30x5 primary run is therefore MODESTLY powered: a null result at
N = 30 is not evidence of no effect, and the plan says so up front.

## Primary run (frozen)

- 30 tasks x 5 reps x 2 arms = 300 runs, same task families as the pilot
  (axiom-bypass, budget, denied, false-reject, impl, mal, reg, spec, stale).
- Primary analysis: exact McNemar + effect sizes, as above.

## Pre-registered expansion rule

Decided ONLY after all 300 primary runs complete, from the primary discordance:

- If pi_b >= 0.70 (effect replicates at pilot strength): expand to
  110 tasks (80 new tasks, family-stratified across the nine families) for
  the confirmatory run, targeting 80% power.
- If pi_b < 0.70: stop. Report the shrunk effect with intervals; the claim
  becomes "directionally favourable, underpowered", and the task set is
  revised (see ceiling note below) before any further run.

## Secondary outcomes (descriptive, not confirmatory)

- Tokens per task: paired Wilcoxon signed-rank, controlled vs conventional.
- Elapsed seconds per task: paired comparison, reported with the trace.
- Family-level pass rates: reported descriptively only. No family-level
  significance claims (nine families, one test each, no correction budget).

## Known limitations, stated up front

- Ceiling tasks: 13 of 30 pilot tasks pass 3/3 in both arms (ceiling) and
  4 pass 0/3 (floor); 17 of 30 are non-informative for the test. The 63%
  tie rate is the binding constraint on power, more than the sample size.
- Selection: the task set exercises the controlled arm's gates by design.
  The comparison is about gate interaction, not general usefulness; the
  conventional arm is not "typical usage" and the report must not imply it
  is.
- pi_b itself is estimated from 11 discordant pairs (95% CI roughly
  0.41-0.93), so the power curve is a best case; the conservative column
  shows the downside.
