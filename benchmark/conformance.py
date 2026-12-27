"""M1: compare compiled Rattle observations to a finite Blood model, entirely offline."""
import argparse
import hashlib
import itertools
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from benchmark.replay import Step, pilot, require, unique_fields
from openrattle_cli.policy import TOOLS, guard_checks
from openrattle_cli.state import Project

HERE = Path(__file__).resolve().parent / "conformance"
SOURCE = HERE.parents[1] / "src"
TARGET = "x86_64-unknown-linux-gnu"
OPS = "abcdefghijkl"  # read, edit, unknown, complete; each with empty, a, b
STATES = [1, 4, 9, 14]
SEED = 20261227
PINS = {
    "verify": "07a54cd6df732e476283257990e2c72249c0ace034529adf867281a587190ebb",
    "blood": "94a976eface5c6d2aa6e47ecc67791e0efbd041c6cc01b56c430428855e3d654",
    "std-store": "62e6680d062f48ac47656ea7ce9c7abfd2a104393e13d3e6e5a713933c87d5a1",
    "rattle": "49a6dd26898f02f8bb9246bb3ecb547da404076d3b396b8555c92532fe9a9c2f",
    "build.sh": "30535116c62c43ed5c04d23bd080653243a4a700508d8865b8e71cd4c7e073f3",
    "std": "495af97291ad9d762a17323ddd34fc1b8f23a58ab5b5bee7055abb8d3d4f990b",
}

# Edits target disposable copies of the actual implementation. The expected
# first action and failure kind are fixed before compiling any mutation.
MUTANTS = {
    "cut": (0, 0, "Output", "if self.over_budget() {\n            None",
            "if self.over_budget() {\n            Some(Verdict::EmptyId)"),
    "free refusal": (1, 0, "Drift", "self.spent += 1;", "if id.len() > 0 { self.spent += 1; }"),
    "empty": (1, 0, "Output", "return Verdict::EmptyId;", "return Verdict::Duplicate { id: String::from(id) };"),
    "duplicate": (2, 1, "Output", "return Verdict::Duplicate { id: String::from(id) };", "return Verdict::EmptyId;"),
    "unknown": (1, 7, "Drift", "None => Verdict::Unknown { id: String::from(id), name: String::from(name) },",
                "None => Verdict::Run { id: String::from(id), program: String::new(), arguments: String::new() },"),
    "reservation": (1, 1, "Drift", "self.pending.push(Pending { id: call_id.clone() });", ""),
    "remove": (1, 10, "Drift", "let _dropped: Pending = self.pending.remove(index);", ""),
    "unmatched": (0, 9, "Output", "false\n    }\n\n    /// The budget invariant",
                  "true\n    }\n\n    /// The budget invariant"),
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree(folder):
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    return hashlib.sha256(b"".join(str(p.relative_to(folder)).encode() + b"\0" + bytes.fromhex(sha(p))
                                   for p in files)).hexdigest()


def copy_verify(source, destination):
    destination.mkdir(parents=True)
    for path in source.glob("*.blood"):
        shutil.copyfile(path, destination / path.name)
    require(tree(destination) == PINS["verify"], "unexpected Blood pkg/verify sources")


def mutate(source, old, new):
    require(source.count(old) == 1, "mutation no longer has exactly one target")
    return source.replace(old, new)


def histories(limit):
    return [str(limit) + "".join(ops) for depth in range(5) for ops in itertools.product(OPS, repeat=depth)]


def observations(inputs, output):
    rows = {}
    for case, line in zip(inputs, output.splitlines(), strict=True):
        match = re.fullmatch(r"([0-3]) ([0-9]) ([0-9]{1,4}) (Reset|Cut|Empty|Duplicate|Unknown|Run|Done|Missing)", line)
        if not match or (match[4] == "Reset") != (len(case) == 1):
            raise ValueError(f"invalid probe observation at {case}")
        observed = ((int(match[1]), int(match[2]), int(match[3])), match[4])
        require(rows.setdefault(case, observed) == observed, f"inconsistent repeat at {case}")
    return rows


def transitions(rows):
    """Group measurements by observed pre-state. Never infer a missing verdict."""
    table = {}
    for case, observed in rows.items():
        if len(case) == 1:
            continue
        before = rows[case[:-1]][0]
        replies = table.setdefault(before, {})
        require(replies.setdefault(case[-1], observed) == observed, f"inconsistent observation at {case}")
    return table


def dispatch_cells(budget, steps):
    """Classify proposal prefixes only. No grades, execution or cost data enter the comparison."""
    cells, pending, unknown = set(), set(), set()
    for i, (new_batch, key, registered) in enumerate(steps):
        if new_batch:
            pending.clear()
            unknown.clear()
        status = "empty" if not key else "pending" if key in pending else "unknown-only" if key in unknown else "fresh"
        cells.add((min(2, budget - i), status, registered))
        if i == budget:
            break
        if key:
            (pending if registered else unknown).add(key)
    return cells


def existing_coverage():
    _, runs = pilot()
    historical = set()
    for run in runs.values():
        if run is not None:
            historical.update(dispatch_cells(run.witness.budget, run.witness.steps))
    with tempfile.TemporaryDirectory() as tmp:
        commands = [cmd.split() for cmd, _ in guard_checks(Project(Path(tmp)), False)]
    batches = [int(cmd[1]) for cmd in commands if cmd[0] == "batch"]
    require(len(batches) == 1, "expected one startup batch in an empty project")
    calls = [cmd for cmd in commands if cmd[0] == "call"]
    startup = dispatch_cells(batches[0], [Step(i == 0, int(k), name in TOOLS) for i, (_, k, name) in enumerate(calls)])
    return {"pilot_prefixes": len(historical), "startup": len(startup), "union": len(historical | startup)}


def conditions(rows):
    """Shortest prefixes for the 24 dispatch conditions, including gate-only cuts."""
    cases = []
    for room in range(3):
        for prefix, pending, calls in [("", 0, "ag"), ("", 0, "bh"), ("b", 1, "bh"), ("h", 0, "bh")]:
            limit = room + len(prefix)
            before = str(limit) + prefix
            require(rows[before][0] == (limit, len(prefix), pending), "dispatch prefix did not reach its state")
            if prefix == "h":
                require(rows[before][1] == "Unknown", "expected previous unknown-tool refusal")
            for op in calls:
                case = before + op
                require((rows[case][1] == "Cut") == (room == 0), "wrong cutoff")
                cases.append(case)
    cells = set()
    for case in cases:
        steps = [Step(i == 0, OPS.index(op) % 3, op < "g") for i, op in enumerate(case[1:])]
        cells.update(dispatch_cells(int(case[0]), steps))
    require(len(set(cases)) == len(cells) == 24, "missing dispatch conditions")
    return cases


def measure(folder, kit, source, limits, *, longer=False):
    (folder / "tool_loop.rt").write_text(source, encoding="utf-8")
    exe = folder / "probe"
    subprocess.run([kit / "build.sh", folder / "probe.rt", exe], check=True, cwd=folder,
                   env={"PATH": "/usr/bin:/bin"}, timeout=120)
    inputs = [case for cap in limits for case in histories(cap)]
    if longer:
        rng = random.Random(SEED)
        for cap in limits:
            for _ in range(16):
                ops = "".join(rng.choices(OPS, k=32))
                inputs.extend(str(cap) + ops[:n] for n in range(5, 33))
    raw = subprocess.check_output([exe], text=True, input="\n".join(inputs) + "\n", env={}, cwd=folder, timeout=60)
    return observations(inputs, raw)


def literal(st):
    return "state(%d, %d, %d)" % st


def blood_test(name, cap, rows, table, fault=None):
    # Only parsed decimal fields and the closed verdict vocabulary reach Blood.
    root = literal(rows[str(cap)][0])
    lines = [f'test "{name}" {{', f"    let sut = recorded({root}, ["]
    for before, replies in sorted(table.items()):
        if before[0] != cap:
            continue
        require(set(replies) == set(OPS), "incomplete transition row")
        values = [f"result({literal(replies[op][0])}, .{replies[op][1]})" for op in OPS]
        lines.append(f"        row({literal(before)}, [" + ", ".join(values) + "]),")
    lines.append("    ])")
    if fault is None:
        lines.append(f"    compare({cap}, {STATES[cap]}, mut sut, true).assert_proved()")
    else:
        action, kind = fault
        lines.append(f"    let proof = compare({cap}, {STATES[cap]}, mut sut, false)")
        lines.append(f'    verify.breaks("{name}", proof, .{{ op: .Some("action-{action}"), '
                     f'kind: .Some(.Conform{kind}) }}).assert_caught()')
    return "\n".join([*lines, "}", ""])


def check_report(report, names, engine):
    require(report.get("ok") is True and report["target"] == TARGET
            and all(report[k] == len(names) for k in ("executed", "picked", "passed"))
            and all(report[k] == 0 for k in ("failed", "skipped", "refused"))
            and sorted((c["name"], c["engine"]) for c in report["choices"]) ==
            sorted(("openrattle.loop." + name, engine) for name in names), "incomplete Blood comparison")


def run(blood, source, kit, engine):
    start = time.monotonic()
    blood, kit = blood.resolve(), kit.resolve()
    store = blood.parent / "std-store"
    require(sha(blood) == PINS["blood"] and tree(store) == PINS["std-store"], "unexpected Blood toolchain")
    require(sha(kit / "rattle") == PINS["rattle"] and sha(kit / "build.sh") == PINS["build.sh"]
            and tree(kit / "std") == PINS["std"], "unexpected Rattle preview kit")
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        root = base / "lab"
        copy_verify(source / "pkg/verify", root / "pkg/verify")
        app = root / "openrattle"
        app.mkdir()
        shutil.copyfile(HERE / "workspace.blood", root / "workspace.blood")
        shutil.copyfile(HERE / "package.blood", app / "package.blood")
        shutil.copyfile(HERE / "probe.rt", base / "probe.rt")
        shutil.copyfile(SOURCE / "message.rt", base / "message.rt")
        code = (SOURCE / "tool_loop.rt").read_text(encoding="utf-8")
        rows = measure(base, kit, code, range(4), longer=True)
        table = transitions(rows)
        cases = conditions(rows)
        counts = [sum(state[0] == cap for state in table) for cap in range(4)]
        require(counts == STATES, "unexpected observed state counts")
        tests = {f"budget {cap}": blood_test(f"budget {cap}", cap, rows, table) for cap in range(4)}
        for name, (cap, action, kind, old, new) in MUTANTS.items():
            changed = measure(base, kit, mutate(code, old, new), [cap])
            tests[name] = blood_test(name, cap, changed, transitions(changed), (action, kind))
        model = (HERE / "model.blood").read_text(encoding="utf-8")
        (app / "loop_tests.blood").write_text(model + "\n" + "\n".join(tests.values()), encoding="utf-8")
        env = {k: os.environ[k] for k in ("PATH", "HOME", "LD_LIBRARY_PATH", "BLOOD_CC") if k in os.environ}
        env.update(BLOOD_STD_STORE=str(store), BLOOD_CACHE_DIR=str(base / "cache"), BLOOD_NO_VERDICT_CACHE="1")
        proc = subprocess.run([blood, "test", "openrattle/", "--engine", engine, "--json"], cwd=root,
                              env=env, text=True, capture_output=True, timeout=150)
        if proc.returncode:
            try:
                choices = json.loads(proc.stdout)["choices"]
                details = [(c["name"], c["observation"]["detail"] or c["refusal"]) for c in choices
                           if c["refusal"] or c["observation"]["stop"] != "Complete"]
            except (ValueError, KeyError, TypeError):
                details = proc.stderr + proc.stdout
            raise ValueError(f"Blood tests failed ({proc.returncode}): {str(details)[:2500]}")
        report = json.loads(proc.stdout, object_pairs_hook=unique_fields)
        check_report(report, list(tests), engine)
        for verb in ("check", "lint"):
            subprocess.run([blood, verb, "openrattle/", "--frozen"], cwd=root, check=True, env=env,
                           timeout=90, stdout=subprocess.DEVNULL)
    return {"engine": engine, "target": report["target"], "compiler": report["compiler_hash"],
            "states": counts, "edges": sum(map(len, table.values())), "depth": [1, 2, 3, 4],
            "histories": sum(len(k) <= 5 for k in rows), "seed": SEED, "long_histories": sum(len(k) == 33 for k in rows),
            "conditions": len(cases), "existing_conditions": existing_coverage(), "witnesses": cases,
            "caught": list(MUTANTS), "seconds": round(time.monotonic() - start, 2)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blood", type=Path, required=True, help="trusted v0.0.23 blood executable")
    parser.add_argument("--source", type=Path, required=True, help="v0.0.23 checkout containing pkg/verify")
    parser.add_argument("--kit", type=Path, required=True, help="trusted x86-64 Linux Rattle preview kit")
    parser.add_argument("--engine", choices=["vm", "native"], default="vm")
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.blood, args.source, args.kit, args.engine), indent=2))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
