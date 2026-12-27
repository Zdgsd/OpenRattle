# M2 local execution comparison

## Protocol fixed before the timing run

Compare `ce8ad08c1b477b4ebf1821226efb833e89bfb53e` (before) with `487190b35904337d8acbc8298e464c196559288e` (journal). Use a fresh Python process, project, private state directory and native gate for each observation. Load each revision's own workspace modules and gate. Pin the gate and Bubblewrap binary hashes. No live model, shared chat, external grader, AnTT or Blood in the timed path.

Run these targeted cases once per revision before measuring. They reproduce already known failures, so results are descriptive only.

1. Approve creation of `app.py`, add `lib.py` externally, run tests, then answer.
2. Repeat with another reviewed creation (`more.py`) between the external addition and the test.

Both use the same provider ID in separate batches. Record each final label. The target is zero `CandidateReady` decisions for the two changed snapshots. An external file was never part of the first approved change. Check the actual file set, contents, edit count and one real test result in each attempt. A missing report, setup failure or other unexpected outcome invalidates the comparison.

For timing, create `app.py`, run the one passing test in Bubblewrap and answer, with no external changes. Use a fixed eight-attempt limit and scripted immediate approval of the exact edit and test prompts. Require `CandidateReady`, one applied edit and one discovered passing test in both arms. Use `perf_counter_ns` around `Session.turn` only, including proposal checks, approvals, workspace effects, test execution, final assessment and local saves. Exclude interpreter startup, policy initialization, fixture setup, grading and cleanup.

Run **12 consecutive pairs**, before first on odd pairs, journal first on even pairs. No warm-up, discarded outliers, replacement trials or tuning. Abort on error. Save every duration. Report the median in each arm, the median paired difference in milliseconds and the median of `100 × (journal − before) / before` within pairs. This measures one small local workflow, including all policy and persistence changes between revisions. It supplies no estimate for coding success, user review time, live session latency, tokens, billing or production reliability.

## Observations

Protocol commit `2a1024f`, [runner](../journal_cost.py) at `d156b1d`, [raw results](journal.json). One Linux x86-64 host, kernel `5.15.0-126-generic`, Python 3.10.12. The baseline gate came from the local pre-journal package. Both gates and the Bubblewrap executable matched the digests in the runner. The fresh process for each observation used the staged source and gate from its arm.

| Case | Before | Journal |
|---|---|---|
| External addition before test | `CandidateReady` | `VerificationIncomplete` |
| External addition between edits | `CandidateReady` | `VerificationIncomplete` |
| Unchanged input, one edit and one passing test | 12/12 ready | 12/12 ready |
| Median turn time | 47.15 ms | 84.42 ms |

The journal arm took longer in **12/12 pairs**. The median paired increase was **37.70 ms**, or **80.69%** using the within-pair ratios. The comparison includes the new gate calls, snapshot checks, execution journal and durable state writes together. It cannot separate the cost of any one of them. Both changed-input cases are regression controls selected because the earlier revision missed them. There was no live inference.

To reproduce, build `//:gate` at each named revision using the [M2 build command](../../docs/RESEARCH.md#python-change-evidence). Save the two executables separately. From a checkout containing both commits, with the [trusted Bubblewrap build](../../docs/RESEARCH.md#local-verification-record):

```sh
python3 -B -m benchmark.journal_cost --before "$BEFORE_GATE" --journal "$JOURNAL_GATE" --bwrap "$OPENRATTLE_TEST_BWRAP"
```

Rows in `pairs_ms` are always `[before, journal]`, regardless of execution order. The script refuses different executable digests. A new timing run will vary with host and filesystem load.
