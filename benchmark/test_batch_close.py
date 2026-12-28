"""Observe proposals, attempts and closure in disposable, unproved workspace gates."""
import os
import shutil
import subprocess
import tempfile
import unittest
from itertools import product
from pathlib import Path

from benchmark import conformance as lab
from benchmark.replay import Step
from openrattle_cli.policy import TOOLS, dispatch, guard_checks
from openrattle_cli.state import Project

# The cut leaves 2, 1, 3 pending at reset. Both reused IDs are pending at EOF.
MIXED = (b"batch 6\ncall 1 unknown\ncall 2 read\ncall 2 unknown\ncall 0 edit\n"
         b"call 1 edit\ncall 3 search\ncall 4 list\nbatch 3\ncall 1 test\ncall 2 read\n")
VERDICTS = b"unknown\nrun\nduplicate\nempty_id\nrun\nrun\ncut\nrun\nrun\n"
ATTEMPT = 'state.attempt(id, b, "")'


def field(text):
    return f"{len(text.encode())}:{text}"


REGISTRY = " ".join(field(name) + field("") for name in TOOLS)


def snapshot(event, cap, spent, pending=()):
    ids = "".join(" " + field(key) for key in pending)
    return f"{event} {cap} {spent} {REGISTRY} |{ids}\n"


def closed(cap, spent, pending, order=None):
    calls = pending if order is None else order
    return (snapshot("close", cap, spent, pending) + "".join(f"complete {key}\n" for key in calls)
            + snapshot("left", cap, spent))


def expected(data, verdicts, *, eof=True):
    """Replay the valid input prefix using the fixture's independently expected verdicts."""
    cap = spent = 0
    pending = []
    replies = iter(verdicts.decode().splitlines())
    events = []

    for line in data.decode().splitlines():
        events.append(snapshot("input", cap, spent, pending))
        op, *fields = line.split()
        if op == "batch":
            events.append("reset\n" + closed(cap, spent, pending))
            pending.clear()
            cap, spent = int(fields[0]), 0
            continue
        reply = next(replies)
        if op == "call":
            key, name = fields
            key = key if int(key) else ""
            proposal = f"attempt {field(key)} {field(name)} {field('')} before"
            events.append(snapshot(proposal, cap, spent, pending))
            spent = min(spent + 1, cap)
            if reply == "run":
                pending.append(key)
            events.append(snapshot("return " + reply, cap, spent, pending))
    lab.require(next(replies, None) is None, "extra fixture verdict")
    if eof:
        events.append("eof\n" + closed(cap, spent, pending))
    return "".join(events)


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
        if isinstance(mutation, tuple):
            gate = lab.mutate(gate, *mutation)
        if mutation == "reverse":
            loop = lab.mutate(loop, "self.pending[0]", "self.pending[self.pending.len() - 1]")
        if mutation == "repeat":
            hit = "assert!(self.complete(&id));"
            loop = lab.mutate(loop, hit, hit + " assert!(!self.complete(&id));")

        # Mark each successful read, even for policy commands and identical successive cuts.
        gate = lab.mutate(gate, "Ok(_) => {}", 'Ok(_) => { state.observe("input"); }')
        for name, start, end in (("reset", "let cap = number(a)?;", "state = batch(cap);"),
                                 ("eof", "Ok(0) => {", "return Some(());")):
            before, branch = gate.split(start)
            body, after = branch.split(end)
            if mutation == name:
                body = lab.mutate(body, "state.close_batch();", "")
            gate = before + start + f' eprintln!("{name}");' + body + 'state.observe("left"); ' + end + after

        # Instrument the library body itself so a caller printing a verdict cannot supply an entry.
        for method, event in (("attempt", "self.entering(id, name, arguments);"),
                              ("close_batch", 'self.observe("close");'), ("complete", 'eprintln!("complete {}", id);')):
            start = f"pub fn {method}("
            before, function = loop.split(start)
            signature, body = function.split("\n    {\n", 1)
            if method == "attempt":
                original, rest = body.split("\n    }\n", 1)
                body = "let result = {\n" + original + "\n}; self.returned(&result); result\n    }\n" + rest
            loop = before + start + signature + "\n    {\n        " + event + "\n" + body
        loop += Path(__file__).with_name("gate_trace.rt").read_text(encoding="utf-8")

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

    def check(self, exe, data, verdicts, trace=None, *, status=0):
        result = subprocess.run([exe], cwd=exe.parent, env={}, input=data, capture_output=True, timeout=5)
        self.assertEqual(result.returncode, status)
        self.assertEqual(result.stdout, verdicts)
        if trace is None:
            trace = expected(data, verdicts)
        elif status == 0:
            self.assertNotEqual(trace, expected(data, verdicts), "control must differ from the valid trace")
        self.assertEqual(result.stderr, trace.encode())

    def check_commands(self, exe, commands):
        lines, verdicts = zip(*commands)
        self.check(exe, "".join(c + "\n" for c in lines).encode(), "".join(v + "\n" for v in verdicts if v).encode())

    def test_completes_only_admitted_ids_in_order_at_reset_and_eof(self):
        exe = self.build()
        self.check(exe, b"", b"")
        self.check(exe, b"batch 2\nbatch 0\ncall 1 read\nbatch 2\ncall 0 read\ncall 1 unknown\n",
                   b"cut\nempty_id\nunknown\n")
        self.check(exe, b"batch 2\ncall 1 edit\nbatch 1\ncall 1 read\n", b"run\nrun\n")
        self.check(exe, MIXED, VERDICTS)
        self.check(exe, b"call 1 read\nbatch 004\ncall 000 read\ncall 001 read\ncall 1 read\ncall 001 test",
                   b"cut\nempty_id\nrun\nrun\nduplicate\n")
        # The startup guard interleaves policy commands after the last proposal.
        with tempfile.TemporaryDirectory() as tmp:
            self.check_commands(exe, guard_checks(Project(Path(tmp)), False))
        ids = [str(n).encode() for n in range(1, 65)]
        self.check(exe, b"batch 64\n" + b"".join(b"call " + key + b" list\n" for key in ids), b"run\n" * 64)

    def test_attempts_match_every_projected_command_including_repeated_cuts(self):
        exe = self.build()
        choices = tuple(product((0, 1, 2), ("read", "unknown")))
        for cap in range(5):
            commands = []
            for batch in product(choices, repeat=4):
                steps = [Step(i == 0, key, name == "read") for i, (key, name) in enumerate(batch)]
                commands.extend(dispatch(cap, steps, (name for _, name in batch)))
            with self.subTest(cap=cap):
                self.assertEqual(len(commands), 5 * 6**4)
                self.assertEqual(sum(v == "cut" for _, v in commands), (4 - cap) * 6**4)
                self.check_commands(exe, commands)

    def test_same_cut_can_hide_omitted_repeated_or_misrouted_attempts(self):
        data, verdicts = b"batch 0\ncall 1 read\n", b"cut\n"
        trace = expected(data, verdicts)
        entry = snapshot("attempt 1:1 4:read 0: before", 0, 0)
        step = entry + snapshot("return cut", 0, 0)
        self.check(self.build(), data, verdicts)
        for change, observed in (
            ('if state.budget == 0 { println!("cut"); continue; } match ' + ATTEMPT, ""),
            (f"let _extra = {ATTEMPT}; match {ATTEMPT}", step * 2),
            ('match state.attempt("2", b, "")', step.replace("1:1 ", "1:2 ")),
            ('match state.attempt(id, "edit", "")', step.replace("4:read ", "4:edit ")),
            ('match state.attempt(id, b, "x")', step.replace("0: before", "1:x before")),
        ):
            with self.subTest(change=change):
                exe = self.build(("match " + ATTEMPT, change))
                self.check(exe, data, verdicts, lab.mutate(trace, step, observed))

    def test_equal_attempt_counts_can_hide_a_move_to_the_next_command(self):
        # Both lines decode to the same call. Move the first attempt to the line without a final LF.
        data, verdicts = b"batch 0\ncall 1 read\ncall 1 read", b"cut\ncut\n"
        trace = expected(data, verdicts)
        step = snapshot("attempt 1:1 4:read 0: before", 0, 0) + snapshot("return cut", 0, 0)
        marker = snapshot("input", 0, 0)
        self.check(self.build(), data, verdicts)
        change = ('if line.as_str() == "call 1 read\\n" { println!("cut"); continue; } '
                  f'let _extra = {ATTEMPT}; match {ATTEMPT}')
        exe = self.build(("match " + ATTEMPT, change))
        self.check(exe, data, verdicts, lab.mutate(trace, step + marker, marker + step))

    def test_temporary_state_change_during_cut_preserves_verdicts_and_closure(self):
        data, verdicts = b"batch 2\ncall 1 list\ncall 2 read\ncall 3 edit\n", b"run\nrun\ncut\n"
        trace = expected(data, verdicts)
        step = (snapshot("attempt 1:3 4:edit 0: before", 2, 2, ["1", "2"])
                + snapshot("return cut", 2, 2, ["1", "2"]))
        self.check(self.build(), data, verdicts)
        for change, restore, old, new in (
            ("state.pending.reverse();", "state.pending.reverse();", "| 1:1 1:2", "| 1:2 1:1"),
            ('state.tools[0].program = String::from("x");', 'state.tools[0].program = String::new();',
             "4:list0:", "4:list1:x"),
            ("state.budget = 1;", "state.budget = 2;", " 2 2 ", " 1 2 "),
            ("state.spent = 3;", "state.spent = 2;", " 2 2 ", " 2 3 "),
        ):
            with self.subTest(change=change):
                altered = (f'{{ if b == "edit" {{ {change} }} let result = {ATTEMPT}; '
                           f'if b == "edit" {{ {restore} }} result }}')
                changed = lab.mutate(trace, step, step.replace(old, new))
                self.check(self.build((ATTEMPT, altered)), data, verdicts, changed)

    def test_failed_input_neither_closes_the_batch_nor_processes_the_suffix(self):
        exe = self.build()
        prefix = b"batch 3\ncall 1 read\n"
        trace = expected(prefix, b"run\n", eof=False)
        for bad in (b"batch x", b"batch 1000", b"batch 1 extra", b"call 2x read", b"call 2 edit extra", b"call 2 \xff"):
            with self.subTest(bad=bad):
                # Invalid UTF-8 fails in read_line, before the command marker.
                marker = "" if b"\xff" in bad else snapshot("input", 3, 1, ["1"])
                self.check(exe, prefix + bad + b"\ncall 2 edit\n", b"run\n", trace + marker, status=1)

    def test_skipped_reset_close_preserves_verdicts(self):
        trace = lab.mutate(expected(MIXED, VERDICTS), closed(0, 0, []), snapshot("left", 0, 0))
        ids = ["2", "1", "3"]
        self.check(self.build("reset"), MIXED, VERDICTS, lab.mutate(trace, closed(6, 6, ids), snapshot("left", 6, 6, ids)))

    def test_skipped_eof_close_preserves_verdicts(self):
        before = expected(MIXED, VERDICTS, eof=False)
        self.check(self.build("eof"), MIXED, VERDICTS, before + "eof\n" + snapshot("left", 3, 2, ["1", "2"]))

    def test_reversed_close_preserves_verdicts(self):
        trace = expected(MIXED, VERDICTS)
        for cap, spent, ids in ((6, 6, ["2", "1", "3"]), (3, 2, ["1", "2"])):
            trace = lab.mutate(trace, closed(cap, spent, ids), closed(cap, spent, ids, reversed(ids)))
        self.check(self.build("reverse"), MIXED, VERDICTS, trace)

    def test_repeated_completion_records_the_miss(self):
        rows = expected(MIXED, VERDICTS).splitlines(keepends=True)
        self.check(self.build("repeat"), MIXED, VERDICTS, "".join(r * 2 if r.startswith("complete ") else r for r in rows))
