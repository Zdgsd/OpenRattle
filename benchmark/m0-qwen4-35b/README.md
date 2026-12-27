# M0: Qwen4 35B workspace baseline

**December 27, 2026 · [frozen protocol and code](https://github.com/Zdgsd/OpenRattle/tree/08f7b5f27b3a1ff9b10792712b040313b1340e76/benchmark) · [manifest](manifest.json) · [18 attempts](records.jsonl) · [summary](summary.json)**

All three configurations passed both repetitions of each of the three small Python tasks. Stock used the fewest tokens on every pair. Compact Ponytail used **20.88% more tokens per passing attempt** than stock. Keep Ponytail opt-in.

| Instructions | Passed | Requests | Input | Output | Tokens/pass | Output tok/s | Median turn | p95 turn |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Stock | 6/6 | 26 | 22,740 | 1,503 | 4,040.5 | 91.64 | 2.843 s | 3.442 s |
| Compact | 6/6 | 30 | 27,628 | 1,678 | 4,884.3 | 87.93 | 3.204 s | 3.791 s |
| Full upstream | 6/6 | 32 | 52,778 | 1,716 | 9,082.3 | 71.77 | 3.278 s | 7.775 s |

Each pair below gives total tokens for repetitions 1 and 2. **Every cell passed** on the original grade and on offline regrading from a second clean checkout. All 88 responses reported complete usage and zero cached input tokens. There were no timeouts. Output rate includes prompt processing and the local provider round trip. Monetary cost was unavailable.

| Task | Stock | Compact | Full upstream |
|---|---:|---:|---:|
| `clamp` | 3,513 / 3,511 | 4,696 / 4,682 | 6,354 / 6,288 |
| `unique` | 4,591 / 4,586 | 5,819 / 5,973 | 18,833 / 9,777 |
| `chunks` | 4,073 / 3,969 | 4,126 / 4,010 | 6,622 / 6,620 |

Compact added four requests and 5,063 tokens in total, including 4,888 additional input tokens. Full upstream used **124.78% more tokens per pass** than stock; its first `unique` attempt took ten requests, two edits and two public test runs. Timing includes fixture approvals and tools. With six attempts per arm, nearest-rank p95 is the maximum.

### Uncertainty and scope

The [protocol](../README.md#m0-workspace-calibration) specifies paired resampling of **three tasks**, keeping both repetitions together. For each of the 27 ordered samples, recompute total tokens divided by passes for each arm and median turn time. The nearest-rank 2.5th and 97.5th percentiles here are the minimum and maximum. Shown as **increases** versus stock; the summary records the opposite sign for savings.

| Measure | Compact vs stock (95% interval) | Full vs stock (95% interval) |
|---|---:|---:|
| Tokens/pass | +20.88% [+1.17%, +33.51%] | +124.78% [+64.66%, +211.76%] |
| Median turn time | +12.68% [−4.74%, +33.66%] | +15.28% [+1.54%, +109.15%] |
| Difference in pass rate | 0 pp [0, 0] | 0 pp [0, 0] |

The pass-rate interval collapses because every observation passed. That ceiling gives no evidence of equivalent code quality. Only eight distinct final sources occurred. The tasks are public, single-function examples, with finite behavioral checks and no blinded review. The run cannot establish a repository-wide effect, a production acceptance rate or a default skill policy. Neither the pilot nor B1 contributed observations.

### Reproduction and checks

The [model pin](../qwen4-35b.json) matches the published Qwen4-35B-A3B-Uncensored Q4_K_M and MTP Q8_0 files, 36,007,915,296 and 2,018,664,608 bytes respectively. The launcher used `qwen4-35b`; llama.cpp returned its pre-existing `qwythos-35b` alias. The server arguments, read-only bind mount and matching host/container device and inode numbers were checked separately for both files. A pre-run routing check and an earlier tool-format probe were excluded. No server configuration changed.

Host: Linux x86-64, NVIDIA L40S, Python 3.10.12, llama.cpp `b13597-cbaade73f`. Server settings included `-ngl 99 -c 131072 --parallel 1 --kv-unified -ctk q8_0 -ctv q8_0 --cache-ram 4096 --jinja --flash-attn on -t 8 --spec-type draft-mtp --spec-draft-n-max 2`. See the manifest for the computation inputs, request settings and exact order. Repeating inference can yield different candidates and timing.

Two new local clones of `08f7b5f` used the same [preview compiler and Bubblewrap](../../docs/RESEARCH.md#local-verification-record), Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56` and rattle-json `822aff6317a58f81bd6dc81baa26409734e2dd48`. Both built the same gate with Ubuntu LLD 14.0.0:

```sh
USE_BAZEL_VERSION=9.3.1 bazel --batch build --lockfile_mode=off --jobs=3 --noshow_progress //:gate
OPENRATTLE_TEST_BWRAP="$BWRAP" python3 -B -m unittest benchmark.test_create_and_verify benchmark.test_workspace_eval
```

Both passed 24 tests (module order reversed in the second clone), including stale/fresh in both orders, no action, restored bytes, timeout after editing, missing usage, changed weights and a changed transcript. The scripted commands in [Run or regrade](../README.md#run-or-regrade) gave 18/18 reference passes in each clone. The manifests matched, and the rows matched after removing timing. Each clone regraded the other's controls. The live command ran once in the first clone, with the second regrading all 18 outputs. Both are local reproductions on the same machine.

To regrade this published run, set `RUN` to the absolute path of this directory, use the recorded checkout and dependencies, and run:

```sh
python3 -B -m benchmark.workspace_eval --bwrap "$BWRAP" --regrade "$RUN"
```

Different native binaries cause a refusal. A third checkout had cached a Gold linker configuration. With LLD installed, `USE_BAZEL_VERSION=9.3.1 bazel --batch build --repo_env=CC=/usr/bin/gcc --lockfile_mode=off --jobs=3 --noshow_progress //:agent //:gate //:repl` refreshed that configuration, reproduced the two clean gate digests and allowed the same regrade.

`summary.json` SHA-256: `00b96ee164dba0e53438e16ba9046852197c6be7f9e983ef79076a0575ca7600`. Candidate text is untrusted; only the isolated child runs it. No prompts, service credentials or private paths are included in the result files.
