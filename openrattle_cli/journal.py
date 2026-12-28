"""Private, sequential execution records. A saved proposal never confers authority."""
import json
import re
import secrets
import time
from contextlib import contextmanager
from dataclasses import dataclass

from benchmark.replay import natural, require

from .evidence import replay_check
from .policy import TOOLS, promotion_check
from .runner import file_id, snapshot_id, sources
from .state import MAX_BYTES, digest, read_private, save_private
from .usage import check_inference, describe
from .workspace import Refused

SCHEMA = "openrattle/journal-v1"
WINDOW_NS = 300 * 10**9
PHASE = {"reserved": 1, "started": 2, "result": 3}
OBLIGATIONS = ["reviewed-python-diff", "current-unittest", "exit-zero", "positive-test-count"]
PYTHON_SCOPES = ("python-change", "stage-python")
REVIEW_TOOLS = ("grade", "promote", "rollback")
EFFECTS = ("edit", "undo", "test", "restore", *REVIEW_TOOLS)
ORDER = ["proposal", "approved", "reserved", "started", "result", "completed"]
PREFIXES = [ORDER[:i] for i in range(1, len(ORDER) + 1)]
PREFIXES += [ORDER[:i] + ["cancelled"] for i in (1, 2, 3)]
PREFIXES += [["proposal", "declined"], ORDER[:4] + ["unknown"]]
ATTEMPTS = ("run", "invalid", "refused", "read-only", "refused-unknown", "refused-duplicate", "refused-empty_id")


def fingerprint(file):
    return file_id(file).hex() if file else None


def is_digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def clock():
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def binding(request, op, target, expires):
    return digest([request["workspace"], request["id"], request["scope"], op["id"], op["tool"],
                   op["arguments"], target, expires])


def check_entry(request, op):
    base = {"id", "tool", "provider", "arguments", "events"}
    require(isinstance(op, dict) and base <= op.keys() and op["tool"] in (*TOOLS, *EFFECTS, "unknown")
            and isinstance(op["id"], str) and re.fullmatch("[0-9a-f]{32}", op["id"])
            and isinstance(op["events"], list) and op["events"], "invalid journal entry")
    events = op["events"]
    if events[0] in ATTEMPTS:
        require(len(events) == 1 and op.keys() == base, "invalid attempt history")
        return
    recovered = ("discarded",) if op["tool"] in ("test", "grade") else ("observed-before", "observed-after")
    if op["tool"] in ("promote", "rollback"):
        recovered += ("observed-partial",)
    require(events in PREFIXES or (events[-1] in recovered and events[:-1] in (ORDER[:4], ORDER[:4] + ["unknown"])),
            "invalid execution history")
    if "result" in events:
        base.add("result")
        require(isinstance(op.get("result"), dict), "invalid journal result")
    require(op.keys() == base | {"permit", "target", "expires"} and natural(op["expires"])
            and op["tool"] in EFFECTS and isinstance(op["target"], dict)
            and op["permit"] == binding(request, op, op["target"], op["expires"]), "invalid execution permit")
    target = op["target"]
    if op["tool"] == "restore":
        calls = request["calls"]
        keys = {"snapshot", "candidate", "before", "after"}
        require(request["scope"] == "stage-python" and op["provider"] is None and op["arguments"] == digest(target)
                and target.keys() == keys | {"files"} and all(is_digest(target[k]) for k in keys)
                and target["before"] != target["after"] and target["snapshot"] != target["candidate"]
                and isinstance(target["files"], dict) and 1 <= len(target["files"]) <= 512
                and all(isinstance(pair, list) and len(pair) == 2 and (pair[0] is None or is_digest(pair[0]))
                        and is_digest(pair[1]) for pair in target["files"].values()), "invalid private restore")
        if not request["omitted"]:
            require(len(calls) >= 2 and calls[1] is op and calls[0]["tool"] == "test" and calls[0]["events"] == ORDER
                    and calls[0]["target"]["snapshot"] == target["snapshot"] and calls[0]["result"].get("code") == 1,
                    "restore requires a fresh failed baseline")
        if "result" in op:
            require(op["result"] in ({"outcome": "applied"}, {"outcome": "expired"}), "invalid restore result")
    elif op["tool"] in REVIEW_TOOLS:
        keys = {"base", "snapshot", "checkpoint"}
        if op["tool"] != "rollback":
            keys |= {"stage", "request", "checks", "local_recipe", "recipe", "cases"}
            require(request["scope"] == "review-python" and natural(target.get("cases")) and 1 <= target["cases"] <= 64
                    and isinstance(target.get("request"), str) and re.fullmatch("[0-9a-f]{32}", target["request"]),
                    "invalid review scope or check count")
        else:
            require(request["scope"] == "rollback", "invalid rollback scope")
        require(target.keys() == keys and all(is_digest(target[k]) for k in keys - {"cases", "request"})
                and op["arguments"] == digest(target) and op["provider"] is None, "invalid review target")
        result = op.get("result")
        if result is not None and result != {"outcome": "expired"}:
            if op["tool"] == "grade":
                require(result == {"outcome": "no-report"} or (result.keys() == {"code", "matched"}
                        and type(result["code"]) is int and type(result["matched"]) is bool), "invalid grade result")
            else:
                require(result == {"snapshot": target["snapshot"]}, "invalid reviewed write result")
    elif op["tool"] == "test":
        require(is_digest(target.get("snapshot")) and is_digest(target.get("recipe")), "invalid journal snapshot")
        if "result" in op:
            result = op["result"]
            require(result in ({"outcome": "no-report"}, {"outcome": "expired"})
                    or (set(result) == {"code", "tests"} and type(result["code"]) is int
                        and (result["tests"] is None or natural(result["tests"]))), "invalid journal test result")
    else:
        require(isinstance(target.get("path"), str) and {"before", "after"} <= target.keys()
                and target["before"] != target["after"] and all(target[k] is None or is_digest(target[k])
                for k in ("before", "after")), "invalid journal edit")
        if request["scope"] in PYTHON_SCOPES:
            require(op["tool"] == "edit" and is_digest(target.get("candidate")) and is_digest(target.get("snapshot")),
                    "invalid Python change snapshot")
        if "result" in op:
            require(op["result"] in ({"outcome": "applied"}, {"outcome": "conflict"}, {"outcome": "expired"}),
                    "invalid journal write result")


@dataclass(frozen=True)
class Ticket:
    identity: str
    permit: str
    expires: int


def review_check(request, requests):
    end = request["end"]
    promoted = len(request["calls"]) == 2
    expected = ("promoted", "Accepted") if promoted else ("failed", "VerificationFailed")
    require(request["scope"] == "review-python" and not request["omitted"]
            and (end["outcome"], end["decision"]) == expected and len(request["calls"]) in (1, 2),
            "missing approval or independent check")
    grade = request["calls"][0]
    require(grade["tool"] == "grade" and grade["events"] == ORDER and grade["result"].get("matched") is promoted,
            "inconsistent independent check")
    target = grade["target"]
    current = approved = False
    if promoted:
        promote = request["calls"][1]
        approved = promote["events"] == ORDER
        current = promote.get("target") == target and promote.get("result") == {"snapshot": target["snapshot"]}
        require(grade["result"]["code"] == 0 and promote["tool"] == "promote" and approved and current,
                "inconsistent promotion receipt")
    stage = next((r for r in requests if r["id"] == target["request"]), None)
    if stage is None:
        return None  # The older staging request can expire before the review.
    require(digest(stage) == target["stage"] and requests.index(stage) < requests.index(request)
            and stage["scope"] == "stage-python" and not stage["omitted"] and stage["end"]
            and stage["end"]["decision"] == "CandidateReady" and stage["workspace"] == request["workspace"]
            and stage["objective"] == request["objective"]
            and stage["end"]["observed"]["snapshot"] == target["snapshot"], "unrelated staging receipt")
    edits = [op["target"] for op in stage["calls"] if op.get("result") == {"outcome": "applied"}]
    tests = [op["target"] for op in stage["calls"] if op["tool"] == "test" and "result" in op]
    require(edits and edits[0]["snapshot"] == target["base"] and tests and tests[-1]["recipe"] == target["local_recipe"],
            "wrong base or local test recipe")
    return promotion_check(stage["end"]["decision"] == "CandidateReady", grade["result"]["matched"], current, approved)


class Journal:
    def __init__(self, workspace):
        self.work = workspace
        self.path = workspace.policy.state.directory / "journal.json"
        stat = workspace.identity
        self.key = digest([str(workspace.root), stat.st_dev, stat.st_ino])
        self.requests: list[dict] = []
        self.active: dict | None = None
        self.ticket: Ticket | None = None
        self.failed = False
        data = read_private(self.path)
        if data is not None:
            require(set(data) == {"schema", "requests", "checksum"} and data["schema"] == SCHEMA
                    and isinstance(data["requests"], list) and 1 <= len(data["requests"]) <= 16
                    and digest(data["requests"]) == data["checksum"], "invalid execution journal")
            self.requests = data["requests"]
            identities = set()
            for request in self.requests:
                require(isinstance(request, dict) and isinstance(request.get("calls"), list)
                        and request.keys() == {"id", "workspace", "scope", "objective", "budget", "requires",
                                               "calls", "omitted", "end"} and len(request["calls"]) <= 128
                        and natural(request["omitted"]) and request["scope"] in ("chat", *PYTHON_SCOPES, "edit", "undo", "test",
                                                                              "review-python", "rollback")
                        and request["requires"] == (OBLIGATIONS if request["scope"] in PYTHON_SCOPES else [])
                        and (request["end"] is None or isinstance(request["end"], dict)), "invalid journal request")
                for call in request["calls"]:
                    check_entry(request, call)
                    require(call["id"] not in identities, "duplicate execution identity")
                    identities.add(call["id"])
                    if call["events"][-1] in ("started", "unknown"):
                        require(call is self.pending, "invalid pending operation")
            self.check()

    def check(self):
        checks = []
        for request in self.requests:
            end = request["end"]
            if end is None:
                continue
            keys = {"outcome", "decision", "reason", "tokens", "output", "observed"}
            require(end.keys() in (keys, keys | {"inference"})
                    and end["decision"] in (None, "Blocked", "CandidateReady", "VerificationFailed", "VerificationIncomplete", "Accepted"),
                    "invalid journal decision")
            if "inference" in end:
                require(request["scope"] in ("chat", *PYTHON_SCOPES), "unexpected inference record")
                check_inference(request)
            if end["decision"] == "Accepted" or (request["scope"] == "review-python" and (
                    end["outcome"] == "failed" or end["decision"] == "VerificationFailed")):
                check = review_check(request, self.requests)
                if check:
                    checks.append(check)
            elif end["outcome"] == "promoted":
                raise ValueError("missing promotion decision")
            if request["scope"] not in PYTHON_SCOPES:
                continue
            if end["outcome"] != "answered":
                require(end["decision"] == "Blocked", "unanswered change must be blocked")
            elif not request["omitted"]:
                checks.append(replay_check(request))
        if checks:
            self.work.policy.run(checks)
        return len(checks)

    @property
    def pending(self):
        if self.requests and self.requests[-1]["calls"]:
            last = self.requests[-1]["calls"][-1]
            if last["events"][-1] in ("started", "unknown"):
                return last
        return None

    def save(self):
        # An interrupted rename or failed fsync requires a reload. Never let a
        # later finally block overwrite the last durable state in that case.
        if self.failed:
            raise RuntimeError("Execution journal unavailable. Restart OpenRattle.")
        self.failed = True
        while len(json.dumps(self.requests)) > MAX_BYTES - 256:
            if len(self.requests) > 1:
                self.requests.pop(0)
            else:
                request = self.requests[0]
                require(len(request["calls"]) > 1, "execution record too large")
                request["calls"].pop(0)
                request["omitted"] += 1
        try:
            save_private(self.path, {"schema": SCHEMA, "requests": self.requests, "checksum": digest(self.requests)})
        except OSError as exc:
            raise RuntimeError("Cannot save execution journal. Inspect the files and restart OpenRattle.") from exc
        self.failed = False

    def begin(self, scope, prompt=None, budget=None):
        if self.pending:
            raise Refused("Unresolved operation. Inspect /journal and use /recover before continuing.")
        if self.active is not None:
            raise RuntimeError("A request is already active.")
        self.active = {"id": secrets.token_hex(16), "workspace": self.key, "scope": scope,
                       "objective": digest(prompt) if prompt is not None else None, "budget": budget,
                       "requires": OBLIGATIONS if scope in PYTHON_SCOPES else [],
                       "calls": [], "omitted": 0, "end": None}
        self.requests.append(self.active)
        del self.requests[:-16]
        self.save()

    def end(self, outcome, decision=None, tokens=None, output=None, observed=None, *, inference=None):
        if self.active is None or self.failed:
            return
        self.active["end"] = {"outcome": outcome, "decision": decision[0] if decision else None,
                              "reason": decision[1] if decision else None, "tokens": tokens, "output": output,
                              "observed": observed}
        if inference is not None:
            self.active["end"]["inference"] = inference
        self.active = None
        self.save()

    def attempt(self, tool, provider, arguments, verdict):
        if self.active is None or self.pending or self.ticket:
            raise RuntimeError("Cannot register another operation.")
        calls = self.active["calls"]
        if len(calls) == 128:
            calls.pop(0)
            self.active["omitted"] += 1
        local = REVIEW_TOOLS if self.active["scope"] in ("review-python", "rollback") else ()
        if self.active["scope"] == "stage-python" and provider is None:
            local = ("restore",)
        calls.append({"id": secrets.token_hex(16), "tool": tool if tool in (*TOOLS, *local, "undo") else "unknown",
                      "provider": digest(provider) if provider is not None else None,
                      "arguments": digest(arguments), "events": ["run" if verdict == "run" else "refused-" + verdict]})
        return calls[-1]

    def edit_target(self, change, workspace=None):
        target = {"path": change.path, "before": fingerprint(change.before), "after": fingerprint(change.after)}
        if self.active and self.active["scope"] in PYTHON_SCOPES:
            files = sources(workspace or self.work, allow_empty=True)
            target["snapshot"] = snapshot_id(files)
            files[change.path] = change.after
            target["candidate"] = snapshot_id(files)
        return target

    @contextmanager
    def operation(self, tool, target):
        local = self.active is None
        if local:
            self.begin(tool)
            self.attempt(tool, None, target, "run")
        op = self.requests[-1]["calls"][-1]
        if op["tool"] != tool or op["events"] != ["run"] or self.ticket:
            raise RuntimeError("Operation does not match the admitted tool.")
        expires = clock() + WINDOW_NS
        ticket = Ticket(op["id"], binding(self.requests[-1], op, target, expires), expires)
        op.update(events=["proposal"], target=target, permit=ticket.permit, expires=expires)
        self.ticket = ticket
        try:
            self.save()
            yield ticket
            if op["events"][-1] != "completed":
                raise RuntimeError("Missing execution result.")
        finally:
            self.ticket = None
            if not self.failed:
                last = op["events"][-1]
                if last in ("proposal", "approved", "reserved", "started"):
                    op["events"].append("unknown" if last == "started" else "cancelled")
                    self.save()
                if local:
                    self.end(op["events"][-1])

    def approve(self, ticket, question):
        op = self.requests[-1]["calls"][-1]
        if self.ticket is not ticket or op["events"] != ["proposal"]:
            raise RuntimeError("No matching proposal.")
        approved = self.work.confirm(question)
        op["events"].append("approved" if approved else "declined")
        self.save()
        return approved

    def _advance(self, ticket, action, target=None):
        if not self.active or not self.active["calls"]:
            raise RuntimeError("No current execution.")
        op = self.requests[-1]["calls"][-1]
        phase = PHASE.get(op["events"][-1], 0)
        same = (self.ticket is ticket and op["id"] == ticket.identity and op["permit"] == ticket.permit
                and (action != 1 or binding(self.requests[-1], op, target, ticket.expires) == ticket.permit))
        try:
            allowed = self.work.policy.may_advance(phase, action, same, clock() < ticket.expires)
        except OSError as exc:
            # Tool I/O can be reported to the model. A broken gate must stop the request.
            raise RuntimeError("Execution gate unavailable. Inspect /journal after restarting.") from exc
        if not allowed:
            if action == 1 and phase == 1:
                raise Refused("Approval expired or inputs changed. Request fresh review.")
            raise RuntimeError("Mismatched or out-of-order execution result.")
        return op

    def start(self, ticket, target):
        op = self.requests[-1]["calls"][-1]
        if self.ticket is not ticket or op["events"][-1] != "approved":
            raise RuntimeError("Missing approval for this execution.")
        op["events"].append("reserved")
        self.save()
        self._advance(ticket, 1, target)
        op["events"].append("started")
        self.save()
        try:
            self.require_live(ticket)
        except Refused:
            self.result(ticket, {"outcome": "expired"})
            raise

    def require_live(self, ticket):
        """Recheck after potentially slow persistence or executable checks."""
        try:
            now = clock()
        except OSError as exc:
            # A durable start without a result must stop the turn for recovery.
            raise RuntimeError("Execution clock unavailable. Inspect /journal and /recover.") from exc
        if self.ticket is not ticket or now >= ticket.expires:
            raise Refused("Approval expired. Request fresh review.")

    def result(self, ticket, observation):
        op = self._advance(ticket, 2)
        op["result"] = observation
        op["events"].append("result")
        self.save()
        self._advance(ticket, 3)
        op["events"].append("completed")
        self.save()

    def summary(self):
        if not self.requests:
            return "No journal entries."
        request = self.requests[-1]
        end = request["end"] or {}
        label = end.get("decision") or end.get("outcome") or "interrupted"
        lines = [f"Last request · historical only · {request['scope']} · {label}"]
        if "inference" in end:
            info = end["inference"]
            n = info["requests"]
            tokens = f"{end['tokens']:,} tokens" if end["tokens"] is not None else "tokens unknown"
            lines.append(f"Stop · {info['stop'].replace('_', ' ')} · {n} model request{'' if n == 1 else 's'} · {tokens}")
            lines.extend(describe(info["phases"]))
        if end.get("reason"):
            lines.append(str(end["reason"]))
        if request["omitted"]:
            lines.append(f"{request['omitted']} earlier attempts omitted · incomplete history.")
        elif request["scope"] == "review-python" and end.get("decision") in ("Accepted", "VerificationFailed"):
            check = review_check(request, self.requests)
            if check:
                self.work.policy.run([check])
                lines.append("Historical review replayed from recorded observations.")
            else:
                lines.append("Staging history missing. Cannot replay review.")
        elif request["scope"] in PYTHON_SCOPES and end.get("outcome") == "answered":
            self.work.policy.run([replay_check(request)])
            lines.append("Historical decision replayed from recorded observations.")
        for op in request["calls"]:
            path = op.get("target", {}).get("path", "")
            result = op.get("result", {})
            detail = result.get("outcome", "")
            if "matched" in result:
                detail = f"exit {result['code']} · {op['target']['cases']} checks · matched {result['matched']}"
            elif "code" in result:
                detail = f"exit {result['code']} · tests {result.get('tests') if result.get('tests') is not None else 'unknown'}"
            fields = [op["id"][:12], op["tool"], path, " → ".join(op["events"]), detail]
            lines.append(" · ".join(str(field) for field in fields if field))
        if self.pending:
            lines.append("Unknown outcome. Use /recover before continuing.")
        return "\n".join(lines)

    def recover(self):
        op = self.pending
        if not op:
            return "No unresolved operation."
        if self.ticket or self.active or self.requests[-1]["workspace"] != self.key:
            raise Refused("Recovery requires the original, idle workspace.")
        target = op["target"]
        observed = None

        def observe_file():
            if self.requests[-1]["scope"] == "stage-python":
                from .candidate import Candidate
                candidate = Candidate(self.work)
                if op["tool"] == "restore":
                    return candidate.saved["checksum"] if candidate.saved else None
                return fingerprint(candidate.load(target["path"]))
            return fingerprint(self.work.load(target["path"]))

        if op["tool"] in ("test", "grade"):
            observe = None
            finding = "discarded"
            message = "Interrupted test · discard the unknown result. A new test needs fresh approval."
        elif op["tool"] in ("promote", "rollback"):
            from .review import position

            def observe_group():
                return position(self.work, target["checkpoint"])

            group = observe_group()
            observed, observe = group, observe_group
            finding = group[0]
            message = (f"Interrupted {op['tool']} · {finding} · {len(group[1])} staged versions present. "
                       "No write will run. Use /rollback-candidate to review restoring them.")
        else:
            observe = observe_file
            path = "checkpoint" if op["tool"] == "restore" else target["path"]
            observed = observe()
            if observed == target["before"]:
                finding = "observed-before"
            elif observed == target["after"]:
                finding = "observed-after"
            else:
                raise Refused(f"{path} differs from both reviewed versions. Inspect it manually; recovery remains blocked.")
            scope = "private candidate · " if self.requests[-1]["scope"] == "stage-python" else ""
            message = f"Interrupted {op['tool']} · {scope}{path} · {finding}. No change will be applied."
        self.work.tell(message)
        if not self.work.confirm("Acknowledge this observation and close the interrupted operation?"):
            return "Recovery declined. Operation still unresolved."
        if observe is not None and observe() != observed:
            raise Refused("File changed during recovery. Inspect it again.")
        op["events"].append(finding)
        self.save()
        return "Recorded the observation. No action replayed. Start a fresh request."
