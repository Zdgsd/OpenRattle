"""Request-local evidence for review of Python edits. Never grants approval."""
import hashlib

from .runner import TestReceipt, snapshot_id, sources
from .workspace import Refused


class ChangeEvidence:
    def __init__(self):
        self.reviewed: dict[str, tuple[bytes | None, bytes]] = {}
        self.in_scope = True
        self.receipt: TestReceipt | None = None
        self.missing = "no completed test run"

    def applied(self, change):
        if self.receipt:
            self.receipt = None
            self.missing = "edited after the test run; run tests again"
        if not change.path.endswith(".py") or (len(self.reviewed) >= 512 and change.path not in self.reviewed):
            self.in_scope = False
            return
        # Keep the first reviewed input and the latest reviewed output, even
        # when intermediate edits have fallen off the session undo stack.
        if change.path in self.reviewed:
            before = self.reviewed[change.path][0]
        else:
            before = hashlib.sha256(change.before.text.encode()).digest() if change.before else None
        self.reviewed[change.path] = (before, hashlib.sha256(change.after.text.encode()).digest())

    def testing(self):
        # A declined, refused or interrupted retry cannot revive an older pass.
        self.receipt = None
        self.missing = "no completed result for the latest test request"

    def gap(self, workspace):
        if not self.in_scope:
            return "edits outside the Python test snapshot"
        if not any(before != after for before, after in self.reviewed.values()):
            return "no reviewed net Python change"
        if self.receipt is None:
            return self.missing
        try:
            files = sources(workspace)
        except (OSError, Refused):
            return "cannot recheck the Python snapshot"
        if snapshot_id(files) != self.receipt.snapshot:
            return "Python snapshot changed since testing"
        for path, (_, after) in self.reviewed.items():
            if path not in files or hashlib.sha256(files[path]).digest() != after:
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
