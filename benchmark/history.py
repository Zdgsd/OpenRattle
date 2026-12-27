"""M5: record and replay bounded fixture histories, without workspace paths or provider data."""
import itertools
import json
import subprocess
import tempfile
import threading
from collections import Counter
from functools import cache
from pathlib import Path
from unittest.mock import patch

from benchmark.replay import natural, require, unique_fields
from openrattle_cli.policy import GATE, Policy
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.session import Session
from openrattle_cli.state import Project
from openrattle_cli.workspace import Workspace

SCHEMA = "openrattle/history-v1"
# Execution, client, resource, invocation, return (null for lost), operation, observed or proposed version.
CONTROLS = {
    "overlap": [[1, 0, 0, 0, 3, "write", 1], [2, 1, 0, 1, 2, "read", 0]],
    "cancelled": [[1, 0, 0, 0, 1, "cancel", 1], [2, 1, 0, 2, 3, "read", 0]],
    "stale": [[1, 0, 0, 0, 1, "write", 1], [2, 1, 0, 2, 3, "read", 0]],
    "same client": [[1, 0, 0, 0, 3, "write", 1], [2, 0, 0, 1, 2, "read", 0]],
    "duplicate effect": [[1, 0, 0, 0, 1, "write", 1], [2, 1, 0, 2, 3, "write", 1]],
    "wrong resource": [[1, 0, 0, 0, 1, "write", 1], [2, 1, 1, 2, 3, "read", 1]],
    "future": [[1, 0, 0, 0, 1, "read", 1], [2, 1, 0, 2, None, "write", 1]],
}
EXPECTED = {"ordered": "consistent", "reverse": "consistent", "lost before": "inconclusive", "lost after": "inconclusive",
            **{name: "consistent" if name in ("overlap", "cancelled") else "violated" for name in CONTROLS}}


def check(rows):
    """Find a legal order of at most eight two-version operations; never credit a missing return."""
    require(isinstance(rows, list) and 1 <= len(rows) <= 8, "expected 1–8 calls")
    ids = set()
    for row in rows:
        require(isinstance(row, list) and len(row) == 7, "invalid history entry")
        key, client, resource, start, end, op, value = row
        require(all(natural(n) and n < 65536 for n in (key, client, resource, start, value))
                and key and key not in ids and value <= 1 and resource <= 7 and op in ("read", "write", "cancel")
                and ((end is None and op == "write") or (natural(end) and start <= end < 65536)), "invalid call")
        ids.add(key)
    predecessors = []
    for i, (_, client, _, start, *_) in enumerate(rows):
        predecessors.append({j for j, r in enumerate(rows) if (r[4] is not None and r[4] < start)
                             or (r[1] == client and (r[3], j) < (start, i))})

    @cache
    def possible(pending, state):
        if not pending:
            return True
        for i in pending:
            if predecessors[i] & pending:
                continue
            rest = pending - {i}
            _, _, resource, _, end, op, value = rows[i]
            if end is None and possible(rest, state):
                return True
            bit = 1 << resource
            current = int(bool(state & bit))
            if (op == "read" and current != value) or (op == "write" and current == value):
                continue
            if possible(rest, state ^ bit if op == "write" else state):
                return True
        return False

    if not possible(frozenset(range(len(rows))), 0):
        return "violated"
    return "inconclusive" if any(r[4] is None for r in rows) else "consistent"


def observe(scenario):
    """Control the two worker completion orders with events. All data are disposable."""
    rows, tick = [], itertools.count()
    opened, returned = threading.Event(), threading.Event()
    barrier = threading.Barrier(2, timeout=3)
    paths = ("a.txt", "b.txt")
    read = [function_call(name, "read", json.dumps({"path": name})) for name in paths]
    edit = function_call("a.txt", "edit", '{"path":"a.txt","old":"0","new":"1"}')
    replies = iter([envelope("", read[:1]), envelope("", [edit]), envelope("", read), envelope("done", [])])
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "project"
        root.mkdir()
        for path in paths:
            (root / path).write_text("0")

        def fresh():
            policy = Policy(Project(Path(tmp)), lambda _: None)
            work = Workspace(root, policy, policy.tell, lambda _: True)
            return Session(work, lambda _: next(replies), 6, parallel_reads=True)

        original_load, original_commit = Workspace.load, Workspace._commit

        def commit(work, parent, name, change):
            require(not rows and name == paths[0], "unexpected extra effect")
            rows.append([1, 0, 0, next(tick), None, "write", int(change.after.text)])
            if scenario == "lost before":
                raise KeyboardInterrupt
            original_commit(work, parent, name, change)
            if scenario == "lost after":
                raise KeyboardInterrupt
            rows[0][4] = next(tick)

        def load(work, path):
            if threading.current_thread() is threading.main_thread():
                return original_load(work, path)
            resource = paths.index(path)
            if resource:
                require(opened.wait(3), "missing first read")
            row = [resource + 2, resource + 1, resource, next(tick), None, "read", 0]
            rows.append(row)
            opened.set()
            barrier.wait()
            file = original_load(work, path)
            if file is None:
                raise ValueError("missing fixture file")
            if resource != int(scenario == "reverse"):
                require(returned.wait(3), "missing worker result")
            row[4], row[6] = next(tick), int(file.text)
            returned.set()
            return file

        with patch.object(Workspace, "_commit", commit), patch.object(Workspace, "load", load):
            session = fresh()
            if scenario.startswith("lost"):
                try:
                    session.turn("edit")
                except KeyboardInterrupt:
                    session = fresh()
                else:
                    raise ValueError("expected interrupted write")
                journal = session.workspace.journal
                require(journal.pending and session.turn("retry") == "paused", "unresolved operation escaped")
                journal.recover()
                finding = "observed-before" if scenario == "lost before" else "observed-after"
                require(not journal.pending and not fresh().workspace.journal.pending
                        and journal.requests[-1]["calls"][-1]["events"][-1] == finding, "wrong recovery observation")
            require(session.turn("inspect") == "answered", "request did not finish")
            expected = ["0" if scenario == "lost before" else "1", "0"]
            require([m["content"] for m in session.history[-3:-1]] == expected
                    and [(root / path).read_text() for path in paths] == expected, "wrong result order or repeated effect")
            require(len(rows) == 3, "missing observed calls")
    return rows


def record():
    cases = {name: observe(name) for name in EXPECTED if name not in CONTROLS}
    return {"schema": SCHEMA, "cases": cases | CONTROLS}


def saved_suite():
    path = Path(__file__).with_name("conformance") / "histories.json"
    return json.loads(path.read_bytes(), object_pairs_hook=unique_fields)


def replay(data):
    require(isinstance(data, dict) and data.keys() == {"schema", "cases"} and data["schema"] == SCHEMA
            and isinstance(data["cases"], dict) and data["cases"].keys() == EXPECTED.keys(),
            "wrong history suite")
    results = {name: check(rows) for name, rows in data["cases"].items()}
    require(results == EXPECTED, "unexpected history outcome")
    return dict(Counter(results.values()))


def blood_tests(data):
    replay(data)
    tests = {"progress": "", "bound": ""}  # Fixed tests in history.blood.
    for name, rows in data["cases"].items():
        calls = []
        for _, client, resource, start, end, op, value in rows:
            action = f"Op.{op.title()}({value})" if op != "cancel" else "Op.Cancel"
            method = f"completed<Op>({client}, {start}, {end}" if end is not None else f"indeterminate<Op>({client}, {start}"
            calls.append(f"verify.Call.{method}, {resource}, {action})")
        impossible = str(EXPECTED[name] == "violated").lower()
        tests[name] = f'test "{name}" {{ history([{", ".join(calls)}], {impossible}) }}'
    rows = [(op, a, b, c) for op, limit in (("group", 6), ("publish", 2))
            for a, b, c in itertools.product(range(limit), range(2), range(2))]
    lines = [f"{op} {a} {b} {c}" for op, a, b, c in rows]
    verdicts = subprocess.check_output([GATE], input="\n".join(lines) + "\n", text=True, timeout=5, env={}, cwd="/").splitlines()
    for line, verdict in zip(lines, verdicts, strict=True):
        require(verdict in ("allow", "deny"), "invalid native result")
        op, a, b, c = line.split()
        tests[line] = f'test "{line}" {{ assert {op}({a}, {b}, {c}) == {str(verdict == "allow").lower()} }}'
    return tests


if __name__ == "__main__":
    saved = record()
    replay(saved)
    print(json.dumps(saved, separators=(",", ":")))
