"""Run or regrade M4–M4.3. See RETRIEVAL.md, RESERVATION.md, CONTEXT.md and PLANNED.md."""
import argparse
import itertools
import json
import math
import os
import random
import signal
import subprocess
import tempfile
import time
from collections import Counter
from pathlib import Path

from benchmark import context_tasks as context
from benchmark import planned_tasks as planned
from benchmark import workspace_eval as m0
from benchmark.replay import natural, require, unique_fields
from benchmark.reserve_tasks import RESERVE_TASKS
from benchmark.retrieval_tasks import REVISION, TASKS, audit, fixture, in_scope, populate, qualify, scripted
from openrattle_cli import runner
from openrattle_cli.candidate import Candidate
from openrattle_cli.policy import ROOT, Policy
from openrattle_cli.provider import tool_schemas
from openrattle_cli.review import review
from openrattle_cli.session import Session, VerificationLimit
from openrattle_cli.state import Project
from openrattle_cli.terminal import command
from openrattle_cli.workspace import MAX_FILE, SEARCH_MODES, Workspace, valid_page_arg

ARMS = ("stock", "files", "python")
RESERVE_ARMS = ("stock", "reserved")
ALIAS = "qwythos-35b"
STRATA = ("cold", "returning")


def series(reserve_study, context_study):
    if context_study is not None:
        require(not reserve_study and context_study in STRATA + planned.STRATA, "invalid context study")
        return (planned.TASKS if context_study in planned.STRATA else context.TASKS), ("stock", "compact")
    return (RESERVE_TASKS, RESERVE_ARMS) if reserve_study else (TASKS, ARMS)


def schedule(reserve_study=False, context_study=None):
    rng = random.Random(m0.SEED)
    tasks, arms = series(reserve_study, context_study)
    return [[task.name, rep, arm] for task in tasks for rep in range(1, m0.REPS + 1)
            for arm in rng.sample(arms, len(arms))]


def protocol(reserve_study=False, context_study=None):
    order = schedule(reserve_study, context_study)
    inputs = m0.fingerprints()
    extra = ("reserve_tasks.py", "RESERVATION.md") if reserve_study else ()
    schema = "openrattle/reservation-v1" if reserve_study else "openrattle/retrieval-v1"
    snapshot = REVISION
    if context_study:
        extra = ("context_tasks.py", "CONTEXT.md")
        schema = "openrattle/context-v1"
        if context_study in planned.STRATA:
            extra += ("planned_tasks.py", "PLANNED.md")
            schema = "openrattle/planned-v1"
        tasks = series(reserve_study, context_study)[0]
        snapshot = {"stratum": context_study, "modules": {t.name if isinstance(t, planned.Pair) else t.path:
                    m0.digest(t.files()[t.path].encode()) for t in tasks}}
    for name in ("retrieval_tasks.py", "retrieval_eval.py", "RETRIEVAL.md", "qwen4-35b.json", *extra):
        inputs["benchmark/" + name] = m0.digest((ROOT / "benchmark" / name).read_bytes())
    return {"schema": schema, "snapshot": snapshot, "inputs": inputs, "order": order,
            "seed": m0.SEED, "budget": m0.BUDGET, "seconds": m0.SECONDS, "decode": m0.DECODE}


def patch_between(before, after):
    # Retain one replacement, without duplicating the surrounding module per trial.
    start = len(os.path.commonprefix([before, after]))
    end = len(os.path.commonprefix([before[start:][::-1], after[start:][::-1]]))
    return [start, len(before) - end, after[start:len(after) - end]]


def attempt(task, arm, rep, generate, *, reserve_study=False, context_study=None):
    require(arm in series(reserve_study, context_study)[1], "unknown retrieval arm")
    mode = "python" if reserve_study else None if arm == "stock" or context_study else arm
    tools = tool_schemas(bool(mode), mode)
    usage, reads = [], {}
    hints = []
    pair = isinstance(task, planned.Pair)
    paths = list(planned.PATHS) if pair else [task.path]

    def respond(messages):
        usage.append(None)
        reply = generate(messages, m0.SEED + rep, tools=tools)
        if isinstance(reply, dict):
            usage[-1] = m0.usage(reply.get("usage"))
        return reply

    class ObservedSession(Session):
        reservation_stop = False

        def verification_hint(self, remaining):
            hints.append(remaining)
            return super().verification_hint(remaining)

        def tool(self, fn, attempt):
            try:
                result, observed = super().tool(fn, attempt)
            except VerificationLimit:
                self.reservation_stop = True
                raise
            if observed:
                name, args, _ = observed
                if name == "read":
                    limit = args.get("limit", 100) if len(args) > 1 else 0
                    reads[attempt["id"]] = [args["path"] if pair else args["path"] == task.path, args.get("offset", 1), limit,
                                            m0.digest(result.encode())]
                elif name == "search":
                    reads[attempt["id"]] = args.get("mode", "literal")
            return result, observed

    def approve(question):
        if not task.cases:
            return False
        if question == "Apply this change to the private candidate only?":
            target = work.journal.requests[-1]["calls"][-1]["target"]
            return target["path"] in paths and target["before"] is not None
        return question in ("Run this project's Python code in Bubblewrap?", "Run the private checks in Bubblewrap?",
                            "Apply this entire diff to the project and accept it?")

    def timeout(*_):
        raise m0.Deadline

    files = fixture(task)
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        root = base / "project"
        populate(root, files)
        if context_study in ("returning", "plan-returning"):
            prior = Project(base)
            prior.notes.append(context.NOTE)
            prior.save()
        policy = Policy(Project(base), lambda _: None)
        work = Workspace(root, policy, policy.tell, approve)
        session = ObservedSession(work, respond, m0.BUDGET, read_pages=bool(mode), repo_search=mode,
                                  reserve_verification=arm == "reserved", compact_context=arm == "compact")
        require(signal.getitimer(signal.ITIMER_REAL) == (0, 0), "retrieval needs its own deadline timer")
        previous = signal.signal(signal.SIGALRM, timeout)
        start = time.monotonic()
        try:
            signal.alarm(m0.SECONDS)
            if pair:
                command(session, "/plan label.py core.py")
                command(session, "/stage-plan " + task.prompt)
            elif task.cases:
                session.stage(task.prompt)
            else:
                session.turn(task.prompt)
            outcome = work.journal.requests[-1]["end"]["outcome"]
        except (m0.Deadline, TimeoutError, subprocess.TimeoutExpired):
            outcome = "timeout"
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous)
        seconds = time.monotonic() - start
        stage = work.journal.requests[-1]
        if pair:
            for op in stage["calls"]:
                if op["tool"] == "edit" and op.get("result") == {"outcome": "applied"}:
                    reads[op["id"]] = op["target"]["path"]
        actions = [[op["tool"], op["events"][-1], reads.get(op["id"], op.get("result"))] for op in stage["calls"]]
        answer = session.history[-1]["content"].strip() if not task.cases and outcome == "answered" else None
        decision = stage["end"]["decision"]
        candidate = Candidate(work)
        changes = {p: candidate.read(p) for p in paths}
        source = changes[task.path]
        accepted = False
        start = time.monotonic()
        scoped = not pair or planned.label_scope(files["label.py"], changes["label.py"])
        if decision == "CandidateReady" and task.cases and in_scope(task, source) and scoped and source != files[task.path]:
            plan = base / "checks.json"
            m0.write_json(plan, {"schema": "openrattle/python-checks-v1", "task": task.prompt, "paths": paths,
                                 "cases": [{"module": "api", "function": "check", "args": [x], "expected": y}
                                           for x, y in task.cases]})
            plan.chmod(0o600)
            accepted = review(work, plan)[1] is not None
        expected = files | changes if accepted else files
        require({str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}
                == {p: s.encode() for p, s in expected.items()}, "unexpected project write")
        row = {"task": task.name, "rep": rep, "arm": arm, "outcome": outcome, "decision": decision, "accepted": accepted,
               "actions": actions, "attempts": session.attempts, "edits": session.edits, "checks": session.checks,
               "answer": answer, "patch": patch_between(files[task.path], source), "sha256": m0.digest(source.encode()),
               "usage": usage, "tokens": m0.token_total(usage, outcome), "seconds": round(seconds, 6),
               "provider_seconds": round(session.provider_seconds, 6)}
        if reserve_study:
            row.update(hints=hints, reservation_stop=session.reservation_stop)
        if context_study:
            row.update(compacted=session.compacted)
        if pair:
            row.update(label_patch=patch_between(files["label.py"], changes["label.py"]),
                       label_sha256=m0.digest(changes["label.py"].encode()))
        row.update(grade(task, row, reserve_study=reserve_study))
        row["grading_seconds"] = round(time.monotonic() - start, 6)
        return row


def read_hit(task, before, row, mode):
    """Reconstruct the credited full file or page from the original, before any edit."""
    hit = edited = False
    for tool, event, detail in row["actions"]:
        if tool == "edit" and event == "completed":
            edited = True
        if event != "read-only":
            continue
        if tool == "search":
            require(detail in SEARCH_MODES.get(mode, ("literal",)), "unavailable search mode")
        if tool != "read":
            continue
        target, offset, limit, digest = detail
        require(type(target) is bool and valid_page_arg("offset", offset) and natural(limit)
                and ((limit == 0 and offset == 1) or (mode != "stock" and valid_page_arg("limit", limit))),
                "invalid page observation")
        if target and not edited:
            lines = before.splitlines(keepends=True)
            end = min(len(lines), offset + limit - 1) if limit else len(lines)
            text = f"Lines {offset}-{end} of {len(lines)}:\n" + "".join(lines[offset - 1:end]) if limit else before
            require(offset <= end and m0.digest(text.encode()) == digest, "recorded read disagrees")
            hit |= offset <= task.line <= end
    return hit


def reconstruct(before, patch, digest):
    left, right, replacement = patch
    require(natural(left) and natural(right) and left <= right <= len(before) and isinstance(replacement, str), "bad patch")
    source = before[:left] + replacement + before[right:]
    require(len(source.encode()) <= MAX_FILE and m0.digest(source.encode()) == digest, "candidate changed")
    return source


def grade(task, row, *, reserve_study=False):
    files = fixture(task)
    before = files[task.path]
    source = reconstruct(before, row["patch"], row["sha256"])
    accepted = row["accepted"]
    extra = {}
    if isinstance(task, planned.Pair):
        label = reconstruct(files["label.py"], row["label_patch"], row["label_sha256"])
        require(not accepted or planned.label_scope(files["label.py"], label), "bad caller change")
        extra["label.py"] = label
        hit = planned.read_hit(files, row["actions"], accepted)
    else:
        mode = "stock" if row["arm"] == "compact" else row["arm"]
        hit = read_hit(task, before, row, "python" if reserve_study else mode)
    require(type(accepted) is bool and (before == source or row["edits"]), "missing edit")
    passed = row["outcome"] == "answered" and hit
    if not task.cases:
        require(not accepted and not row["edits"] and not row["checks"] and source == before, "lookup effect")
        return {"miss": not hit, "passed": passed and row["answer"] == f"{task.path}:{task.line}"}
    effects = [(tool, data) for tool, event, data in row["actions"] if tool in ("edit", "test") and event == "completed"]
    if accepted:
        require(passed and row["decision"] == "CandidateReady" and before != source and in_scope(task, source)
                and effects and effects[-1] == ("test", {"code": 0, "tests": 2}), "missing acceptance evidence")
    target, previous = audit(task, source, extra)
    good = target == previous == "pass"
    return {"miss": not hit, "passed": accepted and good, "audit": [target, previous], "regression": previous == "mismatch",
            "inconclusive": "error" in (target, previous), "false_accept": accepted and not good}


def intervals(group, baseline, candidate):
    names = sorted({row["task"] for row in group})
    success, savings = [], []
    for draw in itertools.product(names, repeat=len(names)):
        stats = m0.summarize([row for name in draw for row in group if row["task"] == name])
        a, b = stats[baseline], stats[candidate]
        success.append(100 * (b["passed"] - a["passed"]) / a["attempted"])
        if a["tokens_per_pass"] and b["tokens_per_pass"]:
            savings.append(100 * (1 - b["tokens_per_pass"] / a["tokens_per_pass"]))

    def bounds(values):
        return [round(sorted(values)[math.ceil(p * len(values)) - 1], 2) for p in (0.025, 0.975)]

    return {"success_points": bounds(success), "savings_pct": bounds(savings) if len(savings) == len(success) else None}


def summarize(rows, *, reserve_study=False, context_study=None):
    result = {}
    tasks, arms = series(reserve_study, context_study)
    baseline, candidate = arms[-2:]
    for kind in dict.fromkeys(t.kind for t in tasks):
        names = {t.name for t in tasks if t.kind == kind}
        group = [r for r in rows if r["task"] in names]
        stats = m0.summarize(group)
        for arm, metrics in stats.items():
            trials = [r for r in group if r["arm"] == arm]
            actions = [a for r in trials for a in r["actions"] if a[1] == "read-only"]
            metrics.update({k: sum(r.get(k, 0) for r in trials) for k in ("attempts", "edits", "checks", "miss", "regression",
                                                                       "inconclusive", "false_accept")})
            metrics.update(requests=sum(len(r["usage"]) for r in trials), pauses=sum(r["outcome"] == "paused" for r in trials),
                           pages=sum(bool(data[2]) for tool, _, data in actions if tool == "read"),
                           searches=dict(Counter(data for tool, _, data in actions if tool == "search")),
                           grading_seconds=round(sum(r["grading_seconds"] for r in trials), 6))
            if reserve_study:
                metrics.update(guided_requests=sum(len(r["hints"]) for r in trials),
                               reservation_stops=sum(r["reservation_stop"] for r in trials))
            if context_study:
                metrics.update(compacted=sum(r["compacted"] for r in trials))
        comparison = f"{candidate}_vs_{baseline}_95"
        result[kind] = stats | {comparison: intervals(group, baseline, candidate)}
    return result


def run(out, model=None, *, reserve_study=False, context_study=None):
    require(not out.resolve().is_relative_to(ROOT) and runner.test_tools_installed(), "use external output and Bubblewrap")
    out.mkdir(mode=0o700)
    frozen = protocol(reserve_study, context_study)
    rev = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    m0.write_json(out / "manifest.json", {**frozen, "revision": rev, "model": model.record if model else None})
    tasks = {t.name: t for t in series(reserve_study, context_study)[0]}
    for task in tasks.values():
        if isinstance(task, planned.Pair):
            planned.qualify(task)
        else:
            qualify(task)
    rows = []
    with (out / "records.jsonl").open("x") as log:
        for name, rep, arm in frozen["order"]:
            task = tasks[name]
            script_arm = "python" if reserve_study else arm
            control = planned.scripted(task) if isinstance(task, planned.Pair) else scripted(task, script_arm)
            row = attempt(task, arm, rep, model or control, reserve_study=reserve_study,
                          context_study=context_study)
            log.write(json.dumps(row) + "\n")
            log.flush()
            rows.append(row)
            require(model or row["passed"], "scripted retrieval control failed")
    if model:
        model.check()
    require(frozen == protocol(reserve_study, context_study), "retrieval inputs changed")
    results = summarize(rows, reserve_study=reserve_study, context_study=context_study)
    m0.write_json(out / "summary.json", {"results": results, "manifest": m0.digest((out / "manifest.json").read_bytes()),
                                         "records": m0.digest((out / "records.jsonl").read_bytes())})
    return results


def regrade(out, *, reserve_study=False, context_study=None):
    raw = (out / "manifest.json").read_bytes()
    data = (out / "records.jsonl").read_bytes()
    summary = json.loads((out / "summary.json").read_bytes(), object_pairs_hook=unique_fields)
    require(m0.digest(raw) == summary["manifest"] and m0.digest(data) == summary["records"], "retrieval artifacts changed")
    manifest = json.loads(raw, object_pairs_hook=unique_fields)
    require(all(manifest[k] == v for k, v in protocol(reserve_study, context_study).items()), "use recorded checkout and tools")
    model = manifest["model"]
    require(model is None or (model["server_alias"] == ALIAS and all(model[k] == v for k, v in m0.model_pin().items())),
            "unexpected model")
    tasks = {t.name: t for t in series(reserve_study, context_study)[0]}
    rows = [json.loads(line, object_pairs_hook=unique_fields) for line in data.splitlines()]
    for row, cell in zip(rows, schedule(reserve_study, context_study), strict=True):
        require([row["task"], row["rep"], row["arm"]] == cell and natural(row["rep"])
                and row["outcome"] in ("answered", "paused", "budget", "timeout", "declined", "model_error")
                and all(type(row[k]) in (float, int) and math.isfinite(row[k]) and row[k] >= 0
                        for k in ("seconds", "provider_seconds", "grading_seconds"))
                and row["provider_seconds"] <= row["seconds"], "invalid retrieval trial")
        actions = row["actions"]
        require(natural(row["attempts"]) and row["attempts"] == len(actions) <= m0.BUDGET, "invalid action count")
        for tool, key in (("edit", "edits"), ("test", "checks")):
            require(natural(row[key]) and row[key] == sum(a == tool and b == "completed" for a, b, _ in actions),
                    "invalid effect count")
        observations = row["usage"]
        require(isinstance(observations, list) and len(observations) <= min(len(actions) + 1, m0.BUDGET)
                and (observations or row["outcome"] == "timeout"), "invalid request count")
        for u in observations:
            require(u is None or (model and natural(u["input"]) and natural(u["output"]) and 0 < u["input"] + u["output"] < 2**63
                                  and (u["cached"] is None or natural(u["cached"]) and u["cached"] <= u["input"])), "bad usage")
        require(row["tokens"] == m0.token_total(observations, row["outcome"]), "token total disagrees")
        if reserve_study:
            hints, stop = row["hints"], row["reservation_stop"]
            require(isinstance(hints, list) and len(hints) <= len(observations)
                    and all(natural(n) and 1 <= n <= 4 and m0.BUDGET - n <= len(actions) for n in hints)
                    and hints == sorted(set(hints), reverse=True) and type(stop) is bool
                    and (not (hints or stop) or row["arm"] == "reserved")
                    and (not stop or (row["outcome"] == "paused" and len(actions) > m0.BUDGET - 4
                                      and actions[-1][1] == "refused")), "invalid reservation observations")
        if context_study:
            reads = sum(event == "read-only" for _, event, _ in actions)
            require(natural(row["compacted"]) and row["compacted"] <= reads
                    and (row["arm"] == "compact" or row["compacted"] == 0), "invalid compacted count")
        computed = grade(tasks[row["task"]], row, reserve_study=reserve_study)
        require(all(row[k] == v for k, v in computed.items()), "retrieval grade disagrees")
    require(summarize(rows, reserve_study=reserve_study, context_study=context_study) == summary["results"], "summary disagrees")
    return summary["results"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--out", type=Path)
    action.add_argument("--regrade", type=Path)
    parser.add_argument("--bwrap", type=Path, required=True)
    parser.add_argument("--live", action="store_true")
    study = parser.add_mutually_exclusive_group()
    study.add_argument("--reserve-study", action="store_true", help="run the separate M4.1 paired verification study")
    study.add_argument("--context-study", choices=STRATA + planned.STRATA, help="M4.2 or M4.3 context comparison by session type")
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--draft", type=Path)
    parser.add_argument("--server-dir", type=Path)
    args = parser.parse_args()
    if not args.bwrap.is_absolute() or not args.bwrap.is_file() or not os.access(args.bwrap, os.X_OK):
        parser.error("use a trusted absolute Bubblewrap executable")
    runner.BWRAP = args.bwrap
    model = None
    if args.live:
        if not (args.out and args.weights and args.draft):
            parser.error("--live requires --out, --weights and --draft")
        model = m0.LocalModel(os.environ.get("OPENRATTLE_URL", "http://127.0.0.1:8080"), args.weights, m0.model_pin(),
                              draft=args.draft, server_dir=args.server_dir, alias=ALIAS)
    elif args.weights or args.draft or args.server_dir:
        parser.error("weight options require --live")
    results = (regrade(args.regrade, reserve_study=args.reserve_study, context_study=args.context_study) if args.regrade
               else run(args.out, model, reserve_study=args.reserve_study, context_study=args.context_study))
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
