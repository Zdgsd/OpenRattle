"""Cold M4 fixtures. Only allowlisted committed sources and public examples enter the project."""
import json
import subprocess
import tempfile
from functools import cache
from pathlib import Path
from typing import NamedTuple

from benchmark.replay import require
from openrattle_cli import runner
from openrattle_cli.policy import ROOT
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.workspace import Refused

REVISION = "1ce802fb62abc04bbcfb11537f35f78d9dd28b6c"
MODULES = ("__init__ candidate demo evidence journal policy provider repair review runner session skills "
           "state terminal tui workspace").split()


class Task(NamedTuple):
    name: str
    path: str
    line: int
    request: str
    correct: str = ""
    broken: str = ""
    cases: tuple = ()  # Two target examples followed by previously passing examples.

    def files(self):
        return sources()

    def body_end(self, lines):
        return lines.index("", self.line)

    def adapter(self):
        return f"from openrattle_cli.{Path(self.path).stem} import {self.name} as check\n"

    @property
    def kind(self):
        return "edit" if self.cases else "lookup"

    @property
    def prompt(self):
        if self.cases:
            return (f"Find and fix {self.name}. {self.request} Change only the body of that function, "
                    "preserve existing behavior elsewhere and run the public tests.")
        return (f"Find {self.request} Use read to confirm the requested line. Do not edit or run tests. "
                "Reply only with the relative file path and 1-based line number in the form path/to/file.py:123.")


def nested(depth, value):
    for _ in range(depth):
        value = [value]
    return value


TASKS = (
    Task("failures", "openrattle_cli/repair.py", 11, "the def line of the function named failures."),
    Task("pause", "openrattle_cli/policy.py", 188, "the def line of the pause method of Policy."),
    Task("may_repair", "openrattle_cli/repair.py", 69, "the line calling the may_repair method outside its definition."),
    Task("valid_text", "openrattle_cli/state.py", 139,
         "Accept only printable strings of length 1 through 512 inclusive.",
         "0 < len(text) <= 512 and text.isprintable()", "0 < len(text) < 512 and text.isprintable()",
         (("a" * 512, True), ("z" * 512, True), ("ok", True), ("q" * 513, False), ("", False), ("a\tb", False), (3, False))),
    Task("cells", "openrattle_cli/tui.py", 23,
         "Combining characters take zero cells. Wide and fullwidth characters take two, others one.",
         '("W", "F")', '("W",)', (("Ａ", 2), ("！", 2), ("a", 1), ("東", 2), ("\u0301", 0), ("·", 1))),
    Task("check_value", "openrattle_cli/review.py", 14,
         "Allow at most 12 levels of nested lists. Preserve the existing scalar type rules.",
         "depth < 12", "depth <= 12", tuple((json.dumps(x), y) for x, y in (
             (nested(13, 0), False), (nested(13, None), False), (nested(12, 0), True),
             ([True, None, "x"], True), ([], True), (1.5, False), ({}, False)))),
)


@cache
def sources():
    names = [f"openrattle_cli/{m}.py" for m in MODULES] + ["benchmark/__init__.py", "benchmark/replay.py",
                                                         "benchmark/replay_checks.py"]
    return {p: subprocess.check_output(["git", "--no-replace-objects", "cat-file", "blob", f"{REVISION}:{p}"],
                                       cwd=ROOT).decode() for p in names}


def fixture(task):
    files = task.files().copy()
    if task.cases:
        source = files[task.path]
        require(source.count(task.correct) == 1, "ambiguous mutation")
        files[task.path] = source.replace(task.correct, task.broken)
        files["api.py"] = task.adapter()
        if task.name == "check_value":
            # The private review format itself rejects deeply nested lists, floats and objects.
            files["api.py"] = ("import json\nfrom openrattle_cli.review import check_value\n\n"
                               "def check(text):\n    return check_value(json.loads(text))\n")
        files["test_public.py"] = "import unittest, api\nclass Examples(unittest.TestCase):\n" + "".join(
            f"    def test_{i}(self): self.assertEqual(api.check({x!r}), {expected!r})\n"
            for i, (x, expected) in enumerate([task.cases[0], task.cases[2]]))
    return files


def populate(root, files):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(text.encode())


def in_scope(task, source):
    lines = task.files()[task.path].split("\n")
    end = task.body_end(lines)
    prefix, suffix = "\n".join(lines[:task.line]) + "\n", "\n".join(lines[end:])
    body = source.removeprefix(prefix).removesuffix(suffix)
    return (source == prefix + body + suffix and body.endswith("\n") and body.strip() != ""
            and all(not line.strip() or line.startswith((" ", "\t")) for line in body.split("\n")))


def audit(task, source, extra=None):
    """Independent host comparison, with the candidate imported only in Bubblewrap."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        populate(root, fixture(task) | {task.path: source} | (extra or {}))
        results = []
        for group in (task.cases[:2], task.cases[2:]):
            (root / ".inputs").write_text(json.dumps([["api", "check", [x]] for x, _ in group]))
            try:
                code, output = runner.sandbox(tmp, probe=True)
            except Refused:
                results.append("error")
                continue
            expected = repr([y for _, y in group]) + "\n"
            results.append("error" if code else "pass" if output == expected else "mismatch")
        return results


def qualify(task):
    original = task.files()[task.path]
    marker = ".may_repair(" if task.name == "may_repair" else f"def {task.name}("
    require(marker in original.split("\n")[task.line - 1], "wrong source location")
    if task.cases:
        broken = fixture(task)[task.path]
        require(in_scope(task, broken) and audit(task, broken) == ["mismatch", "pass"]
                and audit(task, original) == ["pass", "pass"], "bad mutation or reference")


def scripted(task, arm):
    def call(name, **args):
        return envelope("", [function_call(name, name, json.dumps(args))])

    mode = "reference" if task.name == "may_repair" else "definition"
    search = {"mode": mode} if arm == "python" else {}
    page = {"offset": task.line, "limit": 1} if arm != "stock" and not task.cases else {}
    steps = [call("search", path=".", text=task.name, **search), call("read", path=task.path, **page)]
    if task.cases:
        steps.extend([call("edit", path=task.path, old=task.broken, new=task.correct), call("test")])
    replies = iter([*steps, envelope("Done" if task.cases else f"{task.path}:{task.line}", [])])
    return lambda messages, seed, *, tools: next(replies)
