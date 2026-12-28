"""M4.3 requires both files, reads, scopes, checks and the combined review."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmark import retrieval_eval as lab
from openrattle_cli import runner
from openrattle_cli.policy import GATE


@unittest.skipUnless(GATE.is_file() and os.environ.get("OPENRATTLE_TEST_BWRAP"), "build gate and set trusted Bubblewrap")
class PlannedTests(unittest.TestCase):
    def setUp(self):
        binary = patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"]))
        binary.start()
        self.addCleanup(binary.stop)

    def test_qualified_two_faults_and_plan(self):
        protocol = lab.protocol(context_study="plan-cold")
        self.assertEqual(len(protocol["order"]), 12)
        self.assertIn("benchmark/planned_tasks.py", protocol["inputs"])
        for task in lab.planned.TASKS:
            lab.planned.qualify(task)
            seen = []
            script = lab.planned.scripted(task)

            def generate(messages, seed, *, tools):
                seen.append(str(messages))
                return script(messages, seed, tools=tools)

            row = lab.attempt(task, "compact", 1, generate, context_study="plan-returning")
            self.assertIn(lab.context.NOTE, seen[0])
            self.assertIn('"core.py", "label.py"', seen[0])
            self.assertTrue(row["passed"] and row["accepted"])
            self.assertEqual((row["edits"], row["attempts"]), (2, 5))
            with self.assertRaises(ValueError):
                lab.grade(task, row | {"actions": row["actions"][1:]})
            with self.assertRaises(ValueError):
                lab.grade(task, row | {"label_patch": [0, 0, ""]})

    def test_good_core_alone_cannot_pass(self):
        task = lab.planned.TASKS[0]
        row = lab.attempt(task, "stock", 2, lab.scripted(task, "stock"), context_study="plan-cold")
        self.assertTrue(row["miss"])
        self.assertFalse(row["passed"] or row["accepted"])
        self.assertEqual(row["audit"], ["mismatch", "pass"])

    def test_regrade_separate_from_one_file_context(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(lab.planned, "TASKS", lab.planned.TASKS[:1]):
            out = Path(tmp) / "pairs"
            result = lab.run(out, context_study="plan-cold")
            self.assertEqual(lab.regrade(out, context_study="plan-cold"), result)
            self.assertEqual(result["edit"]["stock"]["passed"], 2)
            with self.assertRaises(ValueError):
                lab.regrade(out, context_study="cold")
