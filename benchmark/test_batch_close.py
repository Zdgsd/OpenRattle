"""Observe Loop::complete in disposable, unproved builds of the workspace gate."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from benchmark import conformance as lab
from openrattle_cli.policy import guard_checks
from openrattle_cli.state import Project

# The cut leaves 2, 1, 3 pending at reset. Both reused IDs are pending at EOF.
MIXED = (b"batch 6\ncall 1 unknown\ncall 2 read\ncall 2 unknown\ncall 0 edit\n"
         b"call 1 edit\ncall 3 search\ncall 4 list\nbatch 3\ncall 1 test\ncall 2 read\n")
VERDICTS = b"unknown\nrun\nduplicate\nempty_id\nrun\nrun\ncut\nrun\nrun\n"


@unittest.skipUnless(os.getenv("RATTLE_KIT"), "set RATTLE_KIT for native batch closure")
class BatchClose(unittest.TestCase):
    def build(self, mutation=None):
        kit = Path(os.environ["RATTLE_KIT"]).resolve()
        for name in ("rattle", "build.sh"):
            self.assertEqual(lab.sha(kit / name), lab.PINS[name], name)
        self.assertEqual(lab.tree(kit / "std"), lab.PINS["std"], "std")

        gate = (lab.SOURCE / "gate.rt").read_text(encoding="utf-8")
        loop = (lab.SOURCE / "tool_loop.rt").read_text(encoding="utf-8")
        gate = lab.mutate(gate, "use agent::tool_loop::{self, ", "mod message;\nmod tool_loop;\nuse tool_loop::{")
        if mutation == "reverse":
            loop = lab.mutate(loop, "self.pending[0]", "self.pending[self.pending.len() - 1]")
        if mutation == "repeat":
            hit = "assert!(self.complete(&id));"
            loop = lab.mutate(loop, hit, hit + " assert!(!self.complete(&id));")

        # Bracket the real close independently of whether it calls complete.
        for name, start, end in (("reset", 'if op == "batch" && b.len() == 0 {', "state = batch(number(a));"),
                                 ("eof", "Ok(0) => {", "return ExitCode::SUCCESS;")):
            before, branch = gate.split(start)
            body, after = branch.split(end)
            if mutation == name:
                body = lab.mutate(body, "state.close_batch();", "")
            gate = (before + start + f' eprint!("{name}");' + body
                    + 'eprintln!(" left {}", state.pending.len()); ' + end + after)

        # Observe empty closes too. A complete entry can be a miss.
        for method, event in (("close_batch", 'eprint!(" close");'), ("complete", 'eprint!(" {}", id);')):
            start = f"pub fn {method}("
            before, function = loop.split(start)
            signature, body = function.split("\n    {\n", 1)
            loop = before + start + signature + "\n    {\n        " + event + "\n" + body

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        shutil.copyfile(lab.SOURCE / "message.rt", root / "message.rt")
        (root / "tool_loop.rt").write_text(loop, encoding="utf-8")
        (root / "gate.rt").write_text(gate, encoding="utf-8")
        exe = root / "gate"
        subprocess.run([kit / "build.sh", root / "gate.rt", exe], cwd=root, check=True,
                       env={"PATH": "/usr/bin:/bin", "TMPDIR": str(root)}, timeout=120)
        return exe

    def check(self, exe, data, verdicts, trace):
        result = subprocess.run([exe], cwd=exe.parent, env={}, input=data, capture_output=True,
                                check=True, timeout=5)
        self.assertEqual(result.stdout, verdicts)
        self.assertEqual(result.stderr, trace)

    def test_completes_only_admitted_ids_in_order_at_reset_and_eof(self):
        exe = self.build()
        self.check(exe, b"", b"", b"eof close left 0\n")
        self.check(exe, b"batch 2\nbatch 0\ncall 1 read\nbatch 2\ncall 0 read\ncall 1 unknown\n",
                   b"cut\nempty_id\nunknown\n", b"reset close left 0\n" * 3 + b"eof close left 0\n")
        self.check(exe, b"batch 2\ncall 1 edit\nbatch 1\ncall 1 read\n",
                   b"run\nrun\n", b"reset close left 0\nreset close 1 left 0\neof close 1 left 0\n")
        self.check(exe, MIXED, VERDICTS, b"reset close left 0\nreset close 2 1 3 left 0\neof close 1 2 left 0\n")
        # The startup guard interleaves policy commands after the last proposal.
        with tempfile.TemporaryDirectory() as tmp:
            commands, verdicts = zip(*guard_checks(Project(Path(tmp)), False))
        self.check(exe, "".join(c + "\n" for c in commands).encode(), "".join(v + "\n" for v in verdicts if v).encode(),
                   b"reset close left 0\neof close 1 2 3 4 5 left 0\n")
        ids = [str(n).encode() for n in range(1, 65)]
        self.check(exe, b"batch 64\n" + b"".join(b"call " + key + b" list\n" for key in ids),
                   b"run\n" * 64, b"reset close left 0\neof close " + b" ".join(ids) + b" left 0\n")

    def test_skipped_reset_close_preserves_verdicts(self):
        self.check(self.build("reset"), MIXED, VERDICTS, b"reset left 0\nreset left 3\neof close 1 2 left 0\n")

    def test_skipped_eof_close_preserves_verdicts(self):
        self.check(self.build("eof"), MIXED, VERDICTS, b"reset close left 0\nreset close 2 1 3 left 0\neof left 2\n")

    def test_reversed_close_preserves_verdicts(self):
        self.check(self.build("reverse"), MIXED, VERDICTS,
                   b"reset close left 0\nreset close 3 1 2 left 0\neof close 2 1 left 0\n")

    def test_repeated_completion_records_the_miss(self):
        self.check(self.build("repeat"), MIXED, VERDICTS,
                   b"reset close left 0\nreset close 2 2 1 1 3 3 left 0\neof close 1 1 2 2 left 0\n")
