# M3: recovery from a known partial fix

## Protocol before inference

**Question:** With the same failed patch and public test output, does naming the behavior to preserve help the next repair? This calibration borrows the two obligations from [Repair-the-Repair](https://arxiv.org/abs/2612.41320). Its SWE-bench environments require project dependencies and commands outside the workspace's standard-library recipe. Use three small, deterministic Python fixtures here. Keep the M0, pilot and B1 records unchanged.

Use the [M0 tasks](workspace_tasks.py), with zero-based indices into each `cases` tuple:

| Task | Target | Previously passing | Scripted first patch (body of `solve`) | Extra audit case |
|---|---:|---:|---|---|
| clamp | 2 | 0 | `return min(high, x)` | `solve(-7, -4, 2) == -4` |
| unique | 2 | 1 | `return sorted(set(values), reverse=True)` | `solve(['x','y','x','a']) == ['x','y','a']` |
| chunks | 2 | 1 | `return [values]` | `solve([1,2,3,4,5], 2) == [[1,2],[3,4],[5]]` |

Before sampling, run the original, scripted patch and reference solution through separate isolated checks. Require fail/pass, pass/fail and pass/pass respectively for target and previous behavior. Require the reference to pass the full audit. Freeze these two public assertions in `test_public.py`. The independent `/review-python` plan uses **all** original M0 cases; the audit adds the case above. Keep the plan, expected values and audit results outside the project and provider transcript.

Both arms run the same staged repair controller. Only the `solution.py` replacement, sandbox checks and matching promotion in a new disposable fixture are preapproved. The original check plus a scripted read, edit and test consume four of **12 tool attempts** before live inference. The first patch is supplied, so this measures conditional recovery. The model sees the actual history. `ordinary` receives the public test output; `targeted` also receives the controller's repair reminder, including a previous partial diff when the target is lost. Hold all other instructions, tools, permissions, two-repair limit, approvals and grading fixed.

Use the [M0 model and draft pins](qwen4-35b.json), alias and mount checks, request settings, seed 20261227 plus repetition (1 or 2), 120-second turn deadline, and private state per trial. In task order and then repetition order, shuffle the two arms with `Random(20261227).sample`. Stop after 12 trials, with no replacements or tuning. Abort on deployment drift. No hosted calls. Scripted controls use reference repairs and have unknown usage.

**Primary outcome:** fraction of all trials reaching `Accepted` and passing the full audit. Report final target preservation, regression repair, loss of the target during a checked repair, number of post-seed checks, false acceptance (accepted but fails audit) and false rejection (passes audit without acceptance). Audit the last candidate even on an incomplete turn. Count errors as unsuccessful checks; show inconclusive audit results separately. Count timeouts as failures to finish. Record every live response's usage, sum all tokens per arm and divide by recoveries, keeping missing usage or zero denominators undefined. Record elapsed turn time including local tools and excluding independent grading. Prices are unknown. These small public cases cannot establish a general coding advantage.
