"""M4.2: pinned modules, no solution transfer and comparable requests."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmark import retrieval_eval as lab
from openrattle_cli import runner
from openrattle_cli.policy import GATE
from openrattle_cli.provider import TOOLS


@unittest.skipUnless(GATE.is_file() and os.environ.get("OPENRATTLE_TEST_BWRAP"), "build gate and set trusted Bubblewrap")
class ContextTests(unittest.TestCase):
    def setUp(self):
        binary = patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"]))
        binary.start()
        self.addCleanup(binary.stop)

    def test_protocol_is_separate_and_qualifies_all_pinned_mutations(self):
        order = lab.schedule(context_study="cold")
        self.assertEqual(len(order), 12)
        self.assertEqual(order, lab.schedule(context_study="returning"))
        self.assertFalse({r[0] for r in order} & {r[0] for r in lab.schedule() + lab.schedule(True)})
        with self.assertRaises(ValueError):
            lab.protocol(True, context_study="cold")
        with self.assertRaises(ValueError):
            lab.protocol(context_study="other")
        with patch.object(lab.context, "PACKAGES", Path("absent")):
            with self.assertRaises(FileNotFoundError):
                lab.protocol(context_study="cold")
        for task in lab.context.TASKS:
            lab.qualify(task)
            self.assertFalse(lab.in_scope(task, lab.fixture(task)[task.path] + "other = 0\n"))

    def test_matching_inputs_until_edit_and_no_private_example_in_context(self):
        task = lab.context.TASKS[2]
        for state in ("cold", "returning"):
            seen = {}
            for arm in ("stock", "compact"):
                seen[arm] = []
                script = lab.scripted(task, "stock")

                def reply(messages, seed, *, tools):
                    self.assertEqual(tools, TOOLS)
                    self.assertEqual(lab.context.NOTE in messages[0]["content"], state == "returning")
                    self.assertNotIn("private-sentinel", str(messages))
                    seen[arm].append(json.dumps(messages))
                    return script(messages, seed, tools=tools)

                row = lab.attempt(task, arm, 1, reply, context_study=state)
                self.assertTrue(row["passed"] and row["accepted"])
                self.assertEqual(row["compacted"], int(arm == "compact"))
            self.assertEqual(seen["compact"][:3], seen["stock"][:3])
            self.assertLess(len(seen["compact"][-1]), len(seen["stock"][-1]))

    def test_context_regrade_rejects_mixed_strata_and_invented_savings(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(lab.context, "TASKS", lab.context.TASKS[:1]):
            out = Path(tmp) / "study"
            result = lab.run(out, context_study="cold")
            self.assertEqual(result, lab.regrade(out, context_study="cold"))
            self.assertEqual(result["edit"]["compact"]["compacted"], 2)
            self.assertIsNone(result["edit"]["compact_vs_stock_95"]["savings_pct"])
            with self.assertRaises(ValueError):
                lab.regrade(out, context_study="returning")
            path, summary = out / "records.jsonl", out / "summary.json"
            lines = path.read_text().splitlines()
            lines[0] = json.dumps(json.loads(lines[0]) | {"compacted": 100})
            path.write_text("\n".join(lines) + "\n")
            summary.write_text(json.dumps(json.loads(summary.read_bytes()) | {"records": lab.m0.digest(path.read_bytes())}))
            with self.assertRaisesRegex(ValueError, "compact"):
                lab.regrade(out, context_study="cold")
