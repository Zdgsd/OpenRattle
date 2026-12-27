#!/usr/bin/env python3
"""Latency decomposition across a benchmark run.

Reads the JSONL traces a run.py run leaves under benchmark/results/<arm>/
and aggregates the turn-end decomposition (model_ms, tool_ms, gate_ms) per
arm, answering B7's latency question: where does the controlled arm's wall
time actually go?

Trace format (one JSON object per line):
  {"event":"turn_end","state":"answered|budget_exhausted|failure",
   "t_ms":<wall ms>,"model_ms":<model time>,"tool_ms":<tool time>,
   "gate_ms":<gate time>}

Usage:
  python3 analyze_latency.py [results-dir]     # default: benchmark/results
"""
import json
import os
import sys


def turn_ends(trace_path):
    """Yield (state, t_ms, model_ms, tool_ms, gate_ms) for each turn_end."""
    with open(trace_path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("event") == "turn_end":
                yield (
                    ev.get("state", "?"),
                    ev.get("t_ms", 0),
                    ev.get("model_ms", 0),
                    ev.get("tool_ms", 0),
                    ev.get("gate_ms", 0),
                )


def collect(results_dir):
    """{arm: [(state, t_ms, model_ms, tool_ms, gate_ms), ...]} from traces."""
    out = {}
    if not os.path.isdir(results_dir):
        return out
    for arm in sorted(os.listdir(results_dir)):
        arm_dir = os.path.join(results_dir, arm)
        if not os.path.isdir(arm_dir):
            continue
        rows = []
        for task in sorted(os.listdir(arm_dir)):
            task_dir = os.path.join(arm_dir, task)
            if not os.path.isdir(task_dir):
                continue
            for rep in sorted(os.listdir(task_dir)):
                if not rep.endswith(".jsonl"):
                    continue
                rows.extend(turn_ends(os.path.join(task_dir, rep)))
        if rows:
            out[arm] = rows
    return out


def pct(values, q):
    """Nearest-rank percentile (no dependencies)."""
    if not values:
        return 0
    s = sorted(values)
    i = max(0, min(len(s) - 1, int(round(q * (len(s) - 1)))))
    return s[i]


def report(results_dir):
    data = collect(results_dir)
    if not data:
        print("no traces under %s — run benchmark/run.py first" % results_dir)
        return 1
    for arm, rows in sorted(data.items()):
        states = {}
        for state, *_ in rows:
            states[state] = states.get(state, 0) + 1
        walls = [r[1] for r in rows]
        models = [r[2] for r in rows]
        tools = [r[3] for r in rows]
        gates = [r[4] for r in rows]
        n = len(rows)
        state_s = ", ".join("%s=%d" % kv for kv in sorted(states.items()))
        print("arm: %s  (%d turn-ends: %s)" % (arm, n, state_s))
        print("  wall ms   mean %8d  p50 %8d  p95 %8d  max %8d" % (
            sum(walls) // n, pct(walls, .5), pct(walls, .95), max(walls)))
        print("  model ms  mean %8d  p50 %8d  p95 %8d  max %8d" % (
            sum(models) // n, pct(models, .5), pct(models, .95), max(models)))
        print("  tool ms   mean %8d  p50 %8d  p95 %8d  max %8d" % (
            sum(tools) // n, pct(tools, .5), pct(tools, .95), max(tools)))
        print("  gate ms   mean %8d  p50 %8d  p95 %8d  max %8d" % (
            sum(gates) // n, pct(gates, .5), pct(gates, .95), max(gates)))
        # Gate overhead share: the sub-millisecond-gate claim becomes a
        # measured number here.
        if sum(walls):
            print("  gate share of wall time: %.3f%%" % (
                100.0 * sum(gates) / sum(walls)))
        print()
    return 0


def main():
    results_dir = sys.argv[1] if len(sys.argv) > 1 else \
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
    sys.exit(report(results_dir))


if __name__ == "__main__":
    main()