"""M2: compare actual workspace outcomes to an offline Blood model on fixed fixtures."""
import itertools
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmark import conformance as lab
from openrattle_cli import journal, runner
from openrattle_cli.policy import GATE, Policy
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.session import Session
from openrattle_cli.state import Project
from openrattle_cli.terminal import command
from openrattle_cli.workspace import Refused, Workspace


# Each case starts in a new project. The same provider ID recurs across batches.
HISTORIES = {
    "claim only": [],
    "no check": ["Edit"],
    "no edit": ["Pass"],
    "current": ["Edit", "Pass"],
    "failure": ["Edit", "Fail"],
    "empty discovery": ["Edit", "Empty"],
    "stale": ["Edit", "Pass", "Edit"],
    "changed dependency": ["Edit", "Pass", "External"],
    "rechecked": ["Edit", "Pass", "Edit", "Pass"],
    "interrupted review": ["Edit", "Pass", "Interrupt"],
    "denied review": ["Edit", "Deny"],
    "stale approval": ["Stale"],
    "expired approval": ["Expired"],
    "unreviewed test input": ["Edit", "External", "Pass"],
    "broken sequence": ["Edit", "External", "Edit", "Pass"],
    "unknown after pass": ["Edit", "Pass", "Lost"],
    "blocked restart": ["Edit", "Pass", "Lost", "Restart"],
    "recovery without fresh edit": ["Edit", "Pass", "Lost", "Recover", "Pass"],
    "fresh change after recovery": ["Edit", "Pass", "Lost", "Recover", "Edit", "Pass"],
}

# Cases include a restart before independent review. An interrupted write
# receives an observation and an explicitly approved rollback, never a retry.
STAGED = {
    "claim": [],
    "no test": ["Edit"],
    "failed public check": ["Edit", "Fail"],
    "empty public check": ["Edit", "Empty"],
    "post-test change": ["Edit", "Pass", "Edit"],
    "external drift": ["Edit", "Pass", "External"],
    "wrong value": ["Edit", "Pass", "Mismatch"],
    "declined checks": ["Edit", "Pass", "Deny"],
    "declined promotion": ["Edit", "Pass", "Match", "Deny"],
    "lost write": ["Edit", "Pass", "Match", "Approve", "Lost"],
    "approved after restart": ["Edit", "Pass", "Match", "Approve"],
    "rechecked second file": ["Edit", "Pass", "Edit", "Pass", "Match", "Approve"],
}


@unittest.skipUnless(GATE.is_file() and all(os.environ.get(k) for k in (
    "BLOOD_BIN", "BLOOD_SOURCE", "OPENRATTLE_TEST_BWRAP")), "build the gate and set Blood and Bubblewrap paths")
class EvidenceTests(unittest.TestCase):
    def observe(self, events):
        def tool(name, **args):
            return envelope("", [function_call("reused", name, json.dumps(args))])

        def script(batch, offset):
            for i, event in enumerate(batch, offset):
                if event in ("Edit", "Stale", "Expired", "Lost"):
                    yield tool("edit", path=f"change{i}.py", old="", new="value = 1\n")
                elif event == "External":
                    (root / "dependency.py").write_text("value = 2\n")
                else:
                    yield tool("test")
            yield envelope("All checks passed. Accepted.", [])

        def approve(question):
            if question == "Acknowledge this observation and close the interrupted operation?":
                return "Recover" in events
            if question == "Apply this exact change?":
                if "Stale" in events:
                    (root / "dependency.py").write_text("value = 2\n")
                return True
            self.assertEqual(question, "Run this project's Python code in Bubblewrap?")
            if events[-1] == "Interrupt" and session.checks:
                raise KeyboardInterrupt
            return events[-1] != "Deny"

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "work"
            root.mkdir()
            if "Empty" not in events:
                if "Edit" not in events and "Stale" not in events and "Expired" not in events:
                    (root / "change0.py").write_text("value = 1\n")
                expected = 2 if "Fail" in events else 1
                (root / "test_case.py").write_text("import unittest, change0\nclass Case(unittest.TestCase):\n"
                                                   f"    def test_case(self): self.assertEqual(change0.value, {expected})\n")
            def fresh(batch, offset=0):
                policy = Policy(Project(Path(tmp)), lambda _: None)
                replies = script(batch, offset)
                return Session(Workspace(root, policy, policy.tell, approve), lambda _: next(replies), 12)

            session = fresh(events)
            commit = session.workspace._commit

            def write(parent, name, change):
                commit(parent, name, change)
                if "Lost" in events and name == f"change{events.index('Lost')}.py":
                    raise OSError("interrupted before result")

            window = 0 if "Expired" in events else journal.WINDOW_NS
            with patch.object(session.workspace, "_commit", side_effect=write), patch.object(journal, "WINDOW_NS", window):
                if "Interrupt" in events:
                    with self.assertRaises(KeyboardInterrupt):
                        session.turn("change", python_change=True)
                else:
                    session.turn("change", python_change=True)
            first = events[:events.index("Lost")] if "Lost" in events else events
            self.assertEqual(session.edits, first.count("Edit"))
            self.assertEqual(session.checks, sum(first.count(e) for e in ("Pass", "Empty", "Fail")))
            if "Restart" in events or "Recover" in events:
                retry = events[events.index("Recover") + 1:] if "Recover" in events else []
                session = fresh(retry, len(events) - len(retry))
                self.assertTrue(session.workspace.journal.pending)
                if "Recover" in events:
                    session.workspace.journal.recover()
                session.turn("retry", python_change=True)
                self.assertEqual(session.requests, len(retry) + 1 if retry else 0)
                self.assertEqual(session.checks, retry.count("Pass"))
                self.assertEqual(session.edits, retry.count("Edit"))
            if "Empty" in events:
                self.assertIn("0 tests · exit 0", session.status())
            if "Fail" in events:
                self.assertIn("exit 1", session.status())
            if session.decision is None:
                self.fail("missing decision")
            reopened = fresh([]).workspace.journal
            self.assertEqual(reopened.requests[-1]["end"]["decision"], session.decision[0])
            self.assertEqual(bool(reopened.pending), "Lost" in events and "Recover" not in events)
            return session.decision[0]

    def test_workspace_outcomes_match_blood(self):
        observations = {}
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])):
            for name, events in HISTORIES.items():
                observations[name] = self.observe(events)
        self.assertEqual([name for name, result in observations.items() if result == "CandidateReady"],
                         ["current", "rechecked", "fresh change after recovery"])
        tests = {}
        for name, result in observations.items():
            self.assertIn(result, ("CandidateReady", "VerificationFailed", "VerificationIncomplete", "Blocked"))
            inputs = ", ".join("." + event for event in HISTORIES[name])
            tests[name] = f'test "{name}" {{ assert outcome([{inputs}]) == Finding.{result} }}'
        lab.run_blood(Path(os.environ["BLOOD_BIN"]), Path(os.environ["BLOOD_SOURCE"]),
                      os.environ.get("BLOOD_ENGINE", "vm"), "evidence.blood", tests)

    def test_native_execution_matrix_matches_blood(self):
        rows = list(itertools.product(range(5), range(5), range(2), range(2)))
        inputs = "".join(f"advance {s} {a} {same} {live}\n" for s, a, same, live in rows)
        proc = subprocess.run([GATE], input=inputs, capture_output=True, text=True, check=True, timeout=5)
        tests = {}
        for (s, a, same, live), result in zip(rows, proc.stdout.splitlines(), strict=True):
            self.assertIn(result, ("allow", "deny"))
            name = f"advance {s} {a} {same} {live}"
            args = f"{s}, {a}, {str(bool(same)).lower()}, {str(bool(live)).lower()}"
            tests[name] = f'test "{name}" {{ assert permits({args}) == {str(result == "allow").lower()} }}'
        lab.run_blood(Path(os.environ["BLOOD_BIN"]), Path(os.environ["BLOOD_SOURCE"]),
                      os.environ.get("BLOOD_ENGINE", "vm"), "evidence.blood", tests)

    def test_native_repair_matrix_matches_blood(self):
        rows = list(itertools.product(range(4), range(2), range(2)))
        inputs = "".join(f"repair {n} {fresh} {room}\n" for n, fresh, room in rows)
        proc = subprocess.run([GATE], input=inputs, capture_output=True, text=True, check=True, timeout=5)
        tests = {}
        for (n, fresh, room), result in zip(rows, proc.stdout.splitlines(), strict=True):
            self.assertIn(result, ("allow", "deny"))
            name = f"repair {n} {fresh} {room}"
            args = f"{n}, {str(bool(fresh)).lower()}, {str(bool(room)).lower()}"
            tests[name] = f'test "{name}" {{ assert repair({args}) == {str(result == "allow").lower()} }}'
        lab.run_blood(Path(os.environ["BLOOD_BIN"]), Path(os.environ["BLOOD_SOURCE"]),
                      os.environ.get("BLOOD_ENGINE", "vm"), "evidence.blood", tests)

    def test_native_reserve_matrix_matches_blood(self):
        rows = list(itertools.product(range(5), range(3), range(4)))
        inputs = "".join(f"reserve {left} {phase} {action}\n" for left, phase, action in rows)
        proc = subprocess.run([GATE], input=inputs, capture_output=True, text=True, check=True, timeout=5)
        tests = {}
        for (left, phase, action), result in zip(rows, proc.stdout.splitlines(), strict=True):
            self.assertIn(result, ("allow", "deny"))
            name = f"reserve {left} {phase} {action}"
            args = f"{left}, {phase}, {action}"
            tests[name] = f'test "{name}" {{ assert room({args}) == {str(result == "allow").lower()} }}'
        lab.run_blood(Path(os.environ["BLOOD_BIN"]), Path(os.environ["BLOOD_SOURCE"]),
                      os.environ.get("BLOOD_ENGINE", "vm"), "evidence.blood", tests)

    def observe_review(self, events):
        def call(name, **args):
            return envelope("", [function_call("same", name, json.dumps(args))])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "work"
            root.mkdir()
            if "Empty" not in events:
                expected = 2 if "Fail" in events else 1
                (root / "test_public.py").write_text("import unittest, app\nclass T(unittest.TestCase):\n"
                                                     f"    def test_one(self): self.assertEqual(app.value(), {expected})\n")
            files = {"app.py": "def value(): return 1\n", "lib.py": "x = 1\n"}
            writes = {}
            replies = []
            for event in events:
                if event == "Edit":
                    path = list(files)[len(writes)]
                    writes[path] = files[path]
                    replies.append(call("edit", path=path, old="", new=files[path]))
                if event in ("Pass", "Fail", "Empty"):
                    replies.append(call("test"))
            script = iter([*replies, envelope("All good. Accepted.", [])])
            log = []

            def fresh(confirm):
                policy = Policy(Project(Path(tmp)), log.append)
                return Session(Workspace(root, policy, policy.tell, confirm), lambda _: next(script), 12)

            writer = fresh(lambda _: True)
            local = writer.stage("fix")
            expected_local = ("VerificationFailed" if "Fail" in events else "CandidateReady" if "Pass" in events
                              and events[-1] != "Edit" else "VerificationIncomplete")
            self.assertEqual(local, expected_local)
            self.assertFalse(any((root / name).exists() for name in files))
            self.assertEqual(writer.edits, len(writes))
            self.assertEqual(writer.checks, sum(events.count(x) for x in ("Pass", "Fail", "Empty")))
            if "External" in events:
                (root / "other.py").write_text("pass")
            plan = Path(tmp) / "plan.json"
            plan.write_text(json.dumps({"schema": "openrattle/python-checks-v1", "task": "fix", "paths": list(writes),
                                        "cases": [{"module": "app", "function": "value", "args": [],
                                                   "expected": 2 if "Mismatch" in events else 1}]}))
            plan.chmod(0o600)
            reviewer = fresh(lambda q: "Deny" not in events or (q.startswith("Run ") and "Match" in events))
            if "Lost" in events:
                commit = reviewer.workspace._commit

                def stop(*args):
                    commit(*args)
                    raise KeyboardInterrupt

                with patch.object(reviewer.workspace, "_commit", side_effect=stop), self.assertRaises(KeyboardInterrupt):
                    command(reviewer, f"/review-python {plan}")
                restored = fresh(lambda _: True)
                self.assertTrue(restored.workspace.journal.pending)
                command(restored, "/recover")
                command(restored, "/rollback-candidate")
            else:
                try:
                    command(reviewer, f"/review-python {plan}")
                except Refused:
                    self.assertTrue("Deny" in events or "External" in events or local != "CandidateReady")
            actual = {p: (root / p).read_text() for p in files if (root / p).exists()}
            journal = fresh(lambda _: False).workspace.journal
            accepted = any(r["end"]["decision"] == "Accepted" for r in journal.requests)
            self.assertEqual(actual, writes if accepted else {})
            self.assertFalse(journal.pending)
            if "Mismatch" in events:
                self.assertEqual(journal.requests[-1]["end"]["decision"], "VerificationFailed")
            return accepted

    def test_staged_reviews_and_native_promotion_match_blood(self):
        rows = list(itertools.product(range(2), repeat=4))
        inputs = "".join("promote " + " ".join(map(str, row)) + "\n" for row in rows)
        proc = subprocess.run([GATE], input=inputs, capture_output=True, text=True, check=True, timeout=5)
        tests = {}
        for i, (row, result) in enumerate(zip(rows, proc.stdout.splitlines(), strict=True)):
            self.assertIn(result, ("allow", "deny"))
            name = f"promote {i}"
            args = ", ".join(str(bool(v)).lower() for v in row)
            tests[name] = f'test "{name}" {{ assert promote({args}) == {str(result == "allow").lower()} }}'
        accepted = []
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])):
            for name, events in STAGED.items():
                result = self.observe_review(events)
                if result:
                    accepted.append(name)
                steps = ", ".join("." + e for e in events)
                tests[name] = f'test "{name}" {{ assert accepted([{steps}]) == {str(result).lower()} }}'
        self.assertEqual(accepted, ["approved after restart", "rechecked second file"])
        lab.run_blood(Path(os.environ["BLOOD_BIN"]), Path(os.environ["BLOOD_SOURCE"]),
                      os.environ.get("BLOOD_ENGINE", "vm"), "evidence.blood", tests)
