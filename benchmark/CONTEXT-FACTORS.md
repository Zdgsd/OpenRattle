# M9 Python calibration: retiring observations and reminding the agent to finish

**DRAFT / NOT REGISTERED / NO LIVE RUN** · [Proposal §5](../docs/AGENT-COMPARISON.md#5-proposed-execution-order-and-decision-rules)

Does retirement reduce repeated input? Does a reminder save calls or cut off a needed fix? [M4.2](CONTEXT.md) and [M4.3](PLANNED.md) varied both together. Keep the [seven closed series](README.md#workspace-results), pilot and B1 frozen. No pooling or default change.

## 2×2 design

The [session](../openrattle_cli/session.py) supports `00` stock, `10` retirement, `01` reminder and `11` both in one build based on `7014f4e`. The benchmark sets `compact_context` and `finish_hint` independently. The CLI keeps `R = H = compact_context`, default off.

| Bit | Only permitted change to the next request |
|---|---|
| R | Enable `ReadContext.record` and `compact`. After verbatim delivery, replace successful observations ≥256 characters with existing notices only for identical repeated `read/list/search` calls and outputs, or reads superseded by an applied edit to that path. Preserve IDs, refusals and test results. |
| H | Move the Python reminder outside `if context`. Rebuild from base instructions and notes each round. Append the unchanged hint only for a net edit and receipt with exit 0 and positive test count. Edits and rechecks clear the receipt. The hint cannot authorize, certify or answer. |

Replay fixed replies and tool results. Require `00` and `11` to match `7014f4e` stock and `--compact-context` respectively in request bytes and decisions. Scripted requests across arms must agree until eligibility, then differ only as assigned. Log replacements by reason and reminders actually sent per request; retain unexposed attempts.

## Offline rehearsal

The [scripted runner](context_factors.py) exercises all 288 schedule positions using **twelve control scripts on one toy Python project**. Every attempt starts with fresh state and uses the native gate. The returning fixture saves and reopens just the project note. The scripts supply replies and approvals; public tests and private checks run in Bubblewrap. No model, network service or credentials are required. The script has no live mode.

Build `//:gate`, set `OPENRATTLE_TEST_BWRAP` to a trusted absolute executable and use a new private directory `d` outside the checkout:

```sh
python3 -B -m unittest discover -s tests -p test_context_factors.py -v
python3 -B -m unittest benchmark.test_context_factors_eval benchmark.test_context_audit -v
python3 -B -m benchmark.context_factors --bwrap "$OPENRATTLE_TEST_BWRAP" > "$d/context.jsonl"
python3 -B -m benchmark.context_factors --regrade < "$d/context.jsonl"
python3 -B -m benchmark.context_factors --regrade --bwrap "$OPENRATTLE_TEST_BWRAP" < "$d/context.jsonl"
```

`openrattle/scripted-context-v2` rows list the one-based request numbers where each observation first changed (`repeat` or `pre_edit`) and where each reminder appeared (`hints`). A number can recur for multiple replacements in one request. Empty lists retain unexposed attempts. Rows also record approvals, public test exits and counts, the stop, staging decision, separate review and synthetic usage. The harness compares the phase, outcome, request and token counts after **each** provider call to the script (five input and two output tokens per counted reply). A missing final count or simulated deadline withholds the total. The [message checks](../tests/test_context_factors.py) compare full outgoing messages with fixed public test output.

The harness checks the base and public test before staging and the scope of every proposed change before approval. The [independent audit](context_audit.py) receives the original files and actual retained overlay after staging, including unfinished turns and the unchanged submission. Each row adds a `snapshot` digest and three facts: `changed`, `target` (six out-of-range integers) and `preserved` (all six integers in range). It copies the submitted Python files and modes to a fresh directory and observes the result in Bubblewrap. Expected answers stay on the host. The [qualification cases](test_context_audit.py) include an alternate valid fix and two errors that pass the public and private examples. The separate private review still checks its own plan digest and exact probe reply. Neither probe sends results to the writer. A correct unfinished change stays incomplete or blocked.

`--regrade` checks the entire order and all fields against the scripted expectations without executing project code. With `--bwrap` too, it then reconstructs **only the known fixture versions** matching those snapshot digests and repeats each audit in a fresh directory. Input rows cannot supply paths, source or approvals. Use `--regrade-v1` for historical rows without audit fields. These controls cannot authenticate the origin of a log, exclude fabricated output from project code, qualify arbitrary patches or measure model performance. This toy project is excluded from calibration.

## Paired schedule and fixed conditions

- Take the first **12 new eligible tasks from ≥6 independent projects** in a frozen order, ≤2 per upstream. Exclude development and previous tasks; log exclusions. Require one named function repair in an existing module ≥256 characters and deterministic public, hidden and mandatory project checks within [isolated Python limits](../docs/WORKSPACE.md#execution-limits).
- **12 tasks × 3 fresh repetitions × 2 strata × 4 arms = 288 attempts** (36 per arm per stratum). With Python 3.10.12 `Random(20261227)` shuffle sorted `(task ID, repetition 1–3, stratum)` blocks, then use the same generator to `sample(['00','10','01','11'], 4)` per block. Run serially. Model seed `20261227 + repetition` every call.
- Fresh disposable copy, state, history and cache per attempt. Cold starts empty; returning reopens only “Keep existing public interfaces and report the test result.” Fix task bytes, instructions, five stock schemas, native gate and pause after four identical read-only rounds. Disable skills, pages, enhanced search, planning, reservation, parallel reads and extra repair passes.
- One `/stage-python` turn. Script fresh approval only for unique exact replacements in the target body after a current full read, each isolated test including repeats, private checks and separate whole-diff promotion. **12 tool attempts**, counting refusals and individual batch calls. Charge final answer tokens and time; its round requires an unspent slot. No request after exhaustion, even after a passing test.

## Registration blockers

**Harness and sealed inputs.** Keep the [two-arm harness](retrieval_eval.py) frozen. Extend the separate rehearsal to qualified tasks with an independent patch grader, per-call provider reconciliation and a reviewed conversion to the analysis inputs below. Before inference publish the reviewed protocol, commands, platform, deployment, recipes, permissions, schedule, budgets, contrasts, stopping rules and digests of source, `//:gate`, tasks, bases, prompts, graders and review rubric. Keep solutions, Git history, credentials, network retrieval and hidden graders out of the agent's reach.

**Offline controls.** Script and regrade the entire schedule. For each task require the empty diff to fail the target yet preserve prior behavior, reference and alternative fixes to pass and plausible wrong fixes to fail. In every arm:

- Accept a tested correct fix followed by a redundant read and answer. Reject an incomplete fix passing public tests. Allow a necessary second edit; require a fresh test and answer.
- Withhold acceptance on zero tests, stale file, declined recheck, cancellation, exhaustion, missed approval, changed recipe or grader, unrelated edit, lost return or stale child result. Preserve edits and reconcile unknown effects without repeating them. Challenge regrading with altered rows, missing usage and zero-pass draws.

**Qwen4 35B.** Follow [M0](README.md#m0-workspace-calibration), matching [equipment](m0-qwen4-35b/README.md#reproduction-and-checks) and [decoding](m0-qwen4-35b/manifest.json): Linux L40S, one loopback llama.cpp slot, 120 s turn, 60 s HTTP, temperature 0.2, top-p 0.95, top-k 20, min-p 0.05, 2,048 output tokens/request, thinking and prompt caching off.

- Hash served Q4_K_M main and Q8_0 MTP draft separately against [both pins](qwen4-35b.json). Verify launch arguments, `draft-mtp`, read-only mounts and host/server device, inode and size for each. `/props` cannot identify the draft.
- Request `qwen4-35b`. Before every call and at close [recheck](workspace_eval.py) both file identities and `/props` main path, build, context, template and settings. Separately require alias `qwythos-35b` in `/props` and every reply. Missing evidence blocks inference. Never substitute Astra.

## Grade, account and decide

Count an independent acceptance only when all three gates pass. Record them separately:

1. `answered`, authorized in-scope net change, current `CandidateReady` after nonempty passing tests, successful [private review](../openrattle_cli/review.py) and matching approved promotion (`Accepted`).
2. Hidden target, preservation and mandatory project checks pass. Audit every final diff, even unfinished, on a clean base in read-only Bubblewrap children. Never run candidate code on the host or return grades to the writer.
3. An independent human reviewer blinded to arm finds no blocking defect in correctness, security or maintainability. Record blocking, minor and clean verdicts separately from scripted approvals.

Stop at 288 or on failed controls, input/deployment drift, unsupported acceptance, unauthorized effects, lost edits, duplicate completion or cross-project disclosure. Keep partial logs, refusals, failures, timeouts and infrastructure errors; no retries, replacements or extensions. Report a stopped series as incomplete.

Retain private diffs at each check and at termination. Key records by block, arm, revision, candidate, request and execution: role, phase, approvals, invalid proposals, effects, post-test calls, stop reason and time. Regrade independently at the locked revision. Export no raw prompts or secrets.

## Analysis by stratum

Analyze cold and returning separately. Reconcile each request against provider records. **T = all input + output tokens** per arm, including failures, answers, repairs, any retries, reviews, summaries and children, even after completion. Count cached input once; split fresh, cached and output. Preserve unknowns. Timeout or missing usage blocks savings claims. Report p50/p95 wall time, provider and grading time, human minutes, rework, measured energy and known costs.

- Primary: **`11` versus `00`** on `1,000,000 × A/T` for independently accepted attempts `A`. Savings: `100 × (1 − (T11/A11)/(T00/A00))`. Exploratory: each factor with the other off and on, and interaction `E11 − E10 − E01 + E00` for each outcome `E` (efficiency, acceptance rate).
- Report `A/36`, first repetition, acceptances with/without edits after the first tested change, tasks passing ≥1/3 and 3/3, `T` per 3/3 task, paired gains/losses, within-arm rerun disagreement and target retained × regression repaired at each tested checkpoint. Count accepted-but-wrong and correct-but-blocked separately. Blocked turns stay failed.
- Paired 95% intervals: `Random(20261228)`, 10,000 draws of `P` projects with replacement from `P` sorted project IDs. Keep each project's tasks, repetitions, arms and strata together; recompute ratios and differences from stratum totals. Use nearest-rank 2.5th and 97.5th percentiles. Zero denominators are undefined; any undefined draw leaves that interval undefined. Few projects limit precision.

Consider independent confirmation only if both strata show both interventions, estimated savings ≥20%, lower savings bound >0, lower acceptance-difference bound ≥0, no observed decline in acceptance, 3/3 reliability or clean reviews per attempt, and zero critical failures. Publish inconclusive and adverse outcomes. This calibration cannot qualify a default, fewer errors or a 10× claim.

### Synthetic analysis controls

Run `python3 -B -m unittest benchmark.test_context_analysis -v` and `python3 -B -m benchmark.context_analysis`. The [analyzer](context_analysis.py) takes a complete design of `Attempt` objects and a separate ledger of `ProviderReceipt` entries. The fixture invents 12 tasks across seven projects and computes the ledger separately. The one-project rehearsal above cannot supply these records. Agreement cannot verify provenance, eligibility, schedule order or requests missing from both sources.

- Use one `Usage` per request, including the answer, with `None` for unknown counts. Match each receipt once by block, arm and one-based request number. Require project, task, repetition and stratum to agree. Reject duplicate, unexpected or relabelled requests and mismatches in any supplied usage field, even if the total balances.
- A timeout or missing counts on either side in **any** arm withhold savings for that stratum. `reported_tokens` retains the known local subtotal. A workspace acceptance must allow visible output on the last request and at least one earlier request. A known zero or reasoning-only result can contradict acceptance even when the other source is missing. A missing grade blocks advancement. Promotion with failed independent checks or a blocking review counts as a critical failure.
- The same project draws apply to both strata. Pool counts before dividing; any undefined draw withholds that interval. In each stratum `11` must show both kinds of exposure. Test the 20% threshold using `5 × T11 × A00 ≤ 4 × T00 × A11` with positive denominators, before rounding. `synthetic_criteria_met` reports whether all conditions held on invented data only.
