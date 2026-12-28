"""Offline M9 rehearsal: twelve scripts on one toy project, synthetic usage, no model."""
import argparse
import json
import os
import random
import sys
import tempfile
from itertools import product
from pathlib import Path
from typing import NamedTuple
from unittest.mock import patch

from benchmark.context_audit import audit, check_scope, checked_reply
from benchmark.replay import require, unique_fields
from openrattle_cli import runner
from openrattle_cli.candidate import Candidate
from openrattle_cli.policy import Policy
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.review import review
from openrattle_cli.session import Deadline, Session
from openrattle_cli.state import Project, digest
from openrattle_cli.workspace import File, Workspace


ARMS = ("00", "10", "01", "11")  # retirement, reminder
STRATA = ("cold", "returning")
SCHEMA = "openrattle/scripted-context-v2"


def schedule(names):
    names = sorted(names)
    require(len(names) == len(set(names)) == 12, "expected twelve distinct IDs")
    rng = random.Random(20261227)
    blocks = list(product(names, range(1, 4), STRATA))
    rng.shuffle(blocks)
    return [(*block, arm) for block in blocks for arm in rng.sample(ARMS, 4)]


def call(name, **args):
    return function_call(name, name, json.dumps(args))


TASK = "Clamp x between 0 and 5."
NOTE = "Keep existing public interfaces and report the test result."
SOURCE = "def clamp(x): return x\n#".ljust(256, "x")
PUBLIC = """import unittest, bounds
class Case(unittest.TestCase):
    def test_lower(self): self.assertEqual(bounds.clamp(-1), 0)
"""
PRIVATE = {"schema": "openrattle/python-checks-v1", "task": TASK, "paths": ["bounds.py"], "cases": [
    {"module": "bounds", "function": "clamp", "args": [7], "expected": 5},
    {"module": "bounds", "function": "clamp", "args": [3], "expected": 3},
]}
PRIVATE_ID = "a62a5442d048623fbf8fd7092b91d18ef34f5166de78bb2af17d69d318c99a28"
READ = call("read", path="bounds.py")
LOWER = call("edit", path="bounds.py", old="return x", new="return max(0, x)")
UPPER = call("edit", path="bounds.py", old="max(0, x)", new="min(5, max(0, x))")
FIX = call("edit", path="bounds.py", old="return x", new="return min(5, max(0, x))")
FIXED = SOURCE.replace("return x", "return min(5, max(0, x))")
TEST = call("test")
ANSWER = []
COUNTS = {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}


class Control(NamedTuple):
    batches: tuple
    attempts: int
    decision: str = "CandidateReady"
    review: str | None = "Accepted"
    stop: str = "answered"
    # One-based requests where the provider first sees a replacement, or sees a reminder.
    pre_edit: tuple = (3,)
    repeat: tuple = ()
    hints: tuple = (4,)


CONTROLS = {
    "correct": Control(([READ], [FIX], [TEST], [READ], ANSWER), 4, hints=(4, 5)),
    "repeat": Control(([READ], [READ], [FIX], [TEST], ANSWER), 4, pre_edit=(4,), repeat=(3,), hints=(5,)),
    "partial": Control(([READ], [LOWER], [TEST], ANSWER), 3, review="VerificationFailed"),
    "second": Control(([READ], [LOWER], [TEST], [READ], [UPPER], [TEST], ANSWER), 6,
                      pre_edit=(3, 6), hints=(4, 5, 7)),
    "untested": Control(([READ], [LOWER], [TEST], [READ], [UPPER], ANSWER), 5,
                        "VerificationIncomplete", None, pre_edit=(3, 6), hints=(4, 5)),
    "mixed": Control(([READ, FIX, TEST], [READ], ANSWER), 4, hints=(2, 3)),
    "empty": Control(([READ], [FIX], [TEST], ANSWER), 3, "VerificationIncomplete", None, hints=()),
    "declined": Control(([READ], [FIX], [TEST], [TEST]), 4, "Blocked", None, "declined"),
    "timeout": Control(([READ], [FIX], [TEST], None), 3, "Blocked", None, "timeout"),
    "budget": Control(([READ | {"id": str(i)} for i in range(10)], [FIX], [TEST]), 12,
                      "Blocked", None, "budget", repeat=(3,) * 9, hints=()),
    "missing": Control(([READ], [FIX], [TEST], ANSWER), 3),
    "early": Control((ANSWER,), 0, "VerificationIncomplete", None, pre_edit=(), hints=()),
}


def fixture(name):
    """The only base and submitted files eligible for this scripted position."""
    original = {"bounds.py": File(SOURCE, 0o600), "test_bounds.py": File("" if name == "empty" else PUBLIC, 0o600)}
    text = {"early": SOURCE, "partial": SOURCE.replace("return x", "return max(0, x)")}.get(name, FIXED)
    return original, original | {"bounds.py": File(text, 0o600)}


def expected(name, rep, stratum, arm):
    case = CONTROLS[name]
    requests = len(case.batches)
    usage: list[int | None] = [7] * requests
    if name in ("timeout", "missing"):
        usage[-1] = None
    approvals = [call["function"]["name"] for batch in case.batches for call in batch or []
                 if call["function"]["name"] in ("edit", "test")]
    if name == "declined":
        approvals.pop()
    probe = None
    if case.review:
        approvals.append("grade")
        probe = "upper mismatch" if name == "partial" else "correct"
    if case.review == "Accepted":
        approvals.append("promote")
    return {"schema": SCHEMA, "control": name, "rep": rep, "stratum": stratum, "arm": arm, "requests": requests,
            "snapshot": runner.snapshot_id(fixture(name)[1]),
            "audit": {"changed": name != "early", "target": name not in ("early", "partial"), "preserved": True},
            "usage": usage, "tokens": None if None in usage else requests * 7,
            "approvals": approvals, "tests": [{"code": 0, "tests": 0 if name == "empty" else 1}] * approvals.count("test"),
            "probe": probe,
            "pre_edit": list(case.pre_edit) if arm[0] == "1" else [],
            "repeat": list(case.repeat) if arm[0] == "1" else [], "hints": list(case.hints) if arm[1] == "1" else [],
            "attempts": case.attempts, "stop": case.stop, "decision": case.decision, "review": case.review}


def check_accounting(batches, usage, prefixes):
    """Reconcile after each scripted reply, before offsetting errors can cancel out."""
    phase = "initial"
    groups = {}
    for batch, total, rows in zip(batches, usage, prefixes, strict=True):
        outcome = "timeout" if batch is None else "tools" if batch else "answer"
        key = phase, outcome
        n = groups.get(key, {}).get("requests", 0) + 1
        # Only a final answer or timeout lacks usage in these controls.
        counts = {} if total is None else {"input_tokens": 5 * n, "output_tokens": 2 * n, "total_tokens": 7 * n}
        groups[key] = {"phase": phase, "outcome": outcome, "requests": n, "missing": int(total is None), "counts": counts}
        actual = [{k: v for k, v in row.items() if k != "provider_us"} for row in rows]
        require(actual == list(groups.values()), "scripted provider accounting mismatch")
        for call in batch or []:
            action = call["function"]["name"]
            if action in ("edit", "test"):
                phase = "after_" + action


def attempt(name, rep, stratum, arm):
    require(arm in ARMS and stratum in STRATA, "unknown context setting")
    require(digest(PRIVATE) == PRIVATE_ID, "scripted private checks changed")
    script = iter(CONTROLS[name].batches)
    pre_edit, repeat, hints = [], [], []
    retired = {"Pre-edit read omitted. Read again for current content.": pre_edit,
               "Identical output repeated later in this request.": repeat}
    previous, usage, prefixes = {}, [], []

    class ObservedSession(Session):
        def model_request(self, messages):
            try:
                return super().model_request(messages)
            finally:
                # The workspace publishes a fresh phase list for each observation.
                prefixes.append(self.phases)

    def respond(messages):
        usage.append(None)
        request = len(usage)
        system = messages[0]["content"]
        require((NOTE in system) == (stratum == "returning"), "project note drift")
        if system.endswith("If the requested work is complete, report the test result now. Further edits require a new test."):
            hints.append(request)
        for i, message in enumerate(messages):
            if message["role"] == "tool":
                text = message["content"]
                if i in previous and previous[i] != text:
                    require(text in retired, "unexpected tool output change")
                    retired[text].append(request)
                previous[i] = text
        batch = next(script)
        if batch is None:
            raise Deadline
        counts = None if name == "missing" and not batch else COUNTS
        if counts:
            usage[-1] = counts["total_tokens"]
        return envelope("" if batch else "Finished.", batch, counts)

    def approve(question):
        if question == "Apply this change to the private candidate only?":
            return work.journal.requests[-1]["calls"][-1]["target"]["path"] == "bounds.py"
        if question == "Run this project's Python code in Bubblewrap?":
            return name != "declined" or session.checks == 0
        if question == "Apply this entire diff to the project and accept it?":
            return runner.sources(Candidate(work)) == fixed
        return (question == "Run the private checks in Bubblewrap?"
                and work.journal.requests[-1]["calls"][-1]["target"]["checks"] == PRIVATE_ID)

    # An unrelated intermediate edit could disappear again before the final audit.
    apply_review = Candidate._review

    def scoped_edit(candidate, change):
        check_scope(original, runner.sources(candidate) | {change.path: change.after})
        apply_review(candidate, change)

    # Check the actual public and private process replies in this serial fixture.
    sandbox = runner.sandbox
    observations = []

    def observe_public(folder):
        return checked_reply(sandbox(folder))

    def observe_grade(folder, *, probe):
        require(probe and not observations, "expected one private probe")
        code, output = checked_reply(sandbox(folder, probe=True))
        valid = {"[5, 3]\n": "correct", "[7, 3]\n": "upper mismatch"}
        observations.append(valid.get(output, "invalid") if code == 0 else "failed")
        return code, output

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        root = base / "work"
        root.mkdir()
        original, _ = fixture(name)
        check_scope(original, original)
        require(bool(original["test_bounds.py"].text) == (name != "empty"), "wrong public fixture")
        for path, file in original.items():
            (root / path).write_bytes(file.text.encode())
            (root / path).chmod(file.mode)
        if stratum == "returning":
            prior = Project(base)
            prior.notes.append(NOTE)
            prior.save()
        policy = Policy(Project(base), lambda _: None)
        work = Workspace(root, policy, policy.tell, approve)
        fixed = original | {"bounds.py": File(FIXED, 0o600)}
        session = ObservedSession(work, respond, 12, compact_context=arm[0] == "1", finish_hint=arm[1] == "1")
        try:
            with patch.object(Candidate, "_review", scoped_edit), patch.object(runner, "sandbox", observe_public):
                session.stage(TASK)
        except Deadline:
            require(name == "timeout", "unexpected deadline")
        end = work.journal.requests[-1]["end"]
        require(runner.sources(work) == original and len(usage) == end["inference"]["requests"], "staging or usage drift")
        # Inspect the retained overlay even when the turn never became reviewable.
        staged = Candidate(work)
        submitted = runner.sources(staged) if staged.saved else original
        snapshot = runner.snapshot_id(submitted)
        findings = audit(original, submitted)
        required = expected(name, rep, stratum, arm)
        check_accounting(CONTROLS[name].batches, usage, prefixes)
        output = None if None in usage else 2 * len(usage)
        require(usage == required["usage"] and end["tokens"] == required["tokens"] and end["output"] == output
                and end["inference"]["phases"] == prefixes[-1], "journal accounting drift")
        work.journal.check()
        tests_run = [op["result"] for op in work.journal.requests[-1]["calls"]
                     if op["tool"] == "test" and "result" in op]
        verdict = None
        # A passing retest can conceal a broken earlier control. Check every run before grading.
        if (end["decision"] == "CandidateReady" and required["review"] and tests_run == required["tests"]
                and snapshot == required["snapshot"] and findings == required["audit"]):
            plan = base / "checks.json"
            plan.write_text(json.dumps(PRIVATE))
            plan.chmod(0o600)
            with patch.object(runner, "sandbox", observe_grade):
                review(work, plan)
            verdict = work.journal.requests[-1]["end"]["decision"]
        require(runner.sources(work) == (fixed if verdict == "Accepted" else original), "unexpected project change")
        work.journal.check()
        approved = [op for turn in work.journal.requests for op in turn["calls"] if "approved" in op["events"]]
        return {"schema": SCHEMA, "control": name, "rep": rep, "stratum": stratum, "arm": arm, "requests": len(usage),
                "snapshot": snapshot, "audit": findings,
                "usage": usage, "tokens": end["tokens"], "pre_edit": pre_edit, "repeat": repeat, "hints": hints,
                "approvals": [op["tool"] for op in approved],
                "tests": tests_run, "probe": observations[0] if observations else None,
                "attempts": session.attempts, "stop": end["inference"]["stop"], "decision": end["decision"], "review": verdict}


def check_row(cell, row, *, legacy=False):
    # JSON distinguishes false from 0 and true from 1.
    reference = expected(*cell)
    if legacy:
        reference["schema"] = "openrattle/scripted-context-v1"
        del reference["snapshot"], reference["audit"]
    require(json.dumps(row, sort_keys=True) == json.dumps(reference, sort_keys=True),
            f"scripted observations disagree at {cell}")


def regrade(rows, *, repeat_audit=False, legacy=False):
    """Check the entire stream before optionally rerunning the pinned fixture probes."""
    require(not (legacy and repeat_audit), "v1 records lack candidate snapshots")
    order = schedule(CONTROLS)
    checked = []
    for cell, row in zip(order, rows, strict=True):
        check_row(cell, row, legacy=legacy)
        if repeat_audit:
            checked.append((cell[0], row["audit"]))
    for name, findings in checked:
        # The checked snapshot fixes the files including modes. No code or path comes from stdin.
        require(audit(*fixture(name)) == findings, "repeated audit disagrees with the scripted result")
    return len(order)


def read_rows():
    while line := sys.stdin.readline(4097):
        require(len(line) <= 4096, "scripted record too long")
        yield json.loads(line, object_pairs_hook=unique_fields)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bwrap", type=Path, help="run scripted controls or repeat audits with trusted Bubblewrap")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--regrade", action="store_true", help="check scripted JSONL on stdin; add --bwrap to repeat audits")
    action.add_argument("--regrade-v1", action="store_true", help="check historical v1 rows without audits")
    args = parser.parse_args()
    if args.bwrap:
        if not args.bwrap.is_absolute() or not args.bwrap.is_file() or not os.access(args.bwrap, os.X_OK):
            parser.error("use a trusted absolute Bubblewrap executable")
        runner.BWRAP = args.bwrap
    if args.regrade or args.regrade_v1:
        count = regrade(read_rows(), repeat_audit=bool(args.bwrap), legacy=args.regrade_v1)
        extra = " Repeated all clean-copy audits." if args.bwrap else " No probes executed."
        print(f"Matched {count} scripted controls.{extra} Synthetic counts only.")
        return
    if not args.bwrap:
        parser.error("choose --bwrap or --regrade")
    for cell in schedule(CONTROLS):
        row = attempt(*cell)
        print(json.dumps(row), flush=True)
        check_row(cell, row)


if __name__ == "__main__":
    main()
