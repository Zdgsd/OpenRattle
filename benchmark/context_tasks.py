"""Pinned Ubuntu source modules for M4.2. Never import them on the host."""
from hashlib import sha256
from pathlib import Path

from benchmark.replay import require
from benchmark.retrieval_tasks import Task

PACKAGES = Path("/usr/lib/python3/dist-packages")
NOTE = "Keep existing public interfaces and report the test result."
PINS = {
    "click/_compat.py": "3f5e4a42e980642d85d8c15efc94916ef54e25c368b107cc0eb759ab445e08b3",
    "more_itertools/recipes.py": "5bfa79d212ccb948c12615c5ae2012315cce09de19ab8d75bc5b03a6eca663b8",
    "pygments/util.py": "b3d9fc0505c8c46de523008f5afe7e722f3285aaaae496c454af6ff19fbcff72",
}


class Module(Task):
    def files(self):
        data = (PACKAGES / self.path).read_bytes()
        require(sha256(data).hexdigest() == PINS[self.path], "unexpected M4.2 package source")
        return {self.path: data.decode(), self.path.split("/")[0] + "/__init__.py": ""}

    def body_end(self, lines):
        # Ignore blank lines inside the original docstrings. All three mutations are in the last paragraph.
        return lines.index("", next(i for i, line in enumerate(lines) if self.correct in line))

    def adapter(self):
        module = self.path.removesuffix(".py").replace("/", ".")
        arg = {"all_equal": "iter(x)", "duplicates_removed": "*x"}.get(self.name, "x")
        return f"from {module} import {self.name}\n\ndef check(x):\n    return {self.name}({arg})\n"


TASKS = (
    Module("term_len", "click/_compat.py", 576,
           "Measure the length after removing ANSI escapes with the existing helper.",
           "return len(strip_ansi(x))", "return len(x)",
           (("\x1b[31mred\x1b[0m", 3), ("x\x1b[1my\x1b[0mz", 3), ("plain", 5), ("", 0), ("λ", 1))),
    Module("all_equal", "more_itertools/recipes.py", 158,
           "Return True for empty iterables and when every element is equal, otherwise False. Keep one-pass iteration.",
           "return next(g, True) and not next(g, False)", "return next(g, False) and not next(g, False)",
           (([], True), ("", True), ([1, 1], True), ([0], True), ([1, 2, 1], False), ([[], []], True), ("aba", False))),
    Module("duplicates_removed", "pygments/util.py", 233,
           "Keep the first occurrence of each value in the original order. Continue to skip already_seen values.",
           "lst.append(i)", "lst.insert(0, i)",
           (([[2, 1, 2, 3]], [2, 1, 3]), ([["z", "private-sentinel", "z"]], ["z", "private-sentinel"]),
            ([[1, 1]], [1]), ([[]], []), ([[None, None]], [None]), ([[1, 2, 2], [1]], [2]))),
)
