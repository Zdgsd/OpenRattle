"""Compare native decisions to the replay model before releasing any tool in a batch."""
import os
import subprocess
from itertools import product
from pathlib import Path

from benchmark.replay import Step, Witness, decision, project, read_witness
from benchmark.replay_checks import check_antt

from .state import MAX_BATCH

ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / ("runtime/gate" if (ROOT / "runtime").is_dir() else "bazel-bin/gate")
STAMP = "src-84206f3683e9863fa6b36ad2603925dcde76001f6a97e32112480b8f396e57ec"
TOOLS = ("list", "read", "search", "edit", "test")
LABEL = {"duplicate": "Repeated pending call ID", "empty_id": "Missing call ID",
         "cut": "Tool limit reached", "unknown": "Unrecognized tool"}


def dispatch(cap, steps, names):
    """Each command has one expected response, except batch initialization."""
    yield f"batch {cap}", None
    pending = set()
    for i, (step, name) in enumerate(zip(steps, names, strict=True)):
        expected = decision(step, pending, i, cap)
        if expected == "run":
            pending.add(step.key)
        # Neither arbitrary tool names nor IDs can introduce protocol tokens.
        yield f"call {step.key} {name if name in TOOLS else 'unknown'}", expected


def replay_cases(cases):
    for case in cases:
        for sample in (case, read_witness(case.contrast().export())):
            names = ("read" if step.registered else "unknown" for step in sample.steps)
            yield from dispatch(sample.budget, sample.steps, names)


def evidence_check(current, success, exercised):
    verdict = "VerificationIncomplete"
    if current and not success:
        verdict = "VerificationFailed"
    elif current and exercised:
        verdict = "CandidateReady"
    return f"evidence {int(current)} {int(success)} {int(exercised)}", verdict


def execution_check(phase, action, same, live):
    allowed = same and phase == action and (phase in (2, 3) or (phase == 1 and live))
    return f"advance {phase} {action} {int(same)} {int(live)}", "allow" if allowed else "deny"


def promotion_check(ready, passed, current, approved):
    bits = (ready, passed, current, approved)
    return "promote " + " ".join(str(int(b)) for b in bits), "allow" if all(bits) else "deny"


def repair_check(repairs, fresh, room):
    allowed = repairs < 2 and fresh and room
    return f"repair {repairs} {int(fresh)} {int(room)}", "allow" if allowed else "deny"


# Minimum remaining attempts after the proposal, including room for an answer.
PHASES = ("edit", "test", "answer")
ACTIONS = ("other", "read", "edit", "test")


def reserve_check(left, phase, action):
    p, a = PHASES.index(phase), ACTIONS.index(action)
    minimum = ((4, 3, 2, 4), (2, 2, 2, 1), (1, 1, 2, 1))[p][a]
    return f"reserve {min(left, 4)} {p} {a}", "allow" if left >= minimum else "deny"


def group_check(size, independent, admitted):
    allowed = 2 <= size <= 4 and independent and admitted
    return f"group {size} {int(independent)} {int(admitted)}", "allow" if allowed else "deny"


def publish_check(complete, matched, current):
    allowed = complete and matched and current
    return f"publish {int(complete)} {int(matched)} {int(current)}", "allow" if allowed else "deny"


def guard_checks(state, early):
    # Exercise each real name and the refusal paths even on an empty project.
    n = len(TOOLS)
    steps = [Step(i == 1, i, True) for i in range(1, n + 1)]
    steps.extend([Step(False, 0, True), Step(False, 1, True), Step(False, n + 1, False), Step(False, n + 2, True)])
    yield from dispatch(n + 3, steps, (*TOOLS, "edit", "read", "unknown", "test"))
    yield from replay_cases(state.cases)
    for phase, action, same, live in product(range(5), range(5), (False, True), (False, True)):
        yield execution_check(phase, action, same, live)
    for bits in product((False, True), repeat=3):
        yield evidence_check(*bits)
        yield publish_check(*bits)
    for size, independent, admitted in product(range(6), (False, True), (False, True)):
        yield group_check(size, independent, admitted)
    for bits in product((False, True), repeat=4):
        yield promotion_check(*bits)
    for repairs, fresh, room in product(range(4), (False, True), (False, True)):
        yield repair_check(repairs, fresh, room)
    for left, phase, action in product(range(5), PHASES, ACTIONS):
        yield reserve_check(left, phase, action)
    for approved in (0, 1):
        for current in (0, 1):
            yield f"apply {approved} {current}", "allow" if approved and current else "deny"
    for approved in state.conflicts:
        yield f"apply {int(approved)} 0", "deny"
        yield "apply 1 1", "allow"
    for mode in (0, 1):
        for n in range(1, 6):
            yield f"reads {n} {mode}", "pause" if n >= 4 - mode else "continue"
    for n in state.answered:
        yield f"reads {n} {int(early)}", "continue"
    for n in state.stalls:
        # Replay the original intervention and its nearest passing input.
        yield f"reads {n} {int(n == 3)}", "pause"
        yield f"reads {n-1} {int(n == 3)}", "continue"
    if early:
        yield "reads 4 1", "pause"


def model_checker():
    # Never discover a compiler or run a program from the target project.
    bundled = ROOT / "runtime/antt"
    if bundled.parent.is_dir():
        checker, lib = bundled / "bin/antt", bundled / "lib"
    elif os.environ.get("ANTTPATH"):
        checker = Path(os.environ["ANTTPATH"])
        if not checker.is_absolute():
            raise ValueError("ANTTPATH must name an absolute, trusted checker path")
        lib = ROOT.parent / "rattle-fork/antt/lib"
    else:
        return None
    result = subprocess.run([checker, "--version"], capture_output=True, env={}, cwd="/", timeout=5)
    if result.returncode or (STAMP + ".bid-").encode() not in result.stdout:
        raise RuntimeError("Unexpected AnTT build. Check the OpenRattle installation.")

    def verify(cases):
        if cases:
            check_antt(cases, checker=checker, lib=lib, quiet=True)

    return verify


class Policy:
    def __init__(self, state, tell, binary=GATE, verify=None):
        self.state = state
        self.tell = tell
        self.binary = binary
        self.verify = verify
        self.check(state.early)
        if verify:
            verify(state.cases)

    def run(self, checks):
        lines, expected = [], []
        for command, verdict in checks:
            lines.append(command)
            if verdict:
                expected.append(verdict)
        if not self.binary.is_file():
            raise RuntimeError("Missing native gate. Build //:gate or use the complete OpenRattle bundle.")
        result = subprocess.run([self.binary], input=("\n".join(lines) + "\n").encode("ascii"),
                                capture_output=True, timeout=5, env={}, cwd="/")
        # A missing final LF or a different separator is a malformed gate reply.
        if result.returncode or result.stdout != "".join(v + "\n" for v in expected).encode("ascii"):
            raise RuntimeError("Rattle policy check failed. Stopped before releasing this operation.")
        return expected

    def check(self, early):
        self.run(guard_checks(self.state, early))

    def evidence(self, current, success, exercised):
        return self.run([evidence_check(current, success, exercised)])[0]

    def may_advance(self, phase, action, same, live):
        return self.run([execution_check(phase, action, same, live)]) == ["allow"]

    def may_promote(self, ready, passed, current, approved):
        return self.run([promotion_check(ready, passed, current, approved)]) == ["allow"]

    def may_repair(self, repairs, fresh, room):
        return self.run([repair_check(repairs, fresh, room)]) == ["allow"]

    def leaves_room(self, left, phase, action):
        return self.run([reserve_check(left, phase, action)]) == ["allow"]

    def may_group(self, size, independent, admitted):
        return self.run([group_check(size, independent, admitted)]) == ["allow"]

    def may_publish(self, complete, matched, current):
        return self.run([publish_check(complete, matched, current)]) == ["allow"]

    def batch(self, calls, budget):
        if not 1 <= len(calls) <= MAX_BATCH or not 1 <= budget <= MAX_BATCH:
            raise ValueError("invalid batch size or remaining budget")
        keys = {}
        names = [call["function"]["name"] for call in calls]
        steps = tuple(project(keys, c["id"], names[i], i == 0, TOOLS) for i, c in enumerate(calls))
        verdicts = self.run(dispatch(budget, steps, names))
        for i, reason in enumerate(verdicts):
            if reason in ("cut", "empty_id", "duplicate"):
                case = read_witness(Witness(budget, steps[:i+1], reason).export())
                if case not in self.state.cases:
                    self.run(replay_cases([case]))
                    if self.verify:
                        self.verify([case])
                    self.state.observe(self.state.cases, case)
                    self.tell(f"{LABEL[reason]}. Saved a local regression case and checked its contrast.")
                break  # v1 records only the first difference of this batch.
        return verdicts

    def may_apply(self, approved, current):
        expected = "allow" if approved and current else "deny"
        actual = self.run([(f"apply {int(approved)} {int(current)}", expected)])
        if not current:
            if self.state.observe(self.state.conflicts, approved):
                self.check(self.state.early)
                self.tell("Saved and replayed a file conflict case. No file contents were stored.")
        return actual == ["allow"]

    def pause(self, streak):
        early = self.state.early
        verdict = "pause" if streak >= 4 - early else "continue"
        return self.run([(f"reads {streak} {int(early)}", verdict)]) == ["pause"]

    def propose(self):
        if self.state.early:
            return "The earlier pause is active. Use /guard reset to return to four rounds."
        if 4 not in self.state.stalls:
            return "Pause after four identical read-only rounds. No stalled run recorded."
        if not self.state.can_tighten:
            return "Kept four rounds: a past turn answered after three identical reads."
        self.check(True)
        return "Earlier pause passed local replay. Use /guard enable to pause after three rounds."

    def select(self, early, confirm):
        if early and not self.state.can_tighten:
            return self.propose()
        self.check(early)
        if not confirm(f"Pause after {4 - early} identical read-only rounds in this project?"):
            return "Policy unchanged."
        self.state.early = early
        self.state.save()
        return "Read policy saved."
