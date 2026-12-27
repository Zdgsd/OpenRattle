"""M2: compare actual workspace outcomes to an offline Blood model on fixed fixtures."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmark import conformance as lab
from openrattle_cli import runner
from openrattle_cli.policy import GATE, Policy
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.session import Session
from openrattle_cli.state import Project
from openrattle_cli.workspace import Workspace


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
}


@unittest.skipUnless(GATE.is_file() and all(os.environ.get(k) for k in (
    "BLOOD_BIN", "BLOOD_SOURCE", "OPENRATTLE_TEST_BWRAP")), "build the gate and set Blood and Bubblewrap paths")
class EvidenceTests(unittest.TestCase):
    def observe(self, events):
        def tool(name, **args):
            return envelope("", [function_call("reused", name, json.dumps(args))])

        def script():
            for i, event in enumerate(events):
                if event == "Edit":
                    yield tool("edit", path=f"change{i}.py", old="", new="value = 1\n")
                elif event == "External":
                    (root / "dependency.py").write_text("value = 2\n")
                else:
                    yield tool("test")
            yield envelope("All checks passed. Accepted.", [])

        def approve(question):
            if question == "Apply this exact change?":
                return True
            self.assertEqual(question, "Run this project's Python code in Bubblewrap?")
            if events[-1] == "Interrupt" and session.checks:
                raise KeyboardInterrupt
            return events[-1] != "Deny"

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "work"
            root.mkdir()
            if "Empty" not in events:
                if "Edit" not in events:
                    (root / "change0.py").write_text("value = 1\n")
                expected = 2 if "Fail" in events else 1
                (root / "test_case.py").write_text("import unittest, change0\nclass Case(unittest.TestCase):\n"
                                                   f"    def test_case(self): self.assertEqual(change0.value, {expected})\n")
            policy = Policy(Project(Path(tmp)), lambda _: None)
            replies = script()
            session = Session(Workspace(root, policy, policy.tell, approve), lambda _: next(replies), 12)
            if "Interrupt" in events:
                with self.assertRaises(KeyboardInterrupt):
                    session.turn("change", python_change=True)
            else:
                session.turn("change", python_change=True)
            self.assertEqual(session.edits, events.count("Edit"))
            self.assertEqual(session.checks, sum(events.count(e) for e in ("Pass", "Empty", "Fail")))
            if "Empty" in events:
                self.assertIn("0 tests · exit 0", session.status())
            if "Fail" in events:
                self.assertIn("exit 1", session.status())
            if session.decision is None:
                self.fail("missing decision")
            return session.decision[0]

    def test_workspace_outcomes_match_blood(self):
        observations = {}
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])):
            for name, events in HISTORIES.items():
                observations[name] = self.observe(events)
        self.assertEqual([name for name, result in observations.items() if result == "CandidateReady"],
                         ["current", "rechecked"])
        tests = {}
        for name, result in observations.items():
            self.assertIn(result, ("CandidateReady", "VerificationFailed", "VerificationIncomplete", "Blocked"))
            inputs = ", ".join("." + event for event in HISTORIES[name])
            tests[name] = f'test "{name}" {{ assert outcome([{inputs}]) == Finding.{result} }}'
        lab.run_blood(Path(os.environ["BLOOD_BIN"]), Path(os.environ["BLOOD_SOURCE"]),
                      os.environ.get("BLOOD_ENGINE", "vm"), "evidence.blood", tests)
