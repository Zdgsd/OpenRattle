# M4.1: reserving verification attempts with Qwen4 35B

December 27, 2026 · [Pre-run protocol](../RESERVATION.md) · [Run revision](https://github.com/Zdgsd/OpenRattle/tree/f89cc93c8238d19f127cea737a84771ef4f4771a) · [Manifest](manifest.json) · [12 trials](records.jsonl) · [Summary](summary.json)

**Each configuration accepted 5/6 changes.** The two configurations produced identical patches within all six pairs. All 12 patches passed the public tests and independent probes. Two turns stopped after the test without a final answer. Neither of those candidates qualified for promotion.

`stock` here means **pages and Python search enabled**. `reserved` adds `--reserve-verification`. Both use a fresh private project and state, the same user request, a 12-attempt budget, scripted approvals and the same grader. These are three new functions from the pinned repository subset. The [original M4 series](../m4-qwen4-35b/) remains separate.

## Outcomes

Each entry shows total input and output tokens. **×** marks a failed grade. The last column gives the remaining attempts at the start of each guided model request in the reserved arm.

| Task | Repetition | stock | reserved | Guidance at |
|---|---:|---:|---:|---|
| `visible` | 1 | 32,791 | 32,938 × | 4, 3, 2 |
| `visible` | 2 | 32,739 | 32,851 | 4, 3, 2 |
| `is_digest` | 1 | 39,857 | 39,931 | 4 |
| `is_digest` | 2 | 39,921 | 39,985 | 4 |
| `clean_count` | 1 | 29,922 × | 25,258 | 4, 3, 2 |
| `clean_count` | 2 | 25,106 | 30,151 | 4, 3, 2, 1 |

- **One gain:** on `clean_count` repetition 1 the baseline read the same ten lines twice after testing, spending attempts 11 and 12. The reserved run answered after the test on attempt 10.
- **One loss:** on `visible` repetition 1 the baseline answered after testing on attempt 10. With two attempts left, the reserved run proposed a listing and a search in the same reply. The listing ran. The search cost the last attempt and the gate refused it before execution. The session stopped `Blocked`. Count this as a possible false pause. The records cannot tell us what the model would have done with different guidance.
- **Four ties:** `is_digest` finished in eight attempts in both arms and both repetitions. On `clean_count` repetition 2 the reserved run used one extra page and then answered with one attempt left. Both `visible` runs in repetition 2 finished in ten attempts.

## Cost and uncertainty

| Measure | stock | reserved |
|---|---:|---:|
| Independently accepted changes | 5/6 | 5/6 |
| Requests / tool attempts | 57 / 58 | 57 / 59 |
| Completed edits / tests | 6 / 6 | 6 / 6 |
| Guided requests / reservation stops | 0 / 0 | 15 / 1 |
| Budget exhaustions / pauses | 1 / 0 | 0 / 1 |
| Page reads | 10 | 9 |
| Literal / reference searches | 6 / 4 | 6 / 4 |
| Input / output tokens | 196,991 / 3,345 | 197,472 / 3,642 |
| Total tokens | 200,336 | 201,114 |
| Tokens per accepted change | 40,067.20 | 40,222.80 |
| Median / p95 turn (s) | 9.975 / 11.399 | 10.386 / 11.161 |
| Total separate grading (s) | 1.394 | 1.494 |

All 114 responses included usage and reported zero cached tokens. Neither arm recorded a retrieval miss, timeout, regression, inconclusive audit or false acceptance. Each completed test reported two tests and exit 0. There were no completed glob or definition searches. Prices are unknown. Turn times include tools. The p95 is the maximum of six observations per arm. Local verification jobs also ran on this host.

The paired change in success was **0 percentage points** (95% interval −50 to +50). Reservation used **0.39% more tokens per accepted change**, counting all failures. The paired interval for savings was −100.79% to +49.65%, enumerating all 27 ordered task draws. The new failed pair, pause and lower bounds fail the [decision rule](../RESERVATION.md#decision-rule). Keep the option off by default. With three small mutations in one repository there is no estimate of broader coding performance.

## Reproduction and limits

The [regrade instructions](../README.md#m41-verification-budget) require revision `f89cc93c8238d19f127cea737a84771ef4f4771a`, including the matching native gate. The summary SHA-256 is `99f4859e95ccaa7c5c7f5839a793ce2fa1243e94c78d9d1d9c2fc690eb6ff348`. The live series ran once in a new local clone with the gate copied from the build. All 12 scripted controls passed and regraded before inference. The saved live grades and summary reproduced offline in the run clone and development checkout on this host.

The [pinned weights and draft](../qwen4-35b.json) matched both file digests. The server used one slot, `draft-mtp`, and the read-only `/data/models` to `/models` mount. Both host/container device, inode and file sizes matched before and after the run. The checked alias was `qwythos-35b`, with request ID `qwen4-35b`. The server build `b13597-cbaade73f`, context, template and default settings matched the recorded M4 deployment.

The grader checks finite examples in Bubblewrap. It trusts the recorded observations and the child can imitate expected output. The session's [later one-call warning](../../docs/RESEARCH.md#m4-verification-budget) has only offline coverage and is absent from these trials.
