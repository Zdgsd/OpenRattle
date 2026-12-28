"""Offline qualification of the scripted clamp task's independent audit."""
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmark.context_audit import audit
from benchmark.context_factors import FIXED, PUBLIC, SOURCE
from openrattle_cli import runner
from openrattle_cli.workspace import File, Refused


def fixture(source=SOURCE, tests=PUBLIC):
    return {"bounds.py": File(source, 0o644), "test_bounds.py": File(tests, 0o644)}


class AuditTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("OPENRATTLE_TEST_BWRAP"), "set a trusted OPENRATTLE_TEST_BWRAP")
    def test_original_fixes_partial_and_regression(self):
        alternate = SOURCE.replace(" return x", "\n    if x < 0: return 0\n    return 5 if x > 5 else x")
        partial = SOURCE.replace("return x", "return max(0, x)")
        # Both pass the public -1 and developer review's 7 and 3.
        wrong = SOURCE.replace("return x", "return 5 if x > 6 else max(0, x)")
        regression = SOURCE.replace("return x", "return 5 if x >= 4 else max(0, x)")
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])):
            for source, target, preserved in ((SOURCE, False, True), (FIXED, True, True), (alternate, True, True),
                                              (partial, False, True), (wrong, False, True), (regression, True, False)):
                with self.subTest(body=source.split("#")[0]):
                    seen = audit(fixture(), fixture(source))
                    self.assertTrue(all(type(value) is bool for value in seen.values()))
                    self.assertEqual(seen, {"target": target, "preserved": preserved, "changed": source != SOURCE})
            self.assertEqual(audit(fixture(tests=""), fixture(FIXED, tests="")),
                             {"target": True, "preserved": True, "changed": True})

    @unittest.skipUnless(os.environ.get("OPENRATTLE_TEST_BWRAP"), "set a trusted OPENRATTLE_TEST_BWRAP")
    def test_real_probe_rejects_extra_output_empty_success_and_failure(self):
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])):
            for statement in ("print(x)", "raise SystemExit(0)", "raise RuntimeError('private')"):
                with self.subTest(statement=statement), self.assertRaises(ValueError) as error:
                    audit(fixture(), fixture(FIXED.replace("return ", statement + "; return ")))
                self.assertNotIn("private", str(error.exception))

    @unittest.skipUnless(os.environ.get("OPENRATTLE_TEST_BWRAP"), "set a trusted OPENRATTLE_TEST_BWRAP")
    def test_clean_copy_contains_exact_submission_and_inputs_only(self):
        original = {name: File(file.text, 0o600) for name, file in fixture().items()}
        submitted = original | {"bounds.py": File(SOURCE.replace("return x", "return max(0, min(x, 5))  # café"), 0o600)}
        sandbox = runner.sandbox
        copies = []

        def observe(folder, *, probe):
            self.assertIs(probe, True)
            root = Path(folder)
            copies.append(root)
            self.assertEqual({p.name for p in root.iterdir()}, {*submitted, ".inputs"})
            for name, file in submitted.items():
                self.assertEqual((root / name).read_bytes(), file.text.encode())
                self.assertEqual((root / name).stat().st_mode & 0o777, file.mode)
            cases = json.loads((root / ".inputs").read_text())
            for module, function, args in cases:
                self.assertEqual((module, function), ("bounds", "clamp"))
                self.assertEqual(len(args), 1)
                self.assertIs(type(args[0]), int)
            return sandbox(folder, probe=probe)

        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])), \
                patch.object(runner, "sandbox", observe):
            for _ in range(2):
                self.assertTrue(all(audit(original, submitted).values()))
        self.assertEqual(len(set(copies)), 2)
        self.assertFalse(any(path.exists() for path in copies))

    def test_rejects_drift_and_unrelated_edits_before_copy_or_probe(self):
        fixed = fixture(FIXED)
        extra = {"other.py": File("", 0o644)}
        executable = {"test_bounds.py": File(PUBLIC, 0o755)}
        with patch.object(runner, "copy_sources") as copy, patch.object(runner, "sandbox") as probe:
            for i, (original, candidate) in enumerate((
                (fixture(SOURCE + " "), fixed), (fixture(FIXED), fixed),
                (fixture(tests="# changed"), fixture(FIXED, "# changed")),
                (fixture(), fixture(FIXED, "")), (fixture(tests=""), fixed),
                (fixture() | extra, fixed | extra), (fixture(), fixed | extra),
                (fixture(), {"bounds.py": fixed["bounds.py"]}),
                (fixture() | executable, fixed | executable),
                (fixture(), fixed | {"bounds.py": File(FIXED, 0o755)}),
                (fixture(), fixed | {"test_bounds.py": File(PUBLIC, 0o600)}),
                (fixture(), fixture(FIXED + "\n")), (fixture(), fixture(FIXED.replace("(x)", "(x, y=0)"))),
                (fixture(), fixture(FIXED.replace("\n#", "\nother = 1\n#"))),
            )):
                with self.subTest(case=i), self.assertRaises(ValueError):
                    audit(original, candidate)
            copy.assert_not_called()
            probe.assert_not_called()

    def test_bad_probe_cannot_count_as_a_behavioral_mismatch(self):
        correct = "[0, 0, 0, 5, 5, 5, 0, 1, 2, 3, 4, 5]\n"
        for reply in (None, [0, correct], (1, correct), (False, correct), (0, ""), (0, "not a grade"), (0, "[7, 3]\n"),
                      (0, correct.strip()), (0, correct + "\n"), (0, correct.replace("0", "false", 1)),
                      (0, correct.replace("0", "0.0", 1)), (0, correct.encode())):
            with self.subTest(reply=reply), patch.object(runner, "sandbox", return_value=reply), \
                    self.assertRaises(ValueError):
                audit(fixture(), fixture(FIXED))
        with patch.object(runner, "sandbox", side_effect=Refused("time limit")) as probe, self.assertRaises(Refused):
            audit(fixture(), fixture(FIXED))
        probe.assert_called_once()

    def test_relative_sandbox_path_never_launches(self):
        with patch.object(runner, "BWRAP", Path("bwrap")), patch.object(runner, "sandbox") as probe:
            with self.assertRaises(ValueError):
                audit(fixture(), fixture(FIXED))
            probe.assert_not_called()
