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
