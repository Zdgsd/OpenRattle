# Tool-loop transition evidence

This table describes the controlled path in [session.rt](../src/session.rt) and [tool_loop.rt](../src/tool_loop.rt). `Loop` holds a registry, pending IDs, `spent` and `budget`. The budget belongs to the session. A fresh benchmark process starts a fresh session. Given room, `Loop::turn` guarantees that `spent` increases by one, the cap stays fixed and the new count stays within it, including on an identity or lookup refusal. Its precondition requires the caller to check the budget.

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

### Proof boundary

`Loop::new` specifies initial state; `Loop::turn` and `Loop::over_budget` specify spending and the stop predicate. The separate [AnTT model](../specs/tool-loop.antt) proves properties of lookup and removal. Preserving uniqueness across arbitrary transitions, connecting the model to the implementation and proving that all sessions enforce these rules remain open. The provider, session and process modules are excluded by [BUILD.bazel](../BUILD.bazel). The package and REPL remain unproved.
