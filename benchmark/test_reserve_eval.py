"""M4.1 controls use disposable copies and no inference."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmark import retrieval_eval as lab
from openrattle_cli import runner
from openrattle_cli.policy import GATE
from openrattle_cli.provider import envelope, function_call


@unittest.skipUnless(GATE.is_file() and os.environ.get("OPENRATTLE_TEST_BWRAP"), "build gate and set trusted Bubblewrap")
class ReserveStudyTests(unittest.TestCase):
    def setUp(self):
        binary = patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"]))
        binary.start()
        self.addCleanup(binary.stop)

    def test_distinct_tasks_and_fixed_paired_order(self):
        plan = lab.protocol(reserve_study=True)
        self.assertEqual(plan["schema"], "openrattle/reservation-v1")
        self.assertEqual((plan["budget"], len(plan["order"])), (12, 12))
        self.assertEqual(plan["order"], lab.schedule(reserve_study=True))
        self.assertEqual(sorted(plan["order"]), sorted([name, rep, arm]
                         for name in ("visible", "is_digest", "clean_count") for rep in (1, 2) for arm in ("stock", "reserved")))
        self.assertFalse({r[0] for r in plan["order"]} & {r[0] for r in lab.schedule()})
        self.assertEqual(len(lab.schedule()), 36)
        self.assertIn("benchmark/RESERVATION.md", plan["inputs"])
        self.assertIn("benchmark/reserve_tasks.py", plan["inputs"])

    def test_same_schemas_and_no_private_values_with_distinct_late_behavior(self):
        task = lab.RESERVE_TASKS[0]
        seen = {}
        for arm in ("stock", "reserved"):
            seen[arm] = []
            steps = iter(["search", "list"] * 4 + ["read", "answer"])

            def reply(messages, seed, *, tools):
                seen[arm].append(json.dumps([messages, seed, tools]))
                self.assertEqual(tools, lab.tool_schemas(True, "python"))
                step = next(steps)
                if step == "answer":
                    return envelope("incomplete", [])
                args = {"path": task.path, "limit": 1} if step == "read" else {"path": "."}
                if step == "search":
                    args.update(text=task.name, mode="definition")
                return envelope("", [function_call(step, step, json.dumps(args))])

            row = lab.attempt(task, arm, 1, reply, reserve_study=True)
            self.assertFalse(row["passed"] or row["accepted"])
            self.assertEqual(row["hints"], [4] if arm == "reserved" else [])
            self.assertEqual(row["reservation_stop"], arm == "reserved")
            self.assertEqual(row["outcome"], "paused" if arm == "reserved" else "answered")
            self.assertNotIn("private-sentinel", str(seen[arm]))
        self.assertEqual(seen["stock"][:8], seen["reserved"][:8])
        self.assertNotEqual(seen["stock"][8], seen["reserved"][8])

    def test_regrade_checks_series_schedule_and_guidance(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(lab, "RESERVE_TASKS", lab.RESERVE_TASKS[:1]):
            out = Path(tmp) / "paired"
            result = lab.run(out, reserve_study=True)
            self.assertEqual(result, lab.regrade(out, reserve_study=True))
            self.assertEqual(result["edit"]["reserved"]["passed"], 2)
            self.assertEqual(result["edit"]["reserved"]["guided_requests"], 0)
            with self.assertRaises(ValueError):
                lab.regrade(out)
            path, summary = out / "records.jsonl", out / "summary.json"
            lines, saved = path.read_text().splitlines(), json.loads(summary.read_bytes())
            for changes in ({"hints": [5]}, {"reservation_stop": True}, {"arm": "python"}):
                path.write_text("\n".join([json.dumps(json.loads(lines[0]) | changes), *lines[1:]]) + "\n")
                summary.write_text(json.dumps(saved | {"records": lab.m0.digest(path.read_bytes())}))
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    lab.regrade(out, reserve_study=True)
