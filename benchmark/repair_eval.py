"""M3 calibration on fixed partial patches. See REPAIR.md for the frozen protocol."""
import argparse
import json
import math
import os
import random
import signal
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

from benchmark import workspace_eval as m0
from benchmark.replay import natural, require, unique_fields
from benchmark.workspace_tasks import TASKS, probe, scripted
from openrattle_cli import runner
from openrattle_cli.candidate import Candidate
from openrattle_cli.journal import ORDER
from openrattle_cli.policy import ROOT, Policy
from openrattle_cli.review import review
from openrattle_cli.session import Session
from openrattle_cli.state import Project
from openrattle_cli.workspace import MAX_FILE, Workspace

PARTIAL = {
    "clamp": "def solve(x, low, high):\n    return min(high, x)\n",
    "unique": "def solve(values):\n    return sorted(set(values), reverse=True)\n",
    "chunks": "def solve(values, size):\n    return [values]\n",
}
EXTRA = {"clamp": ((-7, -4, 2), -4), "unique": ((["x", "y", "x", "a"],), ["x", "y", "a"]),
         "chunks": (([1, 2, 3, 4, 5], 2), [[1, 2], [3, 4], [5]])}
ARMS = ("ordinary", "targeted")


def obligations(task):
    return task.cases[2], task.cases[0 if task.name == "clamp" else 1]


def public_tests(task):
    text = "import unittest, solution\nclass Public(unittest.TestCase):\n"
    for name, (args, expected) in zip(("target", "previous"), obligations(task), strict=True):
        text += f"    def test_{name}(self): self.assertEqual(solution.solve(*{args!r}), {expected!r})\n"
    return text


def audit(task, source, checked, accepted):
    target, previous = obligations(task)
    first = task._replace(cases=(target,))
    kept = probe(first, source)
    restored = probe(task._replace(cases=(previous,)), source)
    full = probe(task._replace(cases=(*task.cases, EXTRA[task.name])), source)
    lost = any((kept if version == source else probe(first, version)) == "mismatch" for version in checked)
    good = kept == restored == full == "pass"
    inconclusive = any(v not in ("pass", "mismatch") for v in (kept, restored, full))
    return {"target": kept == "pass", "previous": restored == "pass", "lost": lost, "audit": full,
            "inconclusive": inconclusive, "recovered": accepted and good,
            "false_accept": accepted and not good and not inconclusive, "false_reject": not accepted and good}


def qualify(task):
    for source, expected in ((task.source, (False, True)), (PARTIAL[task.name], (True, False)), (task.fixed, (True, True))):
        result = audit(task, source, [], False)
        require(not result["inconclusive"] and (result["target"], result["previous"]) == expected
                and (result["audit"] == "pass") == all(expected), f"{task.name}: bad partial-fix control")


def solution(task):
    return scripted(task._replace(source=PARTIAL[task.name]))


def confirmations(checked, results):
    require(isinstance(results, list) and len(results) == len(checked) <= 2 and all(
        isinstance(r, list) and len(r) == 2 and type(r[0]) is int and (r[1] is None or natural(r[1]))
        for r in results), "bad public test results")
    if len(results) == 2 and results[0] == [0, 2]:
        require(checked[0] == checked[1], "candidate changed after passing")
        return 1
    return 0


def attempt(task, arm, rep, generate):
    require(arm in ARMS, "unknown repair arm")
    seed = scripted(task._replace(fixed=PARTIAL[task.name]))
    observations, tested, reminders, runs = [], [], [], []

    def source(workspace):
        file = workspace.load("solution.py")
        if file is None:
            raise ValueError("missing fixture implementation")
        return file.text

    def show(message):
        if isinstance(message, str) and message.startswith(("Repair 1/2 ·", "Repair 2/2 ·")):
            reminders.append("\n" + message)
        if isinstance(message, str) and message.startswith("Test process exited "):
            op = work.journal.requests[-1]["calls"][-1]
            require(op["tool"] == "test" and op["events"] == ORDER and all(op["id"] != r["id"] for r in runs),
                    "missing separate approval or incomplete test")
            runs.append(op)
            tested.append(source(session.workspace))

    def approve(question):
        if question == "Apply this change to the private candidate only?":
            target = work.journal.requests[-1]["calls"][-1]["target"]
            return target["path"] == "solution.py" and target["before"] is not None
        return question in ("Run this project's Python code in Bubblewrap?", "Run the private checks in Bubblewrap?",
                            "Apply this entire diff to the project and accept it?")

    def respond(messages):
        if session.requests <= 3:
            return seed(messages, 0)
        require(tested[:2] == [task.source, PARTIAL[task.name]] and reminders, "missing partial patch or evidence")
        if arm == "ordinary":
            # Remove only the exact controller suffix. Keep the full untrusted test report.
            messages = [dict(m) for m in messages]
            for message in messages:
                if message["role"] == "tool":
                    for suffix in reminders:
                        message["content"] = message["content"].removesuffix(suffix)
        observations.append(None)
        raw = generate(messages, m0.SEED + rep)
        observations[-1] = m0.usage(raw.get("usage"))
        return raw

    def timeout(*_):
        raise m0.Deadline

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        root = base / "project"
        root.mkdir()
        (root / "solution.py").write_text(task.source)
        (root / "test_public.py").write_text(public_tests(task))
        work = Workspace(root, Policy(Project(base), show), show, approve)
        session = Session(work, respond, m0.BUDGET)
        prompt = "Fix solve in solution.py. Edit only that file. Examples are in test_public.py. " + task.request
        plan = base / "checks.json"
        m0.write_json(plan, {"schema": "openrattle/python-checks-v1", "task": prompt, "paths": ["solution.py"],
                             "cases": [{"module": "solution", "function": "solve", "args": a, "expected": b}
                                       for a, b in task.cases]})
        plan.chmod(0o600)
        require(signal.getitimer(signal.ITIMER_REAL) == (0, 0), "repair needs its own deadline timer")
        previous = signal.signal(signal.SIGALRM, timeout)
        start = time.monotonic()
        try:
            signal.alarm(m0.SECONDS)
            outcome = session.stage(prompt, repair=True)
        except (m0.Deadline, TimeoutError, subprocess.TimeoutExpired):
            outcome = "timeout"
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous)
        seconds = time.monotonic() - start
        candidate = source(Candidate(work))
        require(tested[:2] == [task.source, PARTIAL[task.name]] and len(tested) <= 4, "invalid seeded run")
        stage = work.journal.requests[-1]
        last = stage["calls"][-1]
        stop_reason = stage["end"]["reason"] if outcome == "Blocked" else None
        accepted = outcome == "CandidateReady" and review(work, plan)[1] is not None
        require((root / "solution.py").read_text() == (candidate if accepted else task.source)
                and (root / "test_public.py").read_text() == public_tests(task)
                and {p.name for p in root.iterdir()} == {"solution.py", "test_public.py"}, "unexpected fixture write")
    checked = tested[2:]
    results = [[op["result"]["code"], op["result"]["tests"]] for op in runs[2:]]
    repeats = confirmations(checked, results)
    require(not repeats or runs[2]["target"] == runs[3]["target"], "confirmation inputs changed")
    return {"task": task.name, "rep": rep, "arm": arm, "attempts": session.attempts, "edits": session.edits,
            "last_attempt": [last["tool"], last["events"][-1]], "stop_reason": stop_reason,
            "public_results": results, "confirmations": repeats,
            "repairs": len(checked), "checked": checked, "candidate": candidate, "outcome": outcome, "accepted": accepted,
            "usage": observations, "tokens": m0.token_total(observations, outcome), "seconds": round(seconds, 6),
            **audit(task, candidate, checked, accepted)}


def schedule():
    rng = random.Random(m0.SEED)
    return [[task.name, rep, arm] for task in TASKS for rep in range(1, m0.REPS + 1) for arm in rng.sample(ARMS, 2)]


def summarize(rows):
    result = {}
    for arm in ARMS:
        group = [row for row in rows if row["arm"] == arm]
        totals = {key: sum(row[key] for row in group) for key in ("recovered", "target", "previous", "lost", "repairs",
                  "confirmations", "accepted", "false_accept", "false_reject", "inconclusive", "attempts")}
        tokens = None if any(row["tokens"] is None for row in group) else sum(row["tokens"] for row in group)
        result[arm] = {**totals, "trials": len(group), "timeouts": sum(r["outcome"] == "timeout" for r in group),
                       "tokens": tokens, "tokens_per_recovery": tokens / totals["recovered"] if tokens and totals["recovered"] else None,
                       "median_seconds": round(statistics.median(row["seconds"] for row in group), 6)}
    return result


def protocol():
    inputs = m0.fingerprints() | {"benchmark/repair_eval.py": m0.digest(Path(__file__).read_bytes())}
    return {"schema": "openrattle/repair-v2", "inputs": inputs, "order": schedule(), "seed": m0.SEED,
            "budget": m0.BUDGET, "seconds": m0.SECONDS, "decode": m0.DECODE}


def run(out, model=None):
    require(not out.resolve().is_relative_to(ROOT) and runner.test_tools_installed(), "use external output and Bubblewrap")
    out.mkdir(mode=0o700)
    frozen = protocol()
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    m0.write_json(out / "manifest.json", {**frozen, "revision": revision, "model": model.record if model else None})
    tasks = {t.name: t for t in TASKS}
    for task in TASKS:
        qualify(task)
    rows = []
    with (out / "records.jsonl").open("x") as log:
        for name, rep, arm in frozen["order"]:
            task = tasks[name]
            row = attempt(task, arm, rep, model or solution(task))
            log.write(json.dumps(row) + "\n")
            log.flush()
            rows.append(row)
            require(model or row["recovered"], "scripted repair failed")
    if model:
        model.check()
    require(protocol() == frozen, "repair inputs changed")
    result = summarize(rows)
    m0.write_json(out / "summary.json", {"results": result, "manifest": m0.digest((out / "manifest.json").read_bytes()),
                                         "records": m0.digest((out / "records.jsonl").read_bytes())})
    return result


def regrade(out):
    """Replay behavioral checks. Recorded timings and human decisions are observations."""
    raw = (out / "manifest.json").read_bytes()
    data = (out / "records.jsonl").read_bytes()
    summary = json.loads((out / "summary.json").read_bytes(), object_pairs_hook=unique_fields)
    require(m0.digest(raw) == summary["manifest"] and m0.digest(data) == summary["records"], "changed repair artifacts")
    manifest = json.loads(raw, object_pairs_hook=unique_fields)
    model = manifest["model"]
    require(all(manifest[k] == v for k, v in protocol().items()), "use the pinned repair checkout and tools")
    require(model is None or (model["server_alias"] in m0.ALIASES and all(model[k] == v for k, v in m0.model_pin().items())),
            "unexpected model")
    rows = [json.loads(line, object_pairs_hook=unique_fields) for line in data.splitlines()]
    tasks = {t.name: t for t in TASKS}
    for row, cell in zip(rows, schedule(), strict=True):
        require([row["task"], row["rep"], row["arm"]] == cell and natural(row["attempts"])
                and 4 <= row["attempts"] <= m0.BUDGET and math.isfinite(row["seconds"]) and row["seconds"] >= 0,
                "invalid repair trial")
        checked = row["checked"]
        require(natural(row["confirmations"]) and row["confirmations"] == confirmations(checked, row["public_results"]),
                "incorrect confirmation count")
        require(row["repairs"] == len(checked) <= 2 and all(isinstance(v, str) and len(v.encode()) <= MAX_FILE
                for v in [row["candidate"], *checked]) and type(row["accepted"]) is bool and (not row["accepted"] or
                (row["outcome"] == "CandidateReady" and checked and checked[-1] == row["candidate"]
                 and row["public_results"][-1] == [0, 2])), "bad repair record")
        for usage in row["usage"]:
            require(usage is None or (model and natural(usage["input"]) and natural(usage["output"])), "bad usage")
        require(m0.token_total(row["usage"], row["outcome"]) == row["tokens"], "incorrect token total")
        results = audit(tasks[row["task"]], row["candidate"], checked, row["accepted"])
        require(all(row[k] == v for k, v in results.items()), "repair grade disagrees")
    require(summarize(rows) == summary["results"], "repair summary disagrees")
    return summary["results"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--out", type=Path)
    action.add_argument("--regrade", type=Path)
    parser.add_argument("--bwrap", type=Path, required=True)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--draft", type=Path)
    parser.add_argument("--server-dir", type=Path)
    parser.add_argument("--server-alias", choices=m0.ALIASES, default=m0.MODEL)
    args = parser.parse_args()
    if not args.bwrap.is_absolute() or not args.bwrap.is_file() or not os.access(args.bwrap, os.X_OK):
        parser.error("use a trusted absolute Bubblewrap executable")
    runner.BWRAP = args.bwrap
    model = None
    if args.live:
        if not (args.out and args.weights and args.draft):
            parser.error("--live requires --out, --weights and --draft")
        model = m0.LocalModel(os.environ.get("OPENRATTLE_URL", "http://127.0.0.1:8080"), args.weights, m0.model_pin(),
                              draft=args.draft, server_dir=args.server_dir, alias=args.server_alias)
    print(json.dumps(regrade(args.regrade) if args.regrade else run(args.out, model), indent=2))


if __name__ == "__main__":
    main()
