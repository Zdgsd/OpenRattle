"""Calibrate workspace grading offline by default. Use --live only with a trusted local model pin."""
import argparse
import hashlib
import http.client
import json
import math
import os
import random
import re
import signal
import stat
import statistics
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

from benchmark.replay import natural, require, unique_fields
from benchmark.run import MODEL, check_model
from benchmark.skill_tokens import UPSTREAM, upstream_skill
from benchmark.workspace_tasks import TASKS, FixtureWorkspace, probe, scripted
from openrattle_cli import runner
from openrattle_cli.policy import GATE, ROOT, Policy
from openrattle_cli.provider import TOOLS, post
from openrattle_cli.session import Session
from openrattle_cli.state import Project
from openrattle_cli.workspace import MAX_FILE

REPS, SEED, BUDGET, SECONDS = 2, 20261227, 12, 120
DECODE = {"temperature": 0.2, "top_p": 0.95, "top_k": 20, "min_p": 0.05, "max_tokens": 2048,
          "cache_prompt": False, "chat_template_kwargs": {"enable_thinking": False}}
ALIASES = (MODEL, "qwythos-35b")  # The second is the legacy routing label on the pinned local deployment.
PIN = Path(__file__).with_name("qwen4-35b.json")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def verify_weights(path, expected):
    require(path.is_absolute(), "supply an absolute weights path")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as file:
        info = os.fstat(file.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_size > 0, "expected a regular weights file")
        hasher = hashlib.sha256()
        for chunk in iter(lambda: file.read(8 * 1024 * 1024), b""):
            hasher.update(chunk)
        require(hasher.hexdigest() == expected, "weights digest disagrees with model pin")
        return identity(info)


def valid_pin(pin, draft):
    keys = {"model", "revision", "sha256"}
    if draft:
        keys.add("draft_sha256")
    return (isinstance(pin, dict) and set(pin) == keys and pin["model"] == MODEL
            and isinstance(pin["revision"], str) and re.fullmatch("[0-9a-f]{40}", pin["revision"])
            and all(isinstance(pin[k], str) and re.fullmatch("[0-9a-f]{64}", pin[k])
                    for k in keys if k.endswith("sha256")))


def model_pin():
    pin = json.loads(PIN.read_bytes(), object_pairs_hook=unique_fields)
    require(valid_pin(pin, True), "invalid pinned Qwen4 weights")
    return pin


class LocalModel:
    """The operator supplies the trusted file. Server metadata must never choose a local file to open."""

    def __init__(self, base, weights, pin, *, alias=MODEL, server_dir=None, draft=None):
        require(os.environ.get("OPENRATTLE_MODEL", MODEL) == MODEL, f"benchmarks require {MODEL}")
        require(valid_pin(pin, draft is not None), "invalid Qwen4 model pin or missing draft weights")
        require(alias in ALIASES, "unexpected server alias")
        self.base, self.alias = base, alias
        self.server = self.metadata()
        directory = server_dir or weights.parent
        require(directory.is_absolute() and str(directory / weights.name) == self.server["model_path"],
                "unexpected server weights path; verify the host/container mount")
        self.files = {weights: verify_weights(weights, pin["sha256"])}
        if draft is not None:
            require(draft != weights and draft.parent == weights.parent, "expected separate draft in weights directory")
            self.files[draft] = verify_weights(draft, pin["draft_sha256"])
        self.check()
        self.record = {**pin, "server_alias": alias, **{k: v for k, v in self.server.items() if k != "model_path"}}

    def metadata(self):
        meta = check_model(self.base, self.alias)
        require(isinstance(meta.get("chat_template"), str) and meta["chat_template"]
                and isinstance(meta.get("build_info"), str) and meta["build_info"], "missing llama.cpp metadata")
        settings = meta.get("default_generation_settings", {})
        require(isinstance(settings, dict), "invalid generation settings")
        return {"model_path": meta["model_path"], "build": meta["build_info"], "context": settings.get("n_ctx"),
                "settings_sha256": digest(json.dumps(settings, sort_keys=True).encode()),
                "template_sha256": digest(meta["chat_template"].encode())}

    def check(self):
        try:
            if all(identity(p.lstat()) == key for p, key in self.files.items()) and self.metadata() == self.server:
                return
        except (OSError, ValueError, http.client.HTTPException, RecursionError) as exc:
            raise RuntimeError("model identity unavailable during calibration") from exc
        raise RuntimeError("weights or server changed during calibration")

    def __call__(self, messages, seed, *, tools=TOOLS):
        self.check()
        payload = {**DECODE, "seed": seed, "model": MODEL, "tools": tools, "messages": messages, "stream": False}
        key = os.environ.get("OPENRATTLE_KEY")
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        try:
            reply = post(urlsplit(self.base), "/v1/chat/completions", headers, payload)
        except ValueError as exc:
            if isinstance(exc.__cause__, TimeoutError):
                raise TimeoutError from exc
            raise
        if not isinstance(reply, dict) or reply.get("model") != self.alias:
            raise RuntimeError("unexpected response model; calibration stopped")
        return reply


def usage(raw):
    if not isinstance(raw, dict):
        return None
    counts = [raw.get(k, -1) for k in ("prompt_tokens", "completion_tokens", "total_tokens")]
    if not all(natural(n) and n < 2**63 for n in counts) or counts[0] + counts[1] != counts[2] or not counts[2]:
        return None
    details = raw.get("prompt_tokens_details")
    if details is not None and not isinstance(details, dict):
        return None
    cached = details.get("cached_tokens") if isinstance(details, dict) else None
    if cached is not None and (not natural(cached) or cached > counts[0]):
        return None
    return {"input": counts[0], "output": counts[1], "cached": cached}


def token_total(observations, outcome):
    if not observations or outcome == "timeout" or None in observations:
        return None
    return sum(u["input"] + u["output"] for u in observations)


class Deadline(Exception):
    """Kept distinct from OSError, which the provider and workspace handle locally."""


def grade(task, outcome, edits, candidate):
    if outcome != "answered":
        return "unfinished"
    if not edits or candidate == task.source:
        return "no_change"
    return probe(task, candidate)


def attempt(task, arm, rep, generate, full=None):
    observations = []

    def respond(messages):
        if arm == "full":
            system = messages[0] | {"content": messages[0]["content"] + "\n" + full}
            messages = [system, *messages[1:]]
        observations.append(None)
        raw = generate(messages, SEED + rep)
        if isinstance(raw, dict):
            observations[-1] = usage(raw.get("usage"))
        return raw

    def timeout(*_):
        raise Deadline

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        root = folder / "project"
        root.mkdir()
        (root / "solution.py").write_text(task.source, encoding="utf-8")
        (root / "test_public.py").write_text(task.public_test(), encoding="utf-8")
        policy = Policy(Project(folder), lambda _: None)
        reviews = {"Apply this exact change?", "Run this project's Python code in Bubblewrap?"}
        work = FixtureWorkspace(root, policy, policy.tell, reviews.__contains__)
        session = Session(work, respond, BUDGET, ponytail=arm == "compact")
        prompt = "Fix solve in solution.py. Edit only that file. Examples are in test_public.py. " + task.request
        start = time.monotonic()
        require(signal.getitimer(signal.ITIMER_REAL) == (0, 0), "calibration needs its own deadline timer")
        previous = signal.signal(signal.SIGALRM, timeout)
        try:
            signal.alarm(SECONDS)
            outcome = session.turn(prompt)
        except (Deadline, TimeoutError, subprocess.TimeoutExpired):
            outcome = "timeout"
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous)
        elapsed = time.monotonic() - start
        saved = work.load("solution.py")
        if saved is None or (session.edits and saved != work.undo_stack[-1].after):
            raise RuntimeError("candidate no longer matches the recorded edit")
        candidate = saved.text
        require((root / "test_public.py").read_bytes() == task.public_test().encode()
                and set(p.name for p in root.iterdir()) == {"solution.py", "test_public.py"}, "fixture changed")
    verdict = grade(task, outcome, session.edits, candidate)
    return {"task": task.name, "arm": arm, "rep": rep, "outcome": outcome, "edits": session.edits,
            "checks": session.checks, "attempts": session.attempts, "usage": observations,
            "tokens": token_total(observations, outcome),
            "seconds": round(elapsed, 6), "provider_seconds": round(session.provider_seconds, 6),
            "candidate": candidate, "candidate_sha256": digest(candidate.encode()),
            "verdict": verdict, "passed": verdict == "pass"}


def summarize(rows):
    result = {}
    for arm in sorted({row["arm"] for row in rows}):
        group = [row for row in rows if row["arm"] == arm]
        passed = sum(row["passed"] for row in group)
        missing = sum(row["tokens"] is None for row in group)
        total = None if missing else sum(row["tokens"] for row in group)
        receipts = [u for row in group for u in row["usage"]] if not missing else []
        counts = {key: sum(u[key] for u in receipts) if receipts and all(u[key] is not None for u in receipts) else None
                  for key in ("input", "output", "cached")}
        elapsed = sorted(row["seconds"] for row in group)
        provider = sum(row["provider_seconds"] for row in group)
        output = counts["output"]
        result[arm] = {"passed": passed, "attempted": len(group), "missing_usage": missing, "tokens": total,
                       **counts, "timeouts": sum(row.get("outcome") == "timeout" for row in group),
                       "median_seconds": round(statistics.median(elapsed), 4),
                       "p95_seconds": elapsed[math.ceil(0.95 * len(group)) - 1],
                       "output_tok_s": round(output / provider, 2) if output is not None and provider else None,
                       "tokens_per_pass": total / passed if total is not None and passed else None}
    stock = result["stock"]["tokens_per_pass"]
    for arm, metrics in result.items():
        if arm != "stock":
            cost = metrics["tokens_per_pass"]
            metrics["savings_pct_vs_stock"] = round(100 * (1 - cost / stock), 2) if stock and cost else None
    return result


def schedule(include_full):
    rng = random.Random(SEED)
    arms = ["stock", "compact", "full"] if include_full else ["stock", "compact"]
    return [[task.name, rep, arm] for task in TASKS for rep in range(1, REPS + 1)
            for arm in rng.sample(arms, len(arms))]


def fingerprints():
    paths = [*sorted((ROOT / "openrattle_cli").glob("*.py")),
             *(ROOT / "benchmark" / name for name in ("workspace_eval.py", "workspace_tasks.py", "run.py",
                                                       "skill_tokens.py", "replay.py", "replay_checks.py"))]
    return {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in paths} | {
        "gate": digest(GATE.read_bytes()), "bubblewrap": digest(runner.BWRAP.read_bytes()),
        "probe_python": digest(Path(runner.RECIPE[0]).read_bytes()), "prlimit": digest(Path("/usr/bin/prlimit").read_bytes())}


def write_json(path, value):
    with path.open("x", encoding="utf-8") as file:
        json.dump(value, file, indent=2)
        file.write("\n")


def run(out, model=None, skill=None):
    require(not out.resolve().is_relative_to(ROOT), "keep calibration output outside the checkout")
    require(model is None or skill, "live comparison requires the pinned upstream Ponytail skill")
    require(runner.test_tools_installed(), "Bubblewrap and prlimit required; no host fallback")
    full = upstream_skill(skill) if skill else None
    out.mkdir(mode=0o700)
    order = schedule(full is not None)
    tasks = {t.name: t for t in TASKS}
    manifest = {"schema": "openrattle/workspace-calibration-v1", "mode": "live" if model else "scripted",
                "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                "inputs": fingerprints(), "model": model.record if model else None,
                "decode": DECODE if model else None, "seed": SEED, "order": order, "reps": REPS,
                "budget": BUDGET, "turn_seconds": SECONDS, "full_skill_sha256": UPSTREAM if full else None}
    write_json(out / "manifest.json", manifest)
    for task in TASKS:
        require(probe(task, task.source) == "mismatch" and probe(task, task.fixed) == "pass",
                f"{task.name}: grader controls failed")
    rows = []
    with (out / "records.jsonl").open("x", encoding="utf-8") as log:
        for name, rep, arm in order:
            task = tasks[name]
            row = attempt(task, arm, rep, model or scripted(task), full)
            log.write(json.dumps(row) + "\n")
            log.flush()
            if model is None:
                require(row["passed"] and row["checks"] == 1, f"{name}: scripted positive control failed")
            rows.append(row)
    if model:
        model.check()
    require(manifest["inputs"] == fingerprints(), "calibration inputs changed")
    result = summarize(rows)
    write_json(out / "summary.json", {"results": result, "manifest_sha256": digest((out / "manifest.json").read_bytes()),
                                      "records_sha256": digest((out / "records.jsonl").read_bytes())})
    return result


def regrade(out):
    """Re-run candidate probes only; original session events remain trusted observations."""
    raw = (out / "manifest.json").read_bytes()
    manifest = json.loads(raw, object_pairs_hook=unique_fields)
    summary = json.loads((out / "summary.json").read_bytes(), object_pairs_hook=unique_fields)
    require(isinstance(manifest, dict) and isinstance(summary, dict), "invalid calibration metadata")
    data = (out / "records.jsonl").read_bytes()
    require(digest(raw) == summary["manifest_sha256"] and digest(data) == summary["records_sha256"],
            "calibration artifacts changed")
    require(manifest["schema"] == "openrattle/workspace-calibration-v1" and manifest["inputs"] == fingerprints(),
            "use the recorded checkout, native gate and Bubblewrap")
    live = manifest["mode"] == "live"
    require(manifest["mode"] in ("scripted", "live") and manifest["full_skill_sha256"] in (None, UPSTREAM)
            and (not live or manifest["full_skill_sha256"] == UPSTREAM)
            and manifest["decode"] == (DECODE if live else None) and manifest["seed"] == SEED
            and manifest["reps"] == REPS and manifest["budget"] == BUDGET and manifest["turn_seconds"] == SECONDS,
            "invalid calibration settings")
    model = manifest["model"]
    if live:
        require(isinstance(model, dict) and model.get("server_alias") in ALIASES
                and all(model.get(k) == v for k, v in model_pin().items()), "invalid model identity")
    else:
        require(model is None, "unexpected model for scripted controls")
    order = schedule(manifest["full_skill_sha256"] is not None)
    rows = [json.loads(line, object_pairs_hook=unique_fields) for line in data.splitlines()]
    require(manifest["order"] == order and len(rows) == len(order), "incomplete calibration")
    tasks = {t.name: t for t in TASKS}
    for row, cell in zip(rows, order, strict=True):
        require(isinstance(row, dict) and natural(row["rep"]) and [row["task"], row["rep"], row["arm"]] == cell,
                "unexpected calibration cell")
        require(natural(row["edits"]) and natural(row["attempts"]) and natural(row["checks"])
                and row["checks"] + row["edits"] <= row["attempts"] <= BUDGET, "invalid action counts")
        require(row["outcome"] in ("answered", "timeout", "paused", "model_error", "declined", "budget")
                and all(type(row[k]) in (int, float) and math.isfinite(row[k]) for k in ("seconds", "provider_seconds"))
                and 0 <= row["provider_seconds"] <= row["seconds"], "invalid turn outcome or timing")
        candidate = row["candidate"]
        require(isinstance(candidate, str) and len(candidate.encode()) <= MAX_FILE
                and digest(candidate.encode()) == row["candidate_sha256"], "candidate changed")
        observations = row["usage"]
        require(isinstance(observations, list) and len(observations) <= min(row["attempts"] + 1, BUDGET)
                and (observations or row["outcome"] == "timeout"), "invalid usage records")
        for u in observations:
            if u is not None:
                require(manifest["mode"] == "live" and isinstance(u, dict) and natural(u["input"]) and natural(u["output"])
                        and 0 < u["input"] + u["output"] < 2**63 and (u["cached"] is None or
                        (natural(u["cached"]) and u["cached"] <= u["input"])), "invalid usage record")
        require((row["tokens"] is None or natural(row["tokens"]))
                and row["tokens"] == token_total(observations, row["outcome"]), "usage total disagrees")
        verdict = grade(tasks[row["task"]], row["outcome"], row["edits"], candidate)
        require(row["verdict"] == verdict and row["passed"] is (verdict == "pass"), "grade disagrees")
    result = summarize(rows)
    require(result == summary["results"], "summary disagrees")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--out", type=Path, help="new private directory outside the checkout")
    action.add_argument("--regrade", type=Path, help="rerun saved candidates in Bubblewrap without a provider")
    parser.add_argument("--bwrap", type=Path, help="absolute path of a trusted Bubblewrap binary")
    parser.add_argument("--skill", type=Path, help="pinned upstream Ponytail SKILL.md for the third arm")
    parser.add_argument("--live", action="store_true", help="opt in to local Qwen4 35B inference")
    parser.add_argument("--weights", type=Path, help="trusted absolute path to the pinned Q4_K_M GGUF")
    parser.add_argument("--draft", type=Path, help="trusted absolute path to its Q8_0 MTP draft")
    parser.add_argument("--server-dir", type=Path, help="verified read-only mount of the same directory on the server")
    parser.add_argument("--server-alias", choices=ALIASES, help="expected llama.cpp alias (default: qwen4-35b)")
    args = parser.parse_args()
    if args.bwrap:
        if not args.bwrap.is_absolute() or not args.bwrap.is_file() or not os.access(args.bwrap, os.X_OK):
            parser.error("--bwrap requires a trusted absolute executable path")
        runner.BWRAP = args.bwrap
    if args.live and not (args.out and args.weights and args.draft and args.skill):
        parser.error("--live requires --out, --weights, --draft and --skill")
    if (not args.live and (args.weights or args.draft or args.server_dir or args.server_alias)) or (args.regrade and args.skill):
        parser.error("unexpected live or skill inputs")
    try:
        if args.regrade:
            result = regrade(args.regrade)
        else:
            model = None
            if args.live:
                base = os.environ.get("OPENRATTLE_URL", "http://127.0.0.1:8080")
                model = LocalModel(base, args.weights, model_pin(), draft=args.draft, alias=args.server_alias or MODEL,
                                   server_dir=args.server_dir)
            result = run(args.out, model, args.skill)
    except (ValueError, KeyError, RuntimeError, OSError, http.client.HTTPException, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    print("Regraded" if args.regrade else "Live calibration" if args.live else "Scripted controls (no model)")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
