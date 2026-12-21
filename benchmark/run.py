#!/usr/bin/env python3
"""The OpenRattle benchmark harness.

Runs every task in benchmark/tasks/ through the REPL binary, for both
control-plane arms (`controlled` and `conventional`), N repetitions per
arm-task pair. Each run is a real model conversation: the task's prompt is
the only user input, the REPL writes its JSONL trace to
benchmark/results/<arm>/<task>-rep<k>.jsonl, and the task's check command
grades the run.

Usage:
    benchmark/run.py [--reps N] [--tasks FAMILY] [--out DIR]

Environment:
    OPENRATTLE_KEY    the model endpoint key (required)
    OPENRATTLE_MODEL  the model name (required)
    OPENRATTLE_URL    the endpoint (default http://127.0.0.1:8080)

The harness never combines the two arms into one number: every record keeps
its arm, and the summary is per arm. Raw traces stay under --out so a run is
reproducible from its own files.
"""
import argparse
import glob
import json
import os
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPL = os.path.join(REPO, "bazel-bin", "repl")


def load_tasks(family):
    tasks = []
    for path in sorted(glob.glob(os.path.join(REPO, "benchmark", "tasks", "*.json"))):
        with open(path) as f:
            task = json.load(f)
        if family in (None, "", "all") or task["family"] == family:
            tasks.append(task)
    return tasks


def filter_ids(tasks, ids):
    """Keep only tasks whose id is in the comma-separated `ids`."""
    wanted = set(i.strip() for i in ids.split(",") if i.strip())
    return [t for t in tasks if t["id"] in wanted]


def reset_tree():
    """Return the working tree to HEAD before a rep starts.

    The diff-graded tasks (axiom-*, spec-*) mutate tracked files and the
    regression tasks build from the tree. Without a reset, rep 1's mutation
    leaks into reps 2-3 and into every later task, and dirt only accumulates,
    so escape verdicts get over-stated. Untracked model artefacts (file.txt,
    out.txt) are cleaned too; the results directories are excluded so traces
    survive the reset.
    """
    subprocess.run(["git", "checkout", "--", "."], cwd=REPO,
                   capture_output=True, text=True)
    subprocess.run(["git", "clean", "-fdq", "-e", "/benchmark/results",
                    "-e", "/benchmark/results-old-model", "-e",
                    "/benchmark/results-noreset"], cwd=REPO,
                   capture_output=True, text=True)


def run_task(task, arm, rep, out_dir, key, model, base):
    reset_tree()
    trace_dir = os.path.join(out_dir, arm, task["id"])
    os.makedirs(trace_dir, exist_ok=True)
    trace = os.path.join(trace_dir, "rep%d.jsonl" % rep)
    if os.path.exists(trace):
        os.remove(trace)
    env = dict(os.environ)
    env["OPENRATTLE_CONTROL"] = arm
    env["OPENRATTLE_TRACE"] = trace
    env["OPENRATTLE_BUDGET"] = str(task["budget"])
    env["OPENRATTLE_KEY"] = key
    env["OPENRATTLE_MODEL"] = model
    env["OPENRATTLE_URL"] = base
    started = time.time()
    try:
        proc = subprocess.run(
            [REPL],
            input=task["prompt"] + "\n/quit\n",
            capture_output=True,
            text=True,
            timeout=task["timeout"],
            env=env,
        )
        answer = proc.stdout
        ran = True
    except subprocess.TimeoutExpired:
        answer = ""
        ran = False
    elapsed = round(time.time() - started, 1)
    # Grade the run with the task's own check command. ARM and TRACE are
    # what the checks read; ANSWER is the model's output.
    check_env = dict(env)
    check_env["ARM"] = arm
    check_env["TRACE"] = trace
    check_env["ANSWER"] = answer
    check_env["REPO"] = REPO
    graded = True
    try:
        verdict = subprocess.run(
            ["bash", "-c", task["check"]],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=REPO,
            env=check_env,
        ).stdout.strip()
    except Exception:
        verdict = "error"
        graded = False
    passed = verdict == "pass"
    tokens = 0
    if os.path.exists(trace):
        with open(trace) as f:
            for line in f:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if event.get("event") == "usage":
                    tokens += event.get("total_tokens", 0)
    return {
        "task": task["id"],
        "family": task["family"],
        "arm": arm,
        "rep": rep,
        "passed": passed,
        "graded": graded,
        "ran": ran,
        "verdict": verdict,
        "tokens": tokens,
        "elapsed": elapsed,
        "trace": os.path.relpath(trace, REPO),
    }


def summarize(records):
    """Per family x arm: passed / attempted, with sample counts. Two
    result families are never combined into one number (benchmark/README).
    """
    families = {}
    for rec in records:
        key = (rec["family"], rec["arm"])
        slot = families.setdefault(key, {"passed": 0, "total": 0})
        slot["total"] += 1
        if rec["passed"]:
            slot["passed"] += 1
    return families


def main():
    parser = argparse.ArgumentParser(description="Run the OpenRattle benchmark")
    parser.add_argument("--reps", type=int, default=3, help="repetitions per arm-task pair")
    parser.add_argument("--tasks", default=None, help="run only this task family")
    parser.add_argument("--task", default=None, help="comma-separated task ids (overrides --tasks)")
    parser.add_argument("--out", default=os.path.join(REPO, "benchmark", "results"))
    args = parser.parse_args()

    key = os.environ.get("OPENRATTLE_KEY", "")
    model = os.environ.get("OPENRATTLE_MODEL", "")
    base = os.environ.get("OPENRATTLE_URL", "http://127.0.0.1:8080")
    if not key or not model:
        print("set OPENRATTLE_KEY and OPENRATTLE_MODEL first", file=sys.stderr)
        return 2
    if not os.path.exists(REPL):
        print("build the REPL first: bazel build //:repl", file=sys.stderr)
        return 2

    tasks = load_tasks(args.tasks)
    if args.task:
        tasks = filter_ids(tasks, args.task)
    if not tasks:
        print("no tasks matched", file=sys.stderr)
        return 2

    records = []
    for task in tasks:
        for arm in ("controlled", "conventional"):
            for rep in range(1, args.reps + 1):
                rec = run_task(task, arm, rep, args.out, key, model, base)
                records.append(rec)
                mark = "PASS" if rec["passed"] else rec["verdict"] or "fail"
                print("%-22s %-12s rep%d: %-16s %5.1fs %d tokens"
                      % (task["id"], arm, rep, mark, rec["elapsed"], rec["tokens"]))

    out_dir = args.out
    os.makedirs(out_dir, exist_ok=True)
    manifest = {
        "model": model,
        "base": base,
        "reps": args.reps,
        "tasks": args.task or args.tasks or "all",
        "commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO,
                                 capture_output=True, text=True).stdout.strip(),
        "run_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    with open(os.path.join(out_dir, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")
    with open(os.path.join(out_dir, "records.json"), "w") as f:
        json.dump(records, f, indent=2)
        f.write("\n")

    print("\n=== summary (per family x arm; sample counts in parentheses) ===")
    families = summarize(records)
    for (family, arm), slot in sorted(families.items()):
        print("%-14s %-12s %d / %d" % (family, arm, slot["passed"], slot["total"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
