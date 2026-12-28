# M4.2: compact context on three Python modules

December 27, 2026 · [Registered protocol](../CONTEXT.md) · [Run revision `d618047`](https://github.com/Zdgsd/OpenRattle/tree/d61804783258dcd1a37c63f0c1a59c30e9d0af9f) · [Offline regrade](../README.md#m42-and-m43-context)

**The series failed its decision rule.** In returning sessions, stock exhausted the budget on both `duplicates_removed` trials. A task draw containing only that task has zero stock passes, so the returning savings interval is undefined. All 24 live trials are retained. The option stays off by default.

| Qwen4 35B | Cold stock | Cold compact | Returning stock | Returning compact |
|---|---:|---:|---:|---:|
| Accepted | 6/6 | 6/6 | 3/6 | 6/6 |
| Input / output tokens | 206,547 / 2,502 | 124,899 / 2,232 | 288,418 / 3,272 | 124,182 / 2,049 |
| Total tokens | 209,049 | 127,131 | 291,690 | 126,231 |
| Tokens per accepted change | 34,841.50 | 21,188.50 | 97,230.00 | 21,038.50 |
| Requests / tool attempts | 49 / 47 | 48 / 46 | 58 / 59 | 44 / 42 |
| Completed edits / checks | 7 / 6 | 7 / 7 | 6 / 7 | 6 / 6 |
| Literal searches / shortened results | 8 / 0 | 6 / 7 | 12 / 0 | 9 / 6 |
| Median / p95 turn (s) | 8.103 / 18.890 | 6.502 / 11.270 | 11.908 / 19.172 | 6.836 / 9.147 |
| Total separate grading (s) | 0.712 | 0.705 | 0.496 | 0.728 |

Each cell below gives **stock / compact** tokens, including unsuccessful turns (×). The project contained one pinned module, an initializer, an adapter and public examples. Returning sessions reopened a fixed project note. Both arms used the same tools, private staging, 12 attempts and independent checks. `--compact-context` also adds a reminder to answer after a passing check.

| Function | Rep | Cold | Returning |
|---|---:|---:|---:|
| Click `term_len` | 1 | 31,969 / 22,390 | 90,897 × / 9,469 |
| | 2 | 31,974 / 22,390 | 43,914 / 34,251 |
| more-itertools `all_equal` | 1 | 74,902 / 35,578 | 32,576 / 22,637 |
| | 2 | 32,467 / 22,547 | 32,612 / 22,678 |
| Pygments `duplicates_removed` | 1 | 16,810 / 11,977 | 44,499 × / 22,150 |
| | 2 | 20,927 / 12,249 | 47,192 × / 15,046 |

- **Cold:** no gains or losses. Success difference 0 percentage points (paired 95% interval 0 to 0); savings **39.19%** (29.97–45.86%). Five of six final candidate digests matched across arms. `all_equal` repetition 1 differed.
- **Returning:** three gains and no losses, +50 percentage points (0 to 100); point savings **78.36%**, interval undefined under the 27-draw rule. All six pairs matched on candidate digest. The last charged actions of the three unfinished stock turns were a read, a search and a refused edit respectively. Each used all 12 attempts without a final answer.

All 24 final patches passed both separate probes. A passing audit alone cannot qualify an unfinished request. There were zero retrieval misses, pauses, regressions, false acceptances, inconclusive audits, timeouts, missing usage or cached tokens. Prices are unknown. The p95 is the maximum of six turns. These small fixtures cannot isolate the reminder's contribution or establish full-project performance.

| Session | Retained files | Summary SHA-256 |
|---|---|---|
| Cold | [Manifest](cold/manifest.json) · [Records](cold/records.jsonl) · [Summary](cold/summary.json) | `94bbd5b2c7ca698e269191d5e93cab72ee1aa10f6b7d86288dd9b47ecf83f513` |
| Returning | [Manifest](returning/manifest.json) · [Records](returning/records.jsonl) · [Summary](returning/summary.json) | `404dd7d0a4c6ccb4f89bf1d2c7a4739e824c314aaac98614d47ef029d2fa5afc` |

The earlier [M4 search](../m4-qwen4-35b/) and [M4.1 reservation](../m4-1-qwen4-35b/) series also missed their margins. The separate [M4.3 planned changes](../m4-3-qwen4-35b/) used new tasks and a different workflow.
