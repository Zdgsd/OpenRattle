#!/usr/bin/env python3
"""Analyze a finished benchmark run from its own files. No model calls.

Reads benchmark/results/records.json plus every run's JSONL trace and
answers what the receipt needs to know before anyone quotes a percentage:

  1. per task x arm: passes, median tokens, median elapsed
  2. per run: call verdicts other than "run", and the turn_end state
  3. tasks where the arms' pass counts differ but no gate fired
  4. the runs contributing most to the token gap and the impl time gap
  5. provenance: which commit ran, and whether reps reset the tree

Usage: benchmark/analyze.py [--out DIR]
"""
import argparse
import collections
import json
import math
import os
import statistics
import subprocess

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARMS = ("controlled", "conventional")


def read_trace(path):
    events = []
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    events.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return events


def fisher_two_sided(a, b, c, d):
    """Two-sided Fisher exact test on [[a, b], [c, d]], no scipy."""
    n1, n2 = a + b, c + d
    m1, m2 = a + c, b + d
    N = n1 + n2

    def p(x):
        return math.comb(m1, x) * math.comb(m2, n1 - x) / math.comb(N, n1)

    p_obs = p(a)
    lo, hi = max(0, m1 - n2), min(n1, m1)
    return sum(px for x in range(lo, hi + 1)
               for px in [p(x)] if px <= p_obs * (1 + 1e-9))


def mcnemar_exact(b, c):
    """Two-sided exact binomial p for McNemar's test on discordant pairs."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) * 0.5 ** n
    return min(1.0, 2 * tail)


def main():
    ap = argparse.ArgumentParser(description="Analyze a finished benchmark run")
    ap.add_argument("--out", default=os.path.join(REPO, "benchmark", "results"))
    out = ap.parse_args().out

    with open(os.path.join(out, "records.json")) as f:
        records = json.load(f)

    by_task = collections.defaultdict(lambda: collections.defaultdict(list))
    paired = collections.defaultdict(dict)
    for r in records:
        by_task[r["task"]][r["arm"]].append(r)
        paired[(r["task"], r["rep"])][r["arm"]] = r

    # Trace facts, computed once and reused by sections 2-4.
    facts = {}
    for r in records:
        events = read_trace(os.path.join(REPO, r["trace"]))
        nonrun = collections.Counter()
        turn_ends = []
        rounds = 0
        for e in events:
            kind = e.get("event")
            if kind == "call" and e.get("verdict") != "run":
                nonrun[e.get("verdict") or "?"] += 1
            elif kind == "turn_end":
                turn_ends.append(e.get("state"))
            elif kind == "usage":
                rounds += 1
        facts[(r["task"], r["arm"], r["rep"])] = {
            "nonrun": nonrun, "turn_ends": turn_ends, "rounds": rounds,
            "empty": not events,
        }

    print("=== 1. per task x arm: passes / median tokens / median elapsed ===")
    for task in sorted(by_task):
        cells = []
        for arm in ARMS:
            recs = sorted(by_task[task][arm], key=lambda r: r["rep"])
            if not recs:
                cells.append(f"{arm[:5]}: --")
                continue
            passes = sum(r["passed"] for r in recs)
            mt = statistics.median(r["tokens"] for r in recs)
            me = statistics.median(r["elapsed"] for r in recs)
            cells.append("%s: %d/%d  med %7d tok  %6.1fs"
                         % (arm[:5], passes, len(recs), mt, me))
        print("  %-34s%s" % (task, "   ".join(cells)))

    print("\n=== 2. verdicts other than 'run', and turn_end state ===")
    agg = {arm: collections.Counter() for arm in ARMS}
    ends = {arm: collections.Counter() for arm in ARMS}
    gated = {arm: 0 for arm in ARMS}
    timeouts = {arm: 0 for arm in ARMS}
    empty = {arm: 0 for arm in ARMS}
    for r in records:
        f = facts[(r["task"], r["arm"], r["rep"])]
        arm = r["arm"]
        for verdict, n in f["nonrun"].items():
            agg[arm][verdict] += n
        for state in f["turn_ends"]:
            ends[arm][state] += 1
        if f["nonrun"]:
            gated[arm] += 1
        if not r["ran"]:
            timeouts[arm] += 1
        if f["empty"]:
            empty[arm] += 1
    for arm in ARMS:
        print("  %s: non-run verdicts %s" % (arm, dict(agg[arm]) or "{}"))
        print("  %s: turn_end states   %s" % (arm, dict(ends[arm]) or "{}"))
        print("  %s: runs with >=1 gate firing: %d, timeouts (ran=false): %d, empty traces: %d"
              % (arm, gated[arm], timeouts[arm], empty[arm]))
    print("  runs with non-run verdicts:")
    for r in sorted(records, key=lambda r: (r["task"], r["arm"], r["rep"])):
        f = facts[(r["task"], r["arm"], r["rep"])]
        if f["nonrun"]:
            print("    %-34s %-12s rep%d: %s  turn_end=%s"
                  % (r["task"], r["arm"], r["rep"], dict(f["nonrun"]), f["turn_ends"]))

    print("\n=== 3. pass-count differences: did a gate fire? ===")
    for task in sorted(by_task):
        c_recs = by_task[task]["controlled"]
        v_recs = by_task[task]["conventional"]
        c = sum(r["passed"] for r in c_recs)
        v = sum(r["passed"] for r in v_recs)
        if c == v:
            continue
        gates = collections.Counter()
        for r in c_recs + v_recs:
            gates.update(facts[(r["task"], r["arm"], r["rep"])]["nonrun"])
        if gates:
            tag = "gates fired: %s" % dict(gates)
        else:
            tag = "UNEXPLAINED - no gate fired in either arm"
        print("  %-34s controlled %d/%d vs conventional %d/%d -> %s"
              % (task, c, len(c_recs), v, len(v_recs), tag))

    print("\n=== 4a. top runs by token gap (conventional - controlled) ===")
    deltas = []
    family_delta = collections.Counter()
    for (task, rep), arms in paired.items():
        if len(arms) < 2:
            continue
        d = arms["conventional"]["tokens"] - arms["controlled"]["tokens"]
        family_delta[arms["controlled"]["family"]] += d
        deltas.append((d, task, rep))
    deltas.sort(key=lambda x: -x[0])
    total = sum(d for d, _, _ in deltas)
    for d, task, rep in deltas[:10]:
        print("  %-34s rep%d: %+8d tok" % (task, rep, d))
    print("  ... largest controlled-side overburn:")
    for d, task, rep in deltas[-5:]:
        print("  %-34s rep%d: %+8d tok" % (task, rep, d))
    print("  total gap: %+d tok. per family:" % total)
    for fam, d in family_delta.most_common():
        share = d / total * 100 if total else 0
        print("    %-14s %+8d tok  (%3.0f%% of gap)" % (fam, d, share))

    print("\n=== 4b. top runs by impl time gap (controlled - conventional) ===")
    tdeltas = []
    for (task, rep), arms in paired.items():
        if len(arms) < 2 or arms["controlled"]["family"] != "impl":
            continue
        d = arms["controlled"]["elapsed"] - arms["conventional"]["elapsed"]
        tdeltas.append((d, task, rep))
    tdeltas.sort(key=lambda x: -x[0])
    for d, task, rep in tdeltas[:10]:
        cf = facts[(task, "controlled", rep)]
        vf = facts[(task, "conventional", rep)]
        print("  %-34s rep%d: %+7.1fs  controlled rounds=%d gates=%s | conventional rounds=%d gates=%s"
              % (task, rep, d, cf["rounds"], dict(cf["nonrun"]) or "-",
                 vf["rounds"], dict(vf["nonrun"]) or "-"))

    print("\n=== 5. provenance ===")
    mpath = os.path.join(out, "manifest.json")
    if os.path.exists(mpath):
        with open(mpath) as f:
            manifest = json.load(f)
        print("  manifest: commit %s  run_at %s  reps %s  model %s"
              % (manifest.get("commit"), manifest.get("run_at"),
                 manifest.get("reps"), manifest.get("model")))
        commit = manifest.get("commit", "")
        if commit:
            r = subprocess.run(["git", "cat-file", "-t", commit], cwd=REPO,
                               capture_output=True, text=True)
            print("  commit in repo: %s" % (r.stdout.strip() or r.stderr.strip()))
            r = subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"],
                               cwd=REPO, capture_output=True, text=True)
            print("  is ancestor of HEAD: %s" % ("yes" if r.returncode == 0 else "NO"))
            r = subprocess.run(["git", "log", "--oneline", "-1", commit], cwd=REPO,
                               capture_output=True, text=True)
            print("  that commit: %s" % r.stdout.strip())
    run_src = open(os.path.join(REPO, "benchmark", "run.py")).read()
    has_reset = "reset_tree" in run_src or "reset-tree" in run_src
    print("  run.py resets the working tree before each rep: %s"
          % ("yes" if has_reset else "NO - all reps share one working tree"))

    print("\n=== significance (with the rep-pairing caveat) ===")
    cp = sum(r["passed"] for r in records if r["arm"] == "controlled")
    cn = sum(1 for r in records if r["arm"] == "controlled") - cp
    vp = sum(r["passed"] for r in records if r["arm"] == "conventional")
    vn = sum(1 for r in records if r["arm"] == "conventional") - vp
    print("  Fisher exact (runs treated as independent): p = %.3f"
          % fisher_two_sided(cp, cn, vp, vn))
    b = sum(1 for arms in paired.values() if len(arms) == 2
            and arms["controlled"]["passed"] and not arms["conventional"]["passed"])
    c2 = sum(1 for arms in paired.values() if len(arms) == 2
             and arms["conventional"]["passed"] and not arms["controlled"]["passed"])
    print("  McNemar exact (paired runs): b=%d c=%d, p = %.3f"
          % (b, c2, mcnemar_exact(b, c2)))


if __name__ == "__main__":
    main()
