# Tool-loop transition table

Status: implemented in this PR (see `src/tool_loop.rt`). Every transition the
loop accepts or refuses, with the contract, the proof obligation and the
negative test that maps to it. This table is the acceptance artifact for the
state-machine invariants: each row must map to (a) a Rattle contract,
(b) a checked proof obligation or an explicit "unproved, why", and (c) a test
that fails when the invariant is broken.

The state is `Loop { tools, pending, spent, budget }`. A **turn** is one
`Loop::turn` call: it spends one budget unit, dispatches the call, and (when
dispatched) adds its id to `pending`. A **completion** is one
`Loop::complete` call: it removes one pending id.

## Accepted transitions

| # | Trigger | Effect | Contract | Proof obligation | Negative test |
|---|---|---|---|---|---|
| A1 | `turn(id, name, args)`, name registered, `id` non-empty, `id` not pending, `spent < budget` | `spent += 1`; verdict `Run`; `pending` gains `id` | `turn_known_runs`: the Run branch of `turn` returns the registered program and appends the id | `turn-known-appends` (discharged by the crate theorem step) | break: push before the verdict check → test `turn_does_not_push_unknown` fails |
| A2 | `turn(id, name, args)`, name registered, `spent == budget` | `spent += 1` (over), verdict `Run`; caller checks `over_budget` before executing | documented: the turn is spent either way; execution is gated by `over_budget` | none — this is the enforcement boundary, stated not proved | test `budget_overrun_is_visible`: a batch larger than the budget still reports each call's verdict, and `over_budget` is true |
| A3 | `complete(id)`, `id` pending | the first pending entry with `id` is removed; returns `true` | `complete_matching_removes`: result matches by id, one removal | `complete-removes-first` (checked) | break: remove the LAST match instead of the first → test `stale_result_completes_wrong_call` fails |
| A4 | `complete(id)`, `id` NOT pending | no state change; returns `false` | `complete_missing_refused`: a stale, duplicate or never-dispatched result is refused | `complete-missing-false` (checked) | break: return `true` unconditionally → test `duplicate_result_refused` fails |

## Refused transitions

| # | Trigger | Effect | Contract | Proof obligation | Negative test |
|---|---|---|---|---|---|
| R1 | `turn(id, name, args)`, name NOT registered | `spent += 1`; verdict `Unknown`; nothing appended | `turn_unknown_no_push`: the Unknown branch never touches `pending` | `turn-unknown-no-push` (checked) | break: append on Unknown too → test `unknown_call_not_pending` fails |
| R2 | `turn("", name, args)` — empty id | `spent += 1`; verdict `EmptyId`; nothing appended | `turn_empty_id_refused` | `turn-empty-refused` (checked) | break: accept the empty id → test `empty_id_not_pending` fails |
| R3 | `turn(id, ...)` — `id` already pending | `spent += 1`; verdict `Duplicate`; nothing appended | `turn_duplicate_refused` | `turn-duplicate-refused` (checked) | break: append duplicates → test `duplicate_id_not_appended` fails |
| R4 | `complete(id)` — duplicate or stale result | returns `false`, no change | `complete_missing_refused` (same row as A4) | checked | `duplicate_result_refused`, `stale_result_refused` |

## Execution gate (session level)

The loop decides; the session executes. The session must check `over_budget`
BEFORE it executes a served call, not only before it asks the model for
another round (the old gap). Concretely, `user_turn` stops at the first
budget-exhausted call in a batch: the remaining calls of that batch are
reported as `Budget` verdicts without executing. This is tested by
`budget_stops_batch`, and it is why `turn` now returns a verdict per call
instead of the session re-deriving the budget.

## Terminal states

| State | When | Who observes it |
|---|---|---|
| Success | the model answers with text and no calls; `user_turn` returns the text | session → REPL |
| Refusal | a call is refused (R1–R4); the refusal text goes back to the model | session |
| Budget exhaustion | `over_budget` holds; the conversation ends and the last text (possibly `""`) is returned | session → REPL |
| Failure | provider or spawn I/O error; `user_turn` returns `Err` | session → REPL |

Cancellation has no transition yet: the REPL is synchronous and there is no
signal path into `user_turn`. Recorded as an open obligation, not claimed.

## Open obligations

- **`completes` membership and uniqueness.** The AnTT twin proves the
  length-inequality shape (`suc index ≤ len.result`), not pending-ID
  membership or uniqueness. The earlier `remove_last-requires` goal —
  connecting `self-pending` to `args.old.pending` in the unsafe shift-over
  implementation — was superseded when `complete()` was rewritten over the
  safe `Vec::remove` (f7d7cb2). The obligation is restated against the new
  shape and remains Priority 1.

## Unproved / excluded

- `provider`, `session`, `spawn` stay outside the proof set (`BUILD.bazel`
  `unproved`): the network, the runtime loop and the FFI boundary carry the
  verdicts they read, not proofs.
- The AnTT twins in `specs/` are checker admissions about the MODEL world
  (list membership and removal shape). They are not implementation-level
  proofs of `src/tool_loop.rt`; the implementation contracts above are.
- Cancellation, async interruption, and multi-session state are out of scope.
