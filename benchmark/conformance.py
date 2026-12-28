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
from collections import deque
from pathlib import Path
from statistics import median

from benchmark.replay import Step, decision, pilot, require, unique_fields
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
# shortest path from reset and failure kind are fixed before either checker runs.
MUTANTS = {
    "cut": ("0a", "Output", "if self.over_budget() {\n            None",
            "if self.over_budget() {\n            Some(Verdict::EmptyId)"),
    "free refusal": ("1a", "Drift", "self.spent += 1;", "if id.len() > 0 { self.spent += 1; }"),
    "empty": ("1a", "Output", "return Verdict::EmptyId;", "return Verdict::Duplicate { id: String::from(id) };"),
    "duplicate": ("2bb", "Output", "return Verdict::Duplicate { id: String::from(id) };", "return Verdict::EmptyId;"),
    "unknown": ("1h", "Drift", "None => Verdict::Unknown { id: String::from(id), name: String::from(name) },",
                "None => Verdict::Run { id: String::from(id), program: String::new(), arguments: String::new() },"),
    "reservation": ("1b", "Drift", "self.pending.push(Pending { id: call_id.clone() });", ""),
    "remove": ("1bk", "Drift", "let _dropped: Pending = self.pending.remove(index);", ""),
    "unmatched": ("0j", "Output", "false\n    }\n\n    /// The budget invariant",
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


def reference(state, op):
    """Extend the replay dispatch rule with ordered reservations and completion."""
    cap, spent, encoded = state
    pending = list(map(int, str(encoded))) if encoded else []
    action = OPS.index(op)
    key = action % 3
    if action >= 9:
        if key not in pending:
            return state, "Missing"
        pending.remove(key)
        verdict = "Done"
    else:
        outcome = decision(Step(False, key, action < 6), pending, spent, cap)
        if outcome == "cut":
            return state, "Cut"
        spent += 1
        if outcome == "run":
            pending.append(key)
        verdict = "Empty" if outcome == "empty_id" else outcome.capitalize()
    return (cap, spent, int("".join(map(str, pending)) or "0")), verdict


def diagnose(cap, initial, table):
    """Breadth first, with OPS as the tie-breaker. State drift takes precedence."""
    require(initial == (cap, 0, 0), "unexpected reset state")
    queue = deque([(initial, str(cap))])
    seen = {initial}
    while queue:
        state, path = queue.popleft()
        replies = table.get(state, {})
        require(set(replies) == set(OPS), f"incomplete transition row at {path}")
        for op in OPS:
            after, verdict = reference(state, op)
            observed, output = replies[op]
            if observed != after:
                return path + op, "Drift"
            if output != verdict:
                return path + op, "Output"
            if after not in seen:
                seen.add(after)
                queue.append((after, path + op))
    require(len(seen) == STATES[cap] == len(table), "unexpected reachable states")
    return None


def check_python(samples):
    diagnostics = {}
    for name, (cap, initial, table) in samples.items():
        found = diagnose(cap, initial, table)
        expected = MUTANTS[name][:2] if name in MUTANTS else None
        require(found == expected, f"Python {name}: got {found}, expected {expected}")
        if found:
            diagnostics[name] = {"path": found[0], "kind": found[1]}
    return diagnostics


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


def measure(folder, kit, source, limits, digest, *, longer=False):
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
    batch = "\n".join(inputs) + "\n"
    raw = subprocess.check_output([exe], text=True, input=batch, env={}, cwd=folder, timeout=60)
    digest.update(batch.encode() + b"\0" + raw.encode() + b"\0")
    return observations(inputs, raw)


def literal(st):
    return "state(%d, %d, %d)" % st


def blood_test(name, cap, initial, table):
    # Only parsed decimal fields and the closed verdict vocabulary reach Blood.
    root = literal(initial)
    lines = [f'test "{name}" {{', f"    let sut = recorded({root}, ["]
    for before, replies in sorted(table.items()):
        require(set(replies) == set(OPS), "incomplete transition row")
        values = [f"result({literal(replies[op][0])}, .{replies[op][1]})" for op in OPS]
        lines.append(f"        row({literal(before)}, [" + ", ".join(values) + "]),")
    lines.append("    ])")
    if name not in MUTANTS:
        lines.append(f"    compare({cap}, {STATES[cap]}, mut sut, true).assert_proved()")
    else:
        path, kind = MUTANTS[name][:2]
        steps = [OPS.index(op) for op in path[1:]]
        lines.append(f"    let proof = compare({cap}, {STATES[cap]}, mut sut, false)")
        lines.append(f'    verify.breaks("{name}", proof, .{{ op: .Some("action-{steps[-1]}"), '
                     f'kind: .Some(.Conform{kind}) }}).assert_caught()')
        lines.append("    if proof is verify.Proof.Violated { witness: verify.Witness.Edge { steps, .. }, .. } {")
        lines.append(f"        assert steps.len() == {len(steps)}")
        lines.extend(f"        assert steps[{i}] == {op}" for i, op in enumerate(steps))
        lines.append("    } else { assert false }")
    return "\n".join([*lines, "}", ""])


def check_report(report, names, engine):
    require(report.get("ok") is True and report["target"] == TARGET
            and all(report[k] == len(names) for k in ("executed", "picked", "passed"))
            and all(report[k] == 0 for k in ("failed", "skipped", "refused"))
            and sorted((c["name"], c["engine"]) for c in report["choices"]) ==
            sorted(("openrattle.loop." + name, engine) for name in names), "incomplete Blood comparison")


def collect(kit):
    kit = kit.resolve()
    require(sha(kit / "rattle") == PINS["rattle"] and sha(kit / "build.sh") == PINS["build.sh"]
            and tree(kit / "std") == PINS["std"], "unexpected Rattle preview kit")
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        shutil.copyfile(HERE / "probe.rt", base / "probe.rt")
        shutil.copyfile(SOURCE / "message.rt", base / "message.rt")
        code = (SOURCE / "tool_loop.rt").read_text(encoding="utf-8")
        rows = measure(base, kit, code, range(4), digest, longer=True)
        table = transitions(rows)
        cases = conditions(rows)
        samples = {}
        for cap in range(4):
            subset = {s: replies for s, replies in table.items() if s[0] == cap}
            samples[f"budget {cap}"] = (cap, rows[str(cap)][0], subset)
        counts = [len(subset) for _, _, subset in samples.values()]
        require(counts == STATES, "unexpected observed state counts")
        for name, (path, _, old, new) in MUTANTS.items():
            cap = int(path[0])
            changed = measure(base, kit, mutate(code, old, new), [cap], digest)
            samples[name] = (cap, changed[str(cap)][0], transitions(changed))
    return samples, {"inputs": digest.hexdigest(), "states": counts, "edges": sum(map(len, table.values())),
                     "histories": sum(len(k) <= 5 for k in rows), "seed": SEED,
                     "long_histories": sum(len(k) == 33 for k in rows), "conditions": len(cases),
                     "existing_conditions": existing_coverage(), "witnesses": cases}


def check_blood(blood, source, engine, samples):
    tests = {name: blood_test(name, *sample) for name, sample in samples.items()}
    return run_blood(blood, source, engine, "model.blood", tests) | {"depth": [1, 2, 3, 4]}


def run_blood(blood, source, engine, model_file, tests):
    require(engine in ("vm", "native"), "expected vm or native Blood engine")
    blood = blood.resolve()
    store = blood.parent / "std-store"
    require(sha(blood) == PINS["blood"] and tree(store) == PINS["std-store"], "unexpected Blood toolchain")
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        root = base / "lab"
        copy_verify(source / "pkg/verify", root / "pkg/verify")
        app = root / "openrattle"
        app.mkdir()
        shutil.copyfile(HERE / "workspace.blood", root / "workspace.blood")
        shutil.copyfile(HERE / "package.blood", app / "package.blood")
        model = (HERE / model_file).read_text(encoding="utf-8")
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
    return {"engine": engine, "target": report["target"], "compiler": report["compiler_hash"]}


def run(blood, source, kit, engine, *, blood_first=False):
    start = time.monotonic()
    samples, report = collect(kit)
    timing = {"shared": round(1000 * (time.monotonic() - start), 3)}
    for checker in (("blood", "python") if blood_first else ("python", "blood")):
        then = time.monotonic()
        if checker == "python":
            report["diagnostics"] = check_python(samples)
        else:
            report.update(check_blood(blood, source, engine, samples))
        timing[checker] = round(1000 * (time.monotonic() - then), 3)
    return report | {"caught": list(MUTANTS), "timing_ms": timing, "seconds": round(time.monotonic() - start, 2)}


def compare(blood, source, kit, engine):
    """Measure six paired jobs. A changed observation invalidates the comparison."""
    trials = []
    baseline = {}
    for first in [False, True] * 3:
        report = run(blood, source, kit, engine, blood_first=first)
        timing = report.pop("timing_ms")
        report.pop("seconds")
        if not trials:
            baseline = report
        require(report == baseline, "observations or checker results changed between trials")
        for name in ("python", "blood"):
            timing[name + "_job"] = round(timing["shared"] + timing[name], 3)
        timing["combined_job"] = round(timing["python_job"] + timing["blood"], 3)
        trials.append({"first": "blood" if first else "python", **timing})
    medians = {k: round(median(t[k] for t in trials), 4) for k in trials[0] if k != "first"}
    return {**baseline, "trials_ms": trials, "median_ms": medians}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blood", type=Path, required=True, help="trusted v0.0.23 blood executable")
    parser.add_argument("--source", type=Path, required=True, help="v0.0.23 checkout containing pkg/verify")
    parser.add_argument("--kit", type=Path, required=True, help="trusted x86-64 Linux Rattle preview kit")
    parser.add_argument("--engine", choices=["vm", "native"], default="vm")
    parser.add_argument("--compare", action="store_true", help="repeat six times, alternating checker order")
    args = parser.parse_args()
    try:
        job = compare if args.compare else run
        print(json.dumps(job(args.blood, args.source, args.kit, args.engine), indent=2))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
