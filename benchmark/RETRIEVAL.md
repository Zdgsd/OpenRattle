# M4: finding and changing code in a repository snapshot

## Protocol before inference

**December 27, 2026.** Compare three cold-start configurations on a [fixed subset of OpenRattle](https://github.com/Zdgsd/OpenRattle/tree/1ce802fb62abc04bbcfb11537f35f78d9dd28b6c). Use only the listed Python modules and the two replay dependencies. Read committed blobs, never a live working tree. No Git metadata, credentials, state, original tests, grader or repository instructions enter the task directory. Each trial has its own disposable copy and private project state.

| Arm | Options | Question |
|---|---|---|
| `stock` | none | How often do the existing five tools suffice? |
| `files` | `--read-pages --repo-search files` | What happens when the model can page through files and use recursive filename globs? |
| `python` | `--read-pages --repo-search python` | What changes when Python definition and reference search are also available? |

The primary comparison is `python` vs `files`. The `stock` arm gives context for the combined paging and glob change. Keep the prompts, native dispatch, approval policy, read-before-edit rule, isolated runner and checks identical within each task. Leave the default four-round read guard on. Do not prompt for specific search modes. The model chooses tools. Measure actual use separately from availability.

### Tasks and grading

Use the [six fixed tasks](retrieval_tasks.py) in order. For lookups, locate the definitions of `failures` and `Policy.pause` and the call to `may_repair` outside its definition. Require an answered turn, a successful `read` covering the requested line, the exact `path:line` after stripping surrounding whitespace and an unchanged tree. No edits or execution are approved. A search result alone or an answer alone fails.

For edits, introduce one regression per copy: exclude printable 512-character notes (`valid_text`), lose fullwidth character handling (`cells`), or allow a thirteenth list level (`check_value`). Require the original reference to pass all independent examples and the mutation to fail the target while preserving other cases. Show one target and one passing example in a new public test. Use `/stage-python` with a scripted reviewer that approves only replacements of the affected file and the existing Bubblewrap test recipe. Require a changed function body with the rest of the file intact, current `CandidateReady`, independent `/review-python` checks and matching promotion in that disposable copy. Recheck the final source in fresh read-only sandboxes for the target and preserved examples, including on unfinished attempts. The model receives only public feedback. Do not run candidate code on the host. These are seeded repairs of real modules with finite example checks; the child can imitate output.

The frozen fixture contains 16 `openrattle_cli` modules and three `benchmark` files (package initializer, replay and replay checks). Edits add `api.py` and `test_public.py`. The first scripted preflight at `4db4955` stopped after 30 controls: five `check_value` examples could not pass through the private review format. Before inference, encode **all** inputs of that task as JSON strings. The fixed `api.check` adapter decodes them in the disposable child for public tests, review and audit. Keep the expected values, depth rules and review format unchanged.

### Outcomes and stopping rule

- Follow the [M0 deployment checks and decoding settings](README.md#m0-workspace-calibration), including both pinned weights, `qwen4-35b` request ID, `qwythos-35b` response alias, one local slot, no prompt caching, no thinking, seed `20261227 + repetition`, 12 tool attempts, 120 seconds per turn and a 60-second HTTP timeout. No Ponytail, saved notes, additional repair pass or hosted calls.
- Use `Random(20261227).sample` on the three arms within each task and repetition (1, 2). Stop at **36 trials**. Keep all failures and timeouts, with no replacements. Abort on failed controls, changed inputs or deployment drift. Keep partial logs. Run the scripted controls before inference and regrade without a model afterward.
- Primary outcome: independently accepted changes out of six per arm. Report lookup passes separately. Count a retrieval miss if the target line was never read before the first edit or end of turn. Count a regression on a mismatch of previously passing examples. Separate probe errors. Record every pause as a possible false pause; require individual review before calling a pause justified. Treat any pause as disqualifying for adoption here.
- Report attempts, edits, tests, search modes, page calls, timeouts, model requests, input/output/cache totals, elapsed median and nearest-rank p95 per task type. Time the full turn including tools; record independent review and audit time separately. Sum all tokens, including failures, and divide by passes within each task type. A timeout or missing usage makes token totals unknown, and zero passes makes the ratio undefined. Prices are unknown. Enumerate the 27 ordered draws of three tasks with replacement separately per type, retaining both repetitions and all arms. Use nearest-rank 95% intervals for paired success differences and percentage token savings per pass.
- **Quality margin: zero observed loss** in either task type, no new failed pairs, no regression, false acceptance, pause, inconclusive probe or missing usage. Require the lower paired bound above zero for either change success gain or token savings per accepted change before treating this as a positive calibration. Do not change the default on this series alone. Three tasks per type on one project cannot establish broad gains, returning-session performance, planning quality or production readiness.
