# OpenRattle roadmap

The [M0–M5 research milestones](docs/DEVELOPMENT-PLAN.md#milestones) met their fixture criteria. See the [live results](benchmark/README.md#workspace-results) and [offline verification record](docs/RESEARCH.md#m5-verification-record). The phases below track the broader work by subsystem.

The [M6–M10 plan](docs/DEVELOPMENT-PLAN.md#m6m10-delivery-plan) targets everyday OpenCode and Claude Code workflows. Use the [work board](plans/openrattle-2.0.md) for assignments and the [W01–W14 matrix](docs/WORKFLOW-EVIDENCE.md) for evidence and gaps. All three [release requirements](docs/DEVELOPMENT-PLAN.md#production-release-gate) remain open: comparisons on held-out repositories, signed packages tested through installation and upgrade, and independent security review.

## Product direction

OpenRattle is a coding agent built with Rattle. Its differentiator is not that the model is infallible or that every part of the program is already verified. The aim is to make the deterministic control plane explicit, testable and progressively machine-checkable.

The research question is whether those guarantees measurably reduce specific agent failures: invalid tool execution, confused call/result pairing, duplicate execution, budget overruns and unsafe approval transitions.

The [workspace agent](docs/WORKSPACE.md) exercises a narrow path across several phases. It runs the same `Loop::attempt` as the controlled research REPL. Its entry point, registry, per-request budget and execution permissions are separate. Existing pilot results do not measure this agent.

## Status key

- **Done:** present in the repository and described accurately below.
- **In progress:** implementation or reproducibility work exists, but the acceptance gate is not complete.
- **Planned:** not implemented yet.
- **Research:** requires design or empirical evidence before a commitment.

## Phase 0 — Runnable skeleton

**Status: prototype exists.**

- [x] Message types and text extraction.
- [x] A pure tool-loop module with tool lookup, dispatch, pending call IDs, completion and a turn counter.
- [x] Linux process-spawn prototype using FFI.
- [x] HTTP provider boundary and session loop.
- [x] Terminal REPL.
- [x] Smoke test against a local model, including text response, shell execution, file read and a multi-turn conversation.

**Gate:** a maintainer can reproduce the smoke test from a clean checkout. The setup script supplies the sibling sources; the compiler still requires a separate bootstrap. Offline replay works without either.

## Phase 1 — Reproducible development and evidence

**Status: in progress.**

- [ ] Make source and checker setup work from a fresh checkout without undocumented sibling directories.
- [x] Pin the Rattle revision and AnTT source stamp. CI builds the checker from source and records its binary digest.
- [ ] Verify the provenance and digest of any future distributed checker before execution.
- [x] Run the same AnTT checks locally and in CI.
- [x] Emit a machine-readable check record with checker identity, source revision, files, admitted declarations, rejected declarations, holes, flags and exit status.
- [x] Fail CI when an expected declaration is rejected, an unexpected hole appears, or a command fails.
- [ ] Keep checker admission, compiler verdicts, process exit codes and signed attestations as separate status types.

**Acceptance gate:** a contributor can clone the repository, run the documented command, and reproduce the recorded check against the same pinned inputs. Deliberately breaking a specification makes CI fail. The report states what it did not prove.

Related work: [PR #5 — reproducible AnTT checks](https://github.com/Zdgsd/OpenRattle/pull/5).

## Phase 2 — Specify and verify the tool-call state machine

**Status: selected implementation contracts and model theorems checked. The mapping covers registration, admission and completion on normal return.**

The core should be a pure state machine. It should not perform network, filesystem or process I/O.

Required properties:

1. **Known tools only:** an unknown name cannot produce a runnable dispatch.
2. **Unique call identity:** duplicate or empty call IDs are rejected within a turn and while calls remain outstanding.
3. **Exact result matching:** a result is accepted only for an outstanding call with the same identifier.
4. **Single completion:** consume each reservation once, even if a later call reuses the provider's identifier.
5. **Budget enforcement:** check a configured total before accepting each call and before starting a model round. Bound individual batches even when the user allows unlimited attempts. Never silently overrun a finite budget.
6. **Authorization:** a known tool is not automatically an authorized tool. Policy denial must not reach the runner.
7. **Terminal states:** success, refusal, tool failure, model failure and budget exhaustion have explicit, non-ambiguous transitions.

Work:

- [x] Write a state-transition table covering every accepted and refused transition — docs/TOOL-LOOP-TRANSITIONS.md.
- [x] Model selection of the tool name and prove that completion succeeds exactly on membership, including the empty list.
- [x] Specify the exact budget predicate and prove that a permitted `turn` keeps the cap fixed and stays within it.
- [x] Check first differences on recorded proposals and generate contrasts for the ID and budget rules.
- [x] [Replay observed Rattle states and verdicts against a finite Blood model](benchmark/conformance/). All 24 dispatch conditions were represented and all eight seeded implementation mutations were detected for the expected reason.
- [x] [Compare the same observations against Python](benchmark/conformance/#paired-comparison-with-python). Both checkers identified the same eight shortest counterexamples. The additional Blood check took a median 4.13–5.11 seconds locally, depending on the engine.
- [x] Share a checked attempt-spending contract across both controlled entry points. Check the edit authorization predicate and read-streak thresholds over explicit inputs.
- [x] Check [`Loop::complete` on normal return](docs/TOOL-LOOP-TRANSITIONS.md#completion-contract): preserve the registry, cap and spend, succeed exactly on membership, remove the first match in order and leave misses unchanged.
- [x] Derive the [model's decision and ordered ID list](docs/TOOL-LOOP-TRANSITIONS.md#completion-correspondence) from the generated completion postcondition. Check a wrong projection and a wrong byte comparison.
- [ ] Model the full state, including authorization, failure and missing-result transitions.
- [x] Connect [dispatch and charged attempts](docs/TOOL-LOOP-TRANSITIONS.md#admission-and-dispatch) to the model. Check the first matching program, payload, refusal precedence, ordered append and cut with unchanged state.
- [x] Prove [unique nonempty pending IDs, fixed registry and cap, and spend within cap](docs/TOOL-LOOP-TRANSITIONS.md#history-preservation) for finite chains of the specified `new`, `turn`, `attempt`, `complete` and `close_batch` normal returns.
- [x] Derive the [next verdict label](docs/TOOL-LOOP-TRANSITIONS.md#batch-reply) from a batch prefix and a matching normally returning library attempt, including refusal precedence and repeated cuts.
- [ ] Connect the gate driver to [batch closure](docs/TOOL-LOOP-TRANSITIONS.md#batch-closure) and handle late results after ID reuse across clients. The [instrumented gate](benchmark/test_batch_close.py) compares commands with library calls, including failed parses and omitted cuts. The local parallel read collector has separate runtime controls.
- [ ] Add negative controls for every invariant and close remaining obligations without unexpected holes or axioms.
- [x] Keep the package and REPL status unproved until the actual compiler verdict and implementation-to-contract relationship justify a stronger claim.

**Acceptance gate:** a reviewer can map every invariant to (a) a Rattle contract, (b) a checked proof obligation, and (c) a failing negative test when the invariant is intentionally broken. The [evidence table](docs/TOOL-LOOP-TRANSITIONS.md) lists the remaining gaps.

Related work: [issue #1 — core tool-call state machine](https://github.com/Zdgsd/OpenRattle/issues/1).

## Phase 3 — Permission and execution boundary

**Status: in progress for the workspace agent. The benchmark REPL still has an unrestricted shell.**

The workspace agent has no shell tool. It limits file access with directory-relative operations, requires interactive review of changes and runs a fixed Python test command only on an approved snapshot in Bubblewrap. The remaining gate includes hostile concurrent filesystem changes, more complete process lifecycle evidence and independent review.

A formally specified dispatcher is not a sandbox. Rattle does not automatically make an external command safe.

- [ ] Separate tool registration from authorization.
- [ ] Add explicit per-tool capabilities and default-deny behavior.
- [ ] Require human approval for high-impact operations.
- [ ] Bind approval to the exact command, arguments, working directory and relevant file changes; edits after approval require fresh approval.
- [x] Bind the two fixed [Python recipes](docs/WORKSPACE.md#python-change-checks) to their purpose, arguments, limits and executable contents. Recheck before launch and when assessing freshness. Libraries and atomic launch remain open.
- [ ] Confine filesystem access to an explicit workspace root, including symlink and path-traversal handling.
- [ ] Avoid sh -c for ordinary tools; prefer structured argv and narrowly scoped executables.
- [ ] Make shell use an explicit capability with a visible risk boundary.
- [ ] Filter environment variables and prevent accidental secret disclosure.
- [ ] Add process timeouts, output limits, cancellation and reliable child reaping.
- [x] [Record request, authorization, execution identity and result separately](docs/WORKSPACE.md#execution-journal-and-recovery) for workspace edits, undo and tests. Other calls have attempt summaries only.
- [x] [Collect independent full-file reads on request](docs/WORKSPACE.md#parallel-reads), check identities and recheck snapshots. [Bounded controls](docs/RESEARCH.md#m5-concurrency-and-recovery) cover both completion orders, interrupted writes and workspace client approvals. Keep one writer.

**Acceptance gate:** tests demonstrate that unregistered, denied, path-escaping, expired-approval and over-budget actions do not execute. The documentation accurately states which operating-system protections are still outside the program's guarantees.

## Phase 4 — Coding workspace

**Status: in progress.** One-file exact replacements and creation in existing directories are available. Undo is session-local and limited to the last 32 edits. A private Python checkpoint supports multi-file review, sequential promotion, manual reconciliation and reviewed rollback while the evidence is retained. Atomic cross-file transactions remain open.

Build coding-agent features on top of the policy and execution boundary:

- [ ] Workspace discovery and repository status.
- [x] File listing, bounded file reads and literal text search.
- [x] [Optional line ranges](docs/WORKSPACE.md#reading-by-line) on the existing read tool. [Scripted token counts](benchmark/README.md#m4-scripted-range-read-control) include the schema overhead.
- [x] [Recursive filename globs and lexical Python definition and reference search](docs/WORKSPACE.md#finding-files-and-python-names) within the visible workspace. The [local Python map](docs/WORKSPACE.md#map-and-plan-python-changes) also shows referencing scopes, top-level definitions and [absolute and package-relative import aliases](tests/test_map.py). General symbol resolution remains open.
- [x] [Optional reservation for a full read, edit, test and final answer](docs/WORKSPACE.md#reserving-time-to-verify) on finite Python requests. [Native and workspace controls](docs/RESEARCH.md#m4-verification-budget) include a cutoff inside a batch.
- [x] Structured single-file replacement with exact matching and reviewed application.
- [x] Diff preview before approval.
- [x] [Report Python change readiness separately from a model answer](docs/WORKSPACE.md#python-change-checks). Require current local evidence and invalidate it on a later edit, [changed recipe](tests/test_recipe_identity.py) or unsuccessful retry. Retained complete Python change decisions can be replayed offline.
- [x] [Review a staged Python diff against separate function checks](docs/WORKSPACE.md#stage-and-review-python-changes). Require fresh human approval for promotion and rollback. Acceptance covers only the reviewed examples.
- [x] [Reproduce a failing Python test and allow two attempts to repair a tested change](docs/WORKSPACE.md#repair-a-failing-python-test). Public failure feedback stays separate from developer grading. Broader project workflows remain open.
- [x] [Reopen a partial repair](docs/WORKSPACE.md#retry-a-saved-partial-fix) in a fresh, approved request. The saved version and its failed test must still be available. Full session restoration remains open.
- [ ] Atomic writes, backup or rollback behavior, and conflict detection.
- [ ] Explicit test/build command execution.
- [ ] Git diff and status summaries.
- [x] [Select a staged Python edit scope](docs/WORKSPACE.md#map-and-plan-python-changes) and refresh a dependency checklist against the retained diff.
- [ ] Multi-file task plans with per-step completion records.

**Acceptance gate:** a change is reviewable before it is applied, approval is bound to the exact patch, failed application leaves the workspace recoverable, and the agent reports the actual resulting diff.

## Phase 5 — Provider and protocol hardening

**Status: in progress.** The workspace agent supports Chat Completions with optional text streaming, non-streaming Responses and a subset of Anthropic Messages with function tools, plus optional stateless Astra generation over an authenticated local OpenCode v2 connection. The [protocol fixtures](tests/test_providers.py) include a NIM-style Chat request. Live compatibility is deployment-specific. The pilot provider retains its original wire dialect.

- [ ] Define a provider-neutral request and response model.
- [x] Require complete structured tool calls. The explicit Astra adapter requires a JSON envelope and never interprets ordinary prose as calls.
- [x] [Reconcile usage across the three direct protocols](tests/test_providers.py). Record [phase, reply outcome, provider time and stop reason](docs/WORKSPACE.md#reading-model-usage) for workspace turns, including the final answer, rejected replies and handled interruptions. Missing or contradictory totals withhold turn usage and throughput. Per-call billing reconciliation and accounting across delegated work remain open.
- [ ] Add streaming with explicit partial-message and cancellation states.
- [ ] Test malformed JSON, duplicate IDs, partial responses, provider timeouts and retry behavior.
- [ ] Keep provider parsing outside the verified core where possible; verify the validated data passed into the state machine.
- [ ] Make tool-call handling deterministic for a fixed provider response.

**Acceptance gate:** protocol tests cover malformed and adversarial responses, and no provider response can bypass the pure dispatcher or authorization gate.

## Phase 6 — Terminal experience

**Status: in progress.** The [Linux installer](README.md#install-the-linux-preview), `--settings` and `--tour` support a guided first run. The TUI has searchable [terminal preferences](docs/WORKSPACE.md#terminal-settings), live theme previews, a session dashboard, a read-only edit browser, a task checklist, transcript search and in-memory chat tabs. Both interfaces share Plan and Build modes, project memory, diff review, undo and local checks. `--ask` runs a single request. Durable chat resume and provider-side cancellation remain open.

- [x] Interactive TUI with task history, tool activity, scrollable review and request summaries.
- [x] Uncapped interactive turns, optional finite limits, provider-time output tok/s, selective project-note deletion, bundled ECC prompts and an opt-in Ponytail mode.
- [x] Diff review and approval interface.
- [x] Capture a content-minimized first dispatch difference per batch; replay saved cases and contrasts before the next session.
- [x] Compare a fixed read policy candidate to historical controls and require explicit selection.
- [ ] Evaluate skill usefulness, false pauses and the cost of automatic checks on independently graded tasks.
- [x] Display local replay status, AnTT scope and unproved boundaries on the dashboard’s Checks page.
- [ ] Session resume and cancellation.

The UI may remain partly or entirely outside the verified core. It must never display a stronger verification claim than the underlying evidence supports.

## Phase 7 — Evaluation and error-rate research

**Status: pilot recorded; offline decision replay implemented.** The separate [five-repetition follow-up](docs/RESEARCH.md#five-repetition-follow-up) did not confirm a task-level benefit. See [the pilot analysis](benchmark/REPLAY.md) and [next experiments](docs/RESEARCH.md). A controlled estimate of cost per successful change remains open.

M0 completed the [grader controls](benchmark/README.md#m0-workspace-grader-control) and [Qwen4 35B workspace calibration](benchmark/m0-qwen4-35b/). All three arms passed 6/6 small Python attempts. Compact Ponytail cost 20.88% more tokens per pass than stock. The broader quality comparison remains open.

In the [M3 comparison](benchmark/REPAIR.md), ordinary feedback recovered 6/6 seeded partial fixes. Targeted feedback recovered 4/6 with two false rejections and 48.69% higher token use per recovery. All final patches passed the independent audit. In [M3.1](benchmark/REPAIR.md#m31-results) both arms recovered 6/6, including two targeted trials with separately approved repeat tests. The reminder stays opt-in.

In the [M4 repository search series](benchmark/m4-qwen4-35b/), each configuration accepted 4/6 changes. The Python option gained two `cells` passes and lost two `valid_text` passes relative to filename search with pages. The comparison failed the predeclared quality margin. Keep the original defaults.

In [M4.1](benchmark/m4-1-qwen4-35b/), each configuration accepted 5/6 changes. Patches matched within all six pairs. One additional post-test batch stopped at the reserved final slot. The option failed the quality margin and stays off by default.

In [M4.2](benchmark/m4-2-qwen4-35b/), the returning stock arm failed both attempts on one task. The savings interval was undefined. In [M4.3](benchmark/m4-3-qwen4-35b/), compact context met the registered margin within a developer-supplied two-file plan. Both arms passed all 12 attempts and paired patches matched. Keep compaction opt-in. Broader repository quality and the effect of planning alone remain open.

The [M9 offline rehearsal](benchmark/CONTEXT-FACTORS.md#offline-rehearsal) separates retirement of tool output from the reminder to finish. It reconciles synthetic counts and audits each retained submission on one toy project. [Separate synthetic data](benchmark/CONTEXT-FACTORS.md#synthetic-analysis-controls) exercise paired analysis by project. The live comparison still needs sealed tasks, independent grading of real patches, blinded review, provider reconciliation, registration and a pinned deployment.

[M5](benchmark/README.md#m5-bounded-histories) met its fixture criteria on the current workspace entry points. Two lost returns remain inconclusive. Concurrency beyond the bounded read collector, production client parity and exactly-once external effects remain outside this evidence.

A lower error rate is a claim that needs an evaluation, not a slogan.

Build a fixed benchmark with versioned tasks and expected outcomes. Compare OpenRattle to a clearly identified baseline using the same model, prompts, repository snapshots, tool permissions and resource limits.

Track at least:

- task success and regression rate;
- invalid or unauthorized tool attempts;
- mismatched, duplicate or late tool results;
- budget overruns;
- failed or partial file edits;
- build/test failures after edits;
- proof-check outcomes and unresolved holes;
- human interventions and recovery success.

Report sample size, task mix, model/version, configuration and raw failure categories. Separate errors prevented by deterministic code from errors merely caught by tests or a human reviewer.

**Acceptance gate:** publish reproducible benchmark scripts and raw results. Do not claim that AnTT reduces coding errors until results support that specific claim.

## Non-goals

- Claim OpenCode compatibility for untested workflows or bypass Rattle to match a tool's behavior.
- Claim that a language, compiler, model or proof assistant is bug-free.
- Treat a manifest flag, badge, successful process exit or admitted AnTT declaration as a proof certificate.
- Execute arbitrary model-generated shell commands in a production or sensitive workspace.
- Claim that a proof validates the user's intent or the adequacy of a specification.
- Hide FFI, OS, provider, build-system or other trusted assumptions.

## Propose a roadmap change

Open an issue with the problem, the boundary it affects, a small testable proposal, relevant invariants and how success would be demonstrated. A roadmap item is not accepted merely because a model can generate a plausible implementation.
