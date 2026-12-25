# B2 Mutation Catalogue

Priority-1 deliverable of the frozen execution plan (v4). The full mutation
suite: every adversarial mutation must produce the verdict the catalogue
predicts. Reproduce with:

```
ANTTPATH=~/.cache/rattle-agent-src/rattle/antt/target/release/antt \
  EVIDENCE_OUT=benchmark/mutation-catalogue.json bash tools/check-mutations.sh
```

Machine-readable evidence: `benchmark/mutation-catalogue.json`.
Checker: pinned-source antt (`src-84206f...` stamp, verified by
`tools/check-specs.sh`), every mutation checked with `--no-cache`.

## Design

Three families, matching the three assurance levels:

1. **Theorem mutations (T-family).** A proved statement is altered:
   strengthened, weakened, or made false in another way. A false mutation
   must be REJECTED; a still-true mutation must be ACCEPTED (positive
   control, so rejections carry information).
2. **Definition mutations (D-family).** A definition's body is altered while
   its dependent theorem stays the same. The theorem must now FAIL: this
   demonstrates the theorem pins the definition, i.e. the proof is not
   vacuous with respect to that part of the implementation.
3. **Runtime mutations (R-family).** The Rust runtime (`.rt` files) is
   altered and the conformance check must diverge from the proved property.
   These need `build/rattle`; they are catalogued below and run when the
   repl lands.

A note on the original probe: the Dec 23 probe files (`_mutate1.ratt`,
`_mutate2.ratt`) exited 2, which is antt's no-module/unreadable verdict, not
a proof rejection: the probe files sat outside a library project and carried
the wrong extension, so nothing was checked. Both reviewer examples are
re-run here as proper `.antt` modules inside `mutations/` (which carries its
own `antt-project.json` with the same mount geometry as `specs/`), and both
are rejected for real, at exit 1.

## Results: theorem and definition mutations (9/9 as predicted)

| Mutation | Family | Type | Verdict | Predicted | What it demonstrates |
|---|---|---|---|---|---|
| T1 `same-refl-stronger` | T | strengthening, false | rejected | rejected | `same-refl` claiming ANY two lists equal (not merely identical ones) is false: `same [0] [1]` computes to false. The reviewer's example, checked for real. |
| T2 `same-refl-weaker` | T | weakening, true | accepted | accepted | Positive control: reflexivity restricted to the empty list is still true, and the checker admits it. Rejections are not rubber stamps. |
| T3 `completes-membership-drop-plus1` | T | weakening, false | rejected | rejected | The reviewer's second example: dropping the `+1` from `completes_membership` makes the claim false on the matching path (the list does not actually stay the same length). |
| T5 `remove-first-split-drop-hypothesis` | T | strengthening, false | rejected | rejected | `remove_first_split` with the `contains id xs ≡ false` hypothesis dropped: false when the first match sits inside `xs`. The hypothesis is load-bearing. |
| T6 `completes-membership-drop-hypothesis` | T | strengthening, false | rejected | rejected | `completes_membership` with the `contains` hypothesis dropped: false on the empty pending list, exactly where the missing hypothesis bites. |
| T7 `remove-first-split-false-variant` | T | false variant | rejected | rejected | Conclusion weakened to "the removed entry stays in place": computes `ys ≡ id ∷ ys` on the nil case. Caught. |
| D1 `same-base-false` | D | definition flip | rejected | rejected | `same [] []` flipped to false breaks `same-refl [] = refl`. The theorem pins the definition. |
| D2 `remove-first-flip` | D | definition flip | rejected | rejected | `remove_first`'s cond branches swapped (removes the first NON-match) breaks `completes_membership`'s true branch. The theorem pins the definition. |
| D3 `contains-base-true` | D | definition flip | rejected | rejected | `contains _ [] = true` breaks `completes_membership`'s nil case (it would prove 1 ≡ 0 with no usable hypothesis). The theorem pins the definition. |

## Results: runtime mutations (catalogued, pending `build/rattle`)

| Mutation | Target | Conformance check |
|---|---|---|
| R1 flip text order | `src/message.rt` `text_of`: concatenate `rest ++ s` instead of `s ++ rest` | The `.rt` result must equal `specs/message.antt`'s `text_of` on a two-part message. Under R1 it does not. |
| R2 drop the duplicate guard | `src/tool_loop.rt` `is_pending` (the `== id` scan): remove the guard so a duplicate id enters pending twice | The duplicate gate stops answering `Duplicate`; the idempotency property (`same-refl`'s runtime twin) is violated on the second call. |
| R3 flip the status decode | `src/spawn.rt` `decode_status`: 128 → 256 (or swap the cond branches) | `exit_codes`/`signal_codes` conformance fails: the decoded code no longer matches bits 8..15 / 128+signal. |

## What the catalogue establishes, and what it does not

Established:

- The three theorems carry weight: every false variant (stronger, weaker,
  false-variant) is rejected by the checker.
- The theorems pin their definitions: flipping a definition body breaks the
  dependent theorem. The proofs are not vacuous with respect to `same`,
  `remove_first`, `contains`.
- The checker discriminates: the one still-true mutation is accepted, so the
  eight rejections are information, not reflex.
- No axioms anywhere: the gate evidence shows zero axioms in all three spec
  files, so nothing rests on an unexplained assumption.

Not established (the honest boundary):

- Runtime conformance. Detecting a mutated IMPLEMENTATION does not prove the
  unmodified Rust implementation satisfies the antt theorem. That is level 2
  of the three assurance levels, and it needs the repl (`build/rattle`).
  Until then the runtime is described as mutation-tested against formally
  specified properties, not formally verified.
- Seven of the fourteen declarations (`text_of` ×2, `decode_status`,
  `exit_codes`, `signal_codes`, `dispatched`, `dispatches`, `completes`) have
  no theorem dependent on them; they are pinned only by runtime conformance
  (R-family) or not at all. The catalogue says so explicitly rather than
  overclaiming.
