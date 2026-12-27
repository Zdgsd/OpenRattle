"""Offline comparison of two fixed revisions. See conformance/JOURNAL.md."""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from statistics import median

from benchmark.replay import require

REVISIONS = {
    "before": ("ce8ad08c1b477b4ebf1821226efb833e89bfb53e", "07fca919574937001cb3540c0f8c3924a22f84fdf8376ea8a962101e207e501d"),
    "journal": ("487190b35904337d8acbc8298e464c196559288e", "62fe4324db251f607ce2a36d86b4617f5b914355d96dd563b1e47d3e5760c4db"),
}
BWRAP = "bf6cf3d4456665f5d80c14eb79a76e0ce87b39a0883e614a161658b4ec33492c"


def pinned(path, expected):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, "binary digest mismatch")
    return data


def stage(folder, gate, revision, expected):
    binary = folder / "runtime/gate"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(pinned(gate, expected))
    binary.chmod(0o700)
    git = ["git", "--no-replace-objects"]
    paths = subprocess.check_output([*git, "ls-tree", "-r", "--name-only", revision, "--", "openrattle_cli",
                                     "benchmark/__init__.py", "benchmark/replay.py", "benchmark/replay_checks.py"], text=True)
    for name in paths.splitlines():
        require(name.endswith(".py") and not Path(name).is_absolute() and ".." not in Path(name).parts, "bad source path")
        dest = folder / name
        dest.parent.mkdir(exist_ok=True)
        dest.write_bytes(subprocess.check_output([*git, "show", f"{revision}:{name}"]))
    shutil.copyfile(__file__, folder / "benchmark/journal_cost.py")


def measure(bwrap, case):
    from openrattle_cli import runner
    from openrattle_cli.policy import Policy
    from openrattle_cli.provider import envelope, function_call
    from openrattle_cli.session import Session
    from openrattle_cli.state import Project
    from openrattle_cli.workspace import Workspace

    def call(name, **args):
        return envelope("", [function_call("reused", name, json.dumps(args))])

    def replies():
        yield call("edit", path="app.py", old="", new=source)
        if case != "current":
            (root / "lib.py").write_text(source)
        if case == "between":
            yield call("edit", path="more.py", old="", new=source)
        yield call("test")
        yield envelope("Finished.", [])

    runner.BWRAP = Path(bwrap)
    pinned(runner.BWRAP, BWRAP)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "work"
        root.mkdir()
        source = "value = 1\n"
        tests = ("import unittest, app\nclass Test(unittest.TestCase):\n"
                 "    def test_value(self): self.assertEqual(app.value, 1)\n")
        (root / "test_app.py").write_text(tests)
        approve = {"Apply this exact change?", "Run this project's Python code in Bubblewrap?"}
        policy = Policy(Project(Path(tmp)), lambda _: None)
        work = Workspace(root, policy, policy.tell, approve.__contains__)
        script = replies()
        session = Session(work, lambda _: next(script), 8)
        start = time.perf_counter_ns()
        label = session.turn("Create app.py and run the tests.", python_change=True)
        elapsed = time.perf_counter_ns() - start
        expected = {"app.py": source, "test_app.py": tests}
        if case != "current":
            expected["lib.py"] = source
        if case == "between":
            expected["more.py"] = source
        require(expected == {p.name: p.read_text() for p in root.iterdir()}, "unexpected final files")
        receipt = session.evidence.receipt
        require(session.edits == 1 + (case == "between") and session.checks == 1 and receipt is not None
                and receipt.code == 0 and receipt.tests == 1, "invalid edit or test evidence")
        require(label == "CandidateReady" or (case != "current" and label == "VerificationIncomplete"),
                "unexpected decision")
        return label if case != "current" else elapsed / 1_000_000


def summarize(pairs):
    require(len(pairs) == 12 and all(len(row) == 2 and all(type(x) in (float, int) and x > 0 for x in row)
                                    for row in pairs), "incomplete timing comparison")
    before, journal = zip(*pairs)
    return {"before_ms": median(before), "journal_ms": median(journal),
            "paired_ms": median(new - old for old, new in pairs),
            "paired_pct": median(100 * (new - old) / old for old, new in pairs)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in (*REVISIONS, "bwrap"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    bwrap = args.bwrap.resolve(strict=True)
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        for arm, pins in REVISIONS.items():
            stage(base / arm, getattr(args, arm), *pins)

        def trial(arm, case):
            program = ("import sys;sys.path.insert(0,sys.argv[1]);from benchmark.journal_cost import measure;"
                       "import json;print(json.dumps(measure(*sys.argv[2:])))")
            return json.loads(subprocess.check_output([sys.executable, "-IB", "-c", program, base / arm, bwrap, case],
                                                      env={"PATH": "/usr/bin:/bin"}, cwd="/", timeout=30))

        controls = {case: {arm: trial(arm, case) for arm in REVISIONS} for case in ("before-test", "between")}
        pairs = []
        for index in range(12):
            order = list(REVISIONS) if index % 2 == 0 else list(reversed(REVISIONS))
            row = {arm: trial(arm, "current") for arm in order}
            pairs.append([row["before"], row["journal"]])
        print(json.dumps({"revisions_and_gates": REVISIONS, "bwrap": BWRAP, "controls": controls,
                          "pairs_ms": pairs, "medians": summarize(pairs)}, indent=2))


if __name__ == "__main__":
    main()
