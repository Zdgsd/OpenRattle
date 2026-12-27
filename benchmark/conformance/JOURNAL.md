# M2 local execution comparison

## Protocol fixed before the timing run

Compare `ce8ad08c1b477b4ebf1821226efb833e89bfb53e` (before) with `487190b35904337d8acbc8298e464c196559288e` (journal). Use a fresh Python process, project, private state directory and native gate for each observation. Load each revision's own workspace modules and gate. Pin the gate and Bubblewrap binary hashes. No live model, shared chat, external grader, AnTT or Blood in the timed path.

Run these targeted cases once per revision before measuring. They reproduce already known failures, so results are descriptive only.

1. Approve creation of `app.py`, add `lib.py` externally, run tests, then answer.
2. Repeat with another reviewed creation (`more.py`) between the external addition and the test.

Both use the same provider ID in separate batches. Record each final label. The target is zero `CandidateReady` decisions for the two changed snapshots. An external file was never part of the first approved change. Check the actual file set, contents, edit count and one real test result in each attempt. A missing report, setup failure or other unexpected outcome invalidates the comparison.

For timing, create `app.py`, run the one passing test in Bubblewrap and answer, with no external changes. Use a fixed eight-attempt limit and scripted immediate approval of the exact edit and test prompts. Require `CandidateReady`, one applied edit and one discovered passing test in both arms. Use `perf_counter_ns` around `Session.turn` only, including proposal checks, approvals, workspace effects, test execution, final assessment and local saves. Exclude interpreter startup, policy initialization, fixture setup, grading and cleanup.

Run **12 consecutive pairs**, before first on odd pairs, journal first on even pairs. No warm-up, discarded outliers, replacement trials or tuning. Abort on error. Save every duration. Report the median in each arm, the median paired difference in milliseconds and the median of `100 × (journal − before) / before` within pairs. This measures one small local workflow, including all policy and persistence changes between revisions. It supplies no estimate for coding success, user review time, live session latency, tokens, billing or production reliability.
