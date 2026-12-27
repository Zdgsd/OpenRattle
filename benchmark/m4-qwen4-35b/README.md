# M4: Qwen4 35B repository search

**December 27, 2026** · [Pre-run protocol](../RETRIEVAL.md) · [Run revision `0851a34`](https://github.com/Zdgsd/OpenRattle/tree/0851a341cc280e6ff8df0fdf05335d696e800842) · [Manifest](manifest.json) · [36 trials](records.jsonl) · [Summary](summary.json)

**Each configuration accepted 4/6 changes.** With Python name search available, the model solved both `cells` trials and lost both `valid_text` trials. It used **25.16% fewer tokens per accepted change** than the filename and range configuration. The new failures and undefined savings interval fail the [predeclared quality gate](../RETRIEVAL.md#outcomes-and-stopping-rule). Keep both options off by default.

## Results

`stock` uses the original tools. `files` enables range reads and recursive filename globs. `python` also offers definition and reference search. Each row includes every trial of its type, including failures. The edits and tests are completed workspace operations. Grading time is the sum of post-turn review, project checks and independent audits. Turn times include provider calls and local tools; p95 is the maximum of six observations.

| Task type | Arm | Passed | Requests | Tool attempts | Edits / tests | Input + output tokens | Tokens/pass | Median / p95 turn (s) | Grading (s) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Lookup | stock | 4/6 | 20 | 14 | 0 / 0 | 24,214 + 496 | 6,177.50 | 1.556 / 2.126 | 0.008 |
| Lookup | files | 4/6 | 18 | 12 | 0 / 0 | 18,120 + 624 | 4,686.00 | 1.542 / 1.676 | 0.007 |
| Lookup | python | 6/6 | 22 | 16 | 0 / 0 | 21,038 + 784 | 3,637.00 | 1.557 / 2.718 | 0.008 |
| Change | stock | 4/6 | 54 | 55 | 4 / 5 | 158,193 + 2,352 | 40,136.25 | 8.829 / 12.523 | 1.394 |
| Change | files | 4/6 | 58 | 64 | 4 / 4 | 186,320 + 2,966 | 47,321.50 | 10.579 / 13.114 | 1.305 |
| Change | python | 4/6 | 50 | 56 | 6 / 6 | 138,558 + 3,096 | 35,413.50 | 8.597 / 10.455 | 1.372 |

All 222 replies reported complete usage and zero cached tokens. Prices were unavailable. Every trial read the target line. There were zero timeouts, pauses, mismatches on previously passing examples, inconclusive probes or false acceptances. The six unfinished coding attempts all exhausted their tool budget.

Each cell below shows total tokens for repetitions 1 / 2. **×** marks a failed grade.

| Task | stock | files | python |
|---|---:|---:|---:|
| `failures` | 3,334 / 3,334 | 2,718 / 2,718 | 2,799 / 2,799 |
| `pause` | 5,605 × / 5,605 × | 3,716 × / 3,716 × | 5,093 / 5,093 |
| `may_repair` | 3,416 / 3,416 | 2,938 / 2,938 | 3,019 / 3,019 |
| `valid_text` | 20,912 / 20,909 | 21,314 / 21,308 | 23,408 × / 23,408 × |
| `cells` | 37,400 × / 37,434 × | 43,079 × / 43,142 × | 20,878 / 20,841 |
| `check_value` | 18,093 / 25,797 | 30,207 / 30,236 | 26,531 / 26,588 |

## What happened

- **Wrong lines:** `Policy.pause` starts at line 188. Both `stock` answers gave 155 after a full read. Both `files` answers gave 183 after reading from line 120. Both `python` trials read ten lines starting at 185 and answered correctly. All **completed** searches during the lookup tasks were literal. The `python` trials also had one refused search apiece on `pause`. The records omit refused arguments. The lookup gain cannot be attributed to executing symbol search.
- **No edit:** In all four failed `cells` attempts the model read the right file, then spent the remaining budget exploring. Both `python` trials used definition search and completed the edit and public test in seven attempts.
- **Test at the cutoff:** On both `python` attempts at `valid_text`, the model requested pages of the target file and made two refused edit attempts. It then made a full read, a reviewed edit and a successful two-test run on calls 10, 11 and 12. The final answer required remaining budget. Both turns stopped `Blocked` and lacked promotion, although the independent audit passed on their saved code. The refusal arguments and reasons were not retained. A [later scripted control](../../docs/RESEARCH.md#m4-repository-search-controls) reproduces one route to this outcome. These failed grades stay in the denominator.
- **Use during changes:** `stock` completed 18 literal searches. `files` completed 16 literal searches, six globs and two page reads. `python` completed four literal searches, two globs, two definition searches, four reference searches and four page reads. The last two configurations each made six page reads on the separate lookups.

## Uncertainty and scope

For `python` vs `files`, lookup success rose 33.33 percentage points (paired 95% interval 0 to +100). Tokens per correct lookup fell 22.39%, although total lookup tokens rose from 18,744 to 21,822. The change success difference was zero points (−100 to +100). Both token-ratio intervals are undefined: at least one of the 27 task-level draws has an arm with zero passes. Against `stock`, `python` used 11.77% fewer tokens per accepted change and `files` used 17.90% more.

This is a small cold-start calibration on one pinned source subset with seeded single-function regressions, scripted approvals and finite tests. It gives no estimate for other repositories, returning sessions or multi-file planning. Local verification jobs also ran on this host during the series. Treat timing as descriptive.

## Regrading

Use the [recorded checkout and commands](../README.md#m4-repository-search). The live series ran once in a new local clone with the recorded gate copied from the build. The [model and draft](../qwen4-35b.json), server build, settings, template and decoding settings matched M3.1. The read-only `/data/models` to `/models` mount and the two host/container device and inode pairs matched. The request ID was `qwen4-35b`, and the checked server alias was `qwythos-35b`. Host: Linux x86-64, NVIDIA L40S, Python 3.10.12 and llama.cpp `b13597-cbaade73f`.

All 36 grades reproduced offline in the run clone and the development checkout with the same recorded inputs. Both ran on this host. To check the saved copy from a checkout at `0851a34`, set `RUN` to the absolute path of this directory and run:

```sh
python3 -B -m benchmark.retrieval_eval --bwrap "$BWRAP" --regrade "$RUN"
```

The regrader checks recorded input digests before executing any saved changes in Bubblewrap. It trusts the observed actions, promotion decisions, usage and timings. The [summary](summary.json) SHA-256 is `2f9dfeb5e32af38934813a3d4220eb67706b2a0db5e126b3aef50e8c70295c14`.
