"""A reviewed Python overlay. One private file holds the whole checkpoint."""
import json
import re
from dataclasses import asdict

from benchmark.replay import require

from . import runner
from .journal import fingerprint, is_digest
from .state import MAX_BYTES, digest, read_private, save_private, sync_directory
from .workspace import MAX_FILE, Change, Declined, File, Refused, Workspace, writable

SCHEMA = "openrattle/candidate-v1"


def protect_tests(path):
    *folders, leaf = path.lower().split("/")
    if leaf.startswith("test") or leaf.endswith("_test.py") or leaf == "conftest.py" or {"test", "tests"}.intersection(folders):
        raise Refused("This policy does not allow changes to test files.")


def checked_file(value):
    require(isinstance(value, dict) and value.keys() == {"text", "mode"}
            and type(value["mode"]) is int and 0 <= value["mode"] <= 0o777
            and isinstance(value["text"], str) and "\0" not in value["text"]
            and len(value["text"].encode("utf-8")) <= MAX_FILE, "invalid candidate file")
    return File(**value)


class Candidate(Workspace):
    python_scope = "stage-python"

    def __init__(self, base, *, repair=False):
        super().__init__(base.root, base.policy, base.tell, base.confirm, journal=base.journal)
        self.repair = repair
        self.base = base
        self.path = base.policy.state.directory / "candidate.json"
        self.changes: dict[str, Change] = {}
        self.saved = read_private(self.path)
        if self.saved is None:
            return
        data = self.saved
        require(data.keys() == {"schema", "record", "checksum"} and data["schema"] == SCHEMA
                and isinstance(data["record"], dict) and digest(data["record"]) == data["checksum"],
                "invalid candidate checkpoint")
        record = data["record"]
        require(record.keys() == {"base", "workspace", "request", "changes"} and is_digest(record["base"])
                and record["workspace"] == self.journal.key and isinstance(record["request"], str)
                and re.fullmatch("[0-9a-f]{32}", record["request"]) and isinstance(record["changes"], dict)
                and 1 <= len(record["changes"]) <= 512, "invalid candidate or different workspace")
        self.initial = record["base"]
        for path, pair in record["changes"].items():
            writable(path)
            require(path.endswith(".py") and isinstance(pair, dict) and pair.keys() == {"before", "after"},
                    "invalid candidate change")
            before = checked_file(pair["before"]) if pair["before"] is not None else None
            after = checked_file(pair["after"])
            require(after.mode == (before.mode if before else 0o600), "candidate changed permissions")
            self.changes[path] = Change(path, before, after)

    def begin(self):
        if self.saved is not None:
            raise Refused("A private candidate exists. Inspect /candidate or use /discard-candidate first.")
        self.initial = runner.snapshot_id(runner.sources(self.base, allow_empty=True))
        self.tell("Private candidate · reviewed file versions stay in private state. Project files remain unchanged.")

    def check_base(self):
        if read_private(self.path) != self.saved:
            raise Refused("Private checkpoint changed. Inspect /candidate.")
        files = runner.sources(self.base, allow_empty=True)
        if runner.snapshot_id(files) != self.initial or any(
                files.get(name) != change.before for name, change in self.changes.items()):
            raise Refused("The project's Python snapshot changed. Start a fresh candidate.")

    def load(self, path):
        if path in self.changes:
            return self.changes[path].after
        return self.base.load(path)

    def listing(self, path):
        # Snapshot collection always starts at the root. Check even the base files
        # hidden by the overlay before accepting another edit, test or assessment.
        if path == ".":
            self.check_base()
        found = set(self.base.listing(path))
        for name in self.changes:
            parent, _, leaf = name.rpartition("/")
            if (parent or ".") == path:
                found.add(leaf)
        if len(found) > 256:
            raise Refused("Candidate directory too large.")
        return sorted(found)

    def _apply(self, change: Change, tool):
        writable(change.path)
        if self.repair:
            protect_tests(change.path)
        journal = self.journal
        request = journal.active
        if (not request or request["scope"] != self.python_scope or tool != "edit"
                or not change.path.endswith(".py") or change.after is None):
            raise Refused("A candidate requires a staged Python edit.")
        if self.load(change.path) != change.before:
            self._conflict(change, False)
        original = self.changes.get(change.path, change).before
        changes = self.changes | {change.path: Change(change.path, original, change.after)}
        record = {"base": self.initial, "workspace": journal.key, "request": request["id"],
                  "changes": {p: {"before": asdict(c.before) if c.before else None,
                                  "after": asdict(c.after) if c.after else None} for p, c in changes.items()}}
        saved = {"schema": SCHEMA, "record": record, "checksum": digest(record)}
        if len(json.dumps(saved, separators=(",", ":"))) >= MAX_BYTES or len(changes) > 512:
            raise Refused("Candidate checkpoint exceeds 512 KiB or 512 paths. Reduce the change.")
        target = journal.edit_target(change, self)
        with journal.operation(tool, target) as ticket:
            self.tell(change.preview())
            if not journal.approve(ticket, "Apply this change to the private candidate only?"):
                self.policy.may_apply(False, True)
                raise Declined("Staging declined. Request stopped.")
            if self.load(change.path) != change.before:
                self._conflict(change, True)
            if not self.policy.may_apply(True, True):
                raise Refused("Change refused.")
            journal.start(ticket, journal.edit_target(change, self))
            save_private(self.path, saved)
            self.changes, self.saved = changes, saved
            journal.result(ticket, {"outcome": "applied"})
        self.seen.pop(change.path, None)
        self.tell(f"Staged privately: {change.path}")

    def decision(self):
        if self.journal.pending or self.journal.failed:
            return "Blocked"
        if self.last_write():
            return "VerificationIncomplete · already used for a project write; stage a fresh candidate"
        try:
            snapshot = runner.snapshot_id(runner.sources(self))
        except (Refused, OSError):
            return "VerificationIncomplete · stale project or checkpoint"
        request = self.request()
        if not request or request["omitted"] or request["scope"] != self.python_scope or request["workspace"] != self.journal.key:
            return "VerificationIncomplete · missing execution history"
        end = request["end"]
        if not end or end["decision"] not in ("CandidateReady", "VerificationFailed"):
            return end["decision"] if end else "Blocked · interrupted request"
        edits = [op["target"] for op in request["calls"] if op.get("result") == {"outcome": "applied"}]
        tests = [op["target"] for op in request["calls"] if op["tool"] == "test" and "result" in op]
        after = {path: fingerprint(c.after) for path, c in self.changes.items()}
        if (not edits or edits[0]["snapshot"] != self.initial or not tests or tests[-1]["recipe"] != runner.recipe_id()
                or end["observed"] != {"snapshot": snapshot, "reviewed": digest(after)}):
            return "VerificationIncomplete · stale candidate or test recipe"
        return end["decision"]

    def request(self):
        return next((r for r in self.journal.requests if self.saved and r["id"] == self.saved["record"]["request"]), None)

    def last_write(self):
        if not self.saved:
            return None
        checkpoint = self.saved["checksum"]
        return next((op for r in reversed(self.journal.requests) for op in reversed(r["calls"])
                     if op["tool"] in ("promote", "rollback") and "started" in op["events"]
                     and op["target"]["checkpoint"] == checkpoint and op.get("result") != {"outcome": "expired"}), None)

    def net(self):
        return [c for c in self.changes.values() if c.before != c.after]

    def summary(self):
        if not self.saved:
            return "No private candidate. Start with /stage-python TASK."
        diffs = [c.preview() for c in self.net()]
        return "\n".join([f"Private candidate · {self.decision()}", *(diffs or ["No net changes."])])

    def discard(self):
        if self.journal.pending or self.journal.active or self.journal.failed:
            raise Refused("Resolve the interrupted operation before discarding the candidate.")
        if not self.saved:
            return "No private candidate."
        self.tell(self.summary())
        if not self.confirm("Discard the private candidate checkpoint?"):
            return "Candidate retained."
        if read_private(self.path) != self.saved:
            raise Refused("Checkpoint changed during review. Inspect /candidate.")
        self.path.unlink()
        sync_directory(self.path.parent)
        return "Private candidate discarded. Project files were not changed."
