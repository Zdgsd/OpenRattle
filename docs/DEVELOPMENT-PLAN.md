# OpenRattle 2.0 development plan

**Research preview · December 27, 2026.** The [M0–M5 milestones](#milestones) met their fixture criteria. All three [production release requirements](#production-release-gate) remain open.

OpenRattle should solve repository tasks, preserve working behavior through repairs, and show exactly what supports each completion claim. The model proposes changes. Rattle controls execution. Independent checks determine which requirements the resulting patch satisfies. The developer retains approval authority.

**Working from this session:** start with the [2.0 work board](../plans/openrattle-2.0.md) for the next assignment, file owners, dependencies and verification commands. The [roadmap](../ROADMAP.md) tracks implementation status by subsystem. The [benchmark index](../benchmark/README.md#workspace-results) separates live comparisons from offline controls.

## Production target: OpenCode and Claude Code workflows

**Expanded December 27, 2026.** Use the [W01–W14 evidence matrix](WORKFLOW-EVIDENCE.md) to track everyday development against OpenCode 2.6.7 and Claude Code 2.1.358. The [comparative research](AGENT-COMPARISON.md) explains which ideas to test and where previous results transfer poorly. The [workspace guide](WORKSPACE.md) describes what ships today. The requirements below are release criteria. A scripted demo alone cannot qualify a release.

Pin the client, configuration and platform for each comparison. Record the user action, expected result, observed behavior, test, version and known differences. Start with identical files on disposable projects. Preserve stricter approval rules and upstream licenses. Match OpenCode live only if **every** model call can use the pinned Qwen4 deployment under equivalent limits. [Claude Code's gateway policy](https://code.claude.com/docs/en/llm-gateway) excludes non-Claude routing from support. Record that live comparison as unavailable; keep documentation, offline checks and third-party results separate.

The earlier milestones established these research fixtures. The broader user outcomes in the last two columns carry forward into M6–M10.

| Milestone | Required workflow | Evidence before release |
|---|---|---|
| M0 | Measure outcomes, latency, tokens and cost consistently. | A fresh checkout reproduces independent grading, with provider identity and all missing observations visible. |
| M1–M2 | Continue long interactive jobs with no fixed total tool count. Keep user-selected limits, cancel, pause on stalls, deny, inspect and resume. | Cross 24 and 64 calls, including refusals and a boundary inside a batch. Interrupt during review, execution and recovery. No missed approval, lost edit or duplicated effect. Run benchmarks with matched finite budgets. |
| M2–M3 | Plan, edit across files, review one diff, verify, repair and undo/redo. Resume after a client or server restart. | Recover the request, changes, pending work and test evidence from a private checkpoint. Detect external edits and ambiguous operations before proceeding. Never resume a pending approval automatically. |
| M4 | Find the right files and project memory, apply relevant skills and control context cost. | Compare cold and returning sessions separately. Run the [Ponytail comparison](#ponytail-and-code-quality) before enabling it automatically. |
| M5 | Match the terminal, headless, editor and extension workflows under one policy. | Test model switching, streaming, keyboard navigation, attachments, session search/fork/export, background jobs, worktrees and [ACP](https://opencode.ai/docs/cli/acp/). Replay the same approval and cancellation cases through each client. |

### Tools and default installation

Track [OpenCode's tool catalog](https://opencode.ai/docs/tools/) by capability. Ship core tools, help, usage reporting and a reviewed skill set with a clean install. `/tools` and a startup diagnostic should show available, disabled and missing integrations, required permissions and how to enable them. Expose only relevant schemas to the model. List optional integrations even when their credentials or runtimes are absent.

- **Navigation:** paged text and directory reads, glob, literal and regex grep, symbol search, definitions, references, diagnostics and project maps. Support explicit image/PDF attachments for capable models.
- **Changes:** write, exact edit, multi-file patch, rename, delete, formatter, Git status/diff/log and reviewed Git operations. Preview all affected files, including formatter changes. Support [snapshots](https://opencode.ai/docs/snapshots/) with conflict checks.
- **Execution:** build, lint, type check, test and scoped shell commands with reviewed directory, environment, timeout, network, output retention and child cleanup. Track background job IDs, logs and cancellation. Keep the unrestricted pilot shell out of the workspace.
- **Coordination:** questions, plans, task lists, skill discovery, parallel read-only agents, managed worktrees, web fetch/search with sources, browser testing, language servers, [MCP](https://opencode.ai/docs/mcp-servers/) and plugin tools. Apply authorization inside nested calls. Treat external content as untrusted. Add new integrations based on repeated user demand, verified utility, maintenance and permission cost.

### Memory and skills

Keep explicit user preferences, repository facts, session checkpoints and regression cases separate. Store private records outside the repository. Tag inferred facts with source, scope, revision and expiry; recheck after a branch switch or edit. Restore the objective, constraints, current candidate, recent exact exchanges and open decisions after [compaction](https://opencode.ai/docs/compaction/). Never turn a summary into approval or test evidence. Support inspection, correction, selective deletion, retention controls and an ephemeral session. Require a disclosure decision before transferring private context to a different provider.

Install [Ponytail](https://github.com/DietrichGebert/ponytail/tree/4b36f09c2754e7663f93afe1ee8b79b684e59356/skills/ponytail) and a versioned [ECC](https://github.com/affaan-m/ECC/tree/c05b2d6614f62f6db0047669aa4eefb223d478f9/skills) coding collection by default. The preview includes compact text adaptations. Expand to searchable [SKILL.md](https://opencode.ai/docs/skills/) catalogs with pinned origins, hashes, licenses, opt-out and rollback. Load selected instructions on demand. Test collisions, unrelated tasks, tampered updates, project isolation and deletion. Bundled instructions grant no permission to install packages, run scripts, transmit data or publish changes.

### Providers and throughput

Build `/connect`, `/models` and a [provider catalog](https://opencode.ai/docs/providers/) with secure credential storage, endpoint overrides, discovery and per-model capabilities. Test [OpenAI Chat and Responses](https://developers.openai.com/api/docs/guides/function-calling/), [Anthropic Messages](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview), [NVIDIA NIM](https://docs.nvidia.com/nim/large-language-models/reference/api-reference) hosted and self-hosted, and local llama.cpp, vLLM, Ollama and LM Studio. Extend the matrix to Gemini/Vertex, Azure, Bedrock, OpenRouter, GitHub Copilot and compatible gateways. Record exact provider, deployment, model and protocol. Mark each capability as fixture-tested, live-tested or unsupported. Keep interoperability checks separate from the pinned Qwen4 35B benchmarks.

Cover streaming text and structured tools, parallel calls, usage and cache fields, errors, rate limits, malformed or truncated streams, cancellation and retry before any effect. Require complete calls before dispatch. Never silently change providers. Report time to first token, output tokens per provider second, server decode tokens/s when available, input/output/cache counts, tool and review time, end-to-end p50/p95 and cost. Sum token counts and durations before dividing. Leave unknown counts and prices unknown.

### Production release gate

- [ ] Publish a versioned parity matrix, including failures and unsupported workflows. Run end-to-end tests on held-out repositories with real multi-file tasks and interrupted sessions.
- [ ] Test signed, checksummed packages on every supported platform from a clean install through upgrade, migration, rollback and uninstall. Include dependency inventory, third-party notices, diagnostics and a support policy.
- [ ] Require independent security review of permissions, secret handling, isolation, plugins and recovery. Resolve critical and high-severity findings. Exercise long sessions, storage pressure, offline behavior, network failures and cancellation. Block release on lost user edits, unapproved effects, cross-project leakage or unsupported acceptance.

## Workflow for every change

1. **Choose one behavior from the first open milestone.** State the expected outcome, the behavior that must be preserved, and the trust boundary involved. Follow the [contribution rules](../CONTRIBUTING.md) for issues and review.
2. **Capture the failure.** Add a reproducible failing example and a nearby valid example that must keep working. For a performance change, freeze the comparison and measure the baseline first.
3. **Implement the smallest change that satisfies both examples.** For a control rule, connect the implementation, contract or specification, and negative control in the [transition table](TOOL-LOOP-TRANSITIONS.md). Mark any open proof obligation explicitly.
4. **Verify independently.** Run the focused checks, then the applicable [build, proof, replay and workspace checks](../CONTRIBUTING.md#tests-and-proof-evidence). Include failure, interruption and recovery when an external effect changes. Record skips and inconclusive results.
5. **Review the evidence.** Use the [pull request template](../.github/PULL_REQUEST_TEMPLATE.md). Include the exact revision, commands, actual outcomes, assumptions and remaining gaps. Update the roadmap when implementation status changes. Preserve the previous policy if the candidate fails its acceptance criteria.

## Architecture and authority

| Component | Responsibility | Boundary |
|---|---|---|
| Coding engine | Inspect the repository, plan, propose edits, diagnose failures and revise candidates. | The model can suggest requirements and tests. It cannot approve its own patch or change the independent grader. |
| Rattle execution core | Decide typed actions, identity, permissions, budgets, lifecycle and acceptance transitions. | Keep transitions pure. Derive capabilities, effects, resource keys and costs from trusted tool definitions. |
| Python workspace and adapters | Normalize provider responses, display reviews, manage isolated candidates, perform authorized operations and record observations. | Preserve the [workspace safeguards](WORKSPACE.md). A dispatch verdict admits a proposal to validation and review. |
| Verification pipeline | Run qualified tests, build and static checks on a specific candidate. Issue a receipt for the actual result. | Keep final grading separate from the writer and its repair feedback. Model review is advisory. |
| AnTT and Rattle contracts | Check stated model properties and selected implementation obligations. | Record the scope of each verdict. Establish correspondence between the model and implementation separately. |
| Blood verification lab | Explore an independent finite model, compare compiled behavior, test mutations and shrink discrepancies. | Separate build and offline CI job. Ordinary coding sessions must work without Blood. |

Build on the existing [workspace agent](WORKSPACE.md), [`Loop::attempt`](../src/tool_loop.rt), [native gate](../src/gate.rt) and [decision replay](../benchmark/REPLAY.md). The earlier `//:repl` has an unrestricted shell and belongs only in disposable research environments. Keep `proved = false` and the [verification boundaries](../STRATEGY.md#verification-levels) visible.

## Milestones

### M0 — Isolate attempts and establish a workspace baseline

**First control implemented:** the [offline workspace fixture](../benchmark/README.md#m0-workspace-grader-control) adapts [`reg-create-and-verify`](../benchmark/tasks/reg-create-and-verify.json) outside the frozen pilot. A pre-existing marker plus a plausible answer fails. A fresh creation, matching read and correct answer pass in either run order.

**Calibration:** the [M0 protocol](../benchmark/README.md#m0-workspace-calibration) freezes three workspace fixtures, separate grader inputs and 18 paired attempts. Check the deployment against the [Qwen4 35B model and draft pin](../benchmark/qwen4-35b.json). Record the server alias separately. Stop if the weights disagree.

- Give every attempt a pinned source snapshot, private temporary directory, project memory and build state. Keep the grader and hidden tests outside the writable workspace. A Git worktree alone shares repository metadata and host resources.
- Use Qwen4 35B (`qwen4-35b`) for new live benchmarks. Freeze tasks, graders, model revision and decoding settings, permissions, budgets, sample size, primary outcome and stopping rule. Randomize paired execution order. Capture usage per response and retain artifacts for independent regrading.
- Establish the baseline on the current workspace agent. Keep the [pilot](../benchmark/README.md) and [B1 follow-up](RESEARCH.md#five-repetition-follow-up) frozen. B1 stopped at 23/30 controlled versus 24/30 conventional majority successes. Neither study measures workspace coding success.

- [x] **M0 acceptance:** [Two clean checkouts reproduced the grader controls and regraded the baseline](../benchmark/m0-qwen4-35b/). Missing actions, no-op patches and stale artifacts fail the controls. Timeouts count as failures to finish; missing usage stays unknown. [Manifest](../benchmark/m0-qwen4-35b/manifest.json) · [per-task outcomes](../benchmark/m0-qwen4-35b/records.jsonl). Scope: three calibration tasks, two repetitions, one host. The production quality gate stays open.

### M1 — Check the Rattle protocol independently with Blood

**Completed for the finite protocol:** [Python and both Blood engines](../benchmark/conformance/#paired-comparison-with-python) matched 336 measured transitions across 28 states. They found the same shortest inputs and failure classes for 8/8 specified mutations. Blood added a median 5.112 s (VM) or 4.133 s (native) to a local check with the tools installed. Keep it offline. Hosted CI cost and the implementation correspondence proof remain open.

- Use a separate, disposable Blood workspace. The [coordinator](../benchmark/conformance.py) copies pinned sources from an external [Blood v0.0.23](https://github.com/anomalyco/blood/tree/f3fc22cb0beab5bef698feaf274a7d472deb61af/pkg/verify) checkout. Keep the toolchain and that checkout out of the agent package. Pin compiler, source, dependencies and target.
- Write the model from the intended rules independently of the Rattle and Python implementations. Use a test-only, effect-free Rattle probe exposing reset, attempt, completion, verdict, spent budget and pending IDs. The current gate exposes verdicts and closes reservations at batch end. Use an external coordinator for process I/O and label offline trace comparisons separately from live conformance.
- Start with two registered tools and one unknown tool, empty and two nonempty IDs, budgets 0–3 and batches of 0–4 calls. Cover pending duplicates, reuse after completion, mismatched and repeated results, and cuts masking identity refusals. Distinguish gate-only inputs from reachable workspace histories.
- Track 24 dispatch conditions: remaining attempts (0, 1, 2+) × ID status (empty, fresh, pending, previously seen only on an unknown tool) × registration (yes/no). Compare the pilot and startup cases with generated cases. Retain a small set of witnesses and contrasts that preserves the measured coverage.
- Check observable state **and** exact verdicts. In [Blood's conformance API](https://github.com/anomalyco/blood/blob/v0.0.23/pkg/verify/conform.blood), use `conform` for reset-based comparisons and `refine_out` for snapshot-backed output checks where supported. A refusal that spends an attempt is a legal transition with a refusal verdict. A budget cut spends nothing.
- Seed one implementation mutation per critical rule and use `verify.breaks` to require the expected failure. Build failures and unrelated errors earn no detection credit. Add seeded property tests for longer histories. Work toward proving that an actual Rattle step implements the specified transition, then extend that argument across a batch.

- [x] **M1 acceptance:** [All 24 dispatch conditions](../benchmark/conformance/#dispatch-coverage) reproduced. No discrepancies on the four controls; [eight mutations detected for the intended reason](../benchmark/conformance/#mutation-results), zero survivors. [Bounds, depth, seed and exclusions](../benchmark/conformance/#what-was-compared) · [VM](../benchmark/conformance/vm.json) · [native](../benchmark/conformance/native.json). The results cover offline observations.

### M2 — Require current evidence before accepting a change

**Completed for the staged Python examples:** [`/python-change`](WORKSPACE.md#python-change-checks) reports local readiness. [Private staging and review](WORKSPACE.md#stage-and-review-python-changes) add a separate function grader, approval of the combined diff and rollback. The [execution journal](WORKSPACE.md#execution-journal-and-recovery) blocks on unknown outcomes. [19 workspace histories and 100 execution cases](RESEARCH.md#execution-journal) cover the earlier protocol. [Twelve paired local trials](../benchmark/conformance/JOURNAL.md) measured 37.70 ms median added time for that revision. General project recipes, hostile concurrent writers and atomic multi-file writes remain open.

- Record the user request, constraints and checkable obligations. Ask for clarification when an assumption changes scope or authority. An ordinary question can end as `Answered`. A coding request can produce `CandidateReady`, `VerificationFailed`, `VerificationIncomplete`, `Blocked` or `Accepted`.
- Separate registration from authorization. Bind each permit to the exact operation, arguments, workspace, candidate, scope and expiry. Give each execution attempt its own identity. A reused provider ID cannot establish that two operations are equivalent.
- Journal proposal, review, reservation, start, result and completion separately. Reconcile `Unknown` outcomes before retrying effects. Reject late results from an earlier use of an ID. Extend the isolated test runner with reviewed project-specific recipes, resource limits and cancellation cleanup.
- Stage edits in isolated candidates with recoverable multi-file checkpoints. Bind tests, approvals and reviews to the exact candidate and verification inputs. Invalidate affected evidence after a change; rerun all required checks when dependencies are uncertain. Preserve the last supported candidate.
- Exercise evidence freshness and completion in Blood. A reported success, zero discovered tests, failed check, stale approval or unresolved operation cannot satisfy a required check. Promote only a reviewed candidate meeting the declared policy.

- [x] **M2 acceptance:** [Twelve staged histories](RESEARCH.md#staged-python-review) cover a passing change, an unsupported completion claim, a failed test, a post-test edit and an interrupted operation. Only two eligible candidates advanced. [Receipt replay and missing evidence](WORKSPACE.md#execution-journal-and-recovery) · [controls](../tests/test_candidate.py). Scope: fixed Python examples, one local writer, retained evidence.

### M3 — Repair failures while preserving progress

**Completed for three seeded Python fixtures:** [`/repair-python`](WORKSPACE.md#repair-a-failing-python-test) qualifies one original failure and uses the staged candidate, up to two repairs and a separate developer review. [The same-budget comparison](../benchmark/REPAIR.md) found two false rejections with targeted feedback. In [M3.1](../benchmark/REPAIR.md#m31-results) both arms recovered 6/6, including two targeted confirmations. Keep the reminder opt-in. A [separate offline control](RESEARCH.md#repair-restarts-and-range-reads) covers [retrying a saved partial](WORKSPACE.md#retry-a-saved-partial-fix) across sessions. Testing real repository patches and the read-only RETRACE comparison remain open.

- Reproduce a bug when feasible. Qualify and freeze a regression test against the original state. Run it on the candidate alongside previously passing tests, then run relevant broader checks. Keep search-visible feedback separate from held-out grading.
- Start with one solve and up to two targeted repairs under a shared budget. Require new evidence or a distinct hypothesis for each repair. Preserve the successful parts of an earlier candidate. Escalate with the blocker, remaining obligations and best supported patch when progress stops.
- Summarize observed facts, failed hypotheses, file revisions, checks and remaining budget. Compare ordinary repair with [RETRACE-style review](https://arxiv.org/abs/2608.08950): reconstruct intent without the patch, infer behavior without the issue or its restatements, then reconcile discrepancies. Give the reviewer read-only access.

- [x] **M3 acceptance:** [Twelve paired-arm trials](../benchmark/REPAIR.md#observed-results) started from patches that fixed the target and broke previously working behavior. The audit rechecked both obligations. Ordinary feedback recovered 6/6 and targeted feedback 4/6. [Repairs, lost fixes, false acceptances, false rejections and cost](../benchmark/m3-qwen4-35b/summary.json) · [records](../benchmark/m3-qwen4-35b/records.jsonl). The current test recipe cannot run the SWE-bench environments used in [Repair-the-Repair](https://arxiv.org/abs/2612.41320).

### M4 — Improve retrieval, planning and context efficiency

**Search:** [line ranges](WORKSPACE.md#reading-by-line), [filename globs and Python name search](WORKSPACE.md#finding-files-and-python-names) are opt-in. The [36-trial Qwen4 35B series](../benchmark/m4-qwen4-35b/) recorded lookup scores of 4/6 stock, 4/6 with pages and globs, and 6/6 with Python names available. All three accepted 4/6 changes. The Python option used 25.16% fewer tokens per accepted change than pages and globs alone, but lost two previously passing trials. The paired savings interval was undefined. Keep the original defaults.

**Finite verification budget:** [optional reservation](WORKSPACE.md#reserving-time-to-verify) now protects a full read, edit, test and answer within the selected limit. The [M4.1 paired comparison](../benchmark/m4-1-qwen4-35b/) accepted 5/6 changes in each arm, with one gain, one loss and 0.39% more tokens per accepted change with reservation. Both unfinished turns requested extra tools after passing their tests. [Offline controls](RESEARCH.md#m4-verification-budget) cover the subsequent one-call warning. Keep reservation off by default.

**Context and planning:** [M4.2](../benchmark/m4-2-qwen4-35b/) reduced cold token use per accepted change by 39.19%. Returning stock accepted 3/6 and missed both attempts on one task, leaving the savings interval undefined. The final [M4.3 series](../benchmark/m4-3-qwen4-35b/) compared full and [compact context](WORKSPACE.md#compact-context) within the same [Python dependency plan](WORKSPACE.md#map-and-plan-python-changes). All four series are closed. Keep the options off by default. The separate effect of planning and performance on larger repositories remain open.

- Start with bounded lexical search and range reads. Compare symbol retrieval with that baseline. Evaluate Blood's `pkg/tree_sitter` only after validating the target grammars and scanners. Compare `pkg/diff` on shared single-file edit semantics and `pkg/git` on read-only repository queries.
- Use a checklist for small edits and a dependency graph for complex work. Check tool availability, prerequisites, ordering and remaining resources. Reserve enough budget for final verification. Track model calls, tokens, attempts, writes, repairs, elapsed time and cost separately.
- Remove repeated output before summarizing. Keep original requirements, recent interactions, unresolved actions and evidence references available. Refresh source before editing. Revalidate project facts before reuse. Test proposed policy changes against past failures, successful controls and held-out tasks before human approval.

- [x] **M4 acceptance:** Demonstrate improved independently graded success or lower cost per successful change within the predeclared quality margin. On the [registered two-file tasks](../benchmark/PLANNED.md), independent grading accepted 6/6 Qwen4 35B changes in each arm and session type. Tokens per accepted change fell 50.50% cold (paired 95% interval 42.02–54.62%) and 50.04% returning (42.47–53.87%). No regressions, retrieval misses, pauses or lost pairs. [All outcomes and limits](../benchmark/m4-3-qwen4-35b/) · [regrade](RESEARCH.md#m4-context-and-planning).

### M5 — Validate concurrency before extending access

- Run independent verification jobs in isolated environments first. Enable parallel reads only with explicit independence and a consistent snapshot. Serialize conflicting writes and Git mutations. Correlate results by execution identity and return them in deterministic conversation order.
- Record invocation and return order, client, resource, outcome and uncertain calls. Check concurrent histories for linearizability and model progress under stated fairness assumptions. Exercise cancellation, timeouts, partial writes, out-of-order results and recovery. A legal sequential explanation cannot guarantee exactly-once external effects.
- Evaluate optional read-only explorers, additional candidate generation and MCP/IDE adapters separately. Keep a single writer. Validate each adapter's input and route every effect through the same controller and approval policy.

- [x] **M5 acceptance for the workspace fixtures:** [Replay](../benchmark/README.md#m5-bounded-histories) found four consistent histories and five invalid controls. The two interrupted writes remained inconclusive; recovery recorded the observed version without replaying either write. Both completion orders preserved results. [Client and recovery controls](RESEARCH.md#m5-concurrency-and-recovery) cover full-screen, plain, one-shot and piped workspace requests through the native gate. [Parallel reads](WORKSPACE.md#parallel-reads) stay opt-in. The release criteria for editors, extensions and other OpenCode workflows remain open.

## M6–M10 delivery plan

**Open as of December 28, 2026.** Develop M6 and M7 together. Each new effect waits for its own policy, refusal cases and recovery checks. Start measuring cost and quality immediately. Keep one writer, bounded independent reads and fresh human review of promotion. Leave compaction, verification reservation and parallel reads opt-in.

### M6 — Complete the coding workflow

The [Python map](WORKSPACE.md#map-and-plan-python-changes) lists top-level definitions and links unambiguous absolute and package-relative `from` imports. The two fixed Python recipes [identify their executables](WORKSPACE.md#python-change-checks). A separate [offline inventory](../benchmark/recipe_inputs.py) compares shared dependencies and read-only mounts on two fixed projects on one host, including SQLite imports. [Sandbox controls](../tests/test_executor.py) observe direct-child reaping and closure of the output pipe. General symbol resolution, runtime dependency identity, atomic launch, other project recipes and arbitrary descendant lifecycles remain open.

- [ ] **Find and plan (W02–W03).** Clarify scope before changing it. Support bounded glob, literal and regex search, symbol locations, references, diagnostics and language servers. Test aliases, duplicate names, truncation and invalidation after edits. Retain literal fallback. A preview or cached symbol cannot replace a fresh full read for an exact replacement.
- [ ] **Verify and repair (W05).** Qualify reviewed, isolated build, test, lint and type-check recipes for Python and TypeScript/JavaScript first, then Go, Rust and Java. Qualify C/C++, Rattle and Blood separately. Bind tools, dependencies, arguments, directory, environment, network and limits to review. Require child cleanup and meaningful results. Preserve the original fix, passing behavior and best supported candidate during repair.
- [ ] **Change and recover (W04, W06–W07).** Stage create, patch, rename, delete and format operations together. Show actual Git status, diff and history. Isolate branches and worktrees; review selected hunks, commits and remote operations separately. Detect conflicts and preserve dirty files through rollback and restart.
- [ ] **Exit demonstration:** reproduce a defect across a Python service and TypeScript client, verify both, review one diff, interrupt promotion, reconcile without repeating a write, and show which checks remain applicable. Repeat with a declined change and an external edit. Retain receipts.

### M7 — Prove and enforce the control rules

For each row extend the [transition evidence](TOOL-LOOP-TRANSITIONS.md) with the implementation, contract, corresponding model property, counterexample on a weakened rule and remaining assumptions. Specify the mapping between model states and implementation states, then check preservation by each transition and across a batch. Track correspondence separately from differential tests.

The [admission and completion proofs](TOOL-LOOP-TRANSITIONS.md#admission-and-dispatch) connect the normal-return contracts to registration, exact payloads, ordered append, refusal and first-match removal. [Induction over finite histories](TOOL-LOOP-TRANSITIONS.md#history-preservation) establishes unique nonempty pending IDs, unchanged registry and cap, and spend within cap. A batch prefix determines the [next verdict label](TOOL-LOOP-TRANSITIONS.md#batch-reply) given the next proposal and its generated normal-return contract. [Batch closure](TOOL-LOOP-TRANSITIONS.md#batch-closure) joins a fresh sequence of attempts to the library loop's generated exit evidence. Local runtime tests exercise command-to-attempt matching, invalid input, reset, EOF and a stale parallel read after provider ID reuse. Driver correspondence and identity across clients remain open.

| Obligation | Required behavior and negative case |
|---|---|
| Registry, identity and completion | Only a registered proposal advances. Preserve unique nonempty pending IDs. `Loop::complete` consumes exactly one matching pending entry, preserves the others and leaves misses unchanged. Reject duplicate completion and disambiguate late results after provider ID reuse with an execution identity. |
| Budget and terminal states | Charge refusals, retries, batches and children consistently. Cut before exceeding a limit, including between calls and before another model round. Distinguish missing, failed, denied, cancelled and successful results. |
| Authorization and editing (W14) | Default deny. Bind a permit to the exact action, arguments, workspace, candidate, resource versions, scope and expiry. Changed bytes, recipe, client or expired review require revalidation. Nested and child actions cannot enlarge authority. |
| Context, memory and evidence | Preserve instructions and outstanding obligations through compaction. Scope facts by project, revision and origin. A summary, generated test, model answer, empty suite or old receipt cannot establish acceptance. Recheck both target and preservation requirements after repair. |
| Cancellation and recovery | Revoked authority starts no further work. Reconcile lost returns before retry; restore no approval on restart. Keep logical completion distinct from exactly-once external effects. |

- [ ] **Exit:** discharge every declared in-scope obligation with a reproducible verdict and negative control, publish the correspondence argument, and list all exclusions. Keep `proved = false`. Report Rattle verdicts, AnTT admission, Blood finite checks, runtime tests and external review [individually](../STRATEGY.md#verification-levels).

### M8 — Complete the platform

- [ ] **Sessions and providers (W01, W03, W07–W09).** Stream complete structured calls safely, interrupt and switch providers with disclosure consent. Persist searchable sessions with resume, fork, export, deletion and project-scoped memory. The local workspace now records [per-phase counts and stop reasons](WORKSPACE.md#reading-model-usage), including failed calls. Reconcile each call against independent provider records in the evaluation harness.
- [ ] **Extensions and delegation (W10–W11).** Discover skills and tools on demand, verify updates and support rollback. Add cancellable jobs, read-only children with shared limits, MCP, plugins and hooks. Apply policy inside nested calls. Reject stale child results and report their cost.
- [ ] **Clients (W12–W14).** Version headless events and CI exits. Add ACP/editor, web and remote clients, selected image/PDF input, web research and disposable browser tests with separate network consent. Treat external content as data.
- [ ] **Exit:** replay the same approval, denial, partial response, cancellation, restart and recovery scenarios through every supported client. Publish unsupported combinations and missing integrations per workflow.

### M9 — Measure efficiency and reliability

See the [coding efficiency plan](../plans/coding-efficiency.md) for the forecast assumptions and implementation order. The [experiment register](../benchmark/REGISTER.md) tracks offline evidence and the prerequisites for each proposed comparison. Live M9 still requires a separate preregistration.

**Primary metric:** `1,000,000 × independently accepted changes / total inference tokens`. Count all attempts, failures, retries, summaries, reviews, repairs and children, including the final answer. Count cached input once. Report fresh input, cache, output, reasoning where known, actual cost, energy when measured, p50/p95 latency, human effort and first-attempt and three-run success separately. Missing usage blocks a full savings claim. Tokens per acceptance are undefined at zero acceptances. Grade the submitted diff independently on a clean tree; human approval remains separate.

**Experiment order** from the [research review](AGENT-COMPARISON.md#4-research-that-should-change-engineering-decisions): (1) separate observation retirement and completion guidance, (2) test cache-aware context under a separate serving protocol, (3) enrich search and diagnostics, (4) load skills and tools selectively, (5) validate edits deterministically, (6) preserve fixes during repair, (7) compare fresh read-only review at equal total budget, (8) test when to stop, (9) share revision-bound repository knowledge, (10) evaluate interrupted and continuous maintenance. Measure initial context, schema cost and requests before the first edit: retaining the first two inputs on the M4.3 trajectories [limits gains to about 2.9×](AGENT-COMPARISON.md#the-first-two-calls-set-a-limit).

| Proposed stage | Required evidence before advancement |
|---|---|
| Offline controls | The [scripted rehearsal](../benchmark/CONTEXT-FACTORS.md#offline-rehearsal) exercises the four settings on one toy project. Qualify each new task separately: broken original fails target, preserved behaviors pass, reference and alternate valid implementations pass. Reject plausible wrong, partial, regressing, empty, stale and altered-grader cases. Screen generated tests independently. |
| [Factorial calibration](../benchmark/CONTEXT-FACTORS.md) | 12 new tasks from ≥6 projects × 3 repetitions × cold/returning × 4 configurations = **288 attempts**. Both versus neither is primary. Calibration alone cannot change a default. |
| Matched pilot after recipe qualification | 15 multilingual issues plus five interactive tasks in split and concatenated forms × three repetitions × two clients (OpenRattle and OpenCode) = **150 sessions**. Match authority, hardware, model and total budget across turns. |
| Confirmation | Size for observed variability and repository clustering before sampling. Target ≥500 fresh tasks across ≥30 repositories, with sealed material, blinded review, separate interrupted and sequential tasks, and independent reproduction. |

Before any live study [register and freeze](AGENT-COMPARISON.md#new-benchmark-ladder) the code, gate, equipment, budget, eligibility, paired order, seeds, grader and task digests, analysis and stop rule. Require [Qwen4 35B main and draft weights](../benchmark/qwen4-35b.json), verified serving settings and separate `qwythos-35b` alias check. Never substitute Astra. Preserve all closed series, including failures and undefined estimates. Keep hidden checks outside the writer's reach.

| Planning targets vs frozen baseline | First | Longer term |
|---|---:|---:|
| Tokens per accepted change / efficiency | −20% / 1.25× | −90% / 10× |
| Unnecessary model requests / redundant reads | −20% / −40% | −60% / −90% |
| Median speedup | 1.5× | 3–5× |
| First-attempt / consistent three-run acceptance | +3–5 / +5 percentage points | +10 / +15 percentage points |
| Regression rate | −25% | −75% |
| Unsupported acceptance, unauthorized effects or lost edits on mandatory controls | 0 | 0 |

- [ ] **Decision:** use stock `7014f4e` for covered workflows. Freeze the first qualified baseline separately for each new capability. Require a positive paired 95% lower bound on savings in each primary stratum, no observed loss in acceptance, repeatability or blinded quality, a nonnegative lower bound on the acceptance difference and zero critical control failures before changing defaults. Keep repetitions together and cluster confirmation by repository. A claim of fewer errors requires a positive lower bound on the reduction of a predefined error class. A **10×** claim requires the lower 95% bound on the efficiency ratio to reach 10 on unseen repositories under the same gates. Never multiply separate gains.

### M10 — Qualify the release

- [ ] Close the [three release requirements](#production-release-gate). Publish the versioned workflow results, trusted boundaries, independent reproductions, long-session results and unresolved limitations. Require reproducible builds, signed artifacts, clean lifecycle tests and operating and recovery documentation per platform. A time limit can reduce the deliverable; it cannot close an evidence gap.

## Evidence to keep

| Artifact | Contents and use |
|---|---|
| Private journal | Ordered events, execution identities, candidate revisions, authorization, observations and usage. Store outside the editable project. Exclude secrets and minimize retained content. |
| Portable regression case | Versioned semantics, necessary input facts, first disagreement and a nearby control. Replay against the native implementation. Keep raw prompts, paths, arguments and outputs private. |
| Verification manifest | Source, binary, compiler, checker and model revisions; exact commands; exploration limits, counts, seeds, mutation results, assumptions, holes, axioms and exclusions. Generate it from the runs. |
| Change receipt | Base revision, patch and candidate digests, obligations, approvals, test identities and outcomes, independent review, unresolved items and acceptance decision. The verification pipeline issues it. |

When two histories share an export but require different decisions, save the pair, identify the missing fact and report insufficient evidence. Version the format before extending `dispatch-v1` to completion, caching or recovery. Preserve failure identity during shrinking and test that a second implementation can replay the result.

Report Blood's `Proved` with its finite model or history scope. Preserve `Bounded`, `Sampled`, `Violated` and `Unknown` separately. Report AnTT admission, Rattle compiler obligations, native comparisons and behavioral test outcomes independently. None establishes whole-agent correctness.

## How to decide whether a change helps

Use identical protections in all coding comparisons. Compare ordinary checks with Rattle implementing the same policy, then isolate completion checks, regression testing, repair, context selection, review, planning and concurrency. Measure Blood separately through added detection, reproducible counterexamples and CI cost. Keep the weakened REPL comparison confined to historical control research.

### Ponytail and code quality

The [offline input-cost control](../benchmark/README.md#ponytail-input-cost) measures the prompt overhead of one fixed transcript. In the [Qwen4 35B calibration](../benchmark/m0-qwen4-35b/), each arm passed 6/6 attempts and compact used 20.88% more tokens per pass. Keep Ponytail opt-in. The larger comparison below still requires held-out tasks and blinded quality review.

1. Compare the unchanged workspace prompt to the compact built-in instruction. Also measure the full upstream skill as a separate reference. Hold model, tools, memory, context, budgets and verification fixed. Include every input and output, cached usage, retries, review, tests and repair. Randomize arm order within each task and repetition. Freeze the task list, sample size and stopping rule before the first call.
2. Grade each final patch with independent hidden tests, previously passing tests, build, lint, types and blinded review of maintainability, validation, error handling, security and accessibility. Include simple fixes, cross-file work, migrations and ambiguous tasks. Reject weakened checks, missing actions and unrequested changes. Keep every timeout and failure in the denominator.
3. Primary efficiency measure: total tokens across all attempts divided by independently accepted changes. Report `100 × (1 − compact / stock)` with a paired task-level 95% interval. Also report input, output, acceptance, regressions, false refusals, latency and cost separately. Missing usage blocks a complete savings claim; zero accepted changes makes the ratio undefined.
4. Enable automatic use only with lower total tokens per accepted change, no new critical failures, no observed decline in blinded quality or acceptance and a paired lower confidence bound of at least zero for the acceptance difference. Otherwise keep the original default and publish the uncertainty. Never shorten a solution by dropping required checks.

**Planning targets relative to M0** (hypotheses to test):

| Measure | Initial target |
|---|---:|
| Independently accepted changes per attempted task | +3–5 percentage points |
| Total tokens per attempt, including review and repair | 5–15% fewer |
| Total cost of all attempts divided by independently accepted changes | 10–20% lower |
| Median end-to-end time | 5–10% lower; also report p95 |
| Unsupported acceptance on modeled negative fixtures | 0 |
| Applicable critical mutations detected for the intended reason | 100% |

Report paired task-level differences and confidence intervals, repetitions, timeouts, missing data, approval time and regressions. Separate first-attempt success from success after repair. Keep execution integrity and coding quality as separate results. Publish unfavorable outcomes and apply the stopping rule registered before the run.
