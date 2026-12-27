"""Offline regression tests. Set ANTTPATH to include model mutation tests."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from replay import HERE, Step, Witness, from_response, pilot, read_witness, replay, summarize
from replay_checks import antt_source, check_antt, check_rattle


def usage(n=0):
    return dict(event="usage", round=n, prompt_tokens=2, completion_tokens=1, total_tokens=3)


def call(key, name="run", verdict="run", n=0):
    return dict(event="call", round=n, id=key, name=name, verdict=verdict, executed=verdict == "run")


def end(state="answered"):
    return dict(event="turn_end", state=state)


def trace(*events):
    return "".join(json.dumps(e) + "\n" for e in events).encode()


def response(*calls):
    return json.dumps({"choices": [{"finish_reason": "tool_calls", "message": {
        "role": "assistant", "content": "PRIVATE_TEXT", "tool_calls": list(calls),
    }}]})


class ResponseTest(unittest.TestCase):
    example = {"id": "opaque-9", "type": "function",
               "function": {"name": "custom", "arguments": "PRIVATE_ARGUMENTS"}}

    def test_same_decision_as_pilot_different_tools_and_ids(self):
        witness = from_response(response(self.example, self.example), ["custom"], 24)
        pilot_case = pilot()[1]["mal-duplicate-id", 1, "conventional"]
        self.assertEqual(witness.export(), pilot_case.witness.export())
        self.assertNotIn("PRIVATE", witness.export() + antt_source([witness]))

    def test_remaining_budget_and_registry_are_explicit_inputs(self):
        batch = response(self.example, self.example)
        self.assertEqual(from_response(batch, ["custom"], 1).reason, "cut")
        self.assertIsNone(from_response(batch, ["other"], 2).reason)
        with self.assertRaises(ValueError):
            from_response(batch, [], 1)

    def test_missing_identity_is_distinct_from_empty(self):
        self.assertEqual(from_response(response(self.example | {"id": ""}), ["custom"], 1).reason,
                         "empty_id")
        for text in [response({"type": "function", "function": {"name": "a"}}),
                     response(self.example).replace('"tool_calls",', '"length",'),
                     '{"choices":[{},{}]}', response(self.example | {"type": "other"})]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                from_response(text, ["custom"], 1)


class TraceTest(unittest.TestCase):
    def test_duplicate_and_opaque_suffix(self):
        prefix = [usage(), call("a"), call("a", "read")]
        short = replay(trace(*prefix, usage(1), end()), "conventional", 5)
        long = replay(trace(*prefix, call("b"), usage(1), call("c", n=1), usage(2), end()),
                      "conventional", 5)
        self.assertEqual(short.witness, long.witness)
        self.assertEqual(short.witness.reason, "duplicate")
        self.assertEqual((short.later_tokens, long.later_tokens), (3, 6))
        self.assertEqual(short.witness.budget_range(), {"min": 2, "max": None})
        contrast = short.witness.contrast()
        if contrast is None:
            self.fail("missing duplicate-ID contrast")
        self.assertEqual(contrast.steps[-1].key, 2)
        self.assertEqual(antt_source([short.witness]), antt_source([long.witness]))

    def test_only_pending_registered_calls_block_reuse(self):
        raw = trace(usage(), call("a", "other", "unknown"), call("a"), usage(1),
                    call("a", n=1), usage(2), end())
        result = replay(raw, "controlled", 4)
        self.assertIsNone(result.witness.reason)
        self.assertEqual(result.dispatches, 2)
        self.assertEqual(result.witness.steps[-1], Step(True, 1, True))

    def test_different_refusals_are_not_a_saved_dispatch(self):
        raw = trace(usage(), call("x"), call("x", "other", "duplicate"), usage(1), end())
        row = replay(raw, "controlled", 4)
        self.assertEqual(row.report()["first_difference"]["conventional"], "unknown")
        self.assertEqual(summarize({("t", 1, "controlled"): row})["controlled"]["dispatch_changes"], 0)

    def test_budget_charges_unknown_and_stops_batch(self):
        raw = trace(usage(), call("x", "other", "unknown"), call("x", verdict="cut"),
                    end("budget_exhausted"))
        row = replay(raw, "controlled", 1)
        self.assertEqual(row.dispatches, 0)
        self.assertEqual(row.later_tokens, 0)
        self.assertEqual(row.witness.budget_range(), {"min": 1, "max": 1})
        self.assertEqual(row.witness.contrast(), Witness(2, row.witness.steps, None))
        with self.assertRaises(ValueError):
            replay(raw, "conventional", 1)

    def test_cut_masks_bad_identity(self):
        for key in ("", "x"):
            with self.subTest(key=key):
                raw = trace(usage(), call("x"), call(key), end("budget_exhausted"))
                row = replay(raw, "conventional", 1)
                self.assertEqual(row.witness.reason, "cut")
                fixed = row.witness.contrast()
                if fixed is None:
                    self.fail("missing budget contrast")
                self.assertEqual((fixed.budget, fixed.steps[-1].key), (2, 2))

    def test_empty_id_precedes_lookup(self):
        raw = trace(usage(), call("", "other", "empty_id"), usage(1), end())
        self.assertEqual(replay(raw, "controlled", 2).witness.reason, "empty_id")

    def test_plain_answer(self):
        run = replay(trace(usage(), end()), "controlled", 1)
        self.assertEqual(run.witness.steps, ())
        self.assertIsNone(run.later_tokens)
        self.assertIsNone(run.witness.contrast())

    def test_output_does_not_copy_identifiers_or_tool_names(self):
        key = 'PRIVATE_ID"\\\n\u2028'
        raw = trace(usage(), call(key), call(key, "PRIVATE_TOOL", "unknown"), usage(1), end())
        run = replay(raw, "conventional", 3)
        self.assertNotIn("PRIVATE", json.dumps(run.report()) + antt_source([run.witness]))

    def test_reject_invalid_witnesses(self):
        data = json.loads(Witness(2, (Step(True, 1, True), Step(False, 1, True)), "duplicate").export())
        for change in [dict(extra="text"), dict(reason="empty_id"), dict(budget=1),
                       dict(budget=True), dict(steps=[[True, "x", True]]),
                       dict(steps=[[False, 1, True]]), dict(steps=[[True, 2, True]]),
                       dict(steps=data["steps"] + [[False, 2, True]])]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                read_witness(json.dumps(data | change))

    def test_incomplete_or_contradictory_evidence_is_rejected(self):
        for raw in [b"", b"not JSON", b'{"event":"usage","event":"call"}',
                    trace(usage()), trace(usage(), end(), end()), trace(usage(1), end()),
                    trace(usage(), call("x"), end()), trace(usage(), end("failure")),
                    trace(usage(), call("", verdict="run"), end("budget_exhausted")),
                    trace(usage(), call("x"), call("y", verdict="cut"), call("z"), end("budget_exhausted")),
                    trace(usage(), call("x"), usage(1), end()),
                    trace(usage(), call("x") | {"executed": 1}, end("budget_exhausted")),
                    trace(usage() | {"total_tokens": 42}, end()),
                    trace(usage() | {"total_tokens": 0, "prompt_tokens": 0, "completion_tokens": 0}, end()),
                    trace(usage(), call("a", n=1), end("budget_exhausted"))]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                replay(raw, "controlled", 1)


class PilotTest(unittest.TestCase):
    def test_export_and_independent_recheck(self):
        cmd = [sys.executable, HERE / "replay.py"]
        with tempfile.TemporaryDirectory() as tmp:
            data = subprocess.check_output(cmd + ["--case", "conventional/mal-duplicate-id/1",
                                                   "--export"], cwd=tmp, text=True)
            self.assertEqual(len(data.strip()), 107)
            result = subprocess.run(cmd + ["--witness", "-"], cwd=tmp, input=data, text=True,
                                    capture_output=True, check=True)
            self.assertIn("budget at least 2", result.stdout)
            self.assertIn("controlled: duplicate", result.stdout)
            self.assertNotIn("tokens", result.stdout)

    def test_published_pilot(self):
        _, runs = pilot()
        self.assertEqual(len(runs), 180)
        self.assertEqual(sum(r is None for r in runs.values()), 10)
        s = summarize(runs)
        self.assertEqual(s["conventional"]["first_verdict"],
                         {"agree": 52, "duplicate": 25, "empty_id": 3, "cut": 6})
        self.assertEqual(s["controlled"]["first_verdict"],
                         {"agree": 54, "duplicate": 22, "empty_id": 3, "cut": 5})
        self.assertEqual(s["complete_pairs"]["all"],
                         {"pairs": 81, "conventional": 629439, "controlled": 439131})
        self.assertEqual(s["complete_pairs"]["neither"]["pairs"], 38)
        self.assertEqual(s["complete_pairs"]["both"]["pairs"], 17)
        for row in runs.values():
            if row:
                w = row.witness
                self.assertEqual(read_witness(w.export()), w)
                if w.reason:
                    self.assertIsNone(read_witness(w.contrast().export()).reason)

    def test_records_are_bound_to_traces(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tasks").symlink_to(HERE / "tasks")
            results = root / "results"
            shutil.copytree(HERE / "results", results)
            path = results / "records.json"
            records = json.loads(path.read_text())
            row = next(r for r in records if r["ran"])
            for rows in [records[:-1], records + [row],
                         [r | {"tokens": 0} if r is row else r for r in records],
                         [r | {"trace": "unexpected"} if r is row else r for r in records]]:
                path.write_text(json.dumps(rows))
                with self.assertRaises(ValueError):
                    pilot(root)
            path.write_text(json.dumps(records))
            (root / Path(row["trace"]).relative_to("benchmark")).unlink()
            with self.assertRaises(FileNotFoundError):
                pilot(root)


@unittest.skipUnless(os.environ.get("ANTTPATH"), "set ANTTPATH for checker negative controls")
class ModelTest(unittest.TestCase):
    def test_wrong_first_verdict_is_rejected(self):
        from dataclasses import replace
        row = replay(trace(usage(), call("a"), call("a"), usage(1), end()), "conventional", 3)
        check_antt([row.witness])
        wrong = replace(row.witness, reason="empty_id")
        with self.assertRaisesRegex(ValueError, "observed_0"):
            check_antt([wrong])

    def test_model_detects_old_dispatch_and_completion_rules(self):
        specs = HERE.parent / "specs"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "specs"
            shutil.copytree(specs, root)
            config = root / "antt-project.json"
            project = json.loads(config.read_text())
            project["mounts"] = {k: str((specs / v).resolve()) for k, v in project["mounts"].items()}
            config.write_text(json.dumps(project))
            path = root / "tool-loop.antt"
            original = path.read_text()
            old_length = original.replace("use ℕ, ◌+◌, suc", "use ℕ, ◌+◌, ◌-◌, suc")
            old_length = old_length.replace("cond, eqb, false", "cond, eqb, leb, false")
            old_length = old_length.replace("eqb (length (remove_first id pending) + 1) (length pending)",
                                            "leb (length (remove_first id pending)) (length pending - 1)")
            for mutant, theorem in [(original.replace("ToolCall _ name _", "ToolCall name _ _"),
                                     "dispatch_by_name"), (old_length, "completes_iff_pending")]:
                with self.subTest(theorem=theorem):
                    path.write_text(mutant)
                    result = subprocess.run([os.environ["ANTTPATH"], "check", "--no-cache", path],
                                            text=True, capture_output=True)
                    self.assertEqual(result.returncode, 1)
                    self.assertIn(theorem, result.stdout + result.stderr)
                    self.assertIn("1 rejected", result.stdout + result.stderr)


@unittest.skipUnless(os.environ.get("RATTLE_KIT"), "set RATTLE_KIT for native mutation tests")
class NativeTest(unittest.TestCase):
    def test_examples_detect_disabled_gates(self):
        kit = Path(os.environ["RATTLE_KIT"])
        _, rows = pilot()
        cases = [r.witness for r in rows.values() if r]
        check_rattle(cases, kit)
        with tempfile.TemporaryDirectory() as tmp, patch("replay_checks.ROOT", Path(tmp)):
            src = Path(tmp) / "src"
            src.mkdir()
            shutil.copyfile(HERE.parent / "src/message.rt", src / "message.rt")
            original = (HERE.parent / "src/tool_loop.rt").read_text()
            for old, new in [("if self.is_pending(id) {", "if false {"),
                             ("if id.len() == 0 {", "if false {"),
                             ("self.spent >= self.budget", "self.spent > self.budget")]:
                with self.subTest(old=old):
                    self.assertEqual(original.count(old), 1)
                    (src / "tool_loop.rt").write_text(original.replace(old, new))
                    # A compiler/setup failure must never count as a caught mutant.
                    with self.assertRaisesRegex(ValueError, "^replay failed"):
                        check_rattle(cases, kit)


if __name__ == "__main__":
    unittest.main()
