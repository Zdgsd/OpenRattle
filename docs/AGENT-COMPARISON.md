# OpenRattle, OpenCode and Claude Code: what to build and how to measure it

**Research brief · 27 December 2026 · OpenRattle [`7014f4e`](https://github.com/Zdgsd/OpenRattle/tree/7014f4edddb9016aaa72b92d000410ad71103fa3).** This is a scoping review and a proposed experiment sequence. The [release gate](DEVELOPMENT-PLAN.md#production-release-gate) remains open. No new inference or product qualification took place.

**Recommendation:** build a complete repository workflow around a small set of tools visible to the model at each step. Measure how reliably a developer can get an acceptable change, including repeat attempts, human review and regressions. The highest-priority engineering gap is running real project checks safely. The first efficiency experiment can start with the existing Python workflow: separate the effect of retiring old reads from the effect of prompting the agent to finish.

## 1. A direct comparison on the same public model

The [Harness Leaderboard snapshot of 25 December](https://huggingface.co/buckets/harness-hub/harness-leaderboard/resolve/releases/v0.1.24/20261225T140008Z/index.json) contains a useful matched comparison. I checked the [trial archive](https://huggingface.co/buckets/harness-hub/harness-leaderboard/resolve/releases/v0.1.24/20261225T140008Z/trials.csv.gz) against the published SHA-256 and recomputed the following from its individual rows. Both clients used `Qwen/Qwen4-35B-A3B-FP8`, high reasoning effort, `hf-endpoint`. There were 195 common tasks, three scored attempts per task per client, **1,170 scored attempts**. Two further OpenCode infrastructure exclusions on Terminal-Bench have unknown usage. They are outside these scored totals under the [board's rules](https://huggingface.co/buckets/harness-hub/harness-leaderboard/resolve/releases/v0.1.24/20261225T140008Z/README.md).

| Suite and client tested | Passed attempts | Tasks passing ≥1/3 | Tasks passing 3/3 | Tokens/attempt | Tokens/passed attempt |
|---|---:|---:|---:|---:|---:|
| DeepSWE · OpenCode 2.2.6 | 172/324 (53.1%) | 83/108 | 30/108 (27.8%) | 15.99M | 30.12M |
| DeepSWE · Claude Code 2.1.300 | 196/324 (60.5%) | 88/108 | 42/108 (38.9%) | 19.70M | 32.57M |
| Terminal-Bench 2.1 · OpenCode 2.2.6 | 160/261 (61.3%) | 63/87 | 44/87 (50.6%) | 1.98M | 3.24M |
| Terminal-Bench 2.1 · Claude Code 2.1.300 | 165/261 (63.2%) | 65/87 | 44/87 (50.6%) | 2.12M | 3.36M |

The board weights the two suites equally. Its mean scores were **61.86% Claude Code and 57.19% OpenCode**; its paired difference was 4.66 percentage points favoring Claude Code (95% interval 0.31 to 8.91). Use the board's subsets: the [original DeepSWE benchmark](https://arxiv.org/abs/2607.07946) has 113 tasks. These are benchmark passes; the graders did not measure our review, recovery or authorization requirements.

### What changes when reliability counts

- **DeepSWE:** OpenCode used 18.84% fewer tokens per attempt (paired 95% interval 11.17–25.78%). Its advantage per passed attempt shrank to 7.51% (−5.51 to 18.75%). Claude Code passed all three attempts on 12 more tasks. Only 20 tasks passed all three with both clients.
- **Count every attempt, divide by tasks that passed three times:** OpenCode used 172.69M tokens per such task; Claude Code used 151.98M. That reverses the point estimate: 11.99% fewer for Claude Code (−19.18 to 37.12%). Both per-success intervals include zero. This diagnostic measures the cost of obtaining repeatable results across the suite; an individual developer need not run each request three times.
- **Terminal-Bench:** both clients passed all three attempts on 44 tasks, with 36 in common. Claude Code's mean pass advantage was 1.92 points (−3.83 to 7.66). A single ranking hides substantial differences by workload.
- **Tokens and compute:** the board counted cached input in total tokens. On DeepSWE, cached input was 99.29% of OpenCode input and 99.36% of Claude Code input. The board's prices are estimates. These millions of tokens cannot be compared directly with uncached local inference.

These per-suite intervals are exploratory paired task bootstraps, distinct from the board's aggregate interval. They preserve all three attempts together, have no correction for multiple comparisons and do not account for correlation between tasks in the same repository. [Reproduction](#6-reproduction-and-search-notes).

**Comparability limit:** the [current OpenCode release](https://github.com/anomalyco/opencode/releases/tag/v2.6.7) is 2.6.7 (22 December); the [current Claude Code release](https://github.com/anthropics/claude-code/releases/tag/v2.1.358) is 2.1.358 (24 December). The public runs used older versions. [Anthropic explicitly excludes non-Claude gateway routing from support](https://code.claude.com/docs/en/llm-gateway). Treat those Claude Code measurements as third-party evidence about that configuration. For OpenRattle, keep [Qwen4 35B with the pinned main and draft weights](../benchmark/qwen4-35b.json), verified server setup and separate `qwythos-35b` alias check. Compare directly with OpenCode only when every call can meet those requirements. Use documentation and offline interaction tests for Claude Code; mark live comparison unavailable under this constraint. No substitution or implied three-way ranking.

## 2. Workflow parity at the current releases

The columns below summarize official documentation reviewed on 27 December, including optional features. Availability depends on model, platform, account and configuration. These are **test specifications** for future comparisons. No row has passed a live three-product evaluation. OpenRattle's column refers to the [workspace CLI](WORKSPACE.md), its [five schemas](../openrattle_cli/provider.py) and the [implementation roadmap](../ROADMAP.md). The research REPL's unrestricted shell is excluded.

| ID · user workflow | OpenCode V2 | Claude Code | OpenRattle today → proposed acceptance test |
|---|---|---|---|
| W01 · Connect and switch | [Provider accounts](https://opencode.ai/docs/cli/providers/), [local discovery and custom endpoints](https://opencode.ai/docs/models/) | [Claude models, effort](https://code.claude.com/docs/en/model-config), [cloud providers and gateways](https://code.claude.com/docs/en/gateways) | Non-streaming Chat, Responses and partial Messages; optional local text adapter → list supported features, stream and interrupt safely, confirm disclosure before a provider change. Partial calls never execute. |
| W02 · Navigate a large repository | [Glob, regex or literal grep, paged reads](https://opencode.ai/docs/tools/) | [File/search tools and shell](https://code.claude.com/docs/en/tools-reference), [LSP plugins](https://code.claude.com/docs/en/plugins/code-intelligence) | Bounded UTF-8, literal search, optional pages, globs and lexical Python names → find the right definition among aliases and duplicate names, show callers and diagnostics, handle a stale index and report truncation. |
| W03 · Clarify, plan and steer | [Plan and Explore](https://opencode.ai/docs/agents/), [steering, queue and tabs](https://opencode.ai/docs/cli/tui/) | [Plan mode, branching and resumption](https://code.claude.com/docs/en/commands) | Python import map and developer-selected plan → clarify ambiguous behavior, adjust mid-turn, preserve requirements, cancel and show which obligations remain. |
| W04 · Change several files | [Edit/write or model-dependent patch](https://opencode.ai/docs/tools/); [optional formatting](https://opencode.ai/docs/formatters/) | [Edit, write and shell](https://code.claude.com/docs/en/tools-reference), [formatting hooks](https://code.claude.com/docs/en/hooks-guide) | Exact edits and creation, private multi-file Python staging → rename, delete, patch and format in a candidate, review the complete diff, preserve unrelated dirty files through conflict and rollback. |
| W05 · Build, test and repair | [Foreground and background shell](https://opencode.ai/docs/tools/) | [Bash and background work](https://code.claude.com/docs/en/headless), [sandbox limits](https://code.claude.com/docs/en/sandboxing) | One [isolated Python recipe](../openrattle_cli/runner.py) and bounded repair → run reviewed build, lint, type and test recipes with pinned dependencies; cancel a child, reject empty suites and preserve the original fix during repair. |
| W06 · Git and worktrees | [Worktrees](https://opencode.ai/docs/cli/tui/) and shell | [Isolated worktrees](https://code.claude.com/docs/en/worktrees), [PR workflows](https://code.claude.com/docs/en/ship-command) | Session changes and private staging → show Git status, diff and history, create an isolated branch from the exact base, stage only approved hunks. Require separate review for commit and remote effects. |
| W07 · Restore work | [Best-effort snapshots and undo/redo](https://opencode.ai/docs/snapshots/); eligible untracked files ≤2 MiB | [Rewind code, chat or both](https://code.claude.com/docs/en/checkpointing); Bash-only files and many subagent edits fall outside capture | Last 32 session edits, saved Python candidates, journal and reviewed rollback → restart during promotion, enumerate covered and uncovered effects, reconcile uncertain writes, never restore a permit or overwrite an external edit. |
| W08 · Carry knowledge between sessions | [Project instructions](https://opencode.ai/docs/instructions/), [skills](https://opencode.ai/docs/skills/), [compaction](https://opencode.ai/docs/compaction/) | [Project files and auto memory](https://code.claude.com/docs/en/memory), [session search, branching and export](https://code.claude.com/docs/en/sessions) | Explicit project notes, prompt skills, optional removal of old observations → resume, search, fork, export and forget; invalidate branch-specific facts; summaries cannot supply evidence. |
| W09 · Budget and inspect usage | [Background summaries](https://opencode.ai/docs/compaction/) and [optional warming requests](https://opencode.ai/docs/warming/) | [Prefix caching](https://code.claude.com/docs/en/prompt-caching), [CLI limits](https://code.claude.com/docs/en/cli-reference), [whole-tree usage](https://code.claude.com/docs/en/agent-sdk/cost-tracking) | Tool-attempt cap, usage and provider time → enforce a shared request, token and time budget; reconcile every retry, summary and child with provider records. Preserve unknown counts. |
| W10 · Delegate and supervise | [Background subagents](https://opencode.ai/docs/tools/) with their [own permissions](https://opencode.ai/docs/permissions/) | [Subagents and worktrees; agent view in preview, teams experimental](https://code.claude.com/docs/en/agents) | Optional groups of 2–4 independent full reads → cancel a read-only child, reject a late result, show its sources and cost, enforce parent authority and a single writer. |
| W11 · Extend the toolset | [MCP via Code Mode by default](https://opencode.ai/docs/mcp-servers/), [plugins](https://opencode.ai/docs/plugins/) | [Deferred MCP tool search](https://code.claude.com/docs/en/mcp), [plugins and hooks](https://code.claude.com/docs/en/plugins/overview); [Code Mode experimental](https://code.claude.com/docs/en/code-mode) | Bundled prompt adaptations; the [AnTT MCP server](../tools/antt-mcp.py) is separate → discover integrations on demand, validate every nested call, deny undeclared effects and roll back a plugin update. |
| W12 · Work outside the terminal | [NDJSON CLI](https://opencode.ai/docs/cli/commands/), [ACP](https://opencode.ai/docs/cli/acp/), [paired web client](https://opencode.ai/docs/cli/web/) | [CLI and SDK](https://code.claude.com/docs/en/headless), [IDE, desktop, web and mobile](https://code.claude.com/docs/en/platforms), [GitHub Actions](https://code.claude.com/docs/en/github-actions) | TUI, plain, piped and one-shot requests → versioned events, distinct answer/verification exit status, editor integration and session handoff with identical denial, cancellation and recovery semantics. |
| W13 · Research and verify UI work | [Web, browser and tools](https://opencode.ai/docs/tools/), [attachments](https://opencode.ai/docs/attachments/) | [Web and document tools](https://code.claude.com/docs/en/tools-reference), [Chrome](https://code.claude.com/docs/en/chrome) | Text workspace → inspect a selected document and test a disposable app with separate network consent. External content has no authority. |
| W14 · Authorize and review | [Last matching permission rule wins](https://opencode.ai/docs/permissions/), [managed policies](https://opencode.ai/docs/policies/) | [Deny → ask → allow](https://code.claude.com/docs/en/permissions), [PR review on eligible plans](https://code.claude.com/docs/en/code-review) | Exact `yes` for reviewed operations, [decision replay and current evidence](TOOL-LOOP-TRANSITIONS.md) → bind permits to exact arguments, resource versions, workspace and expiry across every client. A reviewer can flag a concern; only the authorized controller can advance the change. |

**How to close a row:** pin the binary, platform, provider, account tier, enabled integrations, initial tree and task. Record expected result, observed output, negative case, retained receipt, version and known differences. Track `documented`, `observed`, `failed`, `unsupported` and `unavailable` separately per product. Match user outcomes; for example OpenCode selects different edit tools by model. Preserve stricter approval rules and test them explicitly. Track optional cloud, mobile, managed review and browser features individually; a terminal milestone cannot close those rows.

## 3. Where OpenRattle spends tokens and loses completed work

I checked the record and manifest hashes against the saved summaries and reconciled input plus output for all **138** trials in the [seven closed series](../benchmark/README.md#workspace-results). This is a read-only calculation. The historical comparisons remain closed, with their original rules, outcomes and revisions.

### The first two calls set a limit

[M4.3](../benchmark/PLANNED.md) used three planned two-file Python tasks, two repetitions, scripted approvals and no prompt cache. Both arms passed 6/6 in each stratum. Returning reused one preference; it did not resume a conversation. Both arms followed two reads, two edits and one test in four model requests. The first two **input counts** matched in every pair.

| Per accepted trial, means | [Cold](../benchmark/m4-3-qwen4-35b/plan-cold/records.jsonl) | [Returning](../benchmark/m4-3-qwen4-35b/plan-returning/records.jsonl) |
|---|---:|---:|
| Stock → compact, input + output tokens | 17,724 → 8,774 | 17,910 → 8,948 |
| Input alone on calls 1 and 2, both arms | 6,145 | 6,179 |
| Share of total token reduction due to less input | 99.86% | 99.65% |
| Turn + independent grading seconds, stock → compact | 5.50 → 3.96 | 5.85 → 4.20 |
| Total token ratio / timed ratio | 2.02× / 1.39× | 2.00× / 1.39× |
| Entire token allowance at 10× stock efficiency | 1,772 | 1,791 |

If those first two input counts stay fixed and all tasks still pass, even free output and free later calls would cap the improvement at **2.88× cold and 2.90× returning**. This follows from `stock tokens / first two input tokens`. It is a bound for those trajectories only. Model requests took 97.42% and 97.62% of stock turn time, including provider overhead. The timed ratio uses summed turn and grading time; it excludes setup and actual human review. Dollar and energy savings remain unknown.

This explains why the next design needs to address **what is sent before the first edit**. On unfamiliar repositories, first avoid opening irrelevant files. Use local symbol lookup and bounded previews to select the right file. Keep the [full read, unique match and fresh review](../openrattle_cli/workspace.py) for replacements. A page, summary, cached symbol or stale snapshot cannot authorize a write. On fixtures where both full files are already essential, accept the limit. Reducing repeated processing through caching is a separate objective from reducing raw tokens.

### Correctness and finishing are different failure modes

- In [M4.1](../benchmark/m4-1-qwen4-35b/records.jsonl) the two blocked turns made two more tool attempts each after a completed test. In [M4.2 returning](../benchmark/m4-2-qwen4-35b/returning/records.jsonl) the three blocked stock turns made eight, four and five more. None applied another edit; all five final candidates passed both audit probes. They remain failures to finish. M4.2's returning interval remains undefined.
- In [M3](../benchmark/REPAIR.md) targeted feedback reduced recoveries from 6/6 to 4/6 despite every final candidate passing the audit. The original terminal calls are unknown. Both M3.1 arms recovered 6/6, with two fresh confirmations. A repeat check still needs approval.
- [Compact Ponytail in M0](../benchmark/m0-qwen4-35b/summary.json) **increased** tokens per pass by 20.88%. [M4 search](../benchmark/m4-qwen4-35b/) gained two change successes and lost two. Neither justifies a default change.

The [current session](../openrattle_cli/session.py) combines retiring observations and a post-test hint under `--compact-context`. It can rewrite old tool messages and the system prompt. The old runs cannot separate these effects or measure how such rewrites affect a prefix cache. [Current tests](../tests/test_candidate.py) already require an answer and prevent a page from granting an edit.

## 4. Research that should change engineering decisions

Numbers below are authors' results on their named setups. Conference and workshop publications are labeled; other links identify specific **arXiv versions** and should be treated as preliminary here. Confidence describes the design recommendation. Transfer to the pinned local Qwen deployment is unmeasured.

### Reduce consumption without losing useful context

| Evidence | Finding and limitation | Application |
|---|---|---|
| [Liu & Han, *What Does a Harness Buy?*, v3, 21 Dec](https://arxiv.org/html/2610.04433v3), §§3–4 | Seven models, three clients. On 45 harder Verified tasks, rerunning and swapping clients each flipped a median 13% of outcomes. Ranking varied by model. OpenCode 1.18 and Claude Code 2.1 were tested. | **High:** include unchanged reruns, paired gains and losses, and fixed model identity. |
| [Lindenbauer et al., *The Complexity Trap*, NeurIPS 2025 DL4C workshop](https://arxiv.org/html/2508.21433v3) and [Yang et al., *Context Has a Price*, v2, 23 Dec](https://arxiv.org/html/2611.22238v2), §§2, 5 | The first found simple masking roughly halved cost versus raw history across SWE-agent settings. The second studied over 20,000 runs: rolling masking saved 19–36% without a cache discount yet cost 38–116% more when cached input was priced at one tenth. These are price-dependent estimates. | **High:** measure fresh input, reused input, output and turns separately. Keep stable instructions first. Compare batched retirement to an append-only history; isolate caches by run. |
| [Qi et al., *PORTAL*, v2, 17 Dec](https://arxiv.org/html/2612.19499v2), Appendix A.5 | On one 245-turn Qwen4-35B-A3B-FP8 replay, uncached prefill fell from 2.06M to 0.42M tokens, while wall time went from 311.6s to 290.8s. This required modified SGLang on multiple GPUs. | **Medium:** measure actual time and energy before considering a serving change. These are different weights and infrastructure from our llama.cpp setup. |
| [Go et al., *SWELSP*, v2, 19 Dec](https://arxiv.org/html/2612.29124v2), tables 1 and 3 | On 300 multilingual issues, enriched search and failure output cut estimated API cost by 10.1–21.3% on three models. Adding navigation tools alone lost 5.0 and 4.7 points on the two ablated models. | **Medium:** return a symbol location with an existing search hit and contextualize diagnostics. Compare plain search, extra tools alone and enriched output. Include startup and p95 overhead. |
| [Zhang et al., *SWE-Edit*, EMNLP Findings 2026](https://aclanthology.org/2026.findings-emnlp.485/), [preprint table 1](https://arxiv.org/html/2604.26102v2) | In the GPT-5/mini experiment, separating viewer and editor improved resolution 69.9→72.0% and reduced cost 17.9%. Editor alone cost 10.1% more. Mixed-model pricing matters. | **Medium:** separate retrieval, exact edit construction and validation. Test deterministic helpers first. No auxiliary model substitution. |
| [Pan et al., *HarnessTax*, 3 Dec](https://arxiv.org/html/2612.05657v1), §8 and [Cho et al., *Librarian*, EMNLP 2026](https://aclanthology.org/2026.emnlp-main.867/) | One Codex delegation ablation tripled cost on Terminal-Bench 2.0 without a detectable success gain. Librarian saved 11–30% GPU energy against existing multi-agent systems by avoiding repeated exploration. Different baselines and units. | **High:** count every child. **Medium:** share revision-bound search results, start with one writer, add a read-only specialist only on demonstrated need. |
| [Gloaguen et al., *Evaluating AGENTS.md*, v3](https://arxiv.org/html/2602.11988v3), [ICLR 2026 workshop](https://iclr.cc/virtual/2026/10021235) and [Thangarajah et al., *When Skill Libraries Help*, 16 Dec](https://arxiv.org/html/2612.26833v1) | Python context files increased average inference cost by over 20% without a general success benefit. Only 9/54 skill settings improved resolution significantly. A broader verification workflow gained 11.3 points over its original library on 283 tasks, with median tool calls rising from 65 to 124. | **High:** retain all mandatory instructions, keep optional advice short and load specialized skills on demand. Measure coverage of requirements and cost together. |

### Reduce errors and recover from them

| Evidence | Finding and limitation | Application |
|---|---|---|
| [Wang et al., *PatchDiff*, ICSE 2026](https://arxiv.org/html/2503.15223v2), [Yu et al., *SWE-ABS*, ICML 2026](https://proceedings.mlr.press/v306/yu26b.html), [Li et al., *PROBE*, ASE 2026](https://arxiv.org/html/2604.01518v2) | Broader developer tests caught failures in 7.8% of plausible patches in PatchDiff. SWE-ABS rejected 19.78% of previously passing patches with stronger tests. PROBE lowered ten agents' measured scores by 4.2–9.0 points. The populations overlap; the percentages cannot be added. | **High:** protect passing behavior, run broad tests and challenge the grader with plausible wrong patches. A difference from one reference solution needs interpretation. |
| [Tao et al., *ExecCritic*, 8 Sep](https://arxiv.org/html/2609.09133v1), table 2 | With a fixed Qwen3.5-35B repair agent, resolution was 61.2% before feedback, 57.3% after base-model tests and 64.1% after specially trained tests. The training and inference budgets differed. | **High:** screen generated tests against the requirement, known bad behavior and valid examples. Keep the hidden grader independent of generation and repair. |
| [*Repair-the-Repair*, 24 Dec](https://arxiv.org/html/2612.41320v1) and [released counts](https://huggingface.co/datasets/DataRepo/pcrr-artifact/raw/main/results/rq1_main_results.csv) | 67 partial fixes on 43 issues. With Qwen3-Coder, explicit feedback improved regression repair from 18 to 23 cases but preserved the target in 35 instead of 41. Complete one-shot recoveries were 15 versus 16. | **High:** checkpoint the partial fix and measure both obligations after each repair. Charge repeated checks. Never hide a lost fix behind a repaired regression. |
| [*RETRACE*, 9 Aug](https://arxiv.org/html/2608.08950v1), tables 1 and 4; [*Rethinking Verification in Agent Harnesses*, 25 Oct](https://arxiv.org/html/2610.34577v1), table 3 | RETRACE gained 7.0 and 3.6 points on 500 Verified tasks with GPT-5 mini and MiniMax M2.5. Simple self-refinement lost 1.4 and 1.8 points there. GPT-5 mini input rose from 26.3K to 60.6K. A separate small-subset study favors fresh-context review on average. | **Medium:** compare a focused read-only review with a same-budget self-check. Separately reconstruct intent and infer behavior from the patch. A review must cite a discrepancy and cannot approve the patch. |
| [Jiang et al., *ProcPilot*, 19 Dec](https://arxiv.org/html/2612.32257v1), table II; [Yang et al., *Done, But Still Working*, v2, 23 Dec](https://arxiv.org/html/2611.22901v2), table 3 | Runtime intervention raised Qwen3.6-27B resolution from 62.8% to 66.4% on Verified. On 100 Pro issues its gain was uncertain and tokens increased. Separately, stopping after two passes on an unchanged patch saved 22.8% estimated cost in 386 replayed runs, losing 1.0 point; the quality margin was **not established** after scoring corrections. | **Medium:** surface missing checks and prompt for an answer when evidence is current. Replay candidate checkpoints offline. Never auto-accept a passing public test, silently erase history or restore a workspace without approval. |
| [Kharkov et al., *KiroLean*, 21 Dec](https://arxiv.org/html/2612.33911v1), §V and [Shao et al., *TAP*, 12 Dec](https://arxiv.org/html/2612.19882v1) | KiroLean reports six findings and two merged fixes using model proofs and replay on one harness. TAP tested a translation of a Lean guard in business-API workflows. Neither establishes correctness of OpenRattle or arbitrary OS effects. | **High:** target exact completion, pending uniqueness, authority and cancellation in the control core. Maintain a proof/implementation map, counterexamples and explicit trusted boundaries. |

### Measure work that survives review and later changes

- [METR's maintainer study](https://metr.org/notes/2026-03-10-many-swe-bench-passing-prs-would-not-be-merged-into-main/) reports a 24.2-point gap between automated grades and adjusted hypothetical acceptance for 296 PRs reviewed by four maintainers across three repositories. [MergeReady-Bench](https://arxiv.org/html/2612.02506v1) found 400/900 attempts solved but only 172 met its stricter review standard. Its judge counted even minor requests. **Report blocking defects and minor feedback separately.**
- [SWE-TaskFlow](https://arxiv.org/html/2610.09633v2) found roughly double cost for split requests versus the original single request in a 700-task pilot. Its [concatenated control](https://huggingface.co/datasets/JetBrains-Research/SWE-TaskFlow-SWE-Bench-Pro) helps isolate sequential disclosure from rewriting. [ChainSWE, EMNLP 2026](https://aclanthology.org/2026.emnlp-main.371/) follows 304 issues in 54 Python projects; [SWE-Milestone, ICML 2026](https://proceedings.mlr.press/v306/deng26d.html) studies continuous development. **Test a third request that must preserve the first two.**
- Weak grading can err in both directions. [OpenAI's selected audit](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/) found material defects in 59.4% of **138 difficult cases**, an intentionally selected subset. [SWE-Bench Pro V2](https://arxiv.org/html/2610.24206v2) repaired 391 and discarded 89 of 731 tasks. Its [release gate](https://github.com/scaleapi/SWE-bench_Pro-os/blob/main/v2/GATE.md) checks a reference and empty patch on every task. **Also require an alternative correct implementation and plausible wrong ones.**

## 5. Proposed execution order and decision rules

M6 expands coding tools; M7 verifies and enforces the control rules each tool needs before it can ship. M8 covers the agent and its clients, M9 covers comparative evaluation and efficiency, and M10 qualifies a release. All five are proposals. A useful first demonstration is a change across a Python service and TypeScript client: reproduce a bug, review both edits together, verify both projects, interrupt promotion, resume without replaying a write and show which checks still apply.

### First experiments

1. **Measure before expanding the agent (M6/M7).** Record task, revision, candidate and execution IDs, calls by role and phase, input/cache/output, time, approvals, invalid proposals, actual effects and why work stopped. Keep raw prompts and secrets out of exports. Distinguish `Answered`, `CandidateReady`, independently graded and promoted. Keep a replayable record of what changed after each check. Extend [transition evidence](TOOL-LOOP-TRANSITIONS.md) for `Loop::complete`, missing/late results and preservation of unique pending IDs before adding asynchronous executors.
2. **Isolate the two existing optimizations.** First run scripted controls: a correct patch with a redundant request, an incomplete patch with green public tests, no tests, stale file, declined recheck, cancellation and a second edit that is genuinely needed. Then propose a **new** 2×2 experiment: old observations retained/retired × finish hint absent/present. Use 12 new eligible tasks from ≥6 projects, three fresh repetitions, cold and one-note returning separately: 288 attempts. Keep the M0 equipment, no-cache settings, 12-attempt limit and identical approval scope in every arm. Primary comparison: both versus neither. Estimate the other contrasts and interaction as exploratory. Charge the final answer. No new attempt after exhaustion.
3. **Make fewer mistakes before editing.** On disjoint development tasks, compare existing search, symbol locations in search results, then source-linked diagnostics. Track wrong-file reads, time to first relevant edit, stale references, invalid replacements and necessary rereads. Cap output and preserve literal fallback. A page never grants an edit. Measure schema and index costs, including on small projects where extra metadata can lose.
4. **Qualify real project checks (M6/M7).** Start with isolated Python project recipes and a TypeScript package; add Go, Rust and Java, followed by separate C/C++, Rattle and Blood fixtures. Pin toolchain and dependency inputs. Review structured arguments, directory, environment, network, limits and expected outputs. No host-shell fallback. Verify cancellation, child cleanup, changed dependency, zero tests, false success, partial write, fresh approval, interrupted recovery and preservation of dirty files. Then add reviewed Git and multi-file operations under the same controller.
5. **Complete the client workflows (M8).** Implement streaming and interruption, session restart and branching, headless events and editor access before delegated writes or remote effects. Test the W01–W14 cases across clients. Keep optional tools discoverable to users, load model schemas selectively, and reject nested calls exceeding the parent's capabilities. Keep one writer. Count background summaries, failed calls and child work even after the foreground answer.
6. **Evaluate review selectively (M9).** Compare ordinary verification, fresh read-only Qwen review and a RETRACE-style review at equal total budgets on a new task set. Require a reproducible reason to revise; compare wrong→right against right→wrong transitions. Preserve public and hidden test separation. A reviewer using the same model can share the writer's blind spots.

### New benchmark ladder

| Stage | Proposed workload | Decision |
|---|---|---|
| Offline controls | All critical positive/negative pairs above, plus a changed test recipe, missed approval, altered grader, unrelated workspace change, lost return and stale child result | Any unsupported acceptance, lost edit, duplicated logical completion, unauthorized effect or cross-project disclosure blocks advancement. Unknown state requires reconciliation. |
| New Python calibration | The 288 attempts in step 2; keep the existing seven series frozen | Establish instrumentation and identify promising contrasts. This sample cannot qualify a default. |
| Matched workflow pilot | Once the tools are qualified: 3 eligible issues per language from the [November SWE-rebench snapshot](https://hub.harborframework.com/orgs/ibragim-badertdinov/datasets/swe-rebench-11-2026/1/readme) (100 issues across five languages), plus 5 independent TaskFlow cases delivered split and concatenated. Two clients × three repetitions × (15 + 10) = **150 sessions**. | Pin clients and verify common permissions, actual supplied tools, scoring, model settings and initial bytes. Apply one total budget across all turns of each session. Publish unsupported cases and mismatches. Never pool a restricted comparison with an unrestricted product run. |
| Confirmation | Size from observed discordance and repository clustering before sampling. Aim for ≥500 fresh tasks across ≥30 repositories: multi-file fixes, features, refactors, builds, repairs, reviews, interrupted work and sequences. Include sealed, newly authored tasks and a separate [continuous development set](https://huggingface.co/datasets/DeepCommit-ai/SWE-Milestone-data). | Require an independent rerun on the locked revision. Hold out entire repositories. Public tasks may have been seen during training: the November set's PRs predate [Qwen4's public release](https://github.com/QwenLM/Qwen4). Public scores and sealed results stay separate. |

**Before inference:** publish a new protocol with exact source/gate, model and draft digests, alias and mounts, server build, platform, permissions, budgets, strata, eligibility rules, seed, planned contrasts and stopping rule. Freeze the task list and hidden grader before viewing outputs; publish their digests and keep sealed materials outside the agent's reach. Use isolated disposable copies without future Git history, network retrieval of solutions or writable graders. Grade only the submitted diff in a clean environment. Randomize paired order, match hardware and use fresh state. [Infrastructure alone moved one reported score by six points](https://www.anthropic.com/engineering/infrastructure-noise). Keep the registered no-cache benchmark unchanged; any cache-enabled serving study needs a separately approved protocol.

**What to report per suite and session type:**

- First-attempt and post-repair acceptance; tasks passing at least once and [all three times](https://arxiv.org/abs/2406.12045); paired gains, losses, unchanged rerun disagreement and a matrix of target retained × regression repaired. Count both accepted-but-wrong and correct-but-blocked candidates. A blocked candidate passing a probe remains blocked.
- Primary efficiency: `1,000,000 × independently accepted trials / total input and output tokens across all attempts`. Require a completed, authorized, in-scope change with passing targeted and preservation checks, mandatory project checks and independent review. Record human approval separately. Count cached input once, all children, repairs and failures. Also publish tokens per task passing all three times, bill estimates only with known prices, fresh prefill, output, p50/p95 wall time, human active minutes, rework and measured energy where available. [Six Pitfalls](https://arxiv.org/html/2612.15434v1) documents order, pricing and missing-usage effects.
- Retain failures, refusals, timeouts, infrastructure errors and missing data. No replacements. Missing usage blocks a complete savings claim. No passes makes tokens per pass undefined. Preserve undefined resamples. Stop for failed controls, deployment drift or the registered limit. Use paired repository-clustered intervals on confirmation, retaining task repetitions together. Publish inconclusive outcomes.

**Proposed gates:** target 20% fewer tokens per independently accepted change first. Compare against stock `7014f4e` for supported workflows and the first qualified implementation for new ones, reporting each separately. Require a positive lower paired 95% bound on savings in each primary stratum, no observed decline in acceptance, repeatability or blinded quality, and a nonnegative lower bound for the acceptance difference before changing defaults. Require zero critical failures in mandatory controls. To claim **fewer errors**, predefine the error class and require its paired reduction to clear zero. To claim **10×**, require the lower 95% bound for the accepted-changes-per-million ratio to reach 10 on unseen repositories, with the same quality and authority gates. Never multiply isolated gains.

**Release (M10):** qualify signed installation, upgrades, migration, rollback and uninstall per supported platform. Require independent security review and resolution of critical and high-severity findings. Rattle contracts, AnTT model results, Blood finite checks and runtime tests remain [separate evidence](../STRATEGY.md#verification-levels). Keep `proved = false`. Model-to-implementation correspondence, Python, providers, process and filesystem effects remain open boundaries.

## 6. Reproduction and search notes

**Scope.** English-language scoping review through 27 December 2026, emphasizing 2026 work and selected earlier controls. Searched the web, arXiv, Crossref, ACL Anthology, PMLR, official product documentation, conference pages and dataset releases. Checked original methods, tables, revisions or release data for the linked claims. Preferred matched-model interventions, execution-based outcomes, repetitions and explicit costs. Excluded untraceable marketing claims, incomparable leaderboard rankings and training-only savings as estimates for OpenRattle. This is a selected evidence review; there is no pooled effect estimate. Strongest evidence: frozen arithmetic and independently checked outcomes. Weakest: transferring effect sizes between models, pricing regimes and clients.

| Question | Representative search string | Selection rationale |
|---|---|---|
| How much does the client change outcomes? | `site:arxiv.org agent harness OpenCode Claude Code comparison same model scaffold SWE-bench token efficiency 2026 coding agents` | Matched models, reruns, raw public trials and client versions. |
| What saves tokens or compute? | `2026 coding agents context compression SWE-bench context masking prompt cache KV token efficiency coding agents harness paper November 2026 arxiv` | Separate input, output, cache, hardware, task success and total cost. |
| Which tools help? | `site:arxiv.org December 2026 software engineering agents token efficiency coding agent harness cost SWE bench context optimization agent 2612` | Prefer ablations, including regressions from extra tools or agents. |
| Which errors should block release? | `ICSE 2026 Wang SWE-Bench PatchDiff behavioral evaluation precision 68 877 PROBE ASE 2026 software engineering agent reference patches` | Check strengthening, recovery, false rejection and developer acceptance. |
| How do we check the controller? | `site:arxiv.org 2026 agentic coding harnesses formal verification runtime verified protocol constraints agents correctness evidence software coding agents test-driven state machine reliability process requirements verification benchmark` | Separate implementation proofs, formal models and sampled conformance. |

<details>
<summary>Reproduce the public comparison and local diagnostics from the repository root (Python 3.10+, no inference)</summary>

The command reads the 15 MB frozen CSV archive in memory and local benchmark records. It never downloads agent trajectories or executes benchmark code. For each suite, sample sorted task IDs with replacement 10,000 times using seed 20261227, retaining both clients and all repetitions. Use nearest-rank percentiles. The five interval rows are Claude Code minus OpenCode in mean and all-three success points, OpenCode's percentage token savings per attempt and per passed attempt, then Claude Code's percentage token savings per all-three task.

```sh
python3 -B - <<'PY'
import csv, gzip, hashlib, io, json, random, urllib.request
from collections import defaultdict
from pathlib import Path

def digest(data):
    return hashlib.sha256(data).hexdigest()

url = 'https://huggingface.co/buckets/harness-hub/harness-leaderboard/resolve/releases/v0.1.24/20261225T140008Z/trials.csv.gz'
with urllib.request.urlopen(url, timeout=60) as response:
    raw = response.read(15193389)
if digest(raw) != '5789f773b3d66a5d6ff57d08b6d26d35765b9481227958fde8d1e0bba1206537':
    raise ValueError('unexpected archive')
agents = ['opencode', 'claude-code']
groups = defaultdict(list)
with gzip.open(io.BytesIO(raw), 'rt', encoding='utf-8') as stream:
    for row in csv.DictReader(stream):
        if (row['model'], row['effort']) == ('Qwen/Qwen4-35B-A3B-FP8', 'high') and row['harness'] in agents:
            if row['verdict'] != 'infra-excluded':
                groups[row['benchmark'], row['harness'], row['task']].append(row)

def totals(rows):
    assert sorted(r['attempt'] for r in rows) == ['1', '2', '3']
    wins = sum(r['verdict'] == 'pass' for r in rows)
    return wins, int(wins == 3), sum(int(r['tokens']) for r in rows)

def metrics(sample):
    (a, x, u), (b, y, v) = [tuple(map(sum, zip(*(s[i] for s in sample)))) for i in (0, 1)]
    return ((b-a)*100/(3*len(sample)), (y-x)*100/len(sample), 100*(1-u/v),
            100*(1-u*b/(v*a)), 100*(1-v*x/(u*y)))

for suite in ['deep-swe', 'terminal-bench-2.1']:
    tasks = sorted({t for b, h, t in groups if b == suite})
    pairs = [tuple(totals(groups[suite, h, t]) for h in agents) for t in tasks]
    rng = random.Random(20261227)
    draws = [metrics(rng.choices(pairs, k=len(tasks))) for _ in range(10000)]
    print(suite, len(tasks), 'tasks, both 3/3:', sum(l[1] * r[1] for l, r in pairs))
    for h, results in zip(agents, zip(*pairs)):
        wins, consistent, tokens = map(sum, zip(*results))
        runs = [r for task in tasks for r in groups[suite, h, task]]
        cached = sum(int(r['cached_tokens']) for r in runs) / sum(int(r['input_tokens']) for r in runs)
        print(h, wins, 'passes;', sum(v[0] > 0 for v in results), 'any;', consistent, 'all;',
              tokens, 'tokens;', f'{cached:.2%} cached input')
    for estimate, values in zip(metrics(pairs), zip(*draws)):
        ordered = sorted(values)
        print('%.2f [%.2f, %.2f]' % (estimate, ordered[249], ordered[9749]))

n = 0
for path in sorted(Path('benchmark').glob('m*-qwen4-35b/**/records.jsonl')):
    summary = json.loads(path.with_name('summary.json').read_bytes())
    suffix = '_sha256' if path.parent.name == 'm0-qwen4-35b' else ''
    for key, file in [('manifest', path.with_name('manifest.json')), ('records', path)]:
        assert summary[key + suffix] == digest(file.read_bytes())
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    n += len(rows)
    assert all(r['tokens'] == sum(u['input'] + u['output'] for u in r['usage']) for r in rows)
    if 'm4-3-qwen4-35b' in path.parts:
        for arm in ['stock', 'compact']:
            group = [r for r in rows if r['arm'] == arm]
            assert len(group) == 6 and all(r['accepted'] and r['passed'] and len(r['usage']) == 4 for r in group)
            inputs = [sum(r['usage'][i]['input'] for r in group) for i in range(4)]
            tokens = sum(r['tokens'] for r in group)
            seconds = sum(r['seconds'] + r['grading_seconds'] for r in group)
            share = sum(r['provider_seconds'] for r in group) / sum(r['seconds'] for r in group)
            print(path.parent.name, arm, tokens, inputs, round(seconds, 3), f'{share:.2%} provider time')
    if {'m4-1-qwen4-35b', 'm4-2-qwen4-35b'}.intersection(path.parts):
        for r in rows:
            if not r['accepted']:
                assert r['audit'] == ['pass', 'pass'] and r['decision'] == 'Blocked'
                start = next(i for i, a in enumerate(r['actions']) if a[:2] == ['test', 'completed'])
                later = r['actions'][start+1:]
                assert all(a[0] != 'edit' or a[1] == 'refused' for a in later)
                print(path.parent.name, r['task'], r['rep'], len(later))
assert n == 138
print(n, 'local trial records checked')
PY
```

</details>
