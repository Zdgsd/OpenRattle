"""Offline workspace controls for reviewed execution and restart recovery."""
import itertools
import subprocess
import unittest

from openrattle_cli.policy import GATE


@unittest.skipUnless(GATE.is_file(), "build //:gate for the execution protocol")
class ExecutionGateTests(unittest.TestCase):
    def test_only_the_current_execution_can_advance_in_order(self):
        # Phase 0 is closed, 1 reserved, 2 running, 3 has a result.
        # Actions 1, 2 and 3 start, record a result and complete respectively.
        lines, expected = [], []
        for phase, action, same, live in itertools.product(range(5), range(5), range(2), range(2)):
            lines.append(f"advance {phase} {action} {same} {live}")
            allowed = same and ((phase, action) in ((2, 2), (3, 3)) or (phase == action == 1 and live))
            expected.append("allow" if allowed else "deny")
        proc = subprocess.run([GATE], input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=5)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), expected)

    def test_advance_requires_two_numbers_and_two_bits(self):
        for bad in ("1 1 1", "1 1 1 1 1", "1 1 2 1", "1 1 1 2", "a 1 1 1"):
            with self.subTest(bad=bad):
                proc = subprocess.run([GATE], input=f"advance {bad}\n", capture_output=True, text=True, timeout=5)
                self.assertNotEqual(proc.returncode, 0)
                self.assertNotIn("allow", proc.stdout)
