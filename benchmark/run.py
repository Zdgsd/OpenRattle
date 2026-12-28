#!/usr/bin/env python3
"""The OpenRattle research REPL harness. Use only in disposable environments.

Runs every task in benchmark/tasks/ through the REPL binary, for both
control-plane arms (`controlled` and `conventional`), N repetitions per
arm-task pair. Each run is a real model conversation: the task's prompt is
the only user input, the REPL writes its JSONL trace to
<out>/<arm>/<task>/rep<k>.jsonl, and the task's check command
grades the run.

Usage:
    benchmark/run.py [--reps N] [--tasks FAMILY] --out NEW_DIRECTORY

Environment:
    OPENRATTLE_KEY    the model endpoint key (required)
    OPENRATTLE_MODEL  must be qwen4-35b if set
    OPENRATTLE_URL    local llama.cpp endpoint (default http://127.0.0.1:8080)

The harness never combines the two arms into one number: every record keeps
its arm, and the summary is per arm. Raw traces stay under --out so a run is
reproducible from its own files.
"""
import argparse
import glob
import http.client
import json
import os
import re
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPL = os.path.join(REPO, "bazel-bin", "repl")
MODEL = "qwen4-35b"


def check_model(base, alias=MODEL):
    """Catch a stale server alias before launching the REPL. This does not attest weights."""
    match = re.fullmatch(r"http://(127\.0\.0\.1|localhost):([0-9]{1,5})", base)
    if not match or not 0 < int(match[2]) < 65536:
        raise ValueError("use a local llama.cpp endpoint: http://127.0.0.1:PORT")
    conn = http.client.HTTPConnection(match[1], int(match[2]), timeout=5)
    try:
        conn.request("GET", "/props")
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("cannot check llama.cpp model metadata")
        data = response.read(524289)
        if len(data) > 524288:
            raise ValueError("llama.cpp metadata exceeds 512 KiB")
        meta = json.loads(data)
    finally:
        conn.close()
    if not isinstance(meta, dict) or meta.get("model_alias") != alias:
        raise ValueError(f"expected server alias {alias}")
    path = meta.get("model_path")
    if not isinstance(path, str) or not re.fullmatch(r"qwen4[-_]35b(?:[-_.][\w.-]+)?\.gguf", os.path.basename(path), re.I):
        raise ValueError(f"server weights do not identify {MODEL}; verify the model before benchmarking")
    return meta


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


def run_task(task, arm, rep, out_dir, key, base):
    trace_dir = os.path.join(out_dir, arm, task["id"])
    os.makedirs(trace_dir, exist_ok=True)
    trace = os.path.join(trace_dir, "rep%d.jsonl" % rep)
    if os.path.lexists(trace):
        raise FileExistsError(trace)
    env = dict(os.environ)
    env["OPENRATTLE_CONTROL"] = arm
    env["OPENRATTLE_TRACE"] = trace
    env["OPENRATTLE_BUDGET"] = str(task["budget"])
    env["OPENRATTLE_KEY"] = key
    env["OPENRATTLE_MODEL"] = MODEL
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
    parser = argparse.ArgumentParser(description=f"Run the research REPL with {MODEL} (unrestricted shell)")
    parser.add_argument("--reps", type=int, default=3, help="repetitions per arm-task pair")
    parser.add_argument("--tasks", default=None, help="run only this task family")
    parser.add_argument("--task", default=None, help="comma-separated task ids (overrides --tasks)")
    parser.add_argument("--out", required=True, type=os.path.abspath, help="new directory for this run")
    args = parser.parse_args()

    key = os.environ.get("OPENRATTLE_KEY", "")
    base = os.environ.get("OPENRATTLE_URL", "http://127.0.0.1:8080")
    if os.environ.get("OPENRATTLE_MODEL", MODEL) != MODEL:
        print(f"benchmarks require OPENRATTLE_MODEL={MODEL}", file=sys.stderr)
        return 2
    if not key:
        print("set OPENRATTLE_KEY first", file=sys.stderr)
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
    try:
        check_model(base)
    except (ValueError, OSError, http.client.HTTPException, RecursionError) as exc:
        print(f"benchmark stopped: {exc}", file=sys.stderr)
        return 2
    try:
        os.makedirs(args.out, mode=0o700)
    except OSError as exc:
        print(f"--out must name a new directory: {exc}", file=sys.stderr)
        return 2

    records = []
    for task in tasks:
        for arm in ("controlled", "conventional"):
            for rep in range(1, args.reps + 1):
                rec = run_task(task, arm, rep, args.out, key, base)
                records.append(rec)
                mark = "PASS" if rec["passed"] else rec["verdict"] or "fail"
                print("%-22s %-12s rep%d: %-16s %5.1fs %d tokens"
                      % (task["id"], arm, rep, mark, rec["elapsed"], rec["tokens"]))

    out_dir = args.out
    manifest = {
        "model": MODEL,
        "base": base,
        "reps": args.reps,
        "tasks": args.task or args.tasks or "all",
        "commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO,
                                 capture_output=True, text=True).stdout.strip(),
        "run_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    with open(os.path.join(out_dir, "manifest.json"), "x") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")
    with open(os.path.join(out_dir, "records.json"), "x") as f:
        json.dump(records, f, indent=2)
        f.write("\n")

    print("\n=== summary (per family x arm; sample counts in parentheses) ===")
    families = summarize(records)
    for (family, arm), slot in sorted(families.items()):
        print("%-14s %-12s %d / %d" % (family, arm, slot["passed"], slot["total"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
