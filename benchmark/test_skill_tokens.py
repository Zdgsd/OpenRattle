"""The token control fixes all tool replies and edits; only system text may differ."""
import tempfile
import unittest
from pathlib import Path

from benchmark import read_tokens
from benchmark.skill_tokens import checked, requests
from openrattle_cli.policy import GATE
from openrattle_cli.provider import SYSTEM
from openrattle_cli.skills import PONYTAIL


class PromptControlTest(unittest.TestCase):
    @unittest.skipUnless(GATE.is_file(), "build //:gate for workspace controls")
    def test_read_control_requires_the_same_function_and_omits_unrelated_lines(self):
        for size in (8, 100, 1000):
            whole = read_tokens.requests(size, False)
            page = read_tokens.requests(size, True)
            self.assertEqual(whole[:2], page[:2])
            self.assertIn("item_0", whole[-1][-1]["content"])
            self.assertNotIn("item_0", page[-1][-1]["content"])
            self.assertIn("return x + 17", page[-1][-1]["content"])

    def test_modified_asset_is_rejected_before_rendering(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "template"
            path.write_bytes(b"different")
            with self.assertRaises(ValueError):
                checked(path, "0" * 64)

    @unittest.skipUnless(GATE.is_file(), "build //:gate for workspace controls")
    def test_controls_only_vary_instructions(self):
        plain, compact = requests(False), requests(True)
        self.assertEqual([len(turn) for turn in plain], [2, 4, 6, 8])
        for left, right in zip(plain, compact, strict=True):
            self.assertEqual(left[1:], right[1:])
            self.assertEqual(left[0]["content"], SYSTEM)
            self.assertEqual(right[0]["content"], SYSTEM + "\n" + PONYTAIL)
        self.assertIn("return min(", plain[-1][-1]["content"])
