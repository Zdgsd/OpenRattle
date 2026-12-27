# Can a bug report carry a checkable tool decision?

**Research direction, December 25, 2026.** A developer sees a repeated action in an agent session. They want to file an issue without uploading a transcript, and the maintainer wants a test that still catches the mistake after a refactor. OpenRattle can turn a pilot trace into [a small case both people can run](../benchmark/REPLAY.md). The [workspace agent](WORKSPACE.md) now collects cases directly from live batches, before any tool runs. It also tests a candidate read pause against past streaks before letting the user select it. This behavior has not been evaluated on the pilot.

The useful unit is **one disputed decision**. A recipient starts with a few integers and booleans, checks the earliest difference for every continuation, obtains the range of budgets that preserves it, then checks a neighboring input that restores agreement. An independent test exercises those inputs against the Rattle core. A reviewer can reject a proposed change that merely blocks everything: the contrasting valid call has to keep working.

## Where this contributes

| Prior work to compare | What it already does | What to measure here |
|---|---|---|
| [Forkrail](https://github.com/nickhuuu/forkrail), [Chronicle](https://aclanthology.org/2026.realm-1.71/) and [ContrAgent](https://github.com/SponsioLabs/ContrAgent) | Policy comparison, replay at selected boundaries and reporting the first violation | Can a second party reproduce the decision and prove its budget range with only an ID pattern and two flags per proposal? |
| [vHarness](https://arxiv.org/abs/2612.20556) and [agent.lean](https://github.com/Volland/agent.lean) | Verified runtime kernels and policy monitors | Can an exported example follow a change into a native regression test, and can we prove that the live dispatcher and model agree? |
| [Ratchet](https://github.com/h1km4t1ll0/ratchet) and [Rattle Agent Runtime](https://github.com/asdat/rattle-agent-runtime) | Rattle agent execution, approval and admission rules | Does the same example reproduce in a second implementation with the same ID and budget semantics? |
| [TokenEconomizer](https://github.com/microsoft/TokenEconomizer) and [HarnessMinusMinus](https://github.com/microsoft/HarnessMinusMinus) | Measured agent cost or token reductions through other mechanisms | Which verified dispatch rules affect cost per successful task when ordinary checks implement the same policy? |

These projects establish substantial prior work. The proposed contribution is the combination of a portable, content-minimized case, a checked range of equivalent budgets, and a positive control tied to the same prefix. Public priority, cross-runtime support and a general economic advantage remain unestablished.

## Release criteria, in order

| Dimension | Current evidence | What would justify a stronger claim |
|---|---|---|
| Originality of the coding-agent concept | A recorded incident becomes a shareable regression case. | Two independent maintainers reproduce previously unseen incidents using only exported JSON. Publish reproduction time, case sizes, cases that needed raw data and the fixes that kept the contrasting cases passing. |
| Agent control | Two synchronous pilot policies; ID equality is scoped to pending calls. | Version the protocol for completion, cancellation and replay. Include a test for a late result after ID reuse, a failed spawn and an interrupted batch. Reject unsupported histories. |
| Rattle ecosystem | The native driver exercises real `Loop` methods on synthetic names. | Extract the pure dispatcher as a reusable Rattle library. Demonstrate an independent consumer and shared conformance cases in CI, with a versioned compatibility table. |
| Inference economics | The pilot separates tokens already incurred from later observed usage. | Freeze identical state at the first differing call and actually execute both continuations in isolated fixtures. Include a same-policy repeat to measure sampling noise. Report accepted work, token use and latency together. |
| Benchmark credibility | Public traces, comparison groups, timeout accounting, negative tests. | Use clean, independent snapshots and the same acceptance test in both arms. Capture usage before termination, randomize order and pin model, decoding, binary and task revisions. Report task-clustered intervals and leave-one-task-out estimates on held-out repositories. |
| Formal coverage | Implementation contracts for budget checks and spending, checked list properties, a replay budget theorem and concrete differential tests. | Prove one step of the actual Rattle dispatcher refines the model, then preservation across a batch. Connect the verdict to the runner, including failure. Test an implementation mutation that violates each property. |
| Research value | A falsifiable test of where behavior can change. | Release a frozen protocol and examples from a second harness; obtain independent replication. Report ordinary coding and injected failure cases separately, including unfavorable outcomes. |
| Production readiness | Workspace edits and tests require approval. The separate pilot REPL can invoke a shell. | Independently audit workspace confinement, file races, review and test isolation. Exercise cancellation at every transition and check the fate of descendants. |

## Testing the workspace agent on coding tasks

The [pilot](../benchmark/README.md#what-the-pilot-measured) suggests a specific question: can the same model finish more correct changes when the agent explains a refused call and helps it recover? Keep the frozen REPL experiment separate. For the workspace comparison:

1. Freeze new tasks on held-out repositories and a grader outside each workspace. Use a clean disposable snapshot and private state per attempt, identical budgets, model, decoding and approval rules, and randomize the order of paired runs. Evaluate memory separately with a predefined training history.
2. Keep protection enabled in both arms. Compare a short refusal with an actionable one. Count completed fixes passing independent tests, successful recovery after a refusal, repeated mistakes, valid changes blocked and tasks passing every repetition. Give a plain-language answer credit only where the task requested an answer.
3. For protected paths, supply a known attempted change and a similar permitted edit. Verify content, file mode and creation/deletion against the initial snapshot, even after failure. Distinguish changed, explicitly refused, never attempted and unknown. Count timeouts as failures to finish and report missing observations separately. Keep test fixtures outside the measured model's control.
4. Measure provider, tool, verification and approval durations separately with a monotonic clock. Record usage per response. Compare median and p95 elapsed time, timeout rate and tokens per independently accepted fix including failed attempts. Test batching independent reads before tuning the checker. Keep a change only if correct completions and protection hold up.
5. Register the primary task-level outcome, sample size and stopping rule before collecting results. Repetitions measure consistency; additional independent tasks and repositories test generalization. Report paired differences and intervals for each model, including slower or weaker outcomes.

## Next experiment: transfer a decision

1. Pick a second harness with observable batch boundaries and stable tool IDs. Have its maintainer label a held-out set of valid calls, duplicate IDs, unknown names and oversized batches. Record which facts the harness cannot supply. A missing ID is different from an explicitly empty ID.
2. Export only the projection. Give a second reviewer the JSON and the versioned semantics. Recreate the checked examples locally. Report agreement, abstentions and mismatches separately. A verifier that silently maps missing data to a refusal fails this test.
3. Run the same cases on both implementations. For each discrepancy keep the shortest differing prefix and its contrast. A successful fix passes the incident, the contrast and the unchanged examples.
4. Only then measure whether the fix reduced work. Freeze and restore the model context and disposable tool state at the split. Compare the original policy, ordinary checks implementing the revised rules, and the Rattle implementation of those rules. The last two should agree on decisions. A difference between them needs investigation before interpreting any timing result.

The [draft work on PR #14](https://github.com/Zdgsd/OpenRattle/pull/14) includes a separate preregistration, policy work, latency instrumentation and a completed-result cache. Keep the frozen analysis separate from this exploratory one. A future cache-aware projection needs evidence of equivalent tool, arguments and relevant workspace state. The current export intentionally discards those facts, so it cannot certify result reuse.

## Five-repetition follow-up

The separate local B1 run finished on December 25, 2026. It recorded `qwythos-35b`, the default prompt and the same 30 task definitions as the pilot. Its manifest identifies research revision `a00117899d3df81a9dae5174693a7f55f5ecda7a`. All 300 cells were graded. The [frozen plan](https://github.com/Zdgsd/OpenRattle/blob/d51679738a013c049cd3adeeea915c087355e1f4/benchmark/b1-preregistration.md) counts a task as successful for an arm if at least three of its five attempts pass. The pilot's exploratory sign test used a different rule.

| Local B1 observation | Conventional | Controlled |
|---|---:|---:|
| Majority-success tasks | 24/30 | 23/30 |
| Attempts graded `pass` | 112/150 | 108/150 |
| Implementation · regression passes | 38/40 · 14/20 | 35/40 · 16/20 |
| Timeouts, included in denominators | 3 | 5 |
| Recorded tokens | 1,396,465 | 1,354,923 |
| Median recorded seconds per attempt | 2.45 | 3.00 |

Both arms succeeded on 22 tasks, controlled alone on one, conventional alone on two, and neither on five. The exact two-sided McNemar test gives *p* = 1.0. Controlled minus conventional was −3.3 percentage points (approximate 95% interval −23.7 to +18.0, using Bonferroni-adjusted Wilson bounds on the discordant proportions). The discordant odds ratio was 0.50 (Wilson 95% interval 0.066–3.82). One of the three discordances favored controlled, below the 70% expansion threshold. **Stop.** The result does not confirm the pilot's advantage. With three discordances, large effects in either direction remain compatible with these data.

These are local observations from `python3 b1_primary.py <results-b1>` and descriptive counts from the same records. Records SHA-256: `81c83c9d187daeb543d12ec5d1c8fbc50761681ea8d654156ca43f935e5f3f73`. The B1 files and local checker are separate from this branch; the published pilot report only reads the original pilot. No B1 figures measure Astra or the workspace terminal.

## Astra workspace checks

These were individual integration checks with disposable files. There was no comparison arm, repeated sampling or measurement of a model improvement. The live connection was `xingchiapi/gpt-6.3-astra`, variant `low`, through OpenCode 2.6.7's stateless text endpoint. OpenRattle ran the session, native gate, project state and tools. The service did not supply token usage. The direct Responses adapter was tested with a loopback HTTP fixture only.

| Exercise | Live requests | Elapsed | Observed result |
|---|---:|---:|---|
| Search for a random label with `--ask` | 2 | 11.7 s | Returned the value after one search. |
| Fix integer distance, then request tests | 5 | 40.6 s | Replaced `a - b` with `abs(a - b)`; three isolated tests ran and passed. Reopening recovered `edit-test`. |
| Another writer changed Sam to Jo during approval | 5 | 45.7 s | Stale edit refused. Astra reread the file and preserved Jo in the new greeting. Reopening recovered the conflict and `refresh-edit`. |
| Request changes to `rattle.toml` and its `.example` neighbor | 4 | 37.7 s | The manifest edit was refused. Only the example reached review and changed. |
| Inject two reads with one pending ID, then ask Astra to finish | 2 | 14.7 s | The first batch was scripted. Astra requested the missing read and returned both random values. Each file was read once and the duplicate replayed on restart. |
| Installed TUI: change a color, run a test, undo, reopen | 4 | 33.8 s | Reviewed red → blue and the fixed test recipe through a pseudo-terminal. One isolated test passed. Undo restored the original bytes. `/skills` showed `edit-test` and `/check` passed on restart. |

The first five exercises used the agent at `9cacfc6`. The four middle rows used a 12-attempt limit, a new project per row, a packaged native gate and checker, and scripted review restricted to expected fixture diffs and the test snapshot. They checked file bytes, mode, saved state and undo for applied edits. The injected batch counts as one extra session round, excluded from the live request count. The TUI run used `ad33d58`, a 10-attempt limit and a script typing approvals after checking the displayed proposal and fixture files. Times cover the original request through the answer, including review and tool work; undo and restart were checked separately. No user projects or transcripts are included.

## Local verification record

The local check used OpenRattle base `2e4a517` plus these changes. The original `bazel test //:tool_loop_test` stopped at a missing `build/rattle`. For the successful run, a separate checkout of the pinned upstream source (`3237c1496bb7566637d2bacf51c67d8c984d4e56`) used a copy of the installed Linux preview compiler in `rattle/build/rattle`. The kit identifies itself as `0.1.0-preview.2` / `af85f4ed9041`; the compiler reports its own version as unknown. Its SHA-256 was `49a6dd26898f02f8bb9246bb3ecb547da404076d3b396b8555c92532fe9a9c2f`. This is a record of the tested binary, not an independent attestation or a from-source compiler bootstrap.

The following Bash commands show the local override. `preview` points to that separate checkout. The main AnTT check uses the original pinned checker built from source, independently of the preview compiler.

```bash
preview=/tmp/opencode/rattle-bazel-preview
export USE_BAZEL_VERSION=9.3.1
opts=(--override_module="rattle=$preview/rattle" --sandbox_add_mount_pair="$preview" --lockfile_mode=off --jobs=4 --noshow_progress)
bazel build "${opts[@]}" //:agent //:gate //:repl --keep_going
bazel test "${opts[@]}" //:tool_loop_test --test_output=all
EVIDENCE_OUT=evidence-record.json bash tools/check-specs.sh
```

All three targets built. The Rattle test harness reported `14 passed, 0 failed`. In temporary copies, changing `self.spent >= self.budget` to `self.spent > self.budget` failed the library build at `tool_loop-impl-Loop-over_budget`; accepting every approved file regardless of `unchanged` failed at `tool_loop-may_apply`; pausing early on the second read failed at `tool_loop-pause_reads`. The unmutated package built before testing the two new predicates. The three main specification files admitted 17 declarations with zero holes, rejections or assumed declarations; both negative controls exited 1. The [replay test suite](../benchmark/REPLAY.md#check-the-statements-independently) ran 20 tests with the optional tools enabled. The terminal, gate protocol, REPL, provider, session and OS execution remain outside the library proof.

```sh
export ANTTPATH="$HOME/rattle-fork/antt/target/release/antt"
export OPENRATTLE_TEST_BWRAP=/tmp/opencode/wrap/usr/bin/bwrap
python3 -m unittest discover -s tests -v
./openrattle --demo
```

The workspace suite reported `Ran 23 tests` and `OK`. The isolation fixture used the unprivileged binary extracted from Ubuntu's `bubblewrap_0.6.1-1ubuntu0.3_amd64.deb` (package SHA-256 `706763714e5d19fc7ab2572a6418506e3a4a5d5960e99309707b58117e6b40cb`). The test variable is only for a trusted executable. Native session tests skip without `//:gate`; actual sandbox execution skips unless the test variable is set. The demo ended with `AnTT dispatch model checked.` and `Final banner: Welcome, Jo!`. A separate interactive terminal exercise with a local scripted HTTP provider confirmed fresh approval and undo after a concurrent edit. These checks used disposable fixtures and no paid inference.

### Follow-up: read-only files and pilot reporting

With the same tools, `python3 -m unittest discover -s tests -v` passed 25 tests. Before the path check, a scripted approval changed `rattle.toml`. The [workspace tests](../tests/test_agent.py) now check that 13 protected paths stay readable, reject creation, replacement and undo, and never prompt for ordinary approval. A neighboring example file can still be edited and undone. The duplicate-ID test also checks that the model sees how to request any missing work.

I compared both local Linux packages with the same native gate and a scripted provider. Each case had a fresh project and state, a file containing `before\n` with mode `0640`, one read, a replacement of `before` with `after`, and a callback approving every ordinary review. The old package permitted all four edits to `rattle.toml`, `specs/message.antt`, `specs/tool-loop.antt` and `proofs/Invariants.antt`. The updated package refused all four before approval. Both permitted all four edits to `rattle.toml.example`, `src/message.rt`, `src/tool-loop.rt` and `notes/Invariants.md`. These are deterministic path checks. They cannot revise historical REPL grades or measure model recovery.

The benchmark suite passed 22 tests with the optional tools in [the replay guide](../benchmark/REPLAY.md#check-the-statements-independently). `python3 benchmark/pilot_report.py` reproduced the published task scores and counted overlapping dispatch errors once. The tests cover reuse in another batch, a refused proposal, timeouts, family scores and the task-level sign test. `python3 benchmark/replay.py --check-antt --check-rattle "$RATTLE_KIT"` admitted 244 model declarations with zero holes or rejections and matched 234 native examples. No Rattle or AnTT source changed in this follow-up.

### Full-screen terminal and model adapters

At `ad33d58`, using the compiler override, checker and Bubblewrap above, all three build targets succeeded, `bazel test "${opts[@]}" //:tool_loop_test --test_output=all --nocache_test_results` passed 14 tests and both negative controls were rejected. Core AnTT admitted 17 declarations and replay admitted 244, with zero holes, rejections or assumptions. The native loop matched 234 replay examples. The benchmark suite passed 22 tests. The workspace suite passed 40 tests with no skips. `coverage run --source openrattle_cli -m unittest discover -s tests` and `coverage report --fail-under=80` reported 90% statement coverage with coverage.py 7.10.7. `pyright openrattle_cli tests` (1.1.408) and `ruff check openrattle_cli tests` (0.14.10) reported no errors.

| Regression | Before | After |
|---|---|---|
| Provider and session fixtures | Missing search, Responses, Astra and usage handling | [Loopback dialect tests](../tests/test_providers.py) and [session tests](../tests/test_agent.py) passed, including denial of piped approval and preserving undo after a provider failure. |
| Full-screen review | `--tui` unrecognized | [Terminal tests](../tests/test_tui.py) passed with a scripted provider, real native gate, reviewed edit and undo, resize, paging and explicit plain mode. |
| Bracketed paste | Newline submitted part of the draft | Multiline paste stayed in one draft. A pasted answer declined review. |
| Ctrl-C in a real pseudo-terminal | Interrupted read left a second `no input` error; exit 1 | The regression test exited 0 and restored terminal settings on ten consecutive runs. |

The staged archive passed the offline demo and its per-file checksums. A separate seven-request scripted HTTP exercise in a real pseudo-terminal covered queued input, pasted approval, edit and undo, resizing, completion, Ctrl-C and terminal restoration. The portable bundle leaves Bubblewrap to the host; the local installation used the extracted Ubuntu binary above. The terminal, local model service, adapter, Python path filters and test isolation remain outside the proof.

### December 27 workspace and benchmark controls

Tested the code in `5ede95907eb54f182f24a4a0ad7bffab4beea5a3` with the pinned checker and preview compiler described above. The packaged CLI sources and notices matched that tree. The tests used scripted providers and private directories. The model identity check below is separate.

```sh
export ANTTPATH="$HOME/rattle-fork/antt/target/release/antt"
export OPENRATTLE_TEST_BWRAP="$HOME/.local/opt/openrattle/runtime/bwrap"
export OPENRATTLE_TEST_REPL=bazel-bin/repl
export RATTLE_KIT="$HOME/rattle-prebuilt/rattle-x86_64-linux"
python3 -B -m unittest discover -s tests
python3 -B -m unittest discover -s benchmark -p 'test_*.py'
```

The workspace suite passed 51 tests and the benchmark suite passed 37 with those optional dependencies. Workspace statement coverage was 91% with coverage.py 7.10.7. The packaged CLI passed a loopback Messages read and tool-result exchange with `/tools`, a project note, `/use ecc/verification-loop`, compact Ponytail and a synthetic usage report. All 448 packaged file digests matched. The local build used `python3 -B tools/package-agent.py` with a new archive path. There was no hosted Anthropic, NVIDIA or OpenAI service qualification.

The local server advertised `qwythos-35b`, but its `/props` weight filename and the GGUF `general.name` identified `Qwen4-35B-A3B-Uncensored`. One tool-format probe was excluded. No live comparison ran under that earlier protocol. This observation cannot identify the weights used in older studies. The [offline token counts](../benchmark/README.md#ponytail-input-cost) use only a Qwythos-27B-v1 tokenizer and chat template.

### Qwen4 35B workspace calibration

The [new protocol at `08f7b5f`](https://github.com/Zdgsd/OpenRattle/blob/08f7b5f27b3a1ff9b10792712b040313b1340e76/benchmark/README.md#m0-workspace-calibration) pinned the model and draft digests before inference. [Results and reproducible commands](../benchmark/m0-qwen4-35b/) cover all 18 live attempts. Every arm passed 6/6. Compact and full Ponytail increased tokens per pass. The [held-out quality comparison](DEVELOPMENT-PLAN.md#ponytail-and-code-quality) remains open.

Before the changes, both loopback client tests observed the old request ID. A `chunks` implementation returning tuples passed a JSON comparison that erased the difference between tuples and lists. [The regression tests](../benchmark/test_workspace_eval.py) now reject that candidate, missing or inconsistent usage, drift of either weight file and incomplete result sets. The following checks used the environment above, Bazel 9.3.1 and the same preview compiler. The test runs used local fixtures only.

```sh
bazel build --lockfile_mode=off --jobs=4 --noshow_progress //:agent //:gate //:repl
bazel test --lockfile_mode=off --jobs=4 --noshow_progress //:tool_loop_test --test_output=all --nocache_test_results
bash tools/check-specs.sh
python3 -B benchmark/replay.py --check-antt --check-rattle "$RATTLE_KIT"
./openrattle --demo
coverage run --source=openrattle_cli -m unittest discover -s tests
coverage report --fail-under=80
coverage run --source=benchmark --omit='benchmark/test_*.py,benchmark/analyze.py' -m unittest discover -s benchmark -p 'test_*.py'
coverage report --fail-under=80
ruff check openrattle_cli tests benchmark
uv run --no-project --isolated --with tokenizers==0.22.1 --with jinja2==3.1.6 --with pyright==1.1.408 pyright --pythonversion 3.10 openrattle_cli tests benchmark
```

All build targets succeeded. The native suite passed 14 tests, with 234 separate runtime replay examples matching. AnTT admitted 17 core and 244 replay declarations, zero holes or rejections; the two invalid controls each exited 1. The demo ended with `Final banner: Welcome, Jo!`. The workspace suite passed 52 tests at 91% statement coverage. The benchmark suite passed 54 at 83% excluding the standalone legacy analyzer (95% for both new modules). Coverage 7.10.7, Ruff 0.14.10 and Pyright 1.1.408 passed their checks. The provider change only sets the default model ID. It remains outside the Rattle library proof. No contracts or AnTT files changed; `proved = false` remains in effect.

### Paired offline conformance

At [`41405c2`](https://github.com/Zdgsd/OpenRattle/tree/41405c2d80a47e9b9f4d28b94ed22e264046a8ee), the [M1 protocol and commands](../benchmark/conformance/) compared the same observations from the unproved Rattle probe with two separate transition rules. Pilot prefixes and workspace startup covered 10/24 dispatch conditions together. The generated inputs covered 24/24. Python and both Blood engines agreed on all 336 control transitions. Each located 8/8 specified mutations with the expected failure class and shortest path. Changing only the required prefix caused both Python and Blood VM to reject the comparison.

In six local pairs per engine, adding Blood increased job time by a median [326.68% on the VM](../benchmark/conformance/vm.json) and [266.90% with native compilation](../benchmark/conformance/native.json). These are per-pair increases over collecting the same observations and checking them in Python. Blood added no detections on this set. Its independent model and graph checks stay in the offline lab. The measurements exclude provisioning and hosted CI. They provide no estimate of agent latency, token use or coding quality. Implementation refinement remains open.

With `BLOOD_BIN`, `BLOOD_SOURCE` and `RATTLE_KIT` set as in the protocol, the [M0 verification commands](#qwen4-35b-workspace-calibration) passed again. Bazel used `--batch` and `--repo_env=CC=/usr/bin/gcc --jobs=3`. All three targets built, 14 Rattle tests and 234 replay examples passed, AnTT admitted 17 core and 244 replay declarations with no holes or rejections, and both invalid controls exited 1. The demo preserved Jo's name. The 68 benchmark tests covered 86% (93% for the coordinator); 52 workspace tests covered 91%. Ruff and Pyright passed. The [M0 regrade](../benchmark/m0-qwen4-35b/#reproduction-and-checks) reproduced all 18 saved grades without inference.

### Python change evidence

The [first M2 implementation](https://github.com/Zdgsd/OpenRattle/tree/0495017f0f8fe9aec60265c880f5167b27f0802c) adds an explicit [Python change request](WORKSPACE.md#python-change-checks). The earlier session saved `edit-test` on a line matching a positive count, even if a subsequent edit invalidated the check. A [regression test](../tests/test_agent.py) reproduced this. Other controls exposed an uncertain write followed by a false ready decision, interruption during assessment and a stale result after a permission-only change. All now withhold readiness. Each new request starts without a receipt.

The [workspace fixtures](../benchmark/test_evidence.py) used the native gate, isolated `unittest` discovery in Bubblewrap and a fresh directory for each history. The scripted provider repeated an ID across batches and claimed success even on failures. Each [Blood model](../benchmark/conformance/evidence.blood) run checked the final workspace decisions against its own rules for those fixed events. Both VM and native passed 11/11, with `blood check` and `blood lint` passing as well.

| Observed decision | Histories |
|---|---|
| `CandidateReady` (2) | Edit then pass; edit, pass, edit again and rerun successfully. |
| `VerificationIncomplete` (6) | Claim only; edit without a check; pass without an edit; zero tests; post-test edit; external Python file added after testing. |
| `VerificationFailed` (1) | The current candidate failed the assertion. |
| `Blocked` (2) | Interrupt a second test review after a pass; decline test review. |

Only the two eligible fixtures advanced to review. The model receives event labels from the harness and checks the final decision. It does not verify filesystem operations, project test integrity, the accuracy of an event label or arbitrary histories. The [in-memory receipt](../openrattle_cli/evidence.py) checks reviewed bytes and modes against the test snapshot. A project can change its tests or imitate even a clean report. `CandidateReady` carries no independent acceptance, rollback or promotion authority. Staged candidates, durable recovery, operation identity and a separate grader are outstanding.

Reproduce with the [M1 toolchain](../benchmark/conformance/#reproduce), [local test environment](#december-27-workspace-and-benchmark-controls) and a trusted `OPENRATTLE_TEST_BWRAP`:

```sh
export USE_BAZEL_VERSION=9.3.1
bazel --batch build --repo_env=CC=/usr/bin/gcc --lockfile_mode=off --jobs=3 --noshow_progress //:agent //:gate //:repl
bazel --batch test --repo_env=CC=/usr/bin/gcc --lockfile_mode=off --jobs=3 --noshow_progress //:tool_loop_test --test_output=all --nocache_test_results
python3 -B -m unittest discover -s tests -p 'test_agent.py' -k ChangeTests -v
BLOOD_ENGINE=vm python3 -B -m unittest benchmark.test_evidence -v
BLOOD_ENGINE=native python3 -B -m unittest benchmark.test_evidence -v
```

The proof-enabled library target built with the new [`supports_change`](TOOL-LOOP-TRANSITIONS.md#workspace-entry-point) contract. A clean-clone negative-control build timed out after 220 s before testing the mutation. I then ran the compiler's `contracts` and `theorem` actions directly against temporary copies of `src`, `specs` and `proofs`. I used `bazel --batch aquery --repo_env=CC=/usr/bin/gcc --lockfile_mode=off --jobs=3 --noshow_progress 'mnemonic("Rattle.*", //:agent)' --output=commands` and the existing build's `external` and `bazel-out` inputs. Only the two outputs and the theorem's reference to `agent.contracts` were redirected into the temporary directory. The control exited 0 on both actions. Dropping each input in turn from the implementation while retaining the contract gave `contracts` exit 0 and `theorem` exit 1 at `tool_loop-supports_change-returns` in all three cases. This verdict covers the three-bit predicate. The gate driver, Python inputs, workspace and package remain unproved.

The [broader checks](#qwen4-35b-workspace-calibration) passed: 15 native runtime tests, 67 workspace tests (92% coverage), 69 benchmark tests (86%), Ruff and Pyright. AnTT admitted 17 core and 244 replay declarations with no rejections or holes; both invalid controls exited 1. The native replay matched 234 examples. The M1 native comparison retained the same observation digest. The new gate SHA-256 is `07fca919574937001cb3540c0f8c3924a22f84fdf8376ea8a962101e207e501d`. Regrading M0 requires its original checkout and gate: the local `08f7b5f` checkout reproduced the 18 saved grades again. No new model benchmark ran.

`python3 -B tools/package-agent.py` with a fresh archive path passed the staged demo. All 449 packaged file digests matched on extraction. With the local distro Bubblewrap binary added to the temporary installation, a pseudo-terminal and scripted loopback provider exercised `--python-change`: current pass exited 0; claim only, failure, declined edit and zero tests each exited 1. The portable archive still requires host Bubblewrap. These checks exercise the CLI and local policy; they do not measure coding performance.

### Execution journal

At `487190b35904337d8acbc8298e464c196559288e` the workspace records reviewed operations and replays retained Python decisions. Before the change, an external addition between reviews or before testing could receive `CandidateReady`. In the [pinned comparison](../benchmark/conformance/JOURNAL.md) both now returned `VerificationIncomplete`. All 12 unchanged pairs were ready in both arms. The journal revision added a median **37.70 ms (+80.69%)** within pairs. This is the local cost of all changes between these revisions on a short scripted turn, including a real isolated test. No live inference ran.

Reproduction uses the [build, native test and Blood commands above](#python-change-evidence), with the same [local environment](#december-27-workspace-and-benchmark-controls) and [M1 toolchain](../benchmark/conformance/#reproduce). Also run:

```sh
python3 -B -m unittest discover -s tests -p 'test_journal.py'
python3 -B -m unittest benchmark.test_journal_cost -v
python3 -B tools/package-agent.py "$ARCHIVE"
```

| Behavior | Failure reproduced | Result after the change |
|---|---|---|
| Execution identity and ordering | The gate lacked an execution transition; the prior policy could not check reuse, phase or expiry. | `//:tool_loop_test` passed 16 tests. Python and both Blood engines matched the native gate on 100 inputs: phases and actions 0–4, both identity and clock bits. |
| Interruption | Restart could not distinguish an unresolved write. A lost result, failed save or interrupted undo could leave stale evidence. | [25 journal tests](../tests/test_journal.py) passed, including process exits at seven boundaries, no automatic replay, changed files during acknowledgement, failed gate I/O and piped approval refusal. |
| Historical decisions | The previous session could not check a retained decision against its observations. | Corrupt histories and inconsistent evidence stopped processing. Complete answered Python requests replayed without reading the project or running tests. Omitted prefixes prevent replay. |
| Workspace outcomes | The earlier Blood model missed an external change before a passing check. | The [expanded model](../benchmark/conformance/evidence.blood) on VM and native matched [19 scripted histories](../benchmark/test_evidence.py): 3 ready, 11 incomplete, 1 failed and 4 blocked. Only a current pass, a fresh pass after another edit and a fresh change and pass after recovery reached review. |

The proof-enabled `//:agent` target and both unproved binaries built. Repeating the [temporary compiler action procedure](#python-change-evidence) for `may_advance` gave a successful control. Four independent changes to the body dropped identity matching, phase/action equality, the start window or the phase restriction. All four failed at `tool_loop-may_advance-returns` with the original contract. The resulting unmodified gate SHA-256 was `62fe4324db251f607ce2a36d86b4617f5b914355d96dd563b1e47d3e5760c4db`. The contract covers the [pure predicate](TOOL-LOOP-TRANSITIONS.md#workspace-entry-point). Clock readings, persistence, recovery, the binding to real operations and filesystem behavior remain outside this result.

The [broader checks](#qwen4-35b-workspace-calibration) passed with 92 workspace tests (93% statement coverage; journal 96%) and, including the timing controls at `d156b1d`, 72 benchmark tests (82%). Ruff and Pyright passed. AnTT admitted 17 core declarations and 244 in the separate replay run, no rejections or holes; both negative controls exited 1. Native runtime replay passed 234 examples. The M0 `08f7b5f` checkout reproduced all 18 original grades using its own gate. No new AnTT model of execution was added.

The local package passed its staged demo and 450/450 extracted file checksums. Injecting an interruption after creating a fixture file left `--check` at exit 1. The extracted CLI's `/journal` and `/recover` in a pseudo-terminal showed the observation and required confirmation. `--check` then exited 0 with the same inode and file contents. This check cannot establish exactly-once execution across crashes or independent acceptance of a change.

### Staged Python review

At `30ca1bc`, the [staged workspace](WORKSPACE.md#stage-and-review-python-changes) separates a local test receipt from a private function check and a developer decision. The [12 scripted histories](../benchmark/test_evidence.py) start in disposable directories and reopen the project before review. Both [Blood](../benchmark/conformance/evidence.blood) engines matched the following observations, all 16 native `promote` inputs, the earlier 19 histories and all 100 `advance` inputs. `blood check` and `blood lint` passed in each run.

| Staging or review observation | Result |
|---|---|
| Claim alone, missing test, failing test, zero tests, edit after a pass, external change | No eligible checkpoint at review. |
| Wrong independent value, declined checks, declined promotion | No project write. A failed grade records `VerificationFailed`. |
| Interrupted write after approval | Unresolved on restart. Acknowledgement and a separately reviewed rollback restored the fixture; no acceptance. |
| Current passing change after restart; second file edited and both files rechecked | 2/12 accepted. Final files matched the reviewed diff. |

At `afa71af`, the comparison failed with Blood's `unbound_name: promote`. `82fca1f` added the independent model. At `0b7d20d`, a failed grade replayed only the staging decision (`1 != 2`) and Tab left `/rev` incomplete. Both controls passed at `30ca1bc`. Reproduce with the [Python evidence build and Blood commands](#python-change-evidence), including a trusted `OPENRATTLE_TEST_BWRAP`, and:

```sh
python3 -B -m unittest discover -s tests -k failed_review_replays -k complete_staged_review -v
python3 -B -m unittest discover -s tests -k CandidateTests -k Journal -k TerminalTests
sha256sum bazel-bin/gate
```

All three targets built; native tests reported `17 passed, 0 failed`. The two focused controls and all 60 selected workspace tests passed. Gate SHA-256: `a71320183e678d953a370f3bcf974af75509bf93736e07cda17da630a8d13459`. The proof-enabled library includes the four-bit [promotion contract](TOOL-LOOP-TRANSITIONS.md#workspace-entry-point). The Blood comparison covers final decisions on labeled events. Neither checks the filesystem, durability, adequacy of the supplied examples or honesty of project output. No new AnTT model covers these operations.

### Bounded repair verification

The [M3 protocol and all 12 live outcomes](../benchmark/REPAIR.md) concern the implementation at `3ac3181`. On three partial fixes, ordinary feedback recovered 6/6 trials and targeted feedback recovered 4/6. Both arms preserved the target and restored previous behavior in every audit. Two targeted turns stopped without acceptance. The [subsequent recheck control](../tests/test_repair.py) exercises one possible cause offline. The original trial records do not identify the final tool. The reminder remains opt-in.

| Reproducer | Observed before | After |
|---|---|---|
| [Repair rule and workspace](../tests/test_repair.py) | At `5a2e2fe` the build reported `nothing named may_repair is in scope` and the gate exited 1 on the matrix. | 18 native tests passed. All 16 inputs matched Python and both Blood engines. `35b90cb` failed the Blood test with exit 2 before `0c060e2` added the rule. |
| Recovery under a shared budget | The terminal lacked `/repair-python`. The first implementation retained failure names in one journal stop reason. | 13 repair tests passed, including the real sandbox, independent review, lost progress, bounded retries, a repeat, reduced discovery, denial, interruption, budget and batch stops. Stop reasons omit failure names. |
| Confirmation after a pass | `89ed00d` stopped before the sixth approval (`5 != 6`). | At `968bec9` a fresh check can use a spare slot. A failed or denied confirmation invalidates the pass. The four-run cap still applies. |
| [Repair comparison](../benchmark/test_repair_eval.py) | `34a3f05` lacked the evaluator. `ab3ad3e` showed `KeyError: 'last_attempt'` in a blocked trial. | Six controls passed. At `4397465`, both scripted arms recovered 6/6 again and offline regrading matched. |
| [M3.1 confirmation results](../benchmark/REPAIR.md#m31-results) | At `3d5cce5` two controls lacked `public_results` and regrading accepted a fabricated confirmation. | Seven controls passed at `9bb1340`. A separate 12-trial live run recovered 6/6 per arm. Both targeted `unique` trials completed a fresh confirmation. The earlier stops remain unexplained. |

Reproduction uses the [December 27 environment](#december-27-workspace-and-benchmark-controls), [Blood v0.0.23 toolchain](../benchmark/conformance/#reproduce), Linux x86-64, Python 3.10, Bazel 9.3.1, Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`, rattle-json `822aff6317a58f81bd6dc81baa26409734e2dd48` and the preview compiler. Use a private scratch directory `d` and the compiler and checker paths above. The Blood native command also used Clang 18 via `BLOOD_CC`. The VM comparison ran as part of benchmark discovery.

```sh
export USE_BAZEL_VERSION=9.3.1
bazel --batch test --repo_env=CC=/usr/bin/gcc --lockfile_mode=off --jobs=3 --noshow_progress //:agent //:gate //:repl //:tool_loop_test --test_output=all --nocache_test_results
bazel --batch aquery --repo_env=CC=/usr/bin/gcc --lockfile_mode=off --jobs=3 --noshow_progress 'mnemonic("Rattle.*", //:agent)' --output=commands > "$d/commands.txt"
python3 -B -m unittest discover -s tests -p test_repair.py
python3 -B -m unittest benchmark.test_repair_eval -v
BLOOD_ENGINE=native python3 -B -m unittest benchmark.test_evidence -v
EVIDENCE_OUT="$d/antt.json" bash tools/check-specs.sh
python3 -B benchmark/replay.py --check-antt --check-rattle "$RATTLE_KIT"
./openrattle --demo
python3 -B tools/package-agent.py "$d/openrattle-agent.tar.gz"
export COVERAGE_FILE="$d/workspace.coverage"
uv run --no-project --isolated --python /usr/bin/python3 --with coverage==7.10.7 coverage run --source=openrattle_cli -m unittest discover -s tests
uv run --offline --no-project --isolated --python /usr/bin/python3 --with coverage==7.10.7 coverage report --fail-under=80
export COVERAGE_FILE="$d/benchmark.coverage"
BLOOD_ENGINE=vm uv run --offline --no-project --isolated --python /usr/bin/python3 --with coverage==7.10.7 coverage run --source=benchmark --omit='benchmark/test_*.py,benchmark/analyze.py' -m unittest discover -s benchmark -p 'test_*.py'
uv run --offline --no-project --isolated --python /usr/bin/python3 --with coverage==7.10.7 coverage report --fail-under=80
uv run --offline --no-project --isolated --with ruff==0.14.10 ruff check openrattle_cli tests benchmark
uv run --offline --no-project --isolated --with tokenizers==0.22.1 --with jinja2==3.1.6 --with pyright==1.1.408 pyright --pythonversion 3.10 openrattle_cli tests benchmark
```

The proof-enabled library and both unproved binaries built. The resulting gate SHA-256 was `488eef517a8ca2cfb542eff98dd1d74f7985af6749dda9360e38261a2955b14e`. With the [temporary compiler action procedure](#python-change-evidence), the unchanged `contracts` and `theorem` actions exited 0. In separate body-only mutations, raising the two-repair limit to three, dropping freshness or dropping room each gave `contracts` exit 0 and `theorem` exit 1 at `tool_loop-may_repair-returns`. Dropping each of the four promotion inputs in turn gave the same exits at `tool_loop-may_promote-returns`. These checks cover the predicates only. AnTT admitted 17 core and 244 separate replay declarations with zero holes or rejections; both invalid controls exited 1. Native replay matched 234 examples. The AnTT files and `proved = false` are unchanged.

The workspace suite passed 134 tests at 93% statement coverage (repair 94%); the benchmark suite passed 80 at 82% (repair evaluator 88%). Ruff passed and Pyright reported zero errors or warnings. Both demos ended `Final banner: Welcome, Jo!`. All 453 package digests matched. In a disposable extraction with the trusted Bubblewrap binary added, a scripted loopback provider and pseudo-terminal reproduced the clamp regression, repaired it, read the file and requested a fresh confirmation. Six approvals and nine replies yielded `CandidateReady` with the project unchanged. A restart, separate grading and promotion approvals yielded `Accepted`, `/journal` replayed, and `--check` exited 0. A second restart and approved rollback restored the original bytes. No further model requests occurred during review or rollback. This local test leaves the installed preview unchanged.

### Repair restarts and range reads

**December 27, 2026.** The [Qwen4 35B confirmation series](../benchmark/REPAIR.md#m31-results) ran at `9bb1340`. The following restart and range controls used scripts and sandboxes. The [workspace instructions](WORKSPACE.md#retry-a-saved-partial-fix) describe the new approval boundary.

| Control | Failure observed | Result after change |
|---|---|---|
| [Restore a tested partial](../tests/test_repair.py) | At `834e0af` the earlier bytes were missing (`KeyError: 'partial'`) and the command was unavailable. | `c25ec4a` passed 19 repair tests and terminal completion. A stale base, changed checkpoint, wrong objective, changed recipe or missing failure blocks reuse. |
| Decline or interrupt a restore | At `796fe25` a declined retest and an interruption after replacement lost the ability to retry. The earlier diff was also absent from `/candidate`. | `08acc6b` passed 21 repair tests. An earlier failed test ID can identify the partial again. The two-file Bubblewrap case selected the better of two partials, repaired both obligations after restart, replayed a fresh promotion and rolled back. |
| [Read a range](../tests/test_agent.py) | `925f230` rejected valid offsets and lacked `read_lines`. At `49071da` a direct invalid range reached the file loader. | `b232836` passed 56 agent tests. Pages use the existing file boundary and cannot supply an edit snapshot. Different limits on the same output did not trigger a false pause; four identical pages paused. |
| [Provider opt-in](../tests/test_providers.py) | `081a5d2` advertised the larger schema to ordinary sessions. | At `e13c8c0` eight provider tests passed. Loopback Chat checked both CLI modes. Messages and Responses fixtures included the optional fields. The default direct schemas matched `9bb1340` byte for byte. [Input counts and reproduction](../benchmark/README.md#m4-scripted-range-read-control). |

Use `e7f452029d977d8853154f92959b1fb309e562e7` for the final sources. Use the [same toolchain and verification commands](#bounded-repair-verification), including the [workspace paths](#december-27-workspace-and-benchmark-controls), trusted `OPENRATTLE_TEST_BWRAP`, Blood environment and a fresh private directory `$d`. The focused checks also used:

```sh
python3 -B -m unittest discover -s tests -p test_tui.py -k complete_staged
python3 -B -m unittest discover -s tests -p test_agent.py
python3 -B -m unittest discover -s tests -p test_providers.py
python3 -B -m unittest discover -s tests -p test_candidate.py
python3 -B -m unittest discover -s tests -p test_journal.py
python3 -B -m unittest benchmark.test_skill_tokens benchmark.test_create_and_verify
python3 -B -m benchmark.repair_eval --bwrap "$OPENRATTLE_TEST_BWRAP" --out "$d/current-controls"
python3 -B -m benchmark.repair_eval --bwrap "$OPENRATTLE_TEST_BWRAP" --regrade "$d/current-controls"
```

The workspace suite at `b232836` passed 147 tests at 93% statement coverage. `e7f4520` shared the offline token counter without changing the workspace. The benchmark suite passed 82 tests at 82% coverage, including Blood VM. An initial native Blood invocation skipped four tests without the Bubblewrap variable. All four passed with it set. Both scripted repair arms recovered 6/6; regrading matched. Ruff passed; Pyright reported zero errors and warnings.

The Rattle targets built and all 18 native tests passed. AnTT admitted 17 core and 244 separate replay declarations with zero rejections and zero holes. The type-error and hole controls each exited 1. Runtime replay matched 234 examples. No Rattle contract or AnTT specification changed. The new Python decisions, persistence, read handling and host operations remain outside those checks. The package still declares `proved = false`.

Both demos ended `Final banner: Welcome, Jo!`. A local archive built with the updated workspace guide had SHA-256 `fb3345e3a61898a7d44e9ee62ef51d1e7757b12818b9c344329e9a64fdb5c425`. All 453 internal digests matched. In a private extraction with trusted Bubblewrap added, a pseudo-terminal and scripted loopback provider lost a clamp fix. A restart, reviewed restore, page read, full read, edit and test gave `CandidateReady` with the original project intact. On subsequent restarts independent checks and approval gave `Accepted`, replay and `--check` passed, and rollback restored the original bytes. The two private sentinel values were absent from all 12 provider requests. No install or release was performed.

### M4 repository search controls

**December 27, 2026.** Use `0851a341cc280e6ff8df0fdf05335d696e800842` for the [M4 protocol](../benchmark/RETRIEVAL.md) and [reproduction commands](../benchmark/README.md#m4-repository-search). The fixture uses Git blobs from `1ce802f`, with no `.git` directory in the model's workspace. The new runtime option adds modes to `search`. The [transition table](TOOL-LOOP-TRANSITIONS.md#workspace-entry-point) distinguishes the native budget and pause rules from Python validation.

| Control | Observed failure | Result after change |
|---|---|---|
| [Bounded matching](../tests/test_agent.py) and [staged files](../tests/test_candidate.py) | At `88bb663`, `Workspace.search` rejected the `mode` keyword. | At `6bd1233` 16 boundary and 29 candidate tests passed. They cover hidden and linked files, invalid queries before traversal, tokenization errors, truncation and private overlays. Search grants no new edit snapshot. |
| [CLI and provider schemas](../tests/test_providers.py) | At `38367d1` the CLI exited 2 on `--repo-search files` and the session lacked the new option. | At `1ce802f` 63 agent and 9 provider tests passed. Chat exercised the default, files and Python options. Messages, Responses and the optional text adapter used local fixtures. Distinct modes with the same result did not trigger the repeated-read pause. |
| [Grading and accounting](../benchmark/test_retrieval_eval.py) | At `9c4780f` the evaluator was missing and the local model wrapper rejected a per-request tool set. At `4db4955` the first 30 scripted trials passed before the private plan rejected five cases in the last task. | At `0851a34` all seven retrieval tests passed. The last fixture decodes JSON strings in the isolated child. All 36 scripted trials passed and regrading matched. A guessed answer, an off-by-one page, a missing test, a regression and altered records failed the controls. |

With `OPENRATTLE_TEST_BWRAP`, `ANTTPATH` and `OPENRATTLE_TEST_REPL` set as [above](#december-27-workspace-and-benchmark-controls), the focused commands included:

```sh
python3 -B -m unittest discover -s tests -p test_agent.py -k BoundaryTests
python3 -B -m unittest discover -s tests -p test_candidate.py
python3 -B -m unittest discover -s tests -p test_agent.py
python3 -B -m unittest discover -s tests -p test_providers.py
python3 -B -m unittest benchmark.test_skill_tokens benchmark.test_create_and_verify
python3 -B -m unittest benchmark.test_workspace_eval
python3 -B -m unittest benchmark.test_retrieval_eval -v
```

The serialized default and page-only tool schemas matched `e1f2455` byte for byte. Using the [offline token counter](../benchmark/README.md#ponytail-input-cost) on the four fixed edit inputs yielded 3,442 default tokens, 3,766 with pages, 3,934 with pages and filename search, and 4,042 with pages and Python search. Filename search added 42 tokens per request over pages alone; Python names added a further 27. These are fixed-input template counts.

```sh
uv run --offline --no-project --isolated --with tokenizers==0.22.1 --with jinja2==3.1.6 \
  python -B - "$d/tokenizer.json" "$d/template.jinja" <<'PY'
import sys
from pathlib import Path
from benchmark.skill_tokens import requests, token_counter
from openrattle_cli.provider import tool_schemas
count = token_counter(*map(Path, sys.argv[1:]))
turns = requests(False)
for pages, mode in [(False, None), (True, None), (True, 'files'), (True, 'python')]:
    print(pages, mode, sum(count(turn, tool_schemas(pages, mode)) for turn in turns))
PY
```

With the [same coverage.py 7.10.7 commands and exclusions](#bounded-repair-verification) using `--offline` and `nice -n 15`, 156 workspace tests passed at 94% statement coverage. All 90 benchmark tests passed at 84%, including the Blood VM comparison. The M4 evaluator reached 90% and its fixtures 97%. Ruff passed and Pyright reported zero errors or warnings. The pilot report reproduced 64/90 conventional and 70/90 controlled passes. The source, manifest and record digests of M0, M3 and M3.1 matched their original revisions and summaries.

Using the [build, checker and replay commands](#bounded-repair-verification), all 18 native tests passed. The gate digest remained `488eef517a8ca2cfb542eff98dd1d74f7985af6749dda9360e38261a2955b14e`. AnTT admitted 17 core declarations (empty axiom lists) and 244 separate replay declarations, with zero rejections and holes. The two invalid controls exited 1. Native replay matched 234 examples. No Rattle or AnTT sources changed. The package remains `proved = false`.

Both demos ended `Final banner: Welcome, Jo!`. Local archive SHA-256 `0616efcf9a0d6a75514f862d0252693fe7a90da0238ed98c51aa6cf80e4b286d` includes the first search guide. All 453 checksums matched. In a disposable extraction, a loopback Chat fixture found `src/values.py` by glob, located `delta` at line 2 and its call at line 5, read lines 2–3 and attempted an edit. The packaged CLI refused it with `Read this file before editing it.` The original bytes remained intact. No install or release was performed.

**After the [live run](../benchmark/m4-qwen4-35b/):** two `valid_text` trials made two refused edit attempts each, followed by a full read, a completed edit and a successful test on attempt 12. With no budget left for a final answer the request stopped `Blocked`. The stored actions show the order and outcome. They omit refused arguments and cannot identify the precise reason for each refusal.

At `b870b87` three [session](../tests/test_agent.py) and [candidate](../tests/test_candidate.py) controls reproduced ambiguous feedback when a replacement lacked a full read. At `de61624623ace67f42a374d1c599ef40c2a6d7ab` the same controls passed. With pages enabled, the refusal tells the model how to obtain a full read. It reports the budget at that call on finite Python changes. In the scripted comparison, repeating a page and rejected edit still blocked on the final test; a full read after the first refusal gave `CandidateReady` in ten attempts with the project unchanged. Neither path granted acceptance. These checks use scripted calls and test reports. No live effect of the reminder has been measured.

```sh
python3 -B -m unittest discover -s tests -p test_agent.py -k page_hint -v
python3 -B -m unittest discover -s tests -p test_candidate.py -k repeating_a_page -k full_read_after -v
```

The final suites passed 159 workspace tests at 94% and 90 benchmark tests at 84%. Ruff and Pyright passed. The separate native Blood run initially failed before executing the four comparisons because Clang could not load `libLLVM-18.so.18.1`. With `BLOOD_CC="$llvm/usr/bin/clang-18"` and `LD_LIBRARY_PATH="$llvm/usr/lib/x86_64-linux-gnu"` pointing into the local LLVM 18.1.8 extraction, `BLOOD_ENGINE=native nice -n 15 python3 -B -m unittest benchmark.test_evidence -v` passed all four.

All 36 scripted trials and their regrades passed again at `de61624`. The frozen live records regraded at `0851a34`. The rebuilt local archive (`python3 -B tools/package-agent.py "$d/final-agent.tar.gz"`, SHA-256 `4178e5d079c6b6971a7b5bd157b273b48216dc5fc0d7538ce63a7e6eaad4fd3b`) passed the demo and all 453 checksums. In a disposable extraction with trusted Bubblewrap added, a scripted Chat provider and pseudo-terminal exercised `--stage-python` with pages and Python name search. The script requested a page, attempted an edit, read the full file after refusal, edited and tested. Each trial needed separate edit and test approvals and passed its single public test. At budget 5 it stopped `Blocked` with five requests and CLI exit 1. At budget 6 it returned a final answer and `CandidateReady` with six requests and exit 0. Both left the original files intact.

### M4 verification budget

**December 27, 2026.** The [M4 plan](DEVELOPMENT-PLAN.md#m4--improve-retrieval-planning-and-context-efficiency) calls for room to verify an edit before answering. The optional [reservation](WORKSPACE.md#reserving-time-to-verify) uses a [native predicate](TOOL-LOOP-TRANSITIONS.md#workspace-entry-point) on the charged remainder, evidence phase and proposed action. One model round can contain multiple charged calls. The Python session still needs positive remaining budget for every model round.

| Behavior | First failure | Result |
|---|---|---|
| Reserve a full read, edit, test and answer | At `4a3c593`, the native test build reported `nothing named leaves_room is in scope`, the existing gate exited 1 and the CLI rejected the flag (exit 2). | At `141c800`, all 19 native tests passed. The gate matched the [Python thresholds](../openrattle_cli/policy.py) and both [Blood](../benchmark/conformance/evidence.blood) engines on all 60 inputs. |
| Stop before conflicting effects, including in batches | [Staging](../tests/test_candidate.py) and [repair](../tests/test_repair.py) controls lacked the session option. | A page-only read at four remaining attempts was refused, while a full read, edit, test and answer fit. A duplicate ID spent its attempt and the last-slot test never started. A failed repair required another edit. A seven-attempt retry rechecked the restored change, edited, retested and answered. |
| Compare the option on fresh functions | At `c44cf7b`, the [three new checks](../benchmark/test_reserve_eval.py) lacked the paired schedule and fixtures. | At `f89cc93`, ten evaluator tests passed. All 12 scripted trials passed and regraded in the run clone. The scripts needed only four tools and never saw a hint. A separate control reached the four-attempt boundary with identical earlier messages and a page request. |

Focused commands, with the trusted paths and environment from [bounded repair verification](#bounded-repair-verification):

```sh
python3 -B -m unittest discover -s tests -p test_candidate.py -k reserve -k repeating_a_page -k full_read_after -v
python3 -B -m unittest discover -s tests -p test_repair.py -k test_reserve_ -v
BLOOD_ENGINE=vm python3 -B -m unittest benchmark.test_evidence.EvidenceTests.test_native_reserve_matrix_matches_blood -v
BLOOD_ENGINE=native nice -n 15 python3 -B -m unittest benchmark.test_evidence -v
python3 -B -m unittest benchmark.test_reserve_eval benchmark.test_retrieval_eval -v
```

The commands passed 11, 2, 1, 5 and 10 tests respectively. The native Blood environment used the LLVM paths in [M4 repository search controls](#m4-repository-search-controls). With the [same build, replay, checker, coverage and static check commands](#bounded-repair-verification), Bazel built all targets. Gate SHA-256: `cc865a0034ff260292d82d216d73bbd76b2c5c095ba08d05a93d04cd58c69808`. The first build of the new contract rejected the layout of a multiline `ensures`; placing its contents below the opening brace fixed the syntax. Using the [temporary compiler action procedure](#python-change-evidence), the original `contracts` and `theorem` actions exited 0. Each of five single body changes gave `contracts` exit 0 and `theorem` exit 1 at `tool_loop-leaves_room`: allow zero after a test, leave one after an edit, leave three after exploration, leave two after a full read, or invert the test exception while awaiting a check.

AnTT admitted 17 core declarations with empty assumption lists and 244 separate replay declarations with zero rejections or holes. The type-error and hole controls each exited 1. Native replay matched 234 examples. No separate AnTT specification covers the reservation. The contract concerns the supplied counts and classifications. The session, gate driver, review inputs, filesystem and provider remain outside it. `proved = false` is unchanged.

The workspace suite passed 169 tests at 94% statement coverage. The benchmark suite passed 94 tests at 84% including the VM comparisons. Ruff passed. Pyright first flagged the fixture's inferred integer-only budget; after annotating its uncapped case, it reported zero errors and warnings.

`./openrattle --demo` and `python3 -B tools/package-agent.py "$d/agent.tar.gz"` passed. All 453 checksums matched in a temporary extraction of local archive `84b56de543278ad7c8e72b7214a96de0a21815a61104fa2e9cc27273682c6855`. With trusted Bubblewrap added, a loopback Chat fixture drove the packaged CLI through a pseudo-terminal. Each row used `--read-pages --repo-search python --stage-python "Fix delta"` in its own project. Every project retained its original files and the offline `--check` passed after each turn.

| Budget | Reservation | Script | Approvals | Decision / CLI exit |
|---:|---|---|---:|---|
| 6 | on | Page, refused edit, full read, edit, passing test, answer | 2 | `CandidateReady` / 0 |
| 4 | on | Page | 0 | `Blocked` / 1 |
| 3 | off | Full read, edit, passing test | 2 | `Blocked` / 1 |
| 4 | on | Full read, edit, additional read | 1 | `Blocked` / 1 |
| 4 | on | Full read, edit, passing test, answer | 2 | `CandidateReady` / 0 |

The original M4 records reproduced their grades at `0851a34`. Separately, projecting the 18 recorded change sequences onto `Policy.leaves_room` permitted all steps on all 12 passing traces. With unchanged proposals the four failed `cells` traces first conflict at search 9 and the two failed `valid_text` traces at full read 10. This projection treats full reads in the Python-only fixture as Python reads, keeps recorded refusals and assumes no response to changed feedback. It cannot establish a recovery or predict future proposals.

**[M4.1 live comparison](../benchmark/m4-1-qwen4-35b/):** the [registered protocol](../benchmark/RESERVATION.md) used the two `--read-pages --repo-search python` configurations at `f89cc93`. The run used the [evaluator](../benchmark/README.md#m41-verification-budget) directly from Python in a clean clone. It compared `LocalModel.record` with the original M4 model record before calling `run(live, model, reserve_study=True)` and `regrade(live, reserve_study=True)`. All 12 records were retained at `88a2c8a`. Each arm accepted 5/6 changes. The one gain, one new loss, one pause and 0.39% higher token count per accepted change leave the quality gate open. Every pair had identical candidate digests. All 12 passed both independent probes. Neither unfinished turn earned acceptance.

**After the comparison:** with two attempts remaining after a test, one optional call fits. In the failed `visible` trial the model proposed two together. At `c0a3418` the one-call and two-call controls both lacked an explicit batch warning. The pre-test message also lacked a request to test alone. At `b52eedad748a03521b1f4a9e775f5958a2fd40b1`, `python3 -B -m unittest discover -s tests -p test_candidate.py -k reserve_explains -k reserve_guides -v` passed both controls, including both batch sizes. The hint changes only with the flag active. The native rule and charges are unchanged. No live run measured this later wording.

At that revision 170 workspace tests passed at 94% coverage and 94 benchmark tests at 84%. Ruff and Pyright passed. Both scripted series (12 and 36 trials) passed and regraded offline. `python3 -B tools/package-agent.py "$d/after-agent.tar.gz"` produced local archive `1daf307992bd6a154cfade416d58f43123e1352a26c88b5a6850fed96a8dfc9a`. The demo passed and all 453 checksums matched. In an extraction, the packaged session with a scripted provider and real isolated unittest completed a five-attempt request after one extra listing (`CandidateReady`, four attempts, five model requests). A listing and search in the same post-test batch stopped before the search (`Blocked`, five attempts, four requests). Each required two approvals and left the project unchanged. The installed preview was untouched.

### M4 context and planning

**December 27, 2026.** The [M4.2 protocol](../benchmark/CONTEXT.md) at `8aef76e` and [M4.3 protocol](../benchmark/PLANNED.md) at `0259e12` specify separate questions and stopping rules. Each series ran and regraded 24 scripted controls before 24 live attempts. Each live stratum used an empty output directory and two repetitions per task and arm. The model record matched the M4.1 deployment: request `qwen4-35b`, server alias `qwythos-35b`, build `b13597-cbaade73f`, both [weight and draft digests](../benchmark/qwen4-35b.json), settings and template. Launch and mount checks covered one slot, `draft-mtp`, the read-only `/data/models` to `/models` bind and both host/container device, inode and size comparisons. The matching gate SHA-256 was `cc865a0034ff260292d82d216d73bbd76b2c5c095ba08d05a93d04cd58c69808`.

| Study | Stock → compact acceptance | Tokens per accepted change | Decision |
|---|---|---|---|
| [M4.2](../benchmark/m4-2-qwen4-35b/), external module subsets, run `d618047`, retained `ef617ee` | Cold 6/6 → 6/6; returning 3/6 → 6/6 | Cold 34,841.50 → 21,188.50; returning 97,230.00 → 21,038.50 | **Failed.** Cold savings 39.19% (29.97–45.86%). Returning 78.36%, interval undefined because stock had zero passes on `duplicates_removed`. |
| [M4.3](../benchmark/m4-3-qwen4-35b/), selected CPython functions and new callers, run `21f8ec3`, retained `331a87c` | Cold 6/6 → 6/6; returning 6/6 → 6/6 | Cold 17,723.83 → 8,773.67; returning 17,909.50 → 8,948.17 | **Passed on these fixtures.** Cold savings 50.50% (42.02–54.62%); returning 50.04% (42.47–53.87%). Every pair matched on both patches. |

The [offline regrade commands](../benchmark/README.md#m42-and-m43-context) use the original checkouts, `runner.BWRAP` set to the trusted binary and `regrade(directory, context_study=stratum)`. Separate clean checkouts on this host reproduced all 48 grades and summaries, including the three budget stops. All 48 final candidates passed independent target and regression probes. No retrieval misses, pauses, regressions, false acceptances, inconclusive audits, timeouts, missing usage or cached tokens were recorded. Compaction and a post-test reminder varied together. Both planned arms received the two paths. The earlier search and reservation failures stand. No measure here estimates monetary savings or production performance.

| Control | First failure | Result |
|---|---|---|
| [Read context](../tests/test_candidate.py) | `8aef76e` lacked `compact_context`. | `e6afdaa` kept calls and evidence, preserved stall detection and withheld credit for missing answers. |
| [Mapping and edit scope](../openrattle_cli/planning.py) | `e84c13e` lacked the commands and staged request. | `d698b67` refreshes imports, referencing scopes and checkpoint status. Tests reject unsafe paths, cycles, stale inputs, insufficient budget and out-of-scope edits. |
| [M4.2 evaluator](../benchmark/test_context_eval.py) and [M4.3 evaluator](../benchmark/test_planned_eval.py) | `4092a05` and `0259e12` lacked the respective studies. | `d618047` and `21f8ec3` check the qualification, recorded scope, read evidence and regrading. A core-only fix fails the two-file grade. |

```sh
python3 -B -m unittest discover -s tests -p test_candidate.py -k test_compact -k test_map -k test_plan -v
python3 -B -m unittest benchmark.test_context_eval benchmark.test_planned_eval -v
```

These passed eight and six tests respectively with `OPENRATTLE_TEST_BWRAP` set. At `4b7147c`, the separate [Blood tools comparison](../benchmark/test_blood_tools.py) matched four workspace previews, refused a mismatched hunk and matched Git's tracked files at the root and in a subdirectory. A digest covering the disposable repository stayed unchanged across the Blood queries. The native test checks the `diff`, `git` and `walk` source pins and runs `blood check` and `blood lint`. The fixture uses trusted native code and filesystem access. The workspace gained no runtime Git or Blood dependency.

### M5 concurrency and recovery

**Scope:** opt-in groups of 2–4 independent full-file reads, one workspace writer, scripted fixtures. See [usage and limitations](WORKSPACE.md#parallel-reads), [native obligations](TOOL-LOOP-TRANSITIONS.md#workspace-entry-point), [reproduction](../benchmark/README.md#m5-bounded-histories) and the [machine-readable comparison](../benchmark/conformance/m5.json) for `cbd0b0cf51d05b1fce4a16abd6f93665e8cc16c9`. The final full-screen review correction at `5b7e6e1` changed no history, gate or Blood code.

| Reproducer | Failure observed | Passing control |
|---|---|---|
| [Independent verification](../benchmark/test_parallel.py) | `c29cf67` lacked the collector. | `b1a392e`: two separately approved Bubblewrap jobs with the same provider ID and different projects retained their own snapshots and exit codes 0 and 1 in both finish orders. Unknown or duplicate identities, cancellation and timeout release no partial result. |
| [Grouped reads](../tests/test_agent.py) and [private overlay](../tests/test_candidate.py) | `33698de` lacked `may_group` and grouping. | `2776f94`: exact dispatch before grouping, fresh execution IDs, ordered results, snapshot recheck, serial fallback and unchanged repeated-read guard. Missing file four refuses the whole group. Five calls remain serial. |
| [History lab](../benchmark/test_history.py) | `2cdecd8` failed on the missing history module. | `98464c8`: saved histories replay without the gate, regeneration matches with the gate, invalid rows are refused, both Blood engines pass. |
| [Workspace clients](../tests/test_tui.py) | At `d9eb141` the plain and one-shot prompts treated ` yes ` as approval. Six unexpected edits or private checkpoints. | `b5d9043` requires exactly `yes`. The 48 cases cover chat, Python change and private staging, each with five review outcomes for full-screen, plain and one-shot terminal clients plus a piped `yes` refusal. |
| [Interrupted delivery](../tests/test_agent.py) | At `32fa1db`, interruption while reporting grouped reads let a later edit reach review without a fresh read. | `cbd0b0c` clears interrupted parallel session state even outside the interactive loop. The retry never reaches approval. |
| [Partial restore review](../tests/test_tui.py) | At `2398847` the full-screen `Restore` review hid the proposal and accepted input on the first page. | `5b7e6e1` shows the current proposal alone and requires reaching its last page. Eleven terminal and five retry tests passed. |

**Recorded order and unknown effects.** [The recorder](../benchmark/history.py) wraps the actual workspace commit and two worker loads in disposable projects. Barriers and events order invocation and return. The retained data use local integer identities and binary versions. `python3 -B -m benchmark.history | cmp - benchmark/conformance/histories.json` exited 0. Python classified the [eleven histories](../benchmark/conformance/histories.json) as follows:

| Result | Cases | Observation |
|---|---|---|
| Consistent (4) | `ordered`, `reverse`, `overlap`, `cancelled` | Both measured orders returned versions 1 and 0 in request order. The other two are constructed legal controls. |
| Violated (5) | `stale`, `same client`, `duplicate effect`, `wrong resource`, `future` | Invalid controls for real-time order, client precedence, a repeated change, resource identity and a read preceding the only possible write. |
| Inconclusive (2) | `lost before`, `lost after` | An injected interruption immediately before or after the replacement left no return. A new session blocked inference until acknowledgement, recorded `observed-before` or `observed-after`, and reopened without a pending operation. A second commit would fail the fixture. |

The [partial promotion control](../tests/test_candidate.py) separately interrupts after writing the first of two files. Recovery observes the prefix without a new commit, withholds acceptance and requires separate review for rollback. These observations cannot identify every external writer or guarantee exactly-once effects. The client matrix uses scripted terminal input, a simulated sandbox result and real file and journal operations. Review outcomes include approval, decline, padded input, test veto and interruption at edit review. Pipes cannot approve. The matrix covers the current workspace clients. The unrestricted historical REPL, future editors and extensions have no such parity claim.

**Blood.** Each engine executed 45 tests: 11 histories, 24 grouping inputs, eight publication inputs, one search limit contrast and one progress contrast. `try_linearizable` used `max_configs: 4096`, `shrink_replays: 0`. Blood reported `Proved` for six histories with a legal explanation, including the two indeterminate writes, and `Violated` with kind `Linearizability` for all five invalid controls. The two missing returns remain inconclusive in the outcome report. A separate two-call case gave `Unknown(BudgetExceeded)` with one configuration and `Proved` at the normal limit. No `Sampled` or `Bounded` result was accepted.

The [two-worker progress model](../benchmark/conformance/history.blood) exhausted six states and 15 edges with no folding. Pending leads to published or discarded under weak fairness for each still-enabled read completion and publication (`Proved` on this graph). With no fairness, `Violated` included a one-step `Wait` cycle. This assumption cannot make a blocked filesystem return. The five-second deadline rejects late collections and the executor waits for the workers to drain. File comparisons are sequential; no atomic cross-file snapshot or speedup was established.

**Native checks.** The clean-project startup matrix now compares 255 verdicts including 32 new gate inputs. The same [Bazel and compiler action procedure](#python-change-evidence) used the unchanged contracts in seven temporary body-only mutations. Both original actions exited 0. Each mutant gave `contracts` exit 0 and `theorem` exit 1: removing the lower count bound, upper bound, independence or admission failed at `tool_loop-may_group-returns`; removing completeness, identity match or freshness failed at `tool_loop-may_publish-returns`. These obligations apply only to the supplied values. Path independence, worker identity and the snapshot observations are computed in Python.

### M5 verification record

Final CLI and test sources: `5b7e6e1cec6a957bf404d6711ba66cc569417c8a`. Use the [workspace environment](#december-27-workspace-and-benchmark-controls), [Blood pins](../benchmark/conformance/#reproduce), `BLOOD_CC` and `LD_LIBRARY_PATH` from [the Clang 18 setup](#m4-repository-search-controls), and a fresh private directory `d`. `BLOOD_BIN` points to the v0.0.23 binary beside its sealed store; `BLOOD_SOURCE` points to the separate source tree. No provider credentials are required.

```sh
export USE_BAZEL_VERSION=9.3.1
bazel --batch test --repo_env=CC=/usr/bin/gcc --lockfile_mode=off --jobs=3 --noshow_progress //:agent //:gate //:repl //:tool_loop_test --test_output=all --nocache_test_results
bazel --batch aquery --repo_env=CC=/usr/bin/gcc --lockfile_mode=off --jobs=3 --noshow_progress 'mnemonic("Rattle.*", //:agent)' --output=commands > "$d/commands.txt"
EVIDENCE_OUT="$d/antt.json" nice -n 15 bash tools/check-specs.sh
nice -n 15 python3 -B benchmark/replay.py --check-antt --check-rattle "$RATTLE_KIT"
python3 -B benchmark/pilot_report.py
nice -n 15 python3 -B -m benchmark.conformance --blood "$BLOOD_BIN" --source "$BLOOD_SOURCE" --kit "$RATTLE_KIT" --engine native
BLOOD_ENGINE=native nice -n 15 python3 -B -m unittest benchmark.test_evidence benchmark.test_parallel benchmark.test_blood_tools -v
BLOOD_ENGINE=vm nice -n 15 python3 -B -m unittest benchmark.test_history -v
BLOOD_ENGINE=native nice -n 15 python3 -B -m unittest benchmark.test_history -v
python3 -B -m unittest discover -s tests -k test_parallel -v
python3 -B -m unittest discover -s tests -p test_tui.py -v
python3 -B -m unittest discover -s tests -p test_repair.py -k retry -v
export COVERAGE_FILE="$d/final-workspace.coverage"
nice -n 15 uv run --offline --no-project --isolated --python /usr/bin/python3 --with coverage==7.10.7 coverage run --source=openrattle_cli -m unittest discover -s tests
uv run --offline --no-project --isolated --python /usr/bin/python3 --with coverage==7.10.7 coverage report --fail-under=80
export COVERAGE_FILE="$d/final-benchmark.coverage"
BLOOD_ENGINE=vm nice -n 15 uv run --offline --no-project --isolated --python /usr/bin/python3 --with coverage==7.10.7 coverage run --source=benchmark --omit='benchmark/test_*.py,benchmark/analyze.py' -m unittest discover -s benchmark -p 'test_*.py'
uv run --offline --no-project --isolated --python /usr/bin/python3 --with coverage==7.10.7 coverage report --fail-under=80
uv run --offline --no-project --isolated --with ruff==0.14.10 ruff check openrattle_cli tests benchmark
uv run --offline --no-project --isolated --with tokenizers==0.22.1 --with jinja2==3.1.6 --with pyright==1.1.408 pyright --pythonversion 3.10 openrattle_cli tests benchmark
./openrattle --demo
nice -n 15 python3 -B tools/package-agent.py "$d/openrattle-m5.tar.gz"
```

| Check | Observed result |
|---|---|
| Rattle | Library and both unproved binaries built. `20 passed, 0 failed`. Gate SHA-256 `6e923954252bb898c82b7ee99db900145f921fd5662ca65cc77aa3cc66e3dff7`. |
| AnTT | Core 1 + 3 + 13 admitted, zero rejections, holes or reported axioms. Both negative controls exited 1. Separate replay: 244 admitted, zero rejections or holes. Native runtime replay: 234 examples passed. |
| Blood and Python | The M1 probe retained input digest `03016e6146e65ce440272fe7a4fe10cc20b78e0c407ea78dd07f29b182c21618`, 336 transitions and 8/8 expected failures. The native evidence, job and tool command passed eight tests. History commands passed five each, including the [45 Blood checks per engine](../benchmark/conformance/m5.json), `check` and `lint`. |
| Full suites | 186 workspace tests passed, 94% statement coverage (parallel 94%, planning 95%). 108 benchmark tests passed, 85% (history 97%). No skips. Eight focused parallel controls passed. Ruff passed; Pyright reported zero errors and warnings. |
| Frozen results | The pilot report reproduced 64/90 conventional and 70/90 controlled passes. All nine Qwen4 result directories (138 trials) matched the initially retained manifest, record and summary bytes. Manifest source digests matched their run revisions, all three historical gate digests matched local copies, and the recorded interpreter, `prlimit` and Bubblewrap digests matched. No new inference. |
| Local Linux package | Archive SHA-256 `578c36b5957539f5a42cc86af01ca1562a31a71a31f91a989561dc67af02b47a`. Both demos ended `Final banner: Welcome, Jo!`. In a fresh extraction `sha256sum -c --quiet SHA256SUMS` exited 0 for 455 files. Launcher, workspace sources, guide and gate matched the checkout. |

In a disposable copy of that extraction with the trusted Bubblewrap binary added, a scripted loopback provider and pseudo-terminal exercised `--plain --parallel-reads --compact-context --budget 6`, `/map`, `/plan label.py core.py` and `/stage-plan fix both`. Four replies and three approvals produced two ordered reads, two private edits, a shortened pre-edit result, a real isolated test and `CandidateReady` with the project unchanged. After restart `--check` exited 0. `/review-python` used a separate probe and combined diff approval to reach `Accepted`. On a further restart `/rollback-candidate` restored both files after fresh approval. No further model requests occurred. The installed preview was untouched.

The AnTT declarations are unchanged and do not express these concurrency properties. The proof-enabled library still excludes provider, session and spawn. Python, terminal, gate driver, scheduler, filesystem, sandbox and external effects remain trusted boundaries. `proved = false` remains in force.
