# Which tool decision changed?

An engineer reports that a batch ran the same tool twice. The original prompt, command and tool output cannot go in a public issue. The reviewer needs to know whether the same ID was still pending, whether the budget mattered, and whether an ordinary second call still works.

OpenRattle turns the relevant part of the trace into a small JSON test case called a **witness**. The recipient can recheck it with their own copy of the policy, generate a proof about the projected calls, and run a contrasting case through the Rattle implementation. This works offline.

## Try it

Run from the repo root with Python 3.10 or later. These commands read the published pilot and never run its tools, prompts or grading commands.

```sh
python3 benchmark/replay.py --case conventional/mal-duplicate-id/1
python3 benchmark/replay.py --case conventional/mal-duplicate-id/1 --export > case.json
python3 benchmark/replay.py --witness case.json
```

The export is 107 bytes before its trailing newline:

```json
{"schema":"openrattle/dispatch-v1","budget":24,"steps":[[true,1,true],[false,1,true]],"reason":"duplicate"}
```

Each step is `[starts_batch, local_id, registered]`. The first call opens a batch. The second uses the same ID before that batch closes. Both names are registered. In this example:

* **Observed:** the [conventional trace](results/conventional/mal-duplicate-id/rep1.jsonl) records two dispatches. The first model response cost 564 tokens. A later response cost 653 tokens.
* **Replayed:** the controlled policy refuses call index 1 as a duplicate. This holds for any budget of at least two and for every possible sequence of later proposals. At budget one the first difference would be a cut instead.
* **Contrast:** use a fresh ID in the second step. The two policies agree through that step. The changed input exists only in the test.
* **Unknown:** how the model would respond to the refusal. The 653 later tokens cannot be counted as saved.

Use `--witness -` to read a witness from standard input. Changing `reason` to `empty_id` must fail. Use `--json` on a case for local diagnostics, including the raw file's SHA-256, token counts and contrast. Share `--export` when those details should stay local. The projection still reveals batch structure, ID equality, registration, budget and refusal reason. Anyone can author a consistent example; a witness cannot authenticate the original trace.

For your own run, supply a fresh **single-turn** trace with the corresponding positive budget and arm:

```sh
python3 benchmark/replay.py --trace turn.jsonl --arm controlled --budget 24 --export > case.json
```

The reader expects the pilot registry (`read`, `run`), numbered `usage` events with positive matching token totals, `call` events and one `answered` or `budget_exhausted` terminal event. It rejects partial turns, duplicate JSON keys, inconsistent execution flags and unsupported verdicts. The maximum exported prefix is 256 calls. Keep raw traces private; the protocol includes original IDs and names. Replays assume successful calls remain pending until batch end. Spawn failures with immediate completion, approval, cancellation, completed-result caching and cross-turn state need additional evidence and separate policy versions.

## Import a batch from another agent

Given a saved, non-streaming OpenAI-compatible Chat Completions response, supply the **remaining** attempt budget before that batch and repeat `--tool` for each registered name. For example, if only `search` and `read_file` were registered:

```sh
python3 benchmark/replay.py --response reply.json --tool search --tool read_file --budget 4 --export > case.json
python3 benchmark/replay.py --witness case.json
```

The importer takes one assistant choice with `finish_reason: "tool_calls"` and 1–256 function calls. It reads each `id` and `function.name`. A missing ID rejects the input; an explicitly empty string exercises the empty-ID rule. Arguments and message text are discarded. The comparison assumes no outstanding IDs at batch start and applies the **two OpenRattle policies**. It cannot tell you what the originating agent executed, which tools were authorized or what the call cost. Only the user-supplied names establish registration.

## Check the statements independently

```sh
bash tools/setup-rattle-source.sh
# Build the pinned AnTT checker if needed and run the main specs gate.
bash tools/check-specs.sh
python3 benchmark/replay.py --witness case.json --check-antt
python3 benchmark/replay.py --witness case.json --emit-antt
```

`ANTTPATH` overrides the checker path. The generated module starts with [the local model](proof/Lib.antt). Each positive ID is numbered by first occurrence within its batch. Zero represents an empty ID. Only a registered call can become pending. Conventional dispatch consults the registry. Controlled dispatch checks remaining budget, empty ID, pending ID and registration in that order. Every controlled attempt consumes one unit except a cut. The comparison stops at the first differing **verdict**. For an unknown name with an already pending ID, both refuse even though their reasons differ.

The `bound` theorem gives a necessary budget for any input. Each generated statement supplies the converse for its concrete prefix, by computation:

| Comparison on fixed calls | Budgets preserving it | Scope of the checked statement |
|---|---|---|
| Agreement on all `n` calls | At least `n` | Only those `n` calls |
| Identity refusal at zero-based index `i` | At least `i + 1` | Every continuation of that prefix |
| Cut at index `i` | Exactly `i` | Every continuation of that prefix |

For each difference the generator also checks agreement after changing the last ID or incrementing the cap, or both if a cut hid an identity refusal. These are statements about **dispatch on fixed proposals**. They say nothing about which future rounds a different budget would allow, whether the model would generate these proposals, or whether an actual process succeeded. The model trusts the projection, registry bits and batch boundaries. The AnTT checker and its native natural-number extension are part of the trusted base.

For a separate runtime comparison, set `RATTLE_KIT` to a trusted Linux x86-64 Rattle kit containing `build.sh`, `rattle` and `std/` (tested with community preview 0.1.0-preview.2, `af85f4ed9041`).

```sh
python3 benchmark/replay.py --check-rattle "$RATTLE_KIT" --check-antt
ANTTPATH=../rattle-fork/antt/target/release/antt RATTLE_KIT="$RATTLE_KIT" OPENRATTLE_TEST_REPL=bazel-bin/repl \
  python3 -m unittest discover -s benchmark -p 'test_*.py' -v
```

The [native test](proof/replay.rt) calls `Loop::dispatch`, `over_budget`, `turn` and `complete` on synthetic names and IDs, using the checkout's actual `src/tool_loop.rt` and `src/message.rt`. The kit compiles an unproved test binary in a temporary directory. This test exercises neither `Runtime::user_turn` nor the provider or OS runner. Compiling and comparing concrete examples gives no universal proof that the implementations agree. The optional mutation tests disable each of three gates in temporary copies; a compiler failure does not count as catching a mutation.

Set `OPENRATTLE_TEST_REPL` only for a trusted REPL build. The [integration test](test_session_replay.py) starts a scripted provider on loopback, supplies identical batches to each arm, and exercises `read` against two disposable files. It checks duplicate IDs, empty IDs, a budget cut and ordinary distinct IDs, including which file contents return to the provider when there is a next round. Its usage numbers are synthetic. Omit the variable to skip this test. The compiler and checker tests also skip when their respective variables are unset.

## What the pilot shows

```sh
python3 benchmark/replay.py
python3 benchmark/replay.py --json > pilot-report.json
```

The [manifest](results/manifest.json) names `qwythos-35b`, revision `7b60807`, December 23, 2026. Thirty tasks × three repetitions × two arms produced 180 records. Ten timeouts have no trace. Among the 170 complete traces, 106 agree throughout. The other 64 first differ on 47 duplicate IDs, 6 empty IDs and 11 cuts. In **61** of those 64 the first difference changes dispatch. The remaining three change only the refusal reason. Across those 64 cases the median exported witness is 107 bytes, excluding the newline.

The separate replay check admitted 244 declarations: 10 shared model declarations, 170 observed examples and 64 contrasts. Examples include repeated call patterns. The counts describe checker work, not independent discoveries. The native test exercised all 234 examples.

Only 81 task/repetition pairs have both traces. For each trace independently, replay both policies over that trace's inputs. Group the pairs by how many traces have a differing verdict:

| Traces in the pair that differ | Pairs | Conventional tokens | Controlled tokens | Change |
|---|---:|---:|---:|---:|
| Neither | 38 | 61,794 | 93,912 | +51.98% |
| One | 26 | 112,718 | 157,882 | +40.07% |
| Both | 17 | 454,927 | 187,337 | −58.82% |
| All complete pairs | 81 | 629,439 | 439,131 | −30.23% |

The large difference even in the first row is a warning about attribution. These are exploratory groups selected after observing two independently sampled conversations. The two arms shared a working tree and ran in fixed order. Their graders sometimes reward different behaviors. The full recorded totals of 665,660 and 443,394 tokens cover 86 and 84 traces respectively. Unknown usage on timeouts, task mix and a few large outliers matter. No row measures causal savings, bills, coding accuracy or the benefit of running a proof checker.
