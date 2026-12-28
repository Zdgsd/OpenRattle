"""Small calibration tasks. Only solution.py and the public examples enter the workspace."""
import json
import re
import tempfile
from pathlib import Path
from typing import NamedTuple

from openrattle_cli import runner
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.workspace import Refused, Workspace


class Task(NamedTuple):
    name: str
    request: str
    source: str
    fixed: str
    # First two examples already pass. Remaining inputs go only to the independent probe.
    cases: tuple

    def public_test(self):
        return ("import unittest, solution\n\nclass Examples(unittest.TestCase):\n"
                "    def test_examples(self):\n"
                f"        for args, expected in {self.cases[:2]!r}:\n"
                "            self.assertEqual(solution.solve(*args), expected)\n")


TASKS = (
    Task("clamp", "Clamp integer x to the inclusive interval [low, high]. Assume low <= high.",
         "def solve(x, low, high):\n    return max(low, x)\n",
         "def solve(x, low, high):\n    return min(high, max(low, x))\n",
         (((-2, 0, 3), 0), ((1, 0, 3), 1), ((12, 0, 3), 3), ((0, -9, -2), -2), ((8, 4, 4), 4))),
    Task("unique", "Return distinct strings in first-seen order. Treat case as significant.",
         "def solve(values):\n    return sorted(set(values))\n",
         "def solve(values):\n    return list(dict.fromkeys(values))\n",
         ((([],), []), ((["a", "a", "b"],), ["a", "b"]), ((["b", "a", "b"],), ["b", "a"]),
          ((["z", "Z", "", "Z"],), ["z", "Z", ""]))),
    Task("chunks", "Split values into lists of at most size elements. Keep the last partial chunk. Size is positive.",
         "def solve(values, size):\n    return [values[i:i+size] for i in range(0, len(values)-size+1, size)]\n",
         "def solve(values, size):\n    return [values[i:i+size] for i in range(0, len(values), size)]\n",
         ((([], 2), []), (([1, 2, 3, 4], 2), [[1, 2], [3, 4]]), (([5], 3), [[5]]),
          (([1, 2, 3], 2), [[1, 2], [3]]), (([7, 7], 1), [[7], [7]]))),
)


class FixtureWorkspace(Workspace):
    def _review(self, change):
        if change.path != "solution.py" or change.before is None or change.after is None:
            raise Refused("Only edits to solution.py are allowed in this fixture.")
        super()._review(change)


def scripted(task):
    """Fixed positive control; no synthetic usage or network requests."""
    def call(name, **args):
        return envelope("", [function_call(name, name, json.dumps(args))])

    replies = iter([call("read", path="solution.py"),
                    call("edit", path="solution.py", old=task.source, new=task.fixed),
                    call("test"), envelope("Finished the fixture.", [])])
    return lambda messages, seed: next(replies)


def probe(task, candidate):
    """Compare returned values on the host. Only the isolated child imports the candidate."""
    inputs, expected = zip(*task.cases)
    # The fixtures use only Python ints, strings and lists. JSON erases tuple/list differences.
    driver = ("import unittest, solution\n\nclass Probe(unittest.TestCase):\n"
              "    def test_values(self):\n"
              f"        print(repr([solution.solve(*a) for a in {inputs!r}]), flush=True)\n")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "solution.py").write_text(candidate, encoding="utf-8")
        (root / "test_probe.py").write_text(driver, encoding="utf-8")
        try:
            code, output = runner.sandbox(root)
        except Refused:
            return "probe_limit"
    result, _, report = output.partition("\n")
    if code or not re.fullmatch(r"\.\n-+\nRan 1 test in [0-9.]+s\n\nOK\n", report):
        return "probe_error"
    return "pass" if result == repr(list(expected)) else "mismatch"
