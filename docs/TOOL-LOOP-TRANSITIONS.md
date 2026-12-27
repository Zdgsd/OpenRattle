# Tool-loop transition evidence

This table describes the controlled research path in [session.rt](../src/session.rt) and [tool_loop.rt](../src/tool_loop.rt). `Loop` holds a registry, pending IDs, `spent` and `budget`. The pilot budget belongs to the session. Given room, `Loop::turn` guarantees that `spent` increases by one, the cap stays fixed and the new count stays within it, including on an identity or lookup refusal. Both controlled entry points use `Loop::attempt` to satisfy its precondition. The attempt contract specifies the fixed cap and exact spend on either side of the cutoff. `cut_leaves_last_call_pending_and_spends_nothing` exercises the cut path.

| Case | Behavior | Evidence and limits | Runtime test in [tests.rt](../src/tests.rt) |
|---|---|---|---|
| A1: known, fresh ID | Return `Run` and append the ID. | `dispatch_by_name` checks field selection in the AnTT model. The implementation has no postcondition for successful lookup or append. | `turn_known_appends_pending` |
| A2: no budget | The session checks before each model round and each call. Mid-batch it records one `cut` for the first omitted call, skips the remainder and stops. | `over_budget` is total and specifies `budget ≤ spent`. `turn` requires `spent < budget` and guarantees `cap_preserved` and `within_cap`. The session remains unproved. | `budget_overrun_is_visible`, `refusal_spends_last_attempt`, and [scripted session test](../benchmark/test_session_replay.py). |
| A3: matching completion | Remove the first matching pending ID and return true. | `completes_membership`, `remove_first_split` and `completes_iff_pending` concern lists in the model. `Loop::complete` has no equivalent postcondition. | `complete_matching_removes_first` |
| A4 / R4: absent completion | Return false, leave the list unchanged. | `remove_missing` and `completes_iff_pending` cover absent IDs, including an empty list, in the model. | `stale_result_refused` |
| R1: unknown tool, valid ID | Return `Unknown`; nothing goes pending. | Lookup in `dispatch`. Registration alone conveys no authorization guarantee. | `turn_does_not_push_unknown` |
| R2: empty ID | Return `EmptyId` before lookup. | `turn` branch, trace replay and native mutation test. | `empty_id_not_pending` |
| R3: already pending ID | Return `Duplicate` before lookup. | `turn` branch, trace replay and native mutation test. Reuse after completion is allowed. | `duplicate_id_not_appended` |

An accepted call normally stays pending through the end of its batch. On spawn I/O error the controlled path records a failure message, completes that call immediately and continues. The conventional path returns an error. A tool's nonzero exit is an outcome. There is no guarantee about the success of external work in either case. A trace's `executed` flag is written at dispatch, before the runner returns. `call_trace_preserves_quoted_fields` checks that ID and name are encoded as JSON strings and arguments are omitted.

### Terminal states and controls

`Answered` means a response contained no calls. `BudgetExhausted` means the session stopped at its limit. Provider I/O errors set `Failure`; see `provider_failure_ends_turn_failure` and `conventional_arm_constructs`. A refused call can be followed by another model round. The prototype has no session cancellation transition.

The conventional arm checks budget **between rounds**, charges dispatches only, and looks up names without pending-ID checks. It exists as an experimental comparator. The [offline comparison](../benchmark/REPLAY.md) stops at the first verdict difference on the same proposed calls. Later model behavior is unknown.

### Workspace entry point

The [terminal](WORKSPACE.md) passes a batch cap and batch-local ID numbers to [gate.rt](../src/gate.rt). Each reply is limited to 64 proposals. For a finite request the cap is `min(64, remaining)`; `unlimited` supplies 64 for each new batch. No batch can spend more than 64. The replay case records this local cap. The Python session tracks any cumulative limit. `test_uncapped_turn_crosses_batches_and_keeps_native_guard` in [test_agent.py](../tests/test_agent.py) contrasts an uncapped 66-attempt request with a cut at 65. This runtime control gives no termination guarantee for uncapped requests.

The gate reserves admitted IDs until the entire batch has been decided. The worker closes those reservations before returning control to the Python executor. This is a synchronous decision protocol; it does not track operating-system jobs. Interrupted, declined, paused and over-budget requests stop without a final model call. The pilot's spawn-failure transition does not apply.

The Python session pauses an uncapped turn after four consecutive rounds with no completed tool. This additional stop is covered by `test_uncapped_turn_pauses_on_repeated_refusals_without_learning_a_read_stall`. It has no Rattle or AnTT obligation discharged and does not create a read-stall observation.

| Input to the Rattle library | Checked contract | Runtime controls | Trusted boundary |
|---|---|---|---|
| `may_apply(approved, unchanged)` | Returns `unchanged` if approved and false otherwise. | `reviewed_snapshot_required`; stale, declined and fresh proposals in [test_agent.py](../tests/test_agent.py). | Python binds the proposal, reads the terminal and compares file snapshots. |
| `supports_change(current, success, exercised)` | True exactly when all three inputs are true. | `change_evidence_needs_current_success_and_tests`, all eight input triples at startup and [19 workspace histories](RESEARCH.md#execution-journal). | Python checks the reviewed edits, snapshot, exit and test output. Project tests can misreport results. |
| `may_advance(phase, action, same, live)` | Requires matching identity, phase and action in 1–3. Only start requires a live permit. | `execution_requires_the_right_phase_identity_and_start_window`, [100 input combinations](../benchmark/test_evidence.py), [recovery tests](../tests/test_journal.py) and [four compiler controls](RESEARCH.md#execution-journal). | Python binds the permit, samples the clock, saves phases and performs the operation. |
| `may_promote(ready, passed, current, approved)` | Requires all four inputs. | `promotion_requires_local_and_independent_checks_and_review`, [16 inputs and 12 staging histories](RESEARCH.md#staged-python-review), [receipt and interruption controls](../tests/test_candidate.py). | Python binds the staging request, local receipt, private checks, checkpoint and project snapshot and performs sequential writes. |
| `may_repair(repairs, fresh, room)` | Requires fewer than two prior repairs and both flags. | `repair_requires_fresh_failure_and_room_for_recheck`, [16 input combinations](../benchmark/test_evidence.py) and [repair controls](../tests/test_repair.py). | Python classifies public failures, tracks snapshot history and counts remaining attempts. |
| `leaves_room(left, phase, action)` | Compares the post-charge remainder with the table below. Zero always denies. | `verification_reserves_read_edit_test_and_answer`, [60 gate inputs](../benchmark/test_evidence.py), [batch and boundary controls](../tests/test_candidate.py), [compiler mutations](RESEARCH.md#m4-verification-budget). | Python classifies the action and evidence, counts calls and stops the batch on denial. |
| `pause_reads(streak, early)` | Pauses at three or four according to `early`; always continues at streaks below three. | `early_pause_preserves_double_checks`; a prior answered triple read vetoes the candidate. | The terminal classifies read-only rounds and compares their paths and output. |

These predicates are total. Their contracts say nothing about whether an approval was genuine, tests were adequate or repeated reads were useful. Replaying a conflict exercises the decision bits without accessing the original file. Before asking for approval, Python refuses edits and undo on [selected verification paths](WORKSPACE.md#files-the-agent-can-read-but-cannot-change). `test_verification_files_are_readable_but_never_offered_for_approval` checks the path filter; `test_protected_edit_returns_feedback_and_valid_edit_still_works` checks a permitted neighboring edit. Path classification is outside the Rattle contract.

`promote READY PASSED CURRENT APPROVED` authorizes a write only on `1 1 1 1`. The workspace still needs the execution permit and the matching final observation before recording `Accepted`. An unknown write blocks subsequent operations. The AnTT dispatch model does not cover promotion or rollback.

`repair PREVIOUS FRESH ROOM` follows a current failed check. `PREVIOUS` counts previously allowed repairs, starting at zero. `FRESH` requires a new tested snapshot. `ROOM` requires an uncapped turn or at least three remaining attempts: an edit and test must leave room to request a final answer. The guard cannot predict additional reads or refusals. `allow` permits further proposals under the same budget. Each effect still requires approval. No AnTT model covers this workflow.

For [finite Python requests with reservation enabled](WORKSPACE.md#reserving-time-to-verify), `reserve LEFT PHASE ACTION` runs after `Loop::attempt` and argument validation, before a model-requested operation. `LEFT` is the remaining total after this charge, capped at four because all thresholds are at most four. Each cell is the minimum `LEFT` that permits further validation and review.

| Phase | 0: other, including pages | 1: full `.py` read | 2: edit | 3: test |
|---|---:|---:|---:|---:|
| 0: no net change or failed repair awaiting another proposal | 4 | 3 | 2 | 4 |
| 1: changed, no test receipt | 2 | 2 | 2 | 1 |
| 2: changed, receipt present | 1 | 1 | 2 | 1 |

The model can answer at any point. Phase 2 makes no claim about test success or freshness. The evidence check remains separate. Invalid proposals and identity refusals still spend attempts. A reservation denial records `refused`, ends the turn `paused` with decision `Blocked` and releases no later calls. Developer-requested repair prefixes use the original charge and approval path with a four-attempt preflight. The phase is recomputed before each tool, before a new test invalidates the prior receipt. The AnTT dispatch model and journal replay do not reconstruct the reservation decision.

[`/retry-repair`](WORKSPACE.md#retry-a-saved-partial-fix) is a developer command. Its prefix charges `test`, `edit`, `test` through the existing native batch gate. Python records the middle effect as `restore`, restricted to a local staging operation with a new permit. `may_apply` gates the approved checkpoint replacement. `may_advance` guards each execution phase. Python binds both checkpoint digests, the base, restored snapshot and file fingerprints, and clears earlier result credit. The [restart controls](../tests/test_repair.py) exercise declined approvals, wrong task, changed inputs, lost results and independent promotion after a new test. The predicates do not cover persistence or the choice of partial fix.

With `--read-pages` a range is one `read` attempt. Python validates the range, includes the arguments and result in the read-streak comparison and withholds edit authorization from page reads. [Read controls](../tests/test_agent.py) cover invalid ranges, file restrictions, repeated and different pages and the budget boundary. The existing `pause_reads` contract covers its input thresholds only.

[`--repo-search`](WORKSPACE.md#finding-files-and-python-names) keeps the native `search` registration and the `Loop::attempt` spend rule. After dispatch, Python checks the allowed modes, validates the query and traverses the same visible directory listings. It compares the mode along with the other arguments and results when counting repeated reads. [Boundary and budget controls](../tests/test_agent.py) cover unrequested modes, invalid names, traversal, truncated output, repeated requests and attempts to edit after search. [Candidate controls](../tests/test_candidate.py) exercise the private overlay. Tokenization, matching and filesystem visibility have no Rattle or AnTT proof.

`advance PHASE ACTION SAME LIVE` returns `allow` or `deny`. The numbered pairs are `1 1` (reserved → started), `2 2` (started → result) and `3 3` (result → completed). `SAME` requires the in-memory ticket and permit for that execution. Starting also checks that recomputing the binding from the reviewed inputs gives the same permit. The [journal](../openrattle_cli/journal.py) records proposal and approval before reservation and checks the deadline again after persisting start. An unresolved start blocks later effects until [manual reconciliation](WORKSPACE.md#execution-journal-and-recovery). The AnTT dispatch model has no execution-journal transition.

`evidence CURRENT SUCCESS EXERCISED` carries three bits. The [gate](../src/gate.rt) emits `CandidateReady` if the checked predicate holds, `VerificationFailed` for a current nonzero exit, and `VerificationIncomplete` otherwise. Python compares the returned label against its own rule. Missing or malformed replies stop processing. Python handles `Blocked` before assessment on an interrupted or unfinished change. None of these outcomes authorizes an edit or promotes a candidate.

### Offline conformance

The [M1 probe and Blood model](../benchmark/conformance/) exercise A1–A4 and R1–R4 through `Loop::attempt` and `Loop::complete`. The original implementation matched the finite state and output checks. Mutating the cap verdict, refusal charge, empty or duplicate verdict, registration, reservation, removal or unmatched completion triggered the specified failure. These are offline checks on projected observations. The model does not see live tool effects or authorization.

### Proof boundary

`Loop::new` specifies initial state; `Loop::turn` and `Loop::over_budget` specify spending and the stop predicate. The separate [AnTT model](../specs/tool-loop.antt) proves properties of lookup and removal. Preserving uniqueness across arbitrary transitions, connecting the model to the implementation and proving that all sessions enforce these rules remain open. The provider, session and process modules are excluded by [BUILD.bazel](../BUILD.bazel). The package and REPL remain unproved.
