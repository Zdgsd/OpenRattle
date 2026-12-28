"""Sample longer Loop histories separately from the frozen two-ID comparison."""
import os
import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmark import conformance as lab
from benchmark.replay import Step, decision

# Zero is empty. The two spellings of é have distinct UTF-8 bytes.
IDS = ("", "call", "call1", "call10", "é", "e\u0301", "猫")


def history(seed):
    rng = random.Random(seed)
    order = list(range(1, len(IDS)))
    rng.shuffle(order)
    first, middle = order[0], order[2]
    steps = [("read", key) for key in order]
    # At cap 10 the first reuse spends the last attempt. Completion still works.
    steps += [("complete", middle), ("complete", middle), ("complete", 0),
              ("other", middle), ("other", first), ("read", 0), ("edit", middle),
              ("read", middle), ("complete", middle), ("read", middle)]
    tail = ["read", "edit", "other", "complete"] * 28
    rng.shuffle(tail)
    return steps + [(name, rng.randrange(len(IDS))) for name in tail]


def reference(cap, steps):
    spent, pending = 0, []
    for name, key in steps:
        if name == "complete":
            verdict = "missing"
            if key in pending:
                pending.remove(key)
                verdict = "done"
        else:
            verdict = decision(Step(False, key, name in ("read", "edit")), pending, spent, cap)
            if verdict != "cut":
                spent += 1
            if verdict == "run":
                pending.append(key)
        yield " ".join([str(cap), str(spent), verdict, str(len(pending)), *(IDS[k] for k in pending)])


def differences(exe, cap, steps):
    ops = [f"{name}:{IDS[key]}" for name, key in steps]
    data = " ".join([str(cap), *ops]) + "\n"
    raw = subprocess.check_output([exe], input=data.encode(), env={}, cwd=exe.parent, timeout=5)
    # A trailing CR is part of the observed ID. Text mode would silently strip it.
    rows = raw.decode().split("\n")
    lab.require(rows.pop() == "", "incomplete native observation")
    results = zip(ops, reference(cap, steps), rows, strict=True)
    return [(i, op, want, got) for i, (op, want, got) in enumerate(results, 1) if want != got]


class ProbeOutput(unittest.TestCase):
    def test_pending_bytes_and_terminal_lf_must_match(self):
        steps = [("read", 1)]
        row = "1 1 run 1 call"
        with patch.object(subprocess, "check_output") as run:
            run.return_value = (row + "\r\n").encode()
            self.assertEqual(differences(Path("probe"), 1, steps), [(1, "read:call", row, row + "\r")])
            for bad in (row, "", row + "\n\n"):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    run.return_value = bad.encode()
                    differences(Path("probe"), 1, steps)


@unittest.skipUnless(os.getenv("RATTLE_KIT"), "set RATTLE_KIT for native completion histories")
class CompletionHistories(unittest.TestCase):
    def build(self, mutation=None):
        kit = Path(os.environ["RATTLE_KIT"]).resolve()
        for name in ("rattle", "build.sh"):
            self.assertEqual(lab.sha(kit / name), lab.PINS[name], name)
        self.assertEqual(lab.tree(kit / "std"), lab.PINS["std"], "std")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        shutil.copyfile(Path(__file__).with_name("completion_histories.rt"), root / "probe.rt")
        shutil.copyfile(lab.SOURCE / "message.rt", root / "message.rt")
        code = (lab.SOURCE / "tool_loop.rt").read_text(encoding="utf-8")
        if mutation:
            code = lab.mutate(code, *mutation)
        (root / "tool_loop.rt").write_text(code, encoding="utf-8")
        exe = root / "probe"
        subprocess.run([kit / "build.sh", root / "probe.rt", exe], cwd=root, check=True,
                       env={"PATH": "/usr/bin:/bin", "TMPDIR": str(root)}, timeout=120)
        return exe

    def test_detect_wrong_index(self):
        # Require precisely the wrong survivors, with spend and success unchanged.
        exe = self.build(("self.pending.remove(index)", "self.pending.remove(0)"))
        changes = differences(exe, 10, history(lab.SEED)[:7])
        self.assertEqual(changes, [(7, "complete:call10", "10 6 done 5 é call1 e\u0301 call 猫",
                                   "10 6 done 5 call1 call10 e\u0301 call 猫")])

    def test_detect_wrong_dispatch_payload_with_correct_pending_state(self):
        # A run with the right ID and spend can still route the wrong command.
        steps = [("read", 1), ("edit", 2)]
        for old, new, field in (("tool.program.clone()", "self.tools[0].program.clone()", "program"),
                                ("arguments: String::from(arguments)", "arguments: String::new()", "arguments")):
            with self.subTest(field=field):
                changes = differences(self.build((old, new)), 2, steps)
                self.assertEqual(changes, [(2, "edit:call1", "2 2 run 2 call call1",
                                            f"2 2 wrong_{field} 2 call call1")])

    def test_seeded_histories(self):
        exe = self.build()
        for seed in range(lab.SEED, lab.SEED + 16):
            steps = history(seed)
            self.assertEqual(len(steps), 128)
            for cap in (10, 65, 96):
                with self.subTest(seed=seed, cap=cap):
                    self.assertEqual(differences(exe, cap, steps)[:1], [])
