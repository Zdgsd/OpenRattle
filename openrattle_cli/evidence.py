"""Current Python change evidence and historical replay. Neither grants approval."""
from benchmark.replay import require

from . import runner
from .policy import evidence_check
from .runner import TestReceipt, file_id, snapshot_id, sources
from .state import digest
from .workspace import Refused


def replay_check(request):
    """Reconstruct the three gate inputs from a complete, answered Python change record."""
    end = request["end"]
    before, after = {}, {}
    candidate = None
    continuous = True
    run = None
    for op in request["calls"]:
        events = op["events"]
        require(events[-1] in ("read-only", "refused", "invalid", "cancelled", "completed")
                or events[-1].startswith("refused-"), "unfinished operation in an answered change")
        if op["tool"] == "test" and not events[0].startswith("refused-"):
            run = op if events[-1] == "completed" and "code" in op["result"] else None
        elif op["tool"] == "restore" and op.get("result") == {"outcome": "applied"}:
            target = op["target"]
            for path, (original, restored) in target["files"].items():
                require(path.endswith(".py"), "non-Python restore in journal")
                before[path], after[path] = original, restored
            candidate = target["candidate"]
            run = None
        elif op["tool"] == "edit" and op.get("result") == {"outcome": "applied"}:
            target = op["target"]
            path = target["path"]
            require(path.endswith(".py"), "non-Python change in journal")
            if candidate is not None and candidate != target["snapshot"]:
                continuous = False
            candidate = target["candidate"]
            before.setdefault(path, target["before"])
            after[path] = target["after"]
            run = None
    observed = end.get("observed")
    current = (run is not None and continuous and candidate == run["target"]["snapshot"] and before != after and observed == {
        "snapshot": run["target"]["snapshot"], "reviewed": digest(after)})
    result = run["result"] if run else {}
    check = evidence_check(current, result.get("code") == 0, bool(result.get("tests")))
    require(check[1] == end["decision"], "journal decision disagrees with recorded evidence")
    return check


class ChangeEvidence:
    def __init__(self):
        self.reviewed: dict[str, tuple[bytes | None, bytes]] = {}
        self.in_scope = True
        self.candidate: str | None = None
        self.continuous = True
        self.receipt: TestReceipt | None = None
        self.observed: dict | None = None
        self.missing = "no completed test run"

    def applied(self, change, target):
        if self.receipt:
            self.receipt = None
            self.missing = "edited after the test run; run tests again"
        if not change.path.endswith(".py") or (len(self.reviewed) >= 512 and change.path not in self.reviewed):
            self.in_scope = False
            return
        if self.candidate is not None and target["snapshot"] != self.candidate:
            self.continuous = False
        self.candidate = target.get("candidate")
        # Keep the first reviewed input and the latest reviewed output, even
        # when intermediate edits have fallen off the session undo stack.
        if change.path in self.reviewed:
            before = self.reviewed[change.path][0]
        else:
            before = file_id(change.before) if change.before else None
        self.reviewed[change.path] = (before, file_id(change.after))

    def restored(self, changes, target):
        self.testing()
        self.candidate = target["candidate"]
        self.reviewed = {p: (file_id(c.before) if c.before else None, file_id(c.after)) for p, c in changes.items()}

    def testing(self):
        # A declined, refused or interrupted retry cannot revive an older pass.
        self.receipt = None
        self.missing = "no completed result for the latest test request"

    def changed(self):
        return any(before != after for before, after in self.reviewed.values())

    def gap(self, workspace):
        self.observed = None
        if not self.in_scope:
            return "edits outside the Python test snapshot"
        if not self.changed():
            return "no reviewed net Python change"
        if self.receipt is None:
            return self.missing
        if not self.continuous or (self.candidate is not None and self.receipt.snapshot != self.candidate):
            return "Python snapshot changed outside reviewed edits; start a fresh request"
        if self.receipt.recipe != runner.recipe_id():
            # Leave observed unset so replay keeps this decision even if the recipe changes again.
            return "Test recipe changed since testing; run tests again"
        try:
            files = sources(workspace)
        except (OSError, Refused):
            return "cannot recheck the Python snapshot"
        self.observed = {"snapshot": snapshot_id(files), "reviewed": digest({
            path: file_id(files[path]).hex() for path in self.reviewed if path in files})}
        if self.observed["snapshot"] != self.receipt.snapshot:
            return "Python snapshot changed since testing"
        for path, (_, after) in self.reviewed.items():
            if path not in files or file_id(files[path]) != after:
                return "tested snapshot differs from reviewed edits"
        return ""

    def assess(self, workspace):
        gap = self.gap(workspace)
        receipt = self.receipt
        success = receipt is not None and receipt.code == 0
        exercised = receipt is not None and bool(receipt.tests)
        verdict = workspace.policy.evidence(not gap, success, exercised)
        if gap or receipt is None:
            return verdict, gap
        tests = receipt.tests
        count = "test count unconfirmed" if tests is None else f"{tests} test{'' if tests == 1 else 's'}"
        return verdict, f"unittest · {count} · exit {receipt.code} · snapshot {receipt.snapshot}"
