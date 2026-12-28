# M1: offline Rattle and Blood comparison

For the later M5 study, see [bounded history replay](../README.md#m5-bounded-histories), the [recorded outcomes](m5.json) and [progress assumptions](../../docs/RESEARCH.md#m5-concurrency-and-recovery). The M1 tables below cover dispatch and completion.

**M1 completed at [`41405c2`](https://github.com/Zdgsd/OpenRattle/tree/41405c2d80a47e9b9f4d28b94ed22e264046a8ee), Linux x86-64.** Python and both Blood engines accepted the four observed Rattle tables and caught the eight specified implementation mutations. No discrepancy was observed on the original code within this scope. Normal OpenRattle sessions have no Blood dependency.

## What was compared

The [coordinator](../conformance.py) copies the real [tool loop](../../src/tool_loop.rt) and [message module](../../src/message.rt) to a temporary directory. It compiles the [test probe](probe.rt) with the standalone preview kit's **unproved** build. Each input line resets `Loop`, applies the given sequence and reports the final budget, spent count, ordered pending IDs and verdict. Neither a model nor a tool executor participates.

The first character is the budget. Each following character selects an operation. Within each column the IDs are empty, `a`, `b` respectively:

| ID | `read` | `edit` | unknown | complete |
|---|---|---|---|---|
| empty | `a` | `d` | `g` | `j` |
| `a` | `b` | `e` | `h` | `k` |
| `b` | `c` | `f` | `i` | `l` |

For example, `2bb` spends twice and returns `Duplicate`. `2hb` spends twice and returns `Run` because the earlier unknown tool never reserved the ID. `1bb` returns `Cut` without spending a second time. `2bkb` permits reuse after completion; `2bkk` rejects the second completion. `2bck` removes the first pending ID and `2bcl` removes the second.

All `4 × (1 + 12 + 12² + 12³ + 12⁴) = 90,484` histories of length 0–4 were observed. Another 64 histories of length 32 used Python 3.10 `Random(20261227).choices`, 16 per budget, checking every prefix. These longer inputs are sampled. They include many cuts because the budget remains small. The coordinator groups actual results by the **observed** state before the last step and the last operation. Missing rows, contradictory repeats and inconsistent transitions fail the check. No missing output is filled from a reference implementation.

The [Blood model](model.blood) defines its own transitions. It treats a refusal as a legal action with a refusal verdict. It charges each attempt except a cut and checks completion without charging budget. For each cap, `try_explore` must exhaust the finite graph with the specified counts. `conform` checks the replayed table from reset. `try_refine_out` checks the state and exact verdict after restoring snapshots. The last verdict is excluded from snapshot identity. Only bounded integers and a fixed verdict vocabulary from the probe enter generated Blood test data.

| Budget | Reachable states | Edges | Blood exploration depth |
|---:|---:|---:|---:|
| 0 | 1 | 12 | 1 |
| 1 | 4 | 48 | 2 |
| 2 | 9 | 108 | 3 |
| 3 | 14 | 168 | 4 |
| Total | 28 | 336 | 4 maximum |

Depth includes the outgoing edge from the deepest expanded state, including a transition to an already visited state. The first test assumed it meant the shortest path to the deepest state. The zero-budget graph reported depth 1 for its self-loops. The counts above follow [Blood's implementation](https://github.com/anomalyco/blood/blob/f3fc22cb0beab5bef698feaf274a7d472deb61af/pkg/verify/space.blood#L699-L711).

## Dispatch coverage

The cross-product is attempts remaining (0, 1, 2+), ID status (empty, fresh, pending, seen only on an unknown tool) and registration (yes/no). The coordinator also classifies the first-divergence prefixes of the 170 available [pilot traces](../REPLAY.md) and the actual startup batch from `guard_checks` for an empty project. These count proposal shapes only. The 10 missing pilot traces and the suffix after each first difference contribute nothing. No pilot grading command is run.

| Source | Distinct conditions |
|---|---:|
| Frozen pilot prefixes | 9/24 |
| Empty-project startup batch | 5/24 |
| Union | 10/24 |
| Generated probe | 24/24 |

These 24 short inputs reproduce all conditions. Each entry pairs registered and unregistered calls. Adjacent rows contrast the budget boundary.

| Remaining | Empty | Fresh | Pending | Unknown only |
|---|---|---|---|---|
| 0 | `0a`, `0g` | `0b`, `0h` | `1bb`, `1bh` | `1hb`, `1hh` |
| 1 | `1a`, `1g` | `1b`, `1h` | `2bb`, `2bh` | `2hb`, `2hh` |
| 2+ | `2a`, `2g` | `2b`, `2h` | `3bb`, `3bh` | `3hb`, `3hh` |

The probe accepts zero initial budget, steps after a cut and explicit completions in any order. The workspace starts batches with a positive cap, stops at a cut and closes reservations at batch end. Several histories here belong only to the library test surface.

## Mutation results

Each mutation edits one uniquely matched site in a temporary copy of `tool_loop.rt` and rebuilds the probe. The coordinator runs every short history at the indicated cap on that build. `verify.breaks` must find the prescribed action and failure kind. The paired comparison also checks every action in `Witness.Edge`, including the prefix. An unrelated failure, missing observation, failed build, skipped test or inconclusive verdict earns no credit.

| Mutation | Shortest input | Final action (zero-based) | Required Blood failure |
|---|---|---:|---|
| Report an empty ID instead of a cut | `0a` | 0 | `ConformOutput` |
| Skip the charge on an empty ID | `1a` | 0 | `ConformDrift` |
| Report a duplicate for an empty ID | `1a` | 0 | `ConformOutput` |
| Report an empty ID for a duplicate | `2bb` | 1 | `ConformOutput` |
| Admit an unknown tool | `1h` | 7 | `ConformDrift` |
| Omit the pending reservation | `1b` | 1 | `ConformDrift` |
| Keep the pending ID on completion | `1bk` | 10 | `ConformDrift` |
| Succeed on unmatched completion | `0j` | 9 | `ConformOutput` |

Both engines caught **8/8** of these mutations, with zero survivors and four passing control tables per engine. A `Proved` result here concerns the finite Blood graph and its offline table. The coordinator, probe, compilers and state projection are trusted. No claim covers arbitrary histories, live Rattle process conformance, payload contents, authorization, providers, concurrency or the whole agent. The implementation-to-specification proof remains open.

## Paired comparison with Python

The [Python reference](../conformance.py) uses the existing [`decision`](../replay.py) for dispatch and adds ordered reservations, charging and completion. It explores the table breadth first in `a`–`l` order. It reports `Drift` for a wrong state, even when the verdict also changed, and `Output` for a wrong verdict alone. The checkers share the measured input and the expected mutations. Neither takes the other's computed answers as input.

For a negative control I changed the expected duplicate witness from `2bb` to `2eb` in memory, leaving the mutation and final action unchanged. Python reported `got ('2bb', 'Output'), expected ('2eb', 'Output')`. Blood VM rejected `openrattle.loop.duplicate` with `assertion_failed: 1 != 4`. The first step identifies which registered tool made the reservation. The checks compare exact paths and failure classes; they do not measure how quickly a developer could repair the fault.

`--compare` runs six pairs per engine with Python first on odd trials and Blood first on even trials. Each pair rebuilds all nine probes, collects observations once and checks the same tables twice. A change in the results or in the SHA-256 of the complete probe input and output streams aborts the comparison. Each stream ends with a NUL separator. Blood time includes validating its pins, staging a fresh workspace, generating tests, running the engine, `check`, `lint` and cleanup. Python time covers the in-process traversal and diagnostics. Shared time covers Rattle validation, builds, observation processing and coverage. Each job estimate sums those components **within each pair** before taking the median. Interpreter startup, downloads, runner scheduling and billing are excluded.

### Results and local job cost

All 12 pairs produced the same streams (`inputs` = `03016e6146e65ce440272fe7a4fe10cc20b78e0c407ea78dd07f29b182c21618`), four passing controls, all eight matching shortest paths and failure classes, and zero survivors. **Additional detections from Blood: 0/8.** The 14 additional dispatch conditions come from the shared probe inputs. They cannot be credited to one checker. Blood provides a separately written model and an explicit graph exhaustion check. Keep it as an offline cross-check.

| Six pairs each, raw data | Shared + Python | Blood phase alone | Shared + both | Median paired increase |
|---|---:|---:|---:|---:|
| [VM](vm.json) | 1.564 s | 5.112 s | 6.667 s | +326.68% |
| [Native](native.json) | 1.546 s | 4.133 s | 5.700 s | +266.90% |

The last column is the median of `100 × blood / python_job` over six pairs. Python traversal alone took medians of 0.474 and 0.510 ms respectively. This is the local cost of the whole additional check, including setup. The host reported AMD EPYC 9254, eight logical CPUs, Linux 5.15 and Python 3.10.12. VM trials preceded native trials. No hosted CI timing or general engine speed ranking follows from this run.

## Reproduce

Use trusted local copies of [Blood v0.0.23](https://github.com/anomalyco/blood/releases/tag/v0.0.23) and [its source](https://github.com/anomalyco/blood/tree/f3fc22cb0beab5bef698feaf274a7d472deb61af), and the [Rattle preview.2 kit](https://github.com/rattle-foundation/rattle/releases/tag/v0.1.0-preview.2). The coordinator pins the Blood binary and sealed `std-store`, the 40 `pkg/verify/*.blood` files, and the Rattle compiler, build script and `std` files by SHA-256. Directory digests hash sorted relative filenames, each followed by NUL and the raw file digest. The tested Blood archive digest was `22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a`. Use the actual binary beside `std-store`. No downloads or in-place changes to those checkouts are required by these commands.

```sh
python3 -B -m benchmark.conformance --blood "$BLOOD_BIN" --source "$BLOOD_SOURCE" --kit "$RATTLE_KIT" --engine vm --compare
python3 -B -m benchmark.conformance --blood "$BLOOD_BIN" --source "$BLOOD_SOURCE" --kit "$RATTLE_KIT" --engine native --compare
python3 -B -m unittest benchmark.test_conformance -v
```

Export those three variables to enable the Python integration test. Omit `--compare` for a single pair. The native engine needs Clang 16+; Clang 14 refused compilation during setup. The successful run used Clang 18.1.8 via `BLOOD_CC`, extracted locally from signed LLVM Jammy packages. The VM needs no Clang upgrade. Both commands used target `x86_64-unknown-linux-gnu`, Blood compiler `304e45c17970d7fe438f25f2668b03057447f45fb0fcbbce49c83eeae045dd54`, private temporary workspaces and disabled verdict caching. Each pair ran 12 Blood tests, then `blood check` and `blood lint` on the test package.

The [four reference tests](../test_conformance.py) initially failed because the Python comparison was missing. All 14 conformance tests passed with the optional integration enabled. See the [verification record](../../docs/RESEARCH.md#paired-offline-conformance) for the broader checks. No AnTT declarations or production dispatch code changed in M1.
