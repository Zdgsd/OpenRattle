"""Developer-only grading, promotion and recovery of one private Python checkpoint."""
import json
import os
import re
import tempfile
from pathlib import Path

from . import runner
from .candidate import Candidate
from .state import digest, read_private
from .workspace import Change, Refused, snapshot, writable


def check_value(value, depth=0):
    # Restrict the wire values so a tuple, bool or float cannot pass as a list or int.
    return (value is None or type(value) in (str, bool, int)
            or (depth < 12 and isinstance(value, list) and all(check_value(v, depth + 1) for v in value)))


def read_plan(work, path):
    try:
        if not path.is_absolute() or path.resolve(strict=True).is_relative_to(work.root):
            raise Refused("Use /review-python with an absolute path to private JSON outside the project.")
        plan = read_private(path)
    except (OSError, ValueError, RecursionError) as exc:
        raise Refused("Cannot read private checks. Use a regular, user-owned 0600 JSON file.") from exc
    if (not plan or plan.keys() != {"schema", "task", "paths", "cases"}
            or plan["schema"] != "openrattle/python-checks-v1" or not isinstance(plan["task"], str)
            or not isinstance(plan["paths"], list) or not all(isinstance(p, str) for p in plan["paths"])
            or not isinstance(plan["cases"], list) or not 1 <= len(plan["cases"]) <= 64):
        raise Refused("Expected a task, exact paths and 1–64 independent Python checks.")
    for case in plan["cases"]:
        if (not isinstance(case, dict) or case.keys() != {"module", "function", "args", "expected"}
                or not all(isinstance(case[k], str) and re.fullmatch(r"[A-Za-z][A-Za-z_0-9]*", case[k])
                           for k in ("module", "function")) or not isinstance(case["args"], list)
                or not check_value(case["args"]) or not check_value(case["expected"])):
            raise Refused("Invalid check. Use a top-level module, public function, positional arguments and expected value.")
    return plan


def position(work, checkpoint):
    """Reconcile only a prefix of the fixed write order, without performing an effect."""
    candidate = Candidate(work)
    if not candidate.saved or candidate.saved["checksum"] != checkpoint:
        raise Refused("Missing or changed private checkpoint. Inspect the files manually.")
    present = []
    changes = sorted(candidate.net(), key=lambda c: c.path)
    for index, change in enumerate(changes):
        file = work.load(change.path)
        if file == change.after and index == len(present):
            present.append(change)
        elif file != change.before:
            raise Refused("Project no longer matches a reviewed write sequence. Inspect the files manually.")
    state = "before" if not present else "after" if len(present) == len(changes) else "partial"
    return "observed-" + state, present


def updated(files, change):
    if change.after is None:
        del files[change.path]
    else:
        files[change.path] = change.after


def checks_current(work, path, target):
    return (digest(read_plan(work, path)) == target["checks"] and runner.recipe_id(probe=True) == target["recipe"]
            and runner.recipe_id() == target["local_recipe"])


def still_accepted(work, path, target):
    try:
        return (not work.journal.pending and not work.journal.failed and checks_current(work, path, target)
                and runner.snapshot_id(runner.sources(work)) == target["snapshot"])
    except (Refused, OSError):
        return False


def write_group(work, candidate, target, changes, path=None):
    """One approved operation; each file is replaced separately. Never retry on error."""
    files = runner.sources(work, allow_empty=True)
    if runner.snapshot_id(files) != target["base"]:
        raise Refused("Project changed before writing. Inspect /journal and /recover.")
    for change in changes:
        folders, name = writable(change.path)
        if (read_private(candidate.path) != candidate.saved or runner.sources(work, allow_empty=True) != files
                or (path is not None and not checks_current(work, path, target))):
            raise Refused("Inputs changed during the write. Inspect /journal and /recover.")
        with work.directory(folders) as parent:
            if snapshot(parent, name) != change.before:
                raise Refused("File changed during the write. Inspect /journal and /recover.")
            work._commit(parent, name, change)
            os.fsync(parent)
        updated(files, change)
    observed = runner.snapshot_id(runner.sources(work, allow_empty=True))
    if (observed != target["snapshot"] or read_private(candidate.path) != candidate.saved
            or (path is not None and not checks_current(work, path, target))):
        raise Refused("Final snapshot differs. Inspect /journal and /recover.")
    return {"snapshot": observed}


def review(work, path):
    candidate = Candidate(work)
    stage = candidate.request()
    if not stage or not candidate.saved or candidate.decision() != "CandidateReady" or not runner.test_tools_installed():
        raise Refused("Review requires a current CandidateReady checkpoint, its execution history and Bubblewrap.")
    plan = read_plan(work, path)
    changes = sorted(candidate.net(), key=lambda c: c.path)
    if not changes or sorted(plan["paths"]) != [c.path for c in changes] or digest(plan["task"]) != stage["objective"]:
        raise Refused("Checks must name the exact staged task and every changed path.")
    for change in changes:
        *folders, leaf = change.path.lower().split("/")
        if leaf.startswith("test") or leaf.endswith("_test.py") or leaf == "conftest.py" or {"test", "tests"}.intersection(folders):
            raise Refused("This review policy does not promote changes to test files.")
    files = runner.sources(candidate)
    cases = plan["cases"]
    if any(c["module"] + ".py" not in files for c in cases):
        raise Refused("Each checked module must be a visible top-level Python file.")
    inputs = [[c["module"], c["function"], c["args"]] for c in cases]
    expected = repr([c["expected"] for c in cases]) + "\n"
    target = {"base": candidate.initial, "snapshot": runner.snapshot_id(files), "checkpoint": candidate.saved["checksum"],
              "stage": digest(stage), "request": stage["id"], "checks": digest(plan), "local_recipe": runner.recipe_id(),
              "recipe": runner.recipe_id(probe=True), "cases": len(cases)}

    def current():
        return (candidate.decision() == "CandidateReady" and candidate.request() is stage
                and checks_current(work, path, target)
                and stage["end"]["observed"]["snapshot"] == target["snapshot"])

    journal = work.journal
    journal.begin("review-python", plan["task"])
    outcome, decision = "interrupted", ("Blocked", "incomplete review")
    try:
        journal.attempt("grade", None, target, "run")
        with journal.operation("grade", target) as ticket:
            work.tell(f"Independent checks · {len(cases)} cases · {target['checks']}\n"
                      f"Python snapshot {target['snapshot']}\nBubblewrap · read-only copy · inputs visible to project code. "
                      "Expected values stay on the host. No results go to the model.")
            if not journal.approve(ticket, "Run the private checks in Bubblewrap?"):
                raise Refused("Independent checks declined.")
            with tempfile.TemporaryDirectory() as tmp:
                runner.copy_sources(files, tmp)
                (Path(tmp) / ".inputs").write_text(json.dumps(inputs), encoding="ascii")
                if not current():
                    raise Refused("Candidate or checks changed before grading.")
                journal.start(ticket, target)
                try:
                    code, output = runner.sandbox(tmp, probe=True)
                except (Refused, OSError, KeyboardInterrupt):
                    journal.result(ticket, {"outcome": "no-report"})
                    raise
                passed = code == 0 and output == expected
                journal.result(ticket, {"code": code, "matched": passed})
        if not passed:
            outcome, decision = "failed", ("VerificationFailed", "independent checks failed")
        else:
            if not current():
                raise Refused("Candidate or checks changed during grading.")
            journal.attempt("promote", None, target, "run")
            with journal.operation("promote", target) as ticket:
                work.tell(f"Independent checks passed · {len(cases)} cases · {target['checks']}\n"
                          f"Task: {plan['task']}\n{candidate.summary()}\nWrites are sequential. Keep the checkpoint for rollback.")
                approved = journal.approve(ticket, "Apply this entire diff to the project and accept it?")
                if not work.policy.may_promote(candidate.decision() == "CandidateReady", passed, current(), approved):
                    raise Refused("Promotion declined." if not approved else "Candidate or checks changed during review.")
                journal.start(ticket, target)
                result = write_group(work, candidate, target, changes, path)
                journal.result(ticket, result)
            outcome, decision = "promoted", ("Accepted", f"reviewed {len(changes)} files · snapshot {target['snapshot']}")
    finally:
        journal.end(outcome, decision)
    return " · ".join(decision), (path, target) if outcome == "promoted" else None


def rollback(work):
    candidate = Candidate(work)
    journal = work.journal
    if not candidate.saved or journal.pending or journal.failed:
        raise Refused("Rollback requires a checkpoint with no unresolved operations.")
    checkpoint = candidate.saved["checksum"]
    latest = candidate.last_write()
    if not latest or latest["events"][-1] == "observed-before" or (latest["tool"] == "rollback" and "result" in latest):
        raise Refused("No retained promotion to roll back.")
    _, present = position(work, checkpoint)
    if not present:
        raise Refused("No promoted versions remain.")
    changes = [Change(c.path, c.after, c.before) for c in reversed(present)]
    files = runner.sources(work, allow_empty=True)
    before = runner.snapshot_id(files)
    for change in changes:
        if files.get(change.path) != change.before:
            raise Refused("Changed file. Rollback refused.")
        updated(files, change)
    target = {"checkpoint": checkpoint, "base": before, "snapshot": runner.snapshot_id(files)}
    with journal.operation("rollback", target) as ticket:
        work.tell("\n".join(c.preview() for c in changes))
        approved = journal.approve(ticket, "Apply this rollback to the project?")
        current = position(work, checkpoint)[1] == present and runner.snapshot_id(runner.sources(work, allow_empty=True)) == before
        if not work.policy.may_apply(approved, current):
            raise Refused("Rollback declined or project changed.")
        journal.start(ticket, target)
        journal.result(ticket, write_group(work, candidate, target, changes))
    return "Rolled back the reviewed files. Private candidate retained."
