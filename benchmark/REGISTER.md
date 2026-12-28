# Coding efficiency and task performance register

**OR-CE-1 · v1 · 28 December 2026 · local planning record**

[Full plan and estimates](../plans/coding-efficiency.md) · [Work board](../plans/openrattle-2.0.md) · [Closed series](README.md#workspace-results) · [M9 protocol draft](CONTEXT-FACTORS.md) · [Decision rules](../docs/DEVELOPMENT-PLAN.md#m9--measure-efficiency-and-reliability)

This register records the engineering plan, hypotheses, existing evidence and decisions still required. **Live M9 is blocked. No live study has been preregistered.** No new inference, change of defaults, deployment, publication or release follows from an entry here. The existing [factorial draft](CONTEXT-FACTORS.md) controls the first proposed experiment. If the two documents diverge, resolve the difference in a reviewed version before running anything live.

## Study ledger

| ID | Status | Population and comparison | Decision permitted |
|---|---|---|---|
| R0 | Recomputed, retrospective | Seven frozen workspace series, 138 attempts. Separately, 1,170 scored public attempts for two other clients. | Diagnose costs and failures. No new effect estimate across studies. |
| R1 | Reproduced, offline | 288 scripted positions on one toy project; independent clean-copy audit. Separate synthetic accounting fixtures. | Qualify specific controls. No measure of task success or live savings. |
| C1 | Blocked | Retire old observations × prompt to finish. 12 new tasks × 3 repetitions × 2 starting states × 4 arms = **288 attempts**. | Consider independent confirmation of the combined change. |
| D2–D10 | Proposed, unregistered | Separate development comparisons in the order below. | Nominate one frozen candidate per qualified workflow. |
| P1 | Blocked on recipes, common authority and deployment | 15 multilingual issues plus five interactive tasks in two forms, three repetitions, two clients = **150 sessions**. | Estimate feasibility, disagreement and resource requirements. |
| Q1 | Blocked on matched internal development data and independent design | Target ≥500 fresh tasks, ≥30 unseen repositories. Size each primary comparison before drawing tasks. | Confirm or reject a specific internal efficiency or quality claim. Cross-client and release qualification are separate. |

Use immutable IDs for actual studies. For each, record `proposed → locked → running → closed` or `stopped` with dated evidence and responsible reviewer. A missing prerequisite means `blocked`. Preserve the original record, failures and any abandoned variants; append a dated amendment with reason, affected IDs and replacement. After examining outcomes, any change to eligibility, grading, budgets, analysis or the primary contrast needs a new ID and fresh data. Never relabel development samples as confirmation.

## C1 design

**Question.** With identical tools and review rules, does shortening superseded observations and reminding the agent to finish improve independently accepted changes per million tokens? Could either change hide an unmet requirement? The [forecast](../plans/coding-efficiency.md#forecast-and-sensitivity) is a sensitivity calculation. It supplies neither expected grades nor an exception to the decision rule.

| Arm | Retire observations | Finish reminder |
|---|---|---|
| `00` | Off | Off |
| `10` | On | Off |
| `01` | Off | On |
| `11` | On | On |

- **Reference:** stock `7014f4edddb9016aaa72b92d000410ad71103fa3` for covered workflows. Run the four arms in the same reviewed build; show `00`/`11` match the frozen stock/compact request bytes and decisions on controls. Resolve differences before attribution. Record Wave 7 separately as the source of the offline controls.
- **Variation:** [ReadContext](../openrattle_cli/session.py#L51-L79) replaces a successful observation of ≥256 characters only after verbatim delivery, on an identical repeated observation or a superseding edit to the read path. The [reminder](../openrattle_cli/session.py#L462-L472) requires a net edit and a positive test count with exit 0. Recheck evidence separately at decision time. Preserve the full-read rule, refusals, budget, verification inputs and private approval boundaries. Keep unexposed runs in the assigned arm.
- **Sample:** first 12 eligible single-function Python tasks in a sealed order from ≥6 projects, ≤2 per project. Existing module ≥256 characters. Exclude historical, toy and development tasks. Freeze the screening order and log every exclusion before inference. Use the existing [isolated recipe limits](../docs/WORKSPACE.md#execution-limits).
- **Eligibility:** require a visible top-level check module and public function supported by [the private review format](../openrattle_cli/review.py#L14-L38), 1–64 cases, positional arguments and supported values (`null`, booleans, integers, strings and bounded lists). A dotted module such as `pkg.core` fails the format. Verify the [exact objective and changed paths](../openrattle_cli/review.py#L107-L123). Before sealing, script both a reference and an alternative valid implementation through staging, public tests, answer, private grade, promotion and clean-copy audit. Both must pass. The broken original must fail the target and pass preservation checks. Reject no-op, partial, unrelated, stale, regressing and grader-altering patches. Exclude ungradable tasks before selection; if the quota cannot be met, stay blocked.
- **Pairing:** fresh private project, state, cache and history per attempt. Cold starts empty. Returning reopens only the [specified preference](CONTEXT-FACTORS.md#paired-schedule-and-fixed-conditions). For Python 3.10.12, [schedule](context_factors.py#L30-L36) sorts IDs, forms `(task, repetition, stratum)` blocks, shuffles with `Random(20261227)` and samples all four arms within each block. Seed every request `20261227 + repetition`, repetitions 1–3. Freeze the actual `72`-block order and digest. Run serially, no replacements.
- **Limits:** one `/stage-python` turn, five stock schemas, 12 charged tool attempts including refusals and individual batch calls, at most 120 seconds per turn and 60 seconds per HTTP call. Leave capacity for the final answer. No new model request after exhaustion. Four identical read-only rounds pause. No extra skills, pages, planning, search modes, parallel reads, reservation, repair passes or background calls. The full turn allowance is 9.6 hours for 288 positions; setup, cleanup and grading are additional. At an illustrative mean of 20,000 tokens/attempt the schedule uses 5.76M tokens. This is a budgeting example; it grants no spend.
- **Model lock:** follow [M0](README.md#m0-workspace-calibration) and its [manifest](m0-qwen4-35b/manifest.json). Linux L40S, one local llama.cpp slot, `b13597-cbaade73f`, context 131072, temperature 0.2, top-p 0.95, top-k 20, min-p 0.05, 2,048 output tokens/request, thinking and prompt caching off. Pin `qwen4-35b` on every request. Verify the served Q4_K_M main and Q8_0 MTP draft **separately** against [both hashes](qwen4-35b.json), actual launcher, `draft-mtp`, read-only mounts, device, inode and size. Before each call and at close verify file identities, main path, template, server settings and build. Check `qwythos-35b` in `/props` and every response separately. No fallback or Astra substitution.

### Acceptance and accounting

1. **Workflow:** record the final answer, in-scope net edit, current nonempty passing test receipt, `CandidateReady`, separate private grade, separate whole-diff approval and matching `Accepted` promotion in the disposable project. Script only the exact approvals permitted by the protocol. A stopped or incomplete workflow earns zero accepted changes even if its saved patch works.
2. **Independent checks:** reconstruct each submitted diff on a clean base, including unfinished candidates, and run hidden target, preservation and mandatory checks outside the writer's control. Keep expected answers, future history and hidden grader out of the working copy. No feedback from the final audit to the writer. Grade the actual bytes and modes. An absent result remains unknown.
3. **Blinded quality:** an independent human, blind to arm, records clean, minor or blocking with a reason against a frozen correctness, security and maintainability rubric. Record unresolved cases and blinded adjudication. An acceptance requires all three stages and no blocker. Count passing-but-blocked separately from promoted-but-wrong. A blocking review or failed independent check on a promotion is critical.
4. **Receipts:** for each `(study, project, task, rep, stratum, block, arm, request)` reconcile one independently metered provider record with one local observation. Include execution ID, role, phase, outcome, wall and provider time, token categories, candidate/check digests and which changes actually reached the next prompt. Reject duplicates, shifted identities, offsetting mismatches and unaccounted calls. Check the schedule for missing attempts and a separately retained transport record for requests omitted from both ledgers. Only export redacted identifiers and aggregates. Current [phase totals](../openrattle_cli/usage.py) and the [synthetic analyzer](context_analysis.py) cannot attest to real provider usage.

### Primary decision

Within each stratum let `N` = scheduled attempts per arm (36), `A` = independently accepted attempts and `T` = summed input plus output for the entire arm. Charge failures, retries, final answers and any reviewer, child, summary or background requests. Cached input and reasoning are subsets counted once. Separate fresh input, cached input, cache writes, output and reasoning where available. Report actual price, energy and human effort only when observed. A timeout or missing token counts on either ledger in **any arm** withhold stratum savings. Unknown billing never becomes zero cost.

| Quantity | Definition |
|---|---|
| Raw consumption | `T/N`, with all failures included |
| Acceptance | `A/N`; separately report repetition 1, ≥1/3 and 3/3 by task, and acceptance without a later edit |
| Primary efficiency | `1,000,000 × A/T`; compare `11` to `00` separately cold and returning |
| Saving per acceptance | `100 × (1 − (T11/A11)/(T00/A00))`; undefined for zero acceptances in either arm |
| Quality and time | Paired gains/losses, target retained × regression repaired at each check, clean reviews per attempt, rerun disagreements, p50/p95 elapsed, provider and grading times, approvals and rework |

**Task performance diagnostics:** grade the first tested change and the final submitted tree per attempt against the same independent tests, without disclosing results during the turn. For each endpoint report passes divided by all scheduled attempts; list absent candidates and inconclusive grades separately. Count correct trees that failed to finish. Within a stratum, one net gain moves acceptance by 1/36 = 2.78 points; a single task moves first-repetition or 3/3 success by 1/12 = 8.33 points. C1 cannot resolve a two-point improvement precisely.

Follow the [analysis contract](CONTEXT-FACTORS.md#analysis-by-stratum): use 10,000 paired replacement draws of projects from sorted IDs with `Random(20261228)`, keeping all arms, tasks, repetitions and strata together. Pool sampled counts before division. Nearest ranks 250 and 9,750 give the 95% interval; any undefined draw withholds that interval. Publish individual factor contrasts and the interaction as exploratory. Report equal-project estimates alongside the main pooled estimates without changing the primary decision.

**Advance to consideration for confirmation only if both strata pass:** complete accounting and grades in all arms; both interventions observed in `11`; savings ≥20% before rounding (`5 × T11 × A00 ≤ 4 × T00 × A11`, positive denominators); lower savings bound >0; lower acceptance-difference bound ≥0; no observed decline in acceptance, 3/3 reliability or clean reviews per attempt; zero critical failures in every arm. The six-project minimum offers limited precision. Do not change defaults on calibration.

**Stop** at 288, on failed controls, input or deployment drift, unauthorized effects, unsupported acceptance, duplicate logical completion, lost edits or cross-project disclosure. Keep partial records and withhold advancement. No extensions, hidden retries or changes based on interim scores.

### Registration blockers

Every unchecked item below blocks a live start. Keep sealed contents private. The final registration needs a timestamp, immutable reference and evidence digest for each item; this checklist alone cannot supply those.

- [ ] Independent task custodian: eligibility list, exclusions, repository splits, license review, sealed tasks, bases, grader and alternate-patch digests.
- [ ] Evaluation owner: qualified isolated recipes, real diff grader, independent request meter and conversion to analysis rows. Rehearse all positions on eligible tasks and independently regrade, including wrong and interrupted cases.
- [ ] Review owner: named independent grader and blinded reviewers, rubric, masking procedure, disagreement resolution and reproduction commitments.
- [ ] Build owner: locked source, compiler and gate, templates, schemas, approval scopes, controls, schedule, tools, sandbox, platform, server and both weight identities. Supply exact run and analysis commands. No live command exists in the scripted runner.
- [ ] Study owner: approve hard resource limits, stop rules, retention and cost, freeze primary outcomes and analysis, publish the redacted preregistration **before** outputs and obtain explicit authorization for that run. Verify deployment again at execution.

## Follow-up experiments

These comparisons require their own approved protocols. Use disjoint development tasks, one changed factor per comparison, the same budgets within each pair and a clean rerun of the selected candidate. Keep the previous qualified baseline as a control. Limit each question to the listed alternatives; record rejected variants and stop on a safety failure. The [engineering steps](../plans/coding-efficiency.md#build-order) can proceed offline while C1 is blocked.

| ID | Change to test | Diagnostic and reason to reject |
|---|---|---|
| D2 | Under a separately qualified cache-enabled deployment compare stable append-only prompts with retiring old output. Keep mandatory instructions fixed. | Record fresh prefill, cache hits, actual time, total tokens and rereads. Reject lost requirements or hidden warming costs. Keep C1 unchanged. |
| D3 | Plain search vs symbol-enriched results; add source-linked diagnostics in another contrast. | Count wrong-file reads, first useful edit, stale citations and fixes per token. Reject false locations or lost edit freshness. |
| D4 | Fixed catalog vs relevant schema and skill discovery on demand. | Measure the first two requests, schemas and lookup calls. Reject a missing required tool, omitted instruction or extra authority. |
| D5 | Unique exact edits vs scoped patch proposals with deterministic preflight. | Compare failed applications, complete diffs, preserved bytes/modes, additional rounds and conflicts. Reject unapproved or partial changes. |
| D6 | Compare the current [repair feedback](../openrattle_cli/repair.py#L45-L85) with the same feedback plus a bounded file and line for each public failure. Keep partial checkpointing, the two-repair cap and the post-pass edit refusal in both arms. | Compare gained fixes and lost fixes at every checkpoint. Reject weakened tests, discarded work or stale receipts. |
| D7 | Self-check vs fresh read-only review of the same candidate under one shared allowance. | Count new verified findings, fixes gained/lost and all child work. Block a child write, stale result or approval. |
| D8 | In ordinary staging, compare the existing reminder with a concise report of outstanding requirements, current evidence and remaining capacity. | Count post-pass tools, omitted necessary second edits, false readiness and unfinished correct changes. No automatic success. |
| D9 | Empty context vs bounded repository facts with source revision and expiry. | Measure repeated discovery and invalidation after branch or file changes. No facts cross projects or confer a permit. |
| D10 | First compare concatenated vs split requirements without interruption. Then hold disclosure fixed and compare uninterrupted vs interrupted execution at a specified write boundary. | Preserve earlier requirements, reconcile uncertain outcomes without repeating effects and recheck new evidence after restart. |

**P1: matched client pilot.** Follow the [proposed task sources](../docs/AGENT-COMPARISON.md#new-benchmark-ladder): three issues each for Python, TypeScript/JavaScript, Go, Rust and Java, plus five independent interactive tasks presented both split and concatenated. Pair fresh trials, randomize client order, keep both forms together in analysis and use one total budget across turns. Freeze client builds, Qwen4 pins for **every** request, identical issue text, base files, enabled capabilities, command recipes, human intervention policy, network, hardware and enforceable token, tool and time limits. Use a common external grader and comparable approval policy. Report shared functional outcomes separately from client-specific acceptance. If tools, permissions, accounting or model identity cannot be matched, label the comparison unavailable. [Claude Code does not support non-Claude gateway routing](https://code.claude.com/docs/en/llm-gateway); its documentary and historical results stay separate.

**Q1: internal confirmation.** Freeze one OpenRattle candidate against its qualified OpenRattle baseline. Obtain paired development observations for that exact comparison and workflow, including discordance, joint token and acceptance variation, repeated outcomes and repository clustering. Use these to simulate the sample needed to meet the joint decision rule before selecting fresh sealed tasks. Keep development repositories out of confirmation. P1 can size a future cross-client comparison only. If P1 is unavailable, Q1 may proceed under its own approved lock; it cannot support a claim against OpenCode.

Plan three repetitions per task and independent reproduction with blinded grading. Keep public, sealed, interrupted and sequential tasks separate. For scale only, with 20% discordant independent paired binary outcomes, a normal approximation `ceil((1.96 + 0.84)² × (0.20 − d²) / d²)` for a rate difference `d` gives 620 pairs for +5 points and 3,913 for +2 points at 80% power and two-sided 5%. This approximation ignores clustering and the joint efficiency/quality decision. Five hundred tasks may be insufficient. A smaller trial may remain inconclusive.

Require the [M9 quality gates](../docs/DEVELOPMENT-PLAN.md#m9--measure-efficiency-and-reliability) and independent confirmation before proposing a new default. A claim of fewer regressions requires a positive paired lower bound on the reduction in a predefined regression rate. A 10× claim requires a lower 95% efficiency-ratio bound ≥10 under the same safeguards. No workflow qualifies a different client or release platform.

## Offline evidence

**Snapshot:** branch `research/first-divergence` at `e677825a7ecd1dc4d4700fbbce8f546bf9858489` plus the [Wave 7 changes](../plans/openrattle-2.0.md#wave-7--local-changes-on-e677825). The six source/test paths still hashed to `d0a65d10162496fce8f631ed39e8b319affa2773ef03ce99a788e8c7540a1481`. This locates the controls; an eventual live study needs its own immutable revision.

| SHA-256 input or output | Observed digest |
|---|---|
| [C1 protocol draft](CONTEXT-FACTORS.md) | `064274bd43e7ad5717ef5a94b147e996eb6943d96b19bb8edd6fada5a7f11add` |
| [Scripted runner](context_factors.py) | `4a0701ec0b837cde4aa7345277866bb3b7b1cfb55273d02f8ddf81cae636c1c1` |
| [Synthetic analysis](context_analysis.py) | `58cb2fabfd2437acaf5bbbfea3875254a2423fed91a2fe95a2096dbc4f3edb28` |
| `bazel-bin/gate` | `f27dc962632c464c19895837cae8b8d7fed92c1e26f1c23eddb4bae4402644c8` |
| Trusted Bubblewrap | `bf6cf3d4456665f5d80c14eb79a76e0ce87b39a0883e614a161658b4ec33492c` |
| R1 scripted JSONL, 288 lines | `d116d733e118d321f21ee549d402e95bd50e385426b9ff8e1209dc8f23b3a47f` |

**R0 reproduction.** Run the [existing archive calculation](../docs/AGENT-COMPARISON.md#6-reproduction-and-search-notes) for the public cross-check and all nine local record/manifest digest pairs. For the additional public columns, use the same filters and scored rows. Divide `sum(int(r['calls']))` and `sum(int(r['tokens']) - int(r['cached_tokens']))` by attempts and passes respectively within each client and suite. For the pass-rate intervals, sort task IDs per suite, take each task's Claude Code pass count minus OpenCode's divided by three, reset `Random(20261227)` per suite and take 10,000 replacement samples of the original task count. Use the same nearest ranks as above.

Run this additional check from the repository root. It reads local records only, executes no candidate code and reproduces the forecast arithmetic in [the plan](../plans/coding-efficiency.md#forecast-and-sensitivity).

```sh
python3 -IB - <<'PY'
import hashlib, json, subprocess
from collections import Counter
from pathlib import Path

root = Path('benchmark')
files = sorted(root.glob('m*-qwen4-35b/**/records.jsonl'))
digest = hashlib.sha256()
count = 0
for path in sorted(f.with_name(name) for f in files for name in ('manifest.json', 'records.jsonl', 'summary.json')):
    data = path.read_bytes()
    assert data == subprocess.check_output(['git', 'show', '7014f4e:' + str(path)])
    digest.update(bytes(path) + b'\0' + hashlib.sha256(data).digest())
    if path.suffix == '.jsonl':
        for line in data.splitlines():
            row = json.loads(line)
            assert sum(u['input'] + u['output'] for u in row['usage']) == row['tokens']
            count += 1
assert (len(files), count) == (9, 138)
assert digest.hexdigest() == 'fcde4c76cbdd2f51381f199a1d6efb515c4608babe78c528f42290e401642bf7'

def rows(series):
    path = root / series / 'records.jsonl'
    return [json.loads(line) for line in path.read_text().splitlines()]

pairs = {(r['task'], r['rep'], r['arm']): r for r in rows('m4-2-qwen4-35b/returning')}
post = Counter()
totals = Counter()
for (task, rep, arm), r in pairs.items():
    if arm != 'stock':
        continue
    other = pairs[task, rep, 'compact']
    assert r['patch'] == other['patch'] and r['sha256'] == other['sha256'] and other['accepted']
    totals['stock'] += r['tokens']
    totals['compact'] += other['tokens']
    if r['accepted']:
        continue
    assert r['decision'] == 'Blocked' and r['audit'] == ['pass', 'pass']
    totals['blocked'] += r['tokens']
    totals['matched'] += other['tokens']
    i = next(i for i, (tool, event, x) in enumerate(r['actions'])
             if (tool, event) == ('test', 'completed') and x['code'] == 0 and x['tests'] > 0)
    post.update((a[0], a[1]) for a in r['actions'][i+1:])
print(totals, post)
for name in ('m4-2-qwen4-35b/cold', 'm4-3-qwen4-35b/plan-cold', 'm4-3-qwen4-35b/plan-returning'):
    compact = [r for r in rows(name) if r['arm'] == 'compact']
    first, second = (sum(r['usage'][i]['input'] for r in compact) for i in (0, 1))
    print(name, first, second, sum(r['tokens'] for r in compact))
for w, r, h, a in ((20,15,8,48), (30,40,2,50), (50,40,2,52), (60,45,2,54), (80,50,2,56)):
    tokens = 2_000_000 * (10_000 - w*r + 100*h) // 10_000
    print(a, tokens // 100, round(tokens / a), round(100 * (1 - tokens / (40_000*a)), 1))
PY
```

**R1 reproduction.** Run from the repository root with a freshly verified Wave 7 gate and the trusted Bubblewrap binary above. Use a private new temporary directory outside the checkout. The commands below run only isolated scripted fixtures and synthetic analysis. On 28 December the two test commands passed **7 and 46 tests**, zero skips. Both regrades printed `Matched 288 scripted controls.` The second repeated all clean-copy audits. Synthetic usage provides no estimate of live model consumption.

```sh
set -eu
d=$(mktemp -d /tmp/opencode/or-context-XXXXXXXX)
export TMPDIR="$d"
export OPENRATTLE_TEST_BWRAP="$HOME/.local/opt/openrattle/runtime/bwrap"
python3 -B -m unittest discover -s tests -p test_context_factors.py
python3 -B -m unittest benchmark.test_context_analysis benchmark.test_context_factors_eval benchmark.test_context_audit benchmark.test_context_eval benchmark.test_planned_eval
python3 -B -m benchmark.context_factors --bwrap "$OPENRATTLE_TEST_BWRAP" > "$d/context.jsonl"
sha256sum "$d/context.jsonl"
python3 -B -m benchmark.context_factors --regrade < "$d/context.jsonl"
python3 -B -m benchmark.context_factors --regrade --bwrap "$OPENRATTLE_TEST_BWRAP" < "$d/context.jsonl"
```
