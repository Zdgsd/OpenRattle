"""M5 starts with independent, explicitly approved verification in disposable projects."""
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from openrattle_cli import runner
from openrattle_cli.policy import GATE, Policy
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.session import Session
from openrattle_cli.state import Project
from openrattle_cli.workspace import Workspace


class IndependentChecks(unittest.TestCase):
    @unittest.skipUnless(GATE.is_file() and os.getenv("OPENRATTLE_TEST_BWRAP"), "build gate and set trusted Bubblewrap")
    def test_isolated_jobs_finish_in_reverse_order_without_swapping_evidence(self):
        from openrattle_cli.parallel import ordered

        for first in (0, 1):
            barrier = threading.Barrier(2, timeout=10)
            done = threading.Event()
            finished = []

            def check(key, expected):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp) / "project"
                    root.mkdir()
                    (root / "app.py").write_text(f"value = {expected}\n")
                    (root / "test_app.py").write_text("import app, unittest\nclass Test(unittest.TestCase):\n"
                                                      "    def test_one(self): self.assertEqual(app.value, 1)\n")
                    policy = Policy(Project(Path(tmp)), lambda _: None)

                    def approve(question):
                        self.assertEqual(question, "Run this project's Python code in Bubblewrap?")
                        barrier.wait()
                        return True

                    work = Workspace(root, policy, policy.tell, approve)
                    replies = iter([envelope("", [function_call("same", "test", "{}")]), envelope("report", [])])
                    s = Session(work, lambda _: next(replies), 2)
                    self.assertEqual(s.turn("test"), "answered")
                    call = work.journal.requests[-1]["calls"][0]
                    self.assertEqual(call["target"]["snapshot"], runner.snapshot_id(runner.sources(work)))
                    self.assertEqual(call["events"][-1], "completed")
                    if key != first:
                        self.assertTrue(done.wait(10))
                    finished.append(key)
                    done.set()
                    return key, call["result"]["code"]

            with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])):
                self.assertEqual(ordered([(0, 1), (1, 0)], check, timeout=30), [0, 1])
            self.assertEqual(finished, [first, 1 - first])

    def test_unknown_identity_duplicate_timeout_and_interruption_never_release_partial_results(self):
        from openrattle_cli.parallel import ordered

        with self.assertRaises(ValueError):
            ordered([(1, "a"), (1, "b")], lambda *_: self.fail("duplicate reached worker"))
        with self.assertRaisesRegex(RuntimeError, "identity"):
            ordered([(1, "a"), (2, "b")], lambda _, value: (2, value))
        finished = threading.Event()

        def job(key, item):
            if key == 1:
                raise KeyboardInterrupt
            finished.set()
            return key, item

        with self.assertRaises(KeyboardInterrupt):
            ordered([(0, "a"), (1, "b")], job)
        self.assertTrue(finished.is_set())
        with self.assertRaises(TimeoutError):
            ordered([(0, "a"), (1, "b")], lambda k, _: (k, threading.Event().wait(0.05)), timeout=0)
