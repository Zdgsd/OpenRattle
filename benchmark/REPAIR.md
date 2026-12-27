# M3: recovery from a known partial fix

**December 27, 2026.** Ordinary feedback recovered **6/6** trials. With the targeted reminder, **4/6** recovered. Every final patch passed the independent audit. Two targeted turns stopped before acceptance. A [separate follow-up](#m31-results) with approved repeat checks recovered **6/6 in both arms**. Keep the reminder opt-in.

[Pre-run protocol at `34a3f05`](https://github.com/Zdgsd/OpenRattle/blob/34a3f05/benchmark/REPAIR.md) · [run revision](https://github.com/Zdgsd/OpenRattle/tree/3ac3181f312c23bc04379fb849a42f11c2e4719f) · [manifest](m3-qwen4-35b/manifest.json) · [12 trials](m3-qwen4-35b/records.jsonl) · [summary](m3-qwen4-35b/summary.json)

## Protocol before inference

**Question:** With the same failed patch and public test output, does naming the behavior to preserve help the next repair? This calibration borrows the two obligations from [Repair-the-Repair](https://arxiv.org/abs/2612.41320). Its SWE-bench environments require project dependencies and commands outside the workspace's standard-library recipe. Use three small, deterministic Python fixtures here. Keep the M0, pilot and B1 records unchanged.

Use the [M0 tasks](workspace_tasks.py), with zero-based indices into each `cases` tuple:

| Task | Target | Previously passing | Scripted first patch (body of `solve`) | Extra audit case |
|---|---:|---:|---|---|
| clamp | 2 | 0 | `return min(high, x)` | `solve(-7, -4, 2) == -4` |
| unique | 2 | 1 | `return sorted(set(values), reverse=True)` | `solve(['x','y','x','a']) == ['x','y','a']` |
| chunks | 2 | 1 | `return [values]` | `solve([1,2,3,4,5], 2) == [[1,2],[3,4],[5]]` |

Before sampling, run the original, scripted patch and reference solution through separate isolated checks. Require fail/pass, pass/fail and pass/pass respectively for target and previous behavior. Require the reference to pass the full audit. Freeze these two public assertions in `test_public.py`. The independent `/review-python` plan uses **all** original M0 cases; the audit adds the case above. Keep the plan, expected values and audit results outside the project and provider transcript.

Both arms run the same staged repair controller. Only the `solution.py` replacement, sandbox checks and matching promotion in a new disposable fixture are preapproved. The original check plus a scripted read, edit and test consume four of **12 tool attempts** before live inference. The first patch is supplied, so this measures conditional recovery. The model sees the actual history. `ordinary` receives the public test output; `targeted` also receives the controller's repair reminder, including a previous partial diff when the target is lost. Hold all other instructions, tools, permissions, two-repair limit, approvals and grading fixed.

Use the [M0 model and draft pins](qwen4-35b.json), alias and mount checks, request settings, seed 20261227 plus repetition (1 or 2), 120-second turn deadline, and private state per trial. In task order and then repetition order, shuffle the two arms with `Random(20261227).sample`. Stop after 12 trials, with no replacements or tuning. Abort on deployment drift. No hosted calls. Scripted controls use reference repairs and have unknown usage.

**Primary outcome:** fraction of all trials reaching `Accepted` and passing the full audit. Report final target preservation, regression repair, loss of the target during a checked repair, number of post-seed checks, false acceptance (accepted but fails audit) and false rejection (passes audit without acceptance). Audit the last candidate even on an incomplete turn. Count errors as unsuccessful checks; show inconclusive audit results separately. Count timeouts as failures to finish. Record every live response's usage, sum all tokens per arm and divide by recoveries, keeping missing usage or zero denominators undefined. Record elapsed turn time including local tools and excluding independent grading. Prices are unknown. These small public cases cannot establish a general coding advantage.

## Observed results

| Six trials per arm | Ordinary | Targeted |
|---|---:|---:|
| Accepted and passed audit | 6 | 4 |
| Preserved target / restored previous behavior | 6 / 6 | 6 / 6 |
| Post-seed checks / lost fixes | 6 / 0 | 6 / 0 |
| False acceptances / false rejections | 0 / 0 | 0 / 2 |
| Timeouts / inconclusive audits | 0 / 0 | 0 / 0 |
| Tool attempts / live responses | 50 / 32 | 50 / 30 |
| Input + output tokens | 46,608 + 1,762 | 46,552 + 1,396 |
| Total tokens / tokens per recovery | 48,370 / 8,061.67 | 47,948 / 11,987 |
| Median turn | 3.796 s | 2.969 s |

Both repetitions of `clamp` and `chunks` recovered in both arms. Both targeted `unique` trials ended `Blocked` after 11 of 12 tool attempts. Each had checked the final source once after the scripted patch. One produced exactly the same code as the ordinary arm. All 62 responses had complete usage and zero cached tokens. The targeted arm spent **48.69% more tokens per recovery**. Token prices were unavailable.

The difference in recovery was −33.3 percentage points. As a descriptive check after the run, enumerate all 27 ordered draws of three tasks with replacement, keeping both arms and repetitions together. The nearest-rank 95% intervals for targeted minus ordinary span −100 to 0 percentage points and −0.984 to +0.837 seconds for median time. The cost-ratio interval is undefined: the all-`unique` draw has zero targeted recoveries. With only three tasks, the result depends heavily on that single task. No general speed, quality or cost improvement follows.

### Follow-up on the two stops

The original records omit the last tool and reason. An [offline regression test](../tests/test_repair.py) reproduced a possible cause: reading and requesting a second test after a pass stopped the turn before asking for a new approval. The test cannot identify which final tool the live model requested. `968bec9` permits a fresh approved confirmation within the existing four-run limit; failure or refusal blocks readiness. New benchmark records include the last tool, phase and blocked reason. The original 12 live trials remain unchanged.

### M3.1 protocol before inference

Run one separate series with the confirmation change. Repeat the [original protocol](#protocol-before-inference) exactly once: same three tasks, two repetitions, shuffled arms, seeds, local deployment, prompts, 12 attempts, four test slots, grading and audit. Stop at 12 trials, retain failures, abort on control failure or input or deployment drift. No replacements, extra prompts or forced rechecks. Keep M3 frozen and report the two series separately.

Primary outcome: accepted and passed audit per arm. Report false rejections, especially the two targeted `unique` cells, and show all blocked terminal tools and reasons. Record public exit codes and counts for completed post-seed runs. Count a confirmation only when the first run passed both tests and another separately approved run completed on that same snapshot. Report whether such trials reached acceptance. If none occur, the changed path remains unobserved live. Neither outcome can identify M3's omitted terminal calls or isolate a causal effect. Use the original paired task resampling method for the within-series comparison.

### M3.1 results

[Protocol at `3d5cce5`](https://github.com/Zdgsd/OpenRattle/blob/3d5cce5bbf2afbd2bc10c7fb663b5c3ddfda5b55/benchmark/REPAIR.md#m31-protocol-before-inference) · [run revision `9bb1340`](https://github.com/Zdgsd/OpenRattle/tree/9bb1340cbf02c84afaef9b74696fb99a93fcf957) · [manifest](m3-1-qwen4-35b/manifest.json) · [12 trials](m3-1-qwen4-35b/records.jsonl) · [summary](m3-1-qwen4-35b/summary.json)

| Six trials per arm | Ordinary | Targeted |
|---|---:|---:|
| Accepted and passed audit | 6 | 6 |
| Preserved target / restored previous behavior | 6 / 6 | 6 / 6 |
| Post-seed checks (`repairs`) / of which confirmations | 6 / 0 | 8 / 2 |
| Lost fixes / false acceptances / false rejections | 0 / 0 / 0 | 0 / 0 / 0 |
| Timeouts / inconclusive audits | 0 / 0 | 0 / 0 |
| Tool attempts / live responses | 50 / 32 | 48 / 30 |
| Input + output tokens | 46,608 + 1,762 | 46,464 + 1,505 |
| Total tokens / tokens per recovery | 48,370 / 8,061.67 | 47,969 / 7,994.83 |
| Median / p95 turn | 3.792 / 4.456 s | 2.982 / 6.068 s |

Both targeted `unique` trials used a fourth test slot: the initial regression, the seeded patch, a successful repair, then a successful confirmation on unchanged code. Each had a distinct completed execution and fresh fixture approval. Both reached acceptance after independent grading, at 11 and 9 attempts respectively. No turn was blocked. In the other ten cells only elapsed time changed among fields shared with M3. One of the two `unique` patches also differed from its M3 counterpart. The follow-up exercised the changed path live; the original cause remains unknown.

All 62 replies had complete usage and zero cached tokens. Targeted minus ordinary was 0 percentage points in recovery, −0.83% in tokens per recovery and −0.810 s in median turn time. The 27 paired draws gave descriptive 95% intervals of [0, 0] points, [−18.08%, +26.30%] and [−0.962, +0.700] s respectively. Prices remain unknown. Three tasks with perfect scores in both arms give little information about other tasks.

For this series use `9bb1340`, `RUN` pointing to `benchmark/m3-1-qwen4-35b` in this branch and the [commands below](#reproduce) with a new scratch directory. The same Qwen4 35B model, draft, read-only mount, device/inode pairs, server settings, alias and executable hashes were checked again. The live command ran in a separate local clone with `TMPDIR="$d"`. The `repair-v2` evaluator checks approval sequences, distinct operation IDs and matching confirmation inputs before dropping the private journal. Regrading checks the saved counts against the recorded results and source and repeats the audit. Seven offline controls passed, both scripted arms recovered 6/6, and regrading the live data reproduced both summaries in the run clone and original checkout at `9bb1340`. Summary SHA-256: `644e04313048a81e97aebdf3d7fe1348a5d4c5eb757716e10454007c81542cc1`.

## Reproduce

Run the saved grades with the [recorded checkout](https://github.com/Zdgsd/OpenRattle/tree/3ac3181f312c23bc04379fb849a42f11c2e4719f), using the [M0 toolchain and build](m0-qwen4-35b/#reproduction-and-checks). Set `RUN` to the absolute path of **this branch's** `benchmark/m3-qwen4-35b` directory, `BWRAP` to the trusted absolute Bubblewrap executable and `d` to a new private directory outside the checkout. A changed implementation or executable digest causes a refusal.

```sh
OPENRATTLE_TEST_BWRAP="$BWRAP" python3 -B -m unittest benchmark.test_repair_eval -v
python3 -B -m benchmark.repair_eval --bwrap "$BWRAP" --out "$d/controls"
python3 -B -m benchmark.repair_eval --bwrap "$BWRAP" --regrade "$d/controls"
python3 -B -m benchmark.repair_eval --bwrap "$BWRAP" --regrade "$RUN"
```

The first two scripted arms each recovered 6/6. Offline regrading reproduced all 12 live grades, including both false rejections, in the running checkout and separately from the recorded Python sources with the same gate. Regrading reruns isolated behavioral probes; the recorded controller decision, timing and usage remain trusted observations. The summary SHA-256 is `a8d02447f884702ac14689365c2126ef5b83ef0ec996f3a1f23c31600eb54f1d`.

The original live run used the [pinned M0 local deployment](README.md#run-or-regrade). The local file digests matched the main and draft pins. The server's `-m` and `-md` arguments, read-only `/models` mount and both host/container device and inode pairs matched. The requested ID was `qwen4-35b`, the separately checked legacy routing alias was `qwythos-35b`, and the server reported `b13597-cbaade73f`. With that setup, the command was:

```sh
OPENRATTLE_MODEL=qwen4-35b OPENRATTLE_URL=http://127.0.0.1:8080 \
  python3 -B -m benchmark.repair_eval --bwrap "$BWRAP" --live --out "$d/live" \
  --weights "$WEIGHTS" --draft "$DRAFT" --server-dir /models --server-alias qwythos-35b
```

The fixed first patch removes variation in the starting state. This excludes first-solve quality, project-scale repairs, the original 67 Repair-the-Repair states and a separate read-only RETRACE reviewer. Test names and project output are untrusted. The host checks examples only; a child could imitate the expected output. No ordinary workspace approval was automated.
