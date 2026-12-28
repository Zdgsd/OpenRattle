"""A reviewed Python overlay. One private file holds the whole checkpoint."""
import json
import re
from dataclasses import asdict

from benchmark.replay import require

from . import runner
from .journal import ORDER, fingerprint, is_digest
from .state import MAX_BYTES, digest, read_private, save_private, sync_directory
from .workspace import MAX_FILE, Change, Declined, File, Refused, Workspace, writable

SCHEMA = "openrattle/candidate-v1"
PARTIAL_SCHEMA = "openrattle/candidate-v2"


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
        self.partial: dict[str, Change] = {}
        self.retrying = False
        self.saved = read_private(self.path)
        if self.saved is None:
            return
        data = self.saved
        require(data.keys() == {"schema", "record", "checksum"} and data["schema"] in (SCHEMA, PARTIAL_SCHEMA)
                and isinstance(data["record"], dict) and digest(data["record"]) == data["checksum"],
                "invalid candidate checkpoint")
        record = data["record"]
        fields = {"base", "workspace", "request", "changes"}
        if data["schema"] == PARTIAL_SCHEMA:
            fields.update(("partial", "failure"))
        require(record.keys() == fields and is_digest(record["base"])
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
        if "partial" in record:
            self.failure = record["failure"]
            require(isinstance(self.failure, str) and re.fullmatch("[0-9a-f]{32}", self.failure), "invalid partial test")
            partial = record["partial"]
            require(isinstance(partial, dict) and partial and partial.keys() <= self.changes.keys(), "invalid partial paths")
            for path, text in partial.items():
                protect_tests(path)
                current = self.changes[path]
                assert current.after is not None
                after = current.after if text is None else checked_file({"text": text, "mode": current.after.mode})
                self.partial[path] = Change(path, current.before, after)

    def begin(self, retry=None):
        if retry is not None:
            self.check_partial(retry)
            self.retrying = True
            self.previous = self.net()
            self.changes = {}  # Run the original suite first, keeping the checkpoint intact until approval.
        elif self.saved is not None:
            raise Refused("A private candidate exists. Inspect /candidate or use /discard-candidate first.")
        else:
            self.initial = runner.snapshot_id(runner.sources(self.base, allow_empty=True))
        self.tell("Private candidate · reviewed file versions stay in private state. Project files remain unchanged.")

    def check_base(self):
        if read_private(self.path) != self.saved:
            raise Refused("Private checkpoint changed. Inspect /candidate.")
        files = runner.sources(self.base, allow_empty=True)
        if runner.snapshot_id(files) != self.initial or any(
                files.get(name) != change.before for name, change in self.changes.items()):
            raise Refused("The project's Python snapshot changed. Start a fresh candidate.")
        return files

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

    def checkpoint(self, changes, partial):
        request = self.journal.active
        if not request or request["scope"] != self.python_scope:
            raise Refused("A candidate requires a staged Python edit.")
        record = {"base": self.initial, "workspace": self.journal.key, "request": request["id"],
                  "changes": {p: {"before": asdict(c.before) if c.before else None,
                                  "after": asdict(c.after)} for p, c in changes.items()}}
        if partial:
            # The base and modes are shared. Null reuses this path's latest text.
            record["partial"] = {p: None if c == changes[p] else c.after.text for p, c in partial.items()}
            record["failure"] = self.failure
        saved = {"schema": PARTIAL_SCHEMA if partial else SCHEMA, "record": record, "checksum": digest(record)}
        if len(json.dumps(saved, separators=(",", ":"))) >= MAX_BYTES or len(changes) > 512:
            raise Refused("Candidate checkpoint exceeds 512 KiB or 512 paths. Reduce the change.")
        return saved

    def keep_partial(self):
        # Tag the current reviewed versions. Only a subsequent edit needs to store extra text.
        self.check_base()
        self.failure = self.journal.requests[-1]["calls"][-1]["id"]
        saved = self.checkpoint(self.changes, self.changes)
        save_private(self.path, saved)
        self.saved, self.partial = saved, self.changes

    def partial_history(self):
        if not self.partial or self.journal.pending or self.journal.failed or self.last_write():
            return None
        stage = self.request()
        if not stage:
            return None
        # A declined or interrupted retest can still refer to the preceding request's failure.
        history = self.journal.requests[:self.journal.requests.index(stage) + 1]
        source = next((r for r in history if any(op["id"] == self.failure for op in r["calls"])), None)
        for request in (source, stage):
            if (not request or request["omitted"] or request["workspace"] != self.journal.key
                    or request["scope"] != self.python_scope or request["objective"] != stage["objective"]
                    or (request["end"] and request["end"]["decision"] == "CandidateReady")
                    or any(op["tool"] == "test" and op.get("result", {}).get("code") == 0 for op in request["calls"])):
                return None
        return source

    def check_partial(self, prompt):
        stage = self.partial_history()
        if not self.repair or not stage or stage["objective"] != digest(prompt):
            raise Refused("Retry requires a failed repair, retained history and the exact original task. Inspect /candidate.")
        files = self.check_base()
        files.update({p: c.after for p, c in self.partial.items()})
        snapshot = runner.snapshot_id(files)
        tests = [op for op in stage["calls"] if op["tool"] == "test" and op["events"] == ORDER]
        recipe = runner.recipe_id()
        if (snapshot == self.initial or not tests or tests[0]["target"] != {"snapshot": self.initial, "recipe": recipe}
                or tests[0]["result"].get("code") != 1
                or not any(op["id"] == self.failure and op["target"] == {"snapshot": snapshot, "recipe": recipe}
                           and op["result"].get("code") == 1 for op in tests[1:])):
            raise Refused("Missing current failure evidence for the partial repair.")
        return snapshot

    def restore(self, prompt):
        snapshot = self.check_partial(prompt)
        changes = self.partial
        saved = self.checkpoint(changes, changes)
        assert self.saved is not None
        target = {"snapshot": self.initial, "candidate": snapshot, "before": self.saved["checksum"],
                  "after": saved["checksum"], "files": {p: [fingerprint(c.before), fingerprint(c.after)]
                                                       for p, c in changes.items()}}
        journal = self.journal
        journal.attempt("restore", None, target, "run")
        with journal.operation("restore", target) as ticket:
            self.tell("\n".join(["Replace this private candidate:", *(c.preview() for c in self.previous),
                                 "With this earlier partial fix (still failing):",
                                 *(c.preview() for c in changes.values() if c.before != c.after)]))
            if not journal.approve(ticket, "Restore this partial fix privately for a new repair request?"):
                raise Declined("Restore declined. Candidate retained.")
            if not self.policy.may_apply(True, self.check_partial(prompt) == snapshot):
                raise Refused("Partial repair changed during review.")
            journal.start(ticket, target)
            save_private(self.path, saved)
            self.changes, self.saved = changes, saved
            journal.result(ticket, {"outcome": "applied"})
        return target

    def _apply(self, change: Change, tool):
        writable(change.path)
        if self.repair:
            protect_tests(change.path)
        journal = self.journal
        if tool != "edit" or not change.path.endswith(".py") or change.after is None:
            raise Refused("A candidate requires a staged Python edit.")
        if self.load(change.path) != change.before:
            self._conflict(change, False)
        original = self.changes.get(change.path, change).before
        changes = self.changes | {change.path: Change(change.path, original, change.after)}
        saved = self.checkpoint(changes, self.partial)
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
        tests = [op for op in request["calls"] if op["tool"] == "test" and "result" in op]
        # Repairs start with a controller-run baseline. Ordinary staging needs only the latest test.
        if tests and tests[0]["provider"] is not None:
            tests = tests[-1:]
        recipe = runner.recipe_id()
        after = {path: fingerprint(c.after) for path, c in self.changes.items()}
        if (not edits or edits[0]["snapshot"] != self.initial or not tests
                or any(op["target"]["recipe"] != recipe for op in tests)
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
        decision = self.decision()
        lines = [f"Private candidate · {decision}", *(diffs or ["No net changes."])]
        if self.partial_history():
            lines.append("Saved partial fix · historical failure · /retry-repair TASK requires the exact original task.")
            if self.partial != self.changes:
                lines.extend(c.preview() for c in self.partial.values() if c.before != c.after)
        return "\n".join(lines)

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
