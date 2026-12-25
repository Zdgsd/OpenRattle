"""Two independent checks of the projected pilot examples. No raw text is compiled."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROOF = ROOT / "benchmark" / "proof"
REASONS = {"cut": "cut", "duplicate": "duplicate", "empty_id": "empty"}
MODEL = {"Step", "Gate", "Comparison", "pending", "first", "needed", "fits", "bound",
         "duplicate_example", "contrast_example"}


def examples(witnesses):
    for i, witness in enumerate(witnesses):
        yield f"observed_{i}", witness
        contrast = witness.contrast()
        if contrast:
            yield f"contrast_{i}", contrast


def boolean(value):
    return "true" if value else "false"


def antt_source(runs):
    """Quantify over the unobserved suffix and every compatible budget."""
    lines = [(PROOF / "Lib.antt").read_text()]
    for name, w in examples(runs):
        steps = [f"({boolean(start)}, {key:d}, {boolean(known)})" for start, key, known in w.steps]
        if w.reason == "cut":
            if w.budget != len(steps) - 1:
                raise ValueError("cut position must equal budget")
            cap, binder, arg = str(w.budget), "", ""
        else:
            if w.budget < len(steps):
                raise ValueError("insufficient budget for declared prefix")
            # Pattern matching on suc consumes the known prefix and leaves
            # extra entirely unconstrained. `bound` proves necessity.
            cap = "(suc " * len(steps) + "extra" + ")" * len(steps)
            binder, arg = "(extra : ℕ) → ", " extra"
        lines.append(f"-- {name}: cap {w.budget:d}, {len(steps)} call(s)")
        if w.reason:
            tail = " ∷ ".join([*steps, "tail"])
            verdict = f"change {len(steps) - 1} {REASONS[w.reason]} {boolean(w.steps[-1].registered)}"
            lines.append(f"{name} : {binder}(tail : List Step) → first {cap} 0 [] ({tail}) ≡ {verdict}")
            lines.append(f"{name}{arg} tail = refl\n")
        else:
            batch = "[ " + ", ".join(steps) + " ]" if steps else "[]"
            lines.append(f"{name} : {binder}first {cap} 0 [] {batch} ≡ agree")
            lines.append(f"{name}{arg} = refl\n")
    return "\n".join(lines)


def checked(argv):
    proc = subprocess.run(argv, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if proc.returncode:
        raise ValueError(f"{Path(argv[0]).name} failed ({proc.returncode}): {proc.stdout[:1500]}")
    return proc.stdout


def check_antt(runs, *, checker=None, lib=None, quiet=False):
    lib = lib or ROOT.parent / "rattle-fork" / "antt" / "lib"
    checker = checker or os.environ.get("ANTTPATH", str(lib.parent / "target" / "release" / "antt"))
    checker = Path(shutil.which(checker) or checker).resolve()
    project = json.loads((PROOF / "antt-project.json").read_text())
    project["mounts"] = {"std": str(lib.resolve()), "native": str((lib / "native").resolve())}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "Lib.antt"
        path.write_text(antt_source(runs))
        (path.parent / "antt-project.json").write_text(json.dumps(project))
        proc = subprocess.run([checker, "report", "--no-cache", path], text=True, env={},
                              cwd=tmp, timeout=60, capture_output=True)
        expected = MODEL | {name for name, _ in examples(runs)}
        try:
            report = json.loads(proc.stdout)
            rows = report["declarations"]
            bad = [d["name"] for d in rows if d["assumed"] is not False or d["kernel_checked"] is not True
                   or d["status"] != "admitted" or d["depends_on_holes"] or d["depends_on_unadmitted"]]
            names = {d["name"] for d in rows}
            accepted = report["verdict"] == "accepted"
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"invalid AnTT report: {proc.stderr[:500]}") from exc
        if proc.returncode or not accepted or bad or names != expected or len(rows) != len(expected):
            raise ValueError(f"AnTT rejected replay: {bad or sorted(expected ^ names)}")
        if not quiet:
            print(f"AnTT: {len(expected)} declaration(s) admitted, 0 rejected, 0 with holes "
                  f"(includes {len(MODEL)} model declarations).", file=sys.stderr)


def check_rattle(runs, kit):
    """Exercise dispatch, turn and complete using only sanitized test values."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for module in ("tool_loop.rt", "message.rt"):
            shutil.copyfile(ROOT / "src" / module, root / module)
        lines = [(PROOF / "replay.rt").read_text()]
        names = []
        for name, w in examples(runs):
            steps = []
            for start, key, known in w.steps:
                identity = f"{key:d}" if key else ""
                steps.append(f'({boolean(start)}, "{identity}", {boolean(known)})')
            reason = w.reason or "agree"
            if reason != "agree" and reason not in REASONS:
                raise ValueError("unexpected decision")
            lines.append(f'fn {name}() {{ check({w.budget:d}, &[{", ".join(steps)}], "{reason}"); }}')
            names.append(name)
        lines.append("fn main() {")
        lines.extend(f"    {name}();" for name in names)
        lines.append("}")
        (root / "replay.rt").write_text("\n".join(lines))
        checked([kit.resolve() / "build.sh", root / "replay.rt", root / "replay"])
        checked([root / "replay"])
        print(f"Rattle: {len(names)} examples passed on src/tool_loop.rt (runtime test only).",
              file=sys.stderr)
