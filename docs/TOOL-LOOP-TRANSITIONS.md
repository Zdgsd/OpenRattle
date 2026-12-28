# Tool-loop transition evidence

This table describes the controlled research path in [session.rt](../src/session.rt) and [tool_loop.rt](../src/tool_loop.rt). `Loop` holds a registry, pending IDs, `spent` and `budget`. The pilot budget belongs to the session. Given room, `Loop::turn` guarantees that `spent` increases by one, the cap stays fixed and the new count stays within it, including on an identity or lookup refusal. Both controlled entry points use `Loop::attempt` to satisfy its precondition. The attempt contract specifies the fixed cap and exact spend on either side of the cutoff. `cut_leaves_last_call_pending_and_spends_nothing` exercises the cut path.

| Case | Behavior | Evidence and limits | Runtime test in [tests.rt](../src/tests.rt) |
|---|---|---|---|
| A1: known, fresh nonempty ID | Return `Run` and append the ID. | [Admission](#admission-and-dispatch): first matching program, requested ID, original arguments and ordered append. | `turn_known_appends_pending` |
| A2: no budget | The session checks before each model round and each call. Mid-batch it records one `cut` for the first omitted call, skips the remainder and stops. | `over_budget` specifies `budget ≤ spent`. `attempt` returns `None` with the whole state unchanged at exhaustion. The session remains unproved. | `budget_overrun_is_visible`, `refusal_spends_last_attempt`, and [scripted session test](../benchmark/test_session_replay.py). |
| A3: matching completion | Remove the first matching pending ID and return true. | [Implementation contract](#completion-contract): a true return gives the match index, excludes every earlier match and specifies the ordered survivors. [Projection](#completion-correspondence) gives `completes` and `remove_first` using the model's `remove_first_split`. | `complete_matching_removes_first`, `complete_middle_preserves_siblings` |
| A4 / R4: absent completion | Return false, leave the list unchanged. | [Implementation contract](#completion-contract): a false return excludes a match at every index and preserves the whole list. [Projection](#completion-correspondence) gives the corresponding model result and unchanged ID list. | `stale_result_refused`, `complete_middle_preserves_siblings` |
| A5: workspace batch close | Drain reservations without spending, even at exhaustion. | [Batch closure](#batch-closure): normal-return state, ordered head completions under the generated loop invariant and exit evidence. Driver calls at reset and EOF have separate runtime controls. | `close_batch_drains_without_charging`, [instrumented gate](../benchmark/test_batch_close.py) |
| A6: next workspace proposal | Decide in order: cut, empty ID, duplicate, then registered or unknown. | [Batch reply](#batch-reply) uses a prefix ending at the exact input of a normally returning `attempt`. [Gate tests](#workspace-entry-point) pair commands with calls in disposable builds. | [Proposal and state controls](../benchmark/test_batch_close.py#L152-L221) |
| R1: unknown tool, valid ID | Return `Unknown`; nothing goes pending. | `selection` excludes every matching name, and preserves the requested ID and name in the verdict. | `turn_does_not_push_unknown` |
| R2: empty ID | Return `EmptyId` before lookup. | `identity` requires the empty ID for this verdict and excludes it for every other verdict. | `empty_id_not_pending` |
| R3: already pending nonempty ID | Return `Duplicate` before lookup. | `is_pending_projects` gives membership; `identity` and `pending` require a matching ID and unchanged list. Reuse after completion is allowed. | `duplicate_id_not_appended` |

`complete_middle_preserves_siblings` checks that completing `b` in `[a,b,c,d]` leaves `[a,c,d]` in order, with the registry, cap and spend unchanged. It refuses an absent, empty or repeated ID, then admits a fresh `b`, cuts the next attempt without spending and completes `b` at exhaustion. In a disposable copy, replacing `pending.remove(index)` with `pending.remove(0)` left `[b,c,d]` and failed this test. The older 20 tests passed that mutation. These runtime observations do not distinguish a late result from a new result after ID reuse.

An accepted call normally stays pending through the end of its batch. On spawn I/O error the controlled path records a failure message, completes that call immediately and continues. The conventional path returns an error. A tool's nonzero exit is an outcome. There is no guarantee about the success of external work in either case. A trace's `executed` flag is written at dispatch, before the runner returns. `call_trace_preserves_quoted_fields` checks that ID and name are encoded as JSON strings and arguments are omitted.

### Admission and dispatch

These are **normal-return** obligations on [`Loop`](../src/tool_loop.rt#L181-L304). The [scan invariants](../proofs/Invariants.antt) for `lookup` and `is_pending` exclude a match in the previously examined prefix. In `lookup` this excludes every program under the requested name. Consequently the first matching tool determines the program even when two registrations have the same name. The contract specifies a tool value, without requiring pointer identity.

The [shared predicates](../specs/Lib.antt) distinguish three decisions:

1. `dispatch` checks registration alone. `Run` carries the requested ID, first matching program and original argument bytes. `Unknown` carries the requested ID and name. This method has no budget, identity or authorization check.
2. `turn` requires room, spends one and preserves the cap and registry. `identity` distinguishes empty, duplicate and fresh nonempty IDs. Only fresh IDs reach tool selection. `reservations` gives the entire new list: append exactly the requested ID for `Run`, keep every entry in order for a refusal.
3. `attempt` cuts when `budget ≤ spent`, returning `None` and preserving the entire state. With room it must return `Some`. [`charged_turn`](../proofs/Lib.antt#L370-L383) derives both the strict budget precondition and the generated `turn` postcondition for that verdict, with the same arguments and states. A rejected proposal with room still costs one. [`run_fields`](../proofs/Lib.antt#L385-L394) states the ID, argument and first-program equalities directly for a successful attempt. It fails to check if `selection` drops argument equality, even when the implementation itself still forwards the right bytes.

[`registered_name`, `dispatch_projects` and `turn_projects`](../proofs/Lib.antt#L211-L257) relate these clauses to the [model](../specs/tool-loop.antt). Making `dispatched` unfoldable exposes its existing equations. Its comparison order is reversed relative to `contains`; `same_bytes` establishes equality in both directions. With `ids` and `names` the ordered projections of the old pending list and registry, the decision equations are:

```text
is_pending(id) = contains id ids
is_run(dispatch(id, name, args)) = dispatched names name
is_run(turn(id, name, args)) = nonempty(id) and not contains(id, ids) and dispatched(names, name)
```

These equations describe a pure verdict. The separate `dispatch_by_name` model theorem selects the name field of a model tool call. Neither establishes faithful parsing of provider bytes or authority to run a program.

### Completion contract

The proof-enabled library checks seven postconditions on **normal return** from [`Loop::complete`](../src/tool_loop.rt#L328-L353). Both return paths preserve the registry, cap and spend. The pending lengths satisfy `old = new + (if result then 1 else 0)`.

- **True:** `on_success` gives an index `i` in the original list at which the ID bytes match. Every earlier index differs. The new list is exactly `take i old ++ drop (i + 1) old`.
- **False:** `absent` rules out a matching entry at every index. `on_refusal` keeps the whole list unchanged.

The [scan invariant](../proofs/Invariants.antt) excludes a match in the prefix already examined. The [proofs for the compiler-generated goals](../proofs/Lib.antt) use `text_eq-eq` to relate the string comparison to byte equality. The successful branch supplies the scan index and uses the `rest` equation of [`Vec::remove`](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/library/alloc/src/vec/editing.rt#L117-L127). On exit, `at_bound` puts any hypothetical match inside the scanned prefix. The implementation body is unchanged.

This contract requires no uniqueness assumption. For a list constructed directly with two matching entries, one remains after success. [History preservation](#history-preservation) establishes uniqueness for a specific class of states. Termination and panic freedom are outside the seven clauses.

The [Wave 2 compiler controls](../plans/openrattle-2.0.md#wave-2--local-changes-on-7014f4e) changed only the function body in disposable copies. All eight contract-generation actions exited 0. The theorem action rejected seven violations:

| Mutation | Undischarged postcondition |
|---|---|
| Clear the registry, reset the cap or reset spend on success (three runs) | `tools_preserved`, `cap_preserved` or `spent_preserved` respectively |
| Omit removal, or return true on a miss (two runs) | `pending_length` |
| Return false after removing an entry | `pending_length` and `on_refusal` |
| Reverse the list before returning false | `on_refusal` only |

The eighth mutation, deleting index zero on every hit, passed the five-clause theorem action and failed `complete_middle_preserves_siblings`. The [Wave 3 controls](../plans/openrattle-2.0.md#wave-3--local-changes-on-7014f4e) compare the same erroneous bodies under the five- and seven-clause contracts. All five below passed the former theorem action. The latter rejected each at the indicated obligation.

| Body mutation | New undischarged obligation |
|---|---|
| Always delete index zero on success | Ordered survivors in `on_success` |
| Compare the scanned ID with itself | Equality with the requested ID in `on_success` |
| Start the scan at index one | Initialization of the prefix invariant |
| Omit the final entry using `len().saturating_sub(1)` | Coverage of all matching indices in `absent` |
| Reverse the survivors on success | Ordered survivors in `on_success` |

### Completion correspondence

The library compiler checks [`complete_projects`](../proofs/Lib.antt#L259-L291) as a consequence of the generated `tool_loop-impl-Loop-complete-ensures` type. Write `ids` for `map (λ p. p.id)`, preserving the order of the implementation's pending entries. For the ID bytes `id`, return value `result` and lists `old` and `new`, the theorem gives all three [model](../specs/tool-loop.antt) equations:

```text
contains id (ids old)     = result
completes id (ids old)    = result
remove_first id (ids old) = ids new
```

`same_id` relates `same id bytes` to `text_eq bytes id`. Making `same` unfoldable permits induction over its existing equations. For a hit, `at_take` lifts any match in the prefix to an earlier index in the original list. The contract excludes such a match. Splitting at the witnessed entry and projecting both pieces lets `remove_first_split` identify the surviving IDs. For a miss, `absent` and `on_refusal` give `remove_missing` and unchanged survivors. Both branches use `completes_iff_pending`.

In the [Wave 4 controls](../plans/openrattle-2.0.md#wave-4--local-changes-on-7014f4e), completing `a` in a constructed `[a,b,a]` gives `[b,a]`. Reversing the projection would require `[a,b]` instead. The compiler rejected that equality. A model comparing each byte to itself still passed the standalone checks and failed the new `same_bytes` proof. These controls exercise the correspondence separately from implementation mutations. The [artifact tests](../benchmark/test_completion_projection.py) inspect the exported theorem after a fresh build. They cannot establish proof validity or artifact provenance by themselves.

**Trust scope.** The local compiler objects report empty `holes`, `axioms` and `rests-on` lists. Three upstream prechecked objects in the import graph list `Prim.Axiom.lem` (excluded middle); `seplogic.Ra.IProd` also lists `Prim.Axiom.ac` (choice). The other two are `seplogic.Ra.Constructions.Opt` and `seplogic.Ra.Share.Defs.PosShare`. The project objects report no such dependence. The separate AnTT check enables native extensions and reports `trust.clean = false` with empty `assumed` and `on_trust` lists. Keep these scopes separate when interpreting the record.

### History preservation

[`ValidIds`](../proofs/Lib.antt#L293-L368) requires each ID to be nonempty and absent from the rest of the list. Fresh append preserves this property. Ordered first removal preserves it and leaves the requested ID absent, including on a miss. `repeat_refused` therefore gives `false` for a second completion of the same ID when the first input was valid and the first output pending list equals the second input pending list.

[`History`](../proofs/Lib.antt#L419-L458) starts at the generated `new` postcondition for a fixed registry and cap. Each step supplies the previous history ending at **the entire old state**, and the generated `attempt`, `turn`, `complete` or `close_batch` postcondition for that step. A direct `turn` also requires room. By induction, `history_valid` gives unique nonempty pending IDs, the original registry and cap, and `spent ≤ cap` after any finite number of these steps. There is no fixed bound on history length. The [Wave 5 controls](../plans/openrattle-2.0.md#wave-5--local-changes-on-7014f4e) include a constructed run → cut → completion → miss chain and rejection when the completion is skipped.

This theorem does not establish that a particular session or gate driver supplies such a history. The public fields allow other states. Re-admitting `a` after completion permits another result named `a`; the ID alone cannot identify the producing execution. Batch parsing, driver ordering, external result identity and exactly-once effects remain open.

### Batch closure

[`Batch tools cap s n ids`](../proofs/Lib.antt#L556-L584) starts with `new` and allows only `attempt` steps. Each `proposed` joins the entire preceding state and increments `n`, including on refusals and cuts. Only `Run` appends the requested ID to `ids`. `batch_state` derives a history, `s.spent = min(n, cap)` and `pending_ids(s.pending) = ids`. Here `n` counts attempts supplied to the library. A proposal the caller silently omits contributes no step.

There are two different conclusions about [`Loop::close_batch`](../src/tool_loop.rt#L364-L376):

- **Normal return.** The four public clauses give an empty pending list and unchanged tools, budget and spend. [`batch_closed`](../proofs/Lib.antt#L596-L604) applies those clauses to a batch, preserving history via `batch_drained`, validity of the admitted IDs and the exact spend. These facts alone leave the order of removal unspecified. [`closing_witness`](../proofs/Lib.antt#L531-L554) can construct an ordered chain between such endpoints even if the driver discarded the list.
- **Loop exit.** The [`Closing` invariant](../proofs/Invariants.antt#L25-L36) starts with an empty prefix. [Preservation](../proofs/Lib.antt#L460-L490) uses the generated `complete` call's before/after states, dereferenced ID and postcondition. The ID matches index zero, excluding a miss; first-match removal consumes the head. The starting IDs equal the completed prefix followed by the current pending IDs. [`close_exit`](../proofs/Lib.antt#L492-L508) uses the generated exit record, including the false length guard and final state equality, to identify the prefix with all starting IDs. The `drained` return goal takes its empty-list conclusion from this result. Given a `Batch` ending at that exact input state, [`batch_exit`](../proofs/Lib.antt#L586-L594) gives a `Closing` indexed by precisely the batch's `Run` IDs, a history extended by successful completions, an empty list and unchanged `min(n, cap)` spend.

These are conditional results about generated obligations. The proof carries no runtime event log. It does not establish that the unproved gate calls the method at every boundary or exclude extra calls with no state change. The [artifact checks](../benchmark/test_completion_projection.py) inspect the compiled constructors, statements, invariant, call and exit dependencies in both builds. They detect specific regressions in the pinned printer's output. Changes to the compiler, generated names or proof structure require review. [Wave 6 controls](../plans/openrattle-2.0.md#wave-6--local-changes-on-7014f4e) include a fully constructed exit after two admissions and two cuts, and a reversed implementation that still compiled with a weaker invariant and an endpoint witness.

### Batch reply

[`batch_reply`](../proofs/Lib.antt#L606-L661) takes a `Batch` of `n` attempts ending at the **entire** input of the next `Loop::attempt` and that attempt's generated normal-return postcondition. It equates the label of the returned `Option<Verdict>` with `next_reply` on the original registry, cap, `n`, previously admitted IDs and the next ID and name bytes. The rule is the first matching row:

| Condition | Label |
|---|---|
| `n ≥ cap` | `cut` |
| Empty ID | `empty_id` |
| ID already admitted | `duplicate` |
| Name registered | `run` |
| Otherwise | `unknown` |

`batch_state` gives `spent = min(n, cap)` and the ordered pending IDs. `history_valid` recovers the original registry and cap. The `charged` clause excludes `None` with room; `charged_turn` excludes a verdict at exhaustion. For a charged call, `turn_reply` uses the identity and selection clauses and the model's byte, membership and registration tests. A pending ID with an unknown name therefore yields `duplicate` while there is room. A cut masks both refusals.

The label omits the payload; [`run_fields`](../proofs/Lib.antt#L385-L394) covers the successful payload separately. The theorem starts at the library boundary. Two different exhausted prefixes can end in the same state and predict the same cut. The label alone cannot certify which commands the driver processed. [Wave 7](../plans/openrattle-2.0.md#wave-7--local-changes-on-e677825) records the constructed prefixes and negative controls.

### Terminal states and controls

`Answered` means a response contained no calls. `BudgetExhausted` means the session stopped at its limit. Provider I/O errors set `Failure`; see `provider_failure_ends_turn_failure` and `conventional_arm_constructs`. A refused call can be followed by another model round. The prototype has no session cancellation transition.

The conventional arm checks budget **between rounds**, charges dispatches only, and looks up names without pending-ID checks. It exists as an experimental comparator. The [offline comparison](../benchmark/REPLAY.md) stops at the first verdict difference on the same proposed calls. Later model behavior is unknown.

### Workspace entry point

The [terminal](WORKSPACE.md) passes a batch cap and batch-local ID numbers to [gate.rt](../src/gate.rt). Each reply is limited to 64 proposals. For a finite request the cap is `min(64, remaining)`; `unlimited` supplies 64 for each new batch. No batch can spend more than 64. The replay case records this local cap. The Python session tracks any cumulative limit. `test_uncapped_turn_crosses_batches_and_keeps_native_guard` in [test_agent.py](../tests/test_agent.py) contrasts an uncapped 66-attempt request with a cut at 65. This runtime control gives no termination guarantee for uncapped requests.

The gate reserves admitted IDs until the entire batch has been decided. The worker closes those reservations before returning control to the Python executor. [Python](../openrattle_cli/policy.py) requires a successful exit and exact ASCII stdout, including one LF after each expected verdict. A [truncated or differently separated reply](../tests/test_agent.py#L739-L758) stops the batch before releasing an operation. This is a synchronous decision protocol; it does not track operating-system jobs. Interrupted, declined, paused and over-budget requests stop without a final model call. The pilot's spawn-failure transition does not apply.

The [batch control](../tests/test_agent.py#L760-L789) compares decisions on raw IDs with the projected commands and native replies. It sends all four-call sequences over an empty ID, two distinct Unicode spellings, one registered tool and one unknown name at caps 1–4. The same native process handles all 5,184 batches. It also checks a full 64-call batch with 63 and 64 attempts available. The control observes verdicts across resets. It cannot tell whether the driver completed each old reservation before discarding the old state.

The [gate parser](../src/gate.rt#L20-L60) accepts one to three ASCII digits for a number and exactly `0` or `1` for a bit. A zero call ID becomes empty; a positive ID keeps its original spelling. The gate validates a new cap before closing the preceding batch. [Malformed input](../tests/test_agent.py#L1065-L1076) or a read error stops the gate with exit 1. A prefix can already have printed verdicts. Python rejects the whole reply even when the prefix matches every expected verdict. No close is promised on failure.

The [instrumented probe](../benchmark/test_batch_close.py) marks each successful line read and observes `attempt` inside the library. It compares the requested ID, tool, argument bytes, returned label and state with expectations from the input and fixture verdicts. [Snapshots](../benchmark/gate_trace.rt) include the cap, spend, ordered registry with programs and ordered pending IDs. They go to stderr only in disposable unproved builds using synthetic data. On 6,480 four-call batches at caps 0–4, all 25,920 proposals matched exactly one attempt apiece. Cap zero is a direct gate control; `Policy.batch` requires a positive budget.

Printing `cut` directly at cap zero preserves stdout and spend but loses the attempt. Moving it to the next identical command even preserves the total count. The read markers detect both changes. At reset and EOF the probe also checks `close_batch` entry, `complete` IDs and the state after closing, including empty batches, the startup guard and a 64-ID batch. In the mixed case, reset consumes `2,1,3` and EOF consumes `1,2`. Skipping either close, reversing order or repeating a completion still produces the same stdout. These finite observations leave correspondence of the uninstrumented driver open.

The Python session pauses an uncapped turn after four consecutive rounds with no completed tool. This additional stop is covered by `test_uncapped_turn_pauses_on_repeated_refusals_without_learning_a_read_stall`. It has no Rattle or AnTT obligation discharged and does not create a read-stall observation.

| Input to the Rattle library | Checked contract | Runtime controls | Trusted boundary |
|---|---|---|---|
| `may_apply(approved, unchanged)` | Returns `unchanged` if approved and false otherwise. | `reviewed_snapshot_required`; stale, declined and fresh proposals in [test_agent.py](../tests/test_agent.py). | Python binds the proposal, reads the terminal and compares file snapshots. |
| `supports_change(current, success, exercised)` | True exactly when all three inputs are true. | `change_evidence_needs_current_success_and_tests`, all eight input triples at startup, [19 workspace histories](RESEARCH.md#execution-journal) and [recipe drift controls](../tests/test_recipe_identity.py). | Python checks the reviewed edits, snapshot, recipe digest, exit and test output. Project tests can misreport results. |
| `may_advance(phase, action, same, live)` | Requires matching identity, phase and action in 1–3. Only start requires a live permit. | `execution_requires_the_right_phase_identity_and_start_window`, [100 input combinations](../benchmark/test_evidence.py), [recovery tests](../tests/test_journal.py) and [four compiler controls](RESEARCH.md#execution-journal). | Python binds the permit, samples the clock, saves phases and performs the operation. |
| `may_promote(ready, passed, current, approved)` | Requires all four inputs. | `promotion_requires_local_and_independent_checks_and_review`, [16 inputs and 12 staging histories](RESEARCH.md#staged-python-review), [receipt and interruption controls](../tests/test_candidate.py). | Python binds the staging request, local receipt, private checks, checkpoint and project snapshot and performs sequential writes. |
| `may_repair(repairs, fresh, room)` | Requires fewer than two prior repairs and both flags. | `repair_requires_fresh_failure_and_room_for_recheck`, [16 input combinations](../benchmark/test_evidence.py) and [repair controls](../tests/test_repair.py). | Python classifies public failures, tracks snapshot history and counts remaining attempts. |
| `leaves_room(left, phase, action)` | Compares the post-charge remainder with the table below. Zero always denies. | `verification_reserves_read_edit_test_and_answer`, [60 gate inputs](../benchmark/test_evidence.py), [batch and boundary controls](../tests/test_candidate.py), [compiler mutations](RESEARCH.md#m4-verification-budget). | Python classifies the action and evidence, counts calls and stops the batch on denial. |
| `may_group(count, independent, admitted)` | Requires 2–4 calls and both flags. | `grouped_reads_require_admission_independence_and_current_results`, [24 gate inputs](../benchmark/test_history.py), [four compiler controls](RESEARCH.md#m5-concurrency-and-recovery). | Python checks batch verdicts, path-only reads, distinct paths, budget and reservation. |
| `may_publish(complete, matched, current)` | Requires all three flags. | Same native test, [eight gate inputs](../benchmark/test_history.py), [three compiler controls](RESEARCH.md#m5-concurrency-and-recovery), [drift and interruption](../tests/test_agent.py). | Python joins workers by execution ID, compares paths, rechecks the files and updates read state. |
| `pause_reads(streak, early)` | Pauses at three or four according to `early`; always continues at streaks below three. | `early_pause_preserves_double_checks`; a prior answered triple read vetoes the candidate. | The terminal classifies read-only rounds and compares their paths and output. |

These predicates are total. Their contracts say nothing about whether an approval was genuine, tests were adequate or repeated reads were useful. Replaying a conflict exercises the decision bits without accessing the original file. Before asking for approval, Python refuses edits and undo on [selected verification paths](WORKSPACE.md#files-the-agent-can-read-but-cannot-change). `test_verification_files_are_readable_but_never_offered_for_approval` checks the path filter; `test_protected_edit_returns_feedback_and_valid_edit_still_works` checks a permitted neighboring edit. Path classification is outside the Rattle contract.

With [parallel reads](WORKSPACE.md#parallel-reads) enabled, `group COUNT INDEPENDENT ADMITTED` can admit collection only after the ordinary batch decisions. Ineligible batches follow serial processing, including cuts and refusals. All grouped attempts are charged and given separate journal IDs before any worker starts. A result with the wrong ID stops the request. `publish COMPLETE MATCHED CURRENT` controls release of a collected group in request order. Missing files, drift or a timeout release no data. The synchronous gate sees predicate inputs; the [offline history check](../benchmark/README.md#m5-bounded-histories) observes bounded schedules separately. The AnTT dispatch model covers neither collection nor progress.

The [worker identity control](../tests/test_agent.py#L1022-L1063) reuses two provider IDs and the same paths across groups. Replaying the previous second result with identical contents but its earlier execution key interrupts the turn, withholds the whole second group and requires another read before editing. This exercises the local [Python collector](../openrattle_cli/parallel.py#L11-L28). Late results across clients and restarts remain open.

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

The separate [longer histories](../benchmark/test_completion_histories.py) compare the [native probe](../benchmark/completion_histories.rt) with Python after every operation. Sixteen seeded histories of 128 steps each run with caps 10, 65 and 96. Shared prefixes, composed and decomposed spellings of `é` and `猫` exercise byte identity in the ordered survivors. Deleting entry zero instead of the matched entry gives the same success, spend and count at step seven but the wrong list. The probe also checks the registry, first matching program and argument bytes. Substituting the first registry entry for the selected program or dropping the quoted edit arguments fails even with the correct pending list. This is sampled runtime evidence from the unproved preview build. It leaves the M1 inputs unchanged.

### Proof boundary

The [admission](#admission-and-dispatch), [completion](#completion-correspondence), [history](#history-preservation) and [batch closure](#batch-closure) results assume the compiler's semantics, generated obligations, imported library contracts and checked logic. The library proof leaves termination, panic freedom, authorization, gate and session enforcement, and late results after ID reuse open. The provider, session and process modules are excluded by [BUILD.bazel](../BUILD.bazel), as are the runtime tests in the test variant. The package, gate and REPL remain unproved.
