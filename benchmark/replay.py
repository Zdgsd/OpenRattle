#!/usr/bin/env python3
"""Find the first differing tool verdict on a recorded OpenRattle pilot turn.

Offline: never send a request, execute a tool, or run a task's check command.
The two policies see the same calls up to the first different verdict. No
continuation is inferred. See benchmark/REPLAY.md for the evidence boundary.
"""
import argparse
import hashlib
import json
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import NamedTuple

if __package__:
    from .replay_checks import antt_source, check_antt, check_rattle
else:  # Direct invocation: python3 benchmark/replay.py
    from replay_checks import antt_source, check_antt, check_rattle

HERE = Path(__file__).resolve().parent
ARMS = ("conventional", "controlled")
SCHEMA = "openrattle/dispatch-v1"
MAX_STEPS = 256


class Step(NamedTuple):
    new_batch: bool
    key: int  # 0 = empty. Positive IDs are local to this batch.
    registered: bool


def decision(step, pending, spent, budget):
    if spent >= budget:
        return "cut"
    if not step.key:
        return "empty_id"
    if step.key in pending:
        return "duplicate"
    return "run" if step.registered else "unknown"


def project(keys, identity, name, starts_batch, tools):
    require(isinstance(identity, str) and isinstance(name, str), "missing or invalid tool ID/name")
    key = keys.setdefault(identity, len(keys) + 1) if identity else 0
    return Step(starts_batch, key, name in tools)


@dataclass(frozen=True)
class Witness:
    budget: int
    steps: tuple[Step, ...]
    reason: str | None

    def export(self):
        return json.dumps({"schema": SCHEMA, **asdict(self)}, separators=(",", ":"))

    def budget_range(self):
        """Budgets preserving the verdict comparison on this fixed input."""
        count = len(self.steps)
        if self.reason == "cut":
            return {"min": count - 1, "max": count - 1}
        return {"min": count, "max": None}

    def contrast(self):
        """Vary only the cap and/or final ID to make the prefix agree."""
        if not self.reason:
            return None
        cap = self.budget + int(self.reason == "cut")
        # A budget cut can mask an identity refusal at the very same call.
        start = max(i for i, s in enumerate(self.steps) if s.new_batch)
        pending = {s.key for s in self.steps[start:-1] if s.registered}
        last = self.steps[-1]
        if not last.key or last.key in pending:
            fresh = max((s.key for s in self.steps[start:-1]), default=0) + 1
            last = last._replace(key=fresh)
        return Witness(cap, self.steps[:-1] + (last,), None)


@dataclass(frozen=True)
class Replay:
    arm: str
    trace_sha256: str
    tokens: int
    dispatches: int
    witness: Witness
    # The model already produced the entire batch when its first call ran.
    # Only usage from later rounds can follow the changed decision.
    later_tokens: int | None

    def report(self):
        w = self.witness
        out = asdict(self)
        out["preserving_budgets"] = w.budget_range()
        contrast = w.contrast()
        if contrast is not None:
            out["first_difference"] = {
                "call_index": len(w.steps) - 1,
                "round": sum(s.new_batch for s in w.steps) - 1,
                "conventional": "run" if w.steps[-1].registered else "unknown",
                "controlled": w.reason,
                "contrast": asdict(contrast),
            }
        return out


def require(condition, message):
    if not condition:
        raise ValueError(message)


def natural(n):
    return type(n) is int and n >= 0


def unique_fields(items):
    obj = dict(items)
    require(len(obj) == len(items), "duplicate JSON field")
    return obj


def read_witness(text):
    """Recompute the claim locally. Accept data only, never sender-supplied code."""
    obj = json.loads(text, object_pairs_hook=unique_fields)
    require(isinstance(obj, dict) and set(obj) == {"schema", "budget", "steps", "reason"}
            and obj["schema"] == SCHEMA, "invalid witness schema")
    budget, steps = obj["budget"], obj["steps"]
    require(natural(budget) and 0 < budget < 2**64, "invalid witness budget")
    require(isinstance(steps, list) and len(steps) <= MAX_STEPS, "expected at most 256 steps")
    prefix = []
    reason = None
    pending, highest = set(), 0
    for i, fields in enumerate(steps):
        require(reason is None, "witness continues beyond first difference")
        require(isinstance(fields, list) and len(fields) == 3, "invalid step")
        step = Step(*fields)
        require(type(step.new_batch) is bool and natural(step.key) and type(step.registered) is bool,
                "invalid step value")
        require(i or step.new_batch, "missing first batch boundary")
        if step.new_batch:
            pending.clear()
            highest = 0
        require(step.key <= highest + 1, "IDs must be numbered in order of appearance")
        highest = max(highest, step.key)
        verdict = decision(step, pending, i, budget)
        if verdict == "run":
            pending.add(step.key)
        elif verdict != "unknown":
            reason = verdict
        prefix.append(step)
    require(reason == obj["reason"], "claimed verdict disagrees with the projected calls")
    return Witness(budget, tuple(prefix), reason)


def from_response(text, tools, budget):
    """Compare one completed Chat Completions batch. No observed outcomes."""
    require(natural(budget) and 0 < budget < 2**64, "expected a positive remaining budget")
    require(tools and all(tools), "supply the tool registry with --tool NAME for each tool")
    obj = json.loads(text, object_pairs_hook=unique_fields)
    choices = obj.get("choices") if isinstance(obj, dict) else None
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        raise ValueError("expected a single Chat Completions choice")
    msg = choices[0].get("message")
    if (choices[0].get("finish_reason") != "tool_calls" or not isinstance(msg, dict)
            or msg.get("role") != "assistant"):
        raise ValueError("expected a complete assistant tool-call response")
    calls = msg.get("tool_calls")
    if not isinstance(calls, list) or not 0 < len(calls) <= MAX_STEPS:
        raise ValueError("expected 1 to 256 calls")
    prefix, keys, pending = [], {}, set()
    reason = None
    for i, call in enumerate(calls):
        require(isinstance(call, dict) and call.get("type") == "function"
                and isinstance(call.get("function"), dict), "expected function calls")
        step = project(keys, call.get("id"), call["function"].get("name"), i == 0, tools)
        if reason is None:
            prefix.append(step)
            verdict = decision(step, pending, i, budget)
            if verdict == "run":
                pending.add(step.key)
            elif verdict != "unknown":
                reason = verdict
    return Witness(budget, tuple(prefix), reason)


def replay(raw, arm, budget):
    """Validate recorded verdicts, collecting just the comparable prefix.

    Pilot v1: one complete user turn, default registry, synchronous batches.
    A successful dispatch stays pending until the end of its batch. The log
    cannot establish spawn success, so evidence is conditional on this model.
    """
    require(arm in ARMS, "unknown arm")
    require(natural(budget) and 0 < budget < 2**64, "expected a positive u64 budget")
    controlled = arm == "controlled"
    spent = tokens = dispatches = 0
    batch = -1
    ended = cut = has_calls = False
    prefix = []
    reason = through = None
    keys, pending = {}, set()
    for line, text in enumerate(raw.decode("utf-8").removesuffix("\n").split("\n"), 1):
        event = json.loads(text, object_pairs_hook=unique_fields)
        require(isinstance(event, dict) and not ended, f"line {line}: unexpected event")
        kind = event.get("event")
        if kind == "turn_end":
            require(batch >= 0, f"line {line}: no usage")
            expected = "budget_exhausted" if spent >= budget else "answered"
            require(event.get("state") == expected and has_calls == (spent >= budget),
                    f"line {line}: inconsistent or unsupported terminal state")
            ended = True
            continue
        require(not cut and natural(event.get("round")), f"line {line}: unexpected round")
        if kind == "usage":
            require(event["round"] == batch + 1 and (batch == -1 or has_calls)
                    and spent < budget, f"line {line}: unexpected usage")
            counts = [event.get(k, -1) for k in ("prompt_tokens", "completion_tokens", "total_tokens")]
            require(all(map(natural, counts)) and counts[0] + counts[1] == counts[2] > 0,
                    f"line {line}: inconsistent usage")
            tokens += counts[2]
            batch += 1
            has_calls = False
            keys.clear()
            pending.clear()
            continue
        require(kind == "call" and event["round"] == batch, f"line {line}: expected call")
        step = project(keys, event.get("id"), event.get("name"), not has_calls, ("read", "run"))
        baseline = "run" if step.registered else "unknown"
        # The projected controlled budget charges ALL proposals. Conventional
        # only charges dispatches. len(prefix) is valid until the first split.
        used = spent if controlled else len(prefix)
        verdict = decision(step, pending, used, budget)
        if reason is None:
            require(len(prefix) < MAX_STEPS, "prefix exceeds 256-step replay limit")
            prefix.append(step)
            if verdict != baseline:
                reason, through = verdict, tokens
        if verdict == "run":
            pending.add(step.key)
        actual = verdict if controlled else baseline
        require(event.get("verdict") == actual and event.get("executed") is (actual == "run"),
                f"line {line}: verdict or dispatch disagrees with pilot policy")
        has_calls = True
        cut = actual == "cut"
        dispatches += int(actual == "run")
        spent += int((controlled and not cut) or actual == "run")
    require(ended, "missing turn_end; partial traces cannot establish a complete turn")
    return Replay(arm, hashlib.sha256(raw).hexdigest(), tokens, dispatches,
                  Witness(budget, tuple(prefix), reason),
                  None if through is None else tokens - through)


def pilot(root=HERE):
    """Bind each record to its task, declared budget and canonical trace path."""
    results = root / "results"
    manifest = json.loads((results / "manifest.json").read_text())
    require(manifest["tasks"] == "all" and natural(manifest["reps"]) and manifest["reps"],
            "expected complete pilot manifest")
    tasks = {p.stem: json.loads(p.read_text()) for p in (root / "tasks").glob("*.json")}
    expected = {(t, n, a) for t in tasks for a in ARMS for n in range(1, manifest["reps"] + 1)}
    runs = {}
    for r in json.loads((results / "records.json").read_text()):
        task, rep, arm = r["task"], r["rep"], r["arm"]
        key = task, rep, arm
        require(natural(rep) and key in expected, "unexpected or duplicate pilot record")
        expected.remove(key)
        case = f"{arm}/{task}/{rep}"
        spec = tasks[task]
        require(spec["id"] == task and spec["family"] == r["family"], f"{case}: task mismatch")
        path = results / arm / task / f"rep{rep}.jsonl"
        require(r["trace"] == f"benchmark/results/{arm}/{task}/rep{rep}.jsonl",
                f"{case}: unexpected trace path")
        require(type(r["ran"]) is bool and natural(r["tokens"]), f"{case}: invalid record")
        if not r["ran"]:
            require(not path.exists() and r["tokens"] == 0, f"{case}: unexpected timeout data")
            runs[key] = None  # Unobserved usage, never an observed zero.
            continue
        try:
            result = replay(path.read_bytes(), arm, spec["budget"])
        except ValueError as exc:
            raise ValueError(f"{case}: {exc}") from exc
        require(result.tokens == r["tokens"], f"{case}: trace and token record disagree")
        runs[key] = result
    require(tasks and not expected, "missing tasks or pilot records")
    return manifest, runs


def summarize(runs):
    summary = {}
    for arm in ARMS:
        rows = [r for (_, _, a), r in runs.items() if a == arm]
        complete = [r for r in rows if r is not None]
        summary[arm] = {
            "observed": len(complete), "timeouts": len(rows) - len(complete),
            "tokens": sum(r.tokens for r in complete),
            "dispatches": sum(r.dispatches for r in complete),
            "first_verdict": dict(Counter(r.witness.reason or "agree" for r in complete)),
            "dispatch_changes": sum(bool(r.witness.reason and r.witness.steps[-1].registered)
                                    for r in complete),
        }
    groups = {}
    for task, rep, arm in runs:
        if arm != ARMS[0]:
            continue
        pair = [runs[task, rep, a] for a in ARMS]
        if None in pair:
            continue
        count = sum(r.witness.reason is not None for r in pair)
        for label in ("all", ("neither", "one", "both")[count]):
            g = groups.setdefault(label, {"pairs": 0, **dict.fromkeys(ARMS, 0)})
            g["pairs"] += 1
            for row in pair:
                g[row.arm] += row.tokens
    summary["complete_pairs"] = groups
    return summary


def describe(summary):
    for arm in ARMS:
        s = summary[arm]
        counts = s["first_verdict"]
        print(f"{arm}: {s['observed']} observed, {s['timeouts']} timed out; "
              f"{s['tokens']:,} tokens, {s['dispatches']} dispatches")
        print("  First comparison: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
        print(f"  First difference changes whether a tool runs: {s['dispatch_changes']}")
    print("\nRuns with a verdict difference in each complete pair:")
    print("             pairs  conventional    controlled   token change")
    for label in ("neither", "one", "both", "all"):
        g = summary["complete_pairs"].get(label)
        if g:
            a, b = (g[arm] for arm in ARMS)
            delta = f"{(b - a) / a:+.2%}" if a else "n/a"
            print(f"  {label:<9} {g['pairs']:>6} {a:>13,} {b:>13,} {delta:>14}")
    print("Observed totals only. Pairing by task and repetition does not fix the model's replies.")


def describe_one(witness, run=None):
    if run:
        print(f"{run.arm}: {run.tokens:,} tokens, {run.dispatches} dispatches")
    bounds = witness.budget_range()
    rule = "exactly" if bounds["max"] is not None else "at least"
    print(f"Same verdict comparison on these calls: budget {rule} {bounds['min']}.")
    if not witness.reason:
        print("Both policies agree on all supplied tool verdicts.")
        return
    index = len(witness.steps) - 1
    batch = sum(s.new_batch for s in witness.steps) - 1
    baseline = "run" if witness.steps[-1].registered else "unknown"
    print(f"First difference: round {batch}, call index {index} (zero-based)")
    print(f"  conventional: {baseline}  |  controlled: {witness.reason}")
    change = []
    contrast = witness.contrast()
    if contrast.budget != witness.budget:
        change.append("increase the budget by one")
    if contrast.steps != witness.steps:
        change.append("give the last call a fresh ID")
    print(f"  Test contrast: {' and '.join(change)}. Both policies agree on that prefix.")
    if run:
        print(f"  Tokens through this round: {run.tokens - run.later_tokens:,}; "
              f"observed later: {run.later_tokens:,}. Savings unknown.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    target = p.add_mutually_exclusive_group()
    target.add_argument("--case", metavar="ARM/TASK/REP", help="select one published run")
    target.add_argument("--trace", type=Path, help="single-turn pilot-format JSONL")
    target.add_argument("--witness", metavar="FILE", help="recheck an exported prefix; - for stdin")
    target.add_argument("--response", type=Path, help="one saved Chat Completions tool-call response")
    p.add_argument("--tool", action="append", help="registered name for --response; repeat for each tool")
    p.add_argument("--arm", choices=ARMS)
    p.add_argument("--budget", type=int)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--json", action="store_true", help="include anonymized prefixes")
    mode.add_argument("--export", action="store_true", help="share one prefix without the trace or token counts")
    mode.add_argument("--emit-antt", action="store_true", help="print checkable AnTT source")
    p.add_argument("--check-antt", action="store_true", help="run AnTT on generated claims")
    p.add_argument("--check-rattle", type=Path, metavar="KIT", help="run the same cases on src/tool_loop.rt")
    args = p.parse_args()
    try:
        run = witness = None
        manifest, runs, by_name = {}, {}, {}
        require(args.trace or args.arm is None, "--arm requires --trace")
        require(args.response or args.tool is None, "--tool requires --response")
        require(args.trace or args.response or args.budget is None, "--budget requires --trace or --response")
        if args.response:
            require(args.budget is not None, "--response requires --budget")
            witness = from_response(args.response.read_text(encoding="utf-8"), args.tool, args.budget)
        elif args.witness is not None:
            if args.witness == "-":
                text = sys.stdin.read(65537)
            else:
                with open(args.witness, encoding="utf-8") as f:
                    text = f.read(65537)
            require(len(text) <= 65536, "witness too large")
            witness = read_witness(text)
        elif args.trace:
            require(args.arm and args.budget is not None, "--trace requires --arm and --budget")
            run = replay(args.trace.read_bytes(), args.arm, args.budget)
        else:
            manifest, runs = pilot()
            by_name = {f"{a}/{t}/{n}": r for (t, n, a), r in sorted(runs.items())}
            if args.case is not None:
                require(args.case in by_name, "unknown pilot case")
                run = by_name[args.case]
                require(run is not None, "timeout: no trace, usage unknown")
        if run:
            witness = run.witness
        selected = [witness] if witness else [r.witness for r in by_name.values() if r]
        require(selected, "no complete traces")
        if args.export and witness is None:
            raise ValueError("--export requires a single input")
        if args.check_antt:
            check_antt(selected)
        if args.check_rattle:
            check_rattle(selected, args.check_rattle)
        if args.emit_antt:
            print(antt_source(selected), end="")
        elif witness is not None and (args.export or (args.json and not run)):
            print(witness.export())
        elif args.json:
            report = run.report() if run else {
                "commit": manifest["commit"], "model": manifest["model"],
                "summary": summarize(runs),
                "runs": {k: r.report() if r else None for k, r in by_name.items()},
            }
            print(json.dumps(report, indent=2))
        elif witness:
            describe_one(witness, run)
        else:
            describe(summarize(runs))
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
