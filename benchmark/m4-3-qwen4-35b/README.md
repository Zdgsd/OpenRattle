# M4.3: compact context with a two-file plan

December 27, 2026 · [Registered protocol](../PLANNED.md) · [Run revision `21f8ec3`](https://github.com/Zdgsd/OpenRattle/tree/21f8ec3ce6ec326f8768e85d7ec32a08e9811db1) · [Offline regrade](../README.md#m42-and-m43-context)

**Both strata met the registered margin.** Qwen4 35B finished all 24 changes. Within every pair the two arms produced the same patches in both files. Compact used **50.50% fewer tokens per accepted change cold** and **50.04% fewer returning**. Both lower bounds were positive. This closes M4 for the planned fixtures. `--compact-context` stays opt-in.

| Measure | Cold stock | Cold compact | Returning stock | Returning compact |
|---|---:|---:|---:|---:|
| Accepted | 6/6 | 6/6 | 6/6 | 6/6 |
| Input / output tokens | 104,270 / 2,073 | 50,644 / 1,998 | 105,050 / 2,407 | 51,472 / 2,217 |
| Total tokens | 106,343 | 52,642 | 107,457 | 53,689 |
| Tokens per accepted change | 17,723.83 | 8,773.67 | 17,909.50 | 8,948.17 |
| Requests / tool attempts | 24 / 30 | 24 / 30 | 24 / 30 | 24 / 30 |
| Completed edits / checks | 12 / 6 | 12 / 6 | 12 / 6 | 12 / 6 |
| Shortened results | 0 | 6 | 0 | 6 |
| Median / p95 turn (s) | 5.264 / 6.875 | 3.755 / 4.418 | 5.609 / 7.487 | 4.234 / 5.172 |
| Total separate grading (s) | 0.693 | 0.700 | 0.694 | 0.708 |

Both arms selected `/plan label.py core.py` and staged within that scope, in suggested order `core.py`, `label.py`. Each [seeded task](../planned_tasks.py) changed one CPython 3.10.12 function and its new caller's display behavior. Each isolated fault had to fail the target probes. The held-out probes checked both outputs together. Returning sessions reopened the same explicit preference as [M4.2](../CONTEXT.md). Only the compact arm shortened earlier read output and prompted for a report after a passing check.

| Task | Rep | Cold tokens: stock / compact | Returning tokens: stock / compact |
|---|---:|---:|---:|
| `isleap` and common-year labels | 1 | 24,534 / 11,136 | 24,785 / 11,436 |
| | 2 | 24,534 / 11,130 | 24,820 / 11,445 |
| `basename` and empty names | 1 | 17,469 / 8,787 | 17,521 / 8,844 |
| | 2 | 17,121 / 8,436 | 17,503 / 8,830 |
| `capwords` and blank titles | 1 | 11,340 / 6,567 | 11,414 / 6,567 |
| | 2 | 11,345 / 6,586 | 11,414 / 6,567 |

The paired 95% savings intervals over all 27 ordered task draws were **42.02–54.62% cold** and **42.47–53.87% returning**. There were no gained or lost pairs; the success difference and both interval endpoints were zero in each stratum. All 24 audits passed both probes. No retrieval misses, pauses, regressions, false acceptances, inconclusive audits, timeouts, missing usage or cached tokens were recorded. The p95 is the maximum of six turns. Prices are unknown.

The developer supplied the files in both arms. The comparison measures context management within a plan. It cannot establish a planning advantage, automatic file discovery, an effect of either prompt change alone, or general repository performance. All three tasks share an interpreter distribution and a caller pattern.

| Session | Retained files | Summary SHA-256 |
|---|---|---|
| Cold | [Manifest](plan-cold/manifest.json) · [Records](plan-cold/records.jsonl) · [Summary](plan-cold/summary.json) | `7b2bbd40dff247f2e1884459e5d0a4b195451456ad9c37104b326523c69016de` |
| Returning | [Manifest](plan-returning/manifest.json) · [Records](plan-returning/records.jsonl) · [Summary](plan-returning/summary.json) | `831c36a944ba5741cee7d973c2787592e9829dfb305fefce50e9026fb79d61d0` |

Earlier results remain separate: [M4](../m4-qwen4-35b/) lost two pairs, [M4.1](../m4-1-qwen4-35b/) lost one and paused once, and [M4.2](../m4-2-qwen4-35b/) had an undefined returning interval. None cleared its rule. No replacement trials or pooled estimate.
