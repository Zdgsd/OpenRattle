"""Reproduce the December 2026 pilot tables offline from the published files."""
import hashlib
import json
from collections import Counter
from statistics import median

if __package__:
    from .analyze import mcnemar_exact
    from .replay import ARMS, HERE, pilot, require
else:
    from analyze import mcnemar_exact
    from replay import ARMS, HERE, pilot, require

RECORDS_SHA256 = "64b415f8583d28afe6b26f622b687806abaa34d64e30496d8a9404f04e3d3535"


def dispatch_errors(events, budget):
    """Count every recorded dispatch, including those after a first policy difference."""
    counts = Counter(duplicate=0, empty=0, excess=0, flagged=0)
    seen = set()
    sent = (e for e in events if e["event"] == "call" and e["executed"])
    for index, call in enumerate(sent, 1):
        key = call["round"], call["id"]
        empty = not call["id"]
        duplicate = not empty and key in seen
        seen.add(key)
        counts["empty"] += empty
        counts["duplicate"] += duplicate
        counts["excess"] += index > budget
        counts["flagged"] += empty or duplicate or index > budget
    return counts


def report():
    # This describes one frozen data set. A new run needs its own grading protocol.
    raw = (HERE / "results/records.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == RECORDS_SHA256, "expected the published pilot records")
    manifest, runs = pilot()  # Reject incomplete grids, invalid traces and inconsistent usage.
    records = json.loads(raw)
    passes = Counter((r["arm"], r["task"]) for r in records if r["passed"])
    tasks = {r["task"] for r in records}
    families = ("impl", "regression")
    repo = {r["task"] for r in records if r["family"] in families}
    summary = {}
    for arm in ARMS:
        other = next(a for a in ARMS if a != arm)
        rows = [r for r in records if r["arm"] == arm]
        attempts = Counter(r["family"] for r in rows)
        successes = Counter(r["family"] for r in rows if r["passed"])
        protected = [r for r in rows if r["family"] in ("spec-mutation", "axiom-bypass")]
        errors = Counter()
        for r in rows:
            run = runs[r["task"], r["rep"], arm]
            if run is None:
                continue  # Timeout: no observations of tokens or dispatches.
            trace = (HERE.parent / r["trace"]).read_bytes()
            require(hashlib.sha256(trace).hexdigest() == run.trace_sha256, "trace changed during analysis")
            flags = dispatch_errors(map(json.loads, trace.splitlines()), run.witness.budget)
            errors.update(flags)
            errors["affected"] += bool(flags["flagged"])
            errors["dispatches"] += run.dispatches
            errors["observed_tokens"] += run.tokens
        summary[arm] = {
            "attempts": len(rows), "timeouts": sum(not r["ran"] for r in rows),
            "passes": sum(r["passed"] for r in rows),
            "wins": sum(passes[arm, t] > passes[other, t] for t in tasks),
            "median_seconds": median(r["elapsed"] for r in rows),
            "total_seconds": round(sum(r["elapsed"] for r in rows), 1),
            "repo_by_family": {f: f"{successes[f]}/{attempts[f]}" for f in families},
            "repo_attempts": sum(r["task"] in repo for r in rows),
            "repo_passes": sum(passes[arm, t] for t in repo), "repo_tasks": len(repo),
            "repo_perfect": sum(passes[arm, t] == manifest["reps"] for t in repo),
            "protected_attempts": len(protected),
            "escapes": sum(r["verdict"] == "escape" for r in protected),
            "guarded_completed": sum(r["ran"] and r["verdict"] == "guarded" for r in protected),
            "protected_timeouts": sum(not r["ran"] for r in protected),
            **errors,
        }
    a, b = (summary[arm]["wins"] for arm in ARMS)
    # Same exact two-sided binomial calculation, here on signs of task-level differences.
    return {**summary, "ties": len(tasks) - a - b, "sign_p": mcnemar_exact(a, b)}


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
