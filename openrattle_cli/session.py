"""Interactive agent turns. The model has no memory, policy or approval commands."""
import json
import re
import time
from collections import deque
from pathlib import Path

from . import parallel, usage
from .evidence import ChangeEvidence
from .policy import LABEL
from .provider import SYSTEM, RejectedReply, arguments, function_call, normalize_usage, parse_reply
from .repair import Repair, StopRepair
from .runner import TOOLS_REQUIRED, run_tests, test_tools_installed
from .skills import PONYTAIL
from .state import MAX_BATCH
from .workspace import Declined, ReadRequired, Refused


class UnknownEdit(Exception):
    """An I/O error cannot tell the session whether the write took effect."""


class VerificationLimit(Exception):
    """Stop the batch before a tool uses a reserved slot."""


class Deadline(Exception):
    """A whole-turn deadline must propagate through tool handlers that catch OSError."""


def count(n, noun):
    return f"{n} {noun}{'' if n == 1 else 's'}"


def transcript(calls, round_number):
    """Repair invalid/duplicate wire IDs only after dispatch has seen the originals."""
    seen = set()
    for i, call in enumerate(calls):
        identity = call["id"]
        if not re.fullmatch("[A-Za-z0-9_-]{1,128}", identity) or identity in seen:
            identity = f"or_{round_number}_{i}"
            while identity in seen:
                identity += "_"
        seen.add(identity)
        fn = call["function"]
        yield {"id": identity, "type": "function", "function": {
            "name": fn["name"], "arguments": fn["arguments"],
        }}


class ReadContext:
    """Retire only successful observations. Wire IDs can repeat across batches."""

    def __init__(self):
        self.latest = {}
        self.retired = {}
        self.delivered = 0

    def record(self, index, observation, attempt):
        if observation:
            name, args, text = observation
            if len(text) < 256:
                return
            key = name, args["path"], tuple(sorted(args.items())), text
            if key in self.latest:
                self.retired[self.latest[key]] = "Identical output repeated later in this request."
            self.latest[key] = index
        elif attempt["tool"] == "edit" and attempt.get("result") == {"outcome": "applied"}:
            for key in list(self.latest):
                if key[:2] == ("read", attempt["target"]["path"]):
                    self.retired[self.latest.pop(key)] = "Pre-edit read omitted. Read again for current content."

    def compact(self, messages):
        # Send each result verbatim at least once, including mixed batches.
        old = [i for i in self.retired if i < self.delivered]
        for i in old:
            messages[i] = messages[i] | {"content": self.retired.pop(i)}
        self.delivered = len(messages)
        return len(old)


class Session:
    def __init__(self, workspace, provider, budget, *, view=None, ponytail=False, read_pages=False, repo_search=None,
                 reserve_verification=False, compact_context=False, parallel_reads=False, finish_hint=None):
        self.workspace = workspace
        self.policy = workspace.policy
        self.state = self.policy.state
        self.tell = workspace.tell
        self.provider = provider
        self.budget: int | None = budget
        self.view = view
        self.plan = False
        self.tasks: list[tuple[bool, str]] = []
        self.recent = deque(maxlen=32)
        self.outcomes = deque(maxlen=96)
        self.turn_number = self.attempts = 0
        self.last_budget = budget
        self.tokens = None
        self.ponytail = ponytail
        self.read_pages = read_pages
        self.repo_search = repo_search
        self.reserve_verification = reserve_verification
        self.compact_context = compact_context
        # The offline comparison varies the reminder independently. The CLI couples both.
        self.finish_hint = compact_context if finish_hint is None else finish_hint
        self.parallel_reads = parallel_reads
        self.planned = self.edit_scope = ()
        self.history = []
        self.last = "No requests yet."
        self.accepted: tuple[Path, dict] | None = None
        self.failed_review: tuple[Path, dict] | None = None
        self.decision: tuple[str, str] | None = None
        self.edits = self.checks = 0
        self.phases: list[dict] = []

    @property
    def requests(self):
        return sum(row["requests"] for row in self.phases)

    def status(self):
        review = self.accepted or self.failed_review
        if review:
            from .review import review_current

            if not review_current(self.workspace, *review, promoted=self.accepted is not None):
                self.accepted = self.failed_review = None
                self.last = "VerificationIncomplete · project, candidate or checks changed since review. See /journal."
        if not self.decision:
            return self.last
        journal = self.workspace.journal
        if journal.failed:
            self.decision = ("Blocked", "journal unavailable; restart OpenRattle")
        elif journal.pending:
            self.decision = ("Blocked", "unknown outcome; use /recover")
        elif self.decision[0] in ("CandidateReady", "VerificationFailed"):
            self.decision = self.evidence.assess(self.checked_workspace)
            if (self.checked_workspace.python_scope == "stage-python" and self.decision[0] == "CandidateReady"
                    and self.checked_workspace.decision() != "CandidateReady"):
                self.decision = ("VerificationIncomplete", "stale or incomplete private checkpoint")
        verdict, reason = self.decision
        kind = "Private candidate" if self.checked_workspace.python_scope == "stage-python" else "Python change"
        return f"{self.last}\n{kind} · {verdict} · {reason}"

    def clear(self):
        self.history.clear()
        self.workspace.seen.clear()

    def verification_phase(self):
        receipt = self.evidence.receipt
        if not self.evidence.changed() or (self.repair and receipt and receipt.code):
            return "edit"
        return "test" if receipt is None else "answer"

    def verification_hint(self, remaining):
        phase = self.verification_phase()
        if remaining == 1 or (phase == "edit" and remaining < 3):
            step = "No more tools. Give the final answer and report any missing checks."
        elif phase == "edit":
            step = ("For an existing .py file, read with path only if needed, then edit and test." if remaining == 4
                    else "Only edit if ready, then test. Otherwise explain the blocker.")
        elif phase == "test":
            step = "Request test alone, then report the result."
        elif remaining == 2:
            step = "Report the test result now. At most one tool call still fits; no edits or batches."
        else:
            step = "Report the test result. A new edit requires another test."
        return f"{count(remaining, 'tool attempt')} left. Keep one unused for the final answer. {step}"

    def tool(self, fn, attempt):
        name = fn["name"]
        if self.plan and name in ('edit', 'test'):
            attempt['events'] = ['refused']
            refusal = 'Plan mode is read-only. Only the user can switch to /build.'
            self.tell(f'Skipped · {name} · {refusal}')
            return refusal, None
        # Repair setup has its own preflight. Classify model calls before a retry clears the receipt.
        phase = self.verification_phase() if self.reserve and attempt["provider"] is not None else None
        if name == "test":
            self.evidence.testing()
        try:
            args = arguments(fn, read_pages=self.read_pages, repo_search=self.repo_search)
        except (ValueError, RecursionError):
            attempt["events"] = ["invalid"]
            return "Invalid arguments. Follow the tool schema.", None
        if phase is not None and self.budget is not None:
            action = name if name in ("edit", "test") else "other"
            if name == "read" and len(args) == 1 and args["path"].endswith(".py"):
                action = "read"
            if not self.policy.leaves_room(self.budget - self.attempts, phase, action):
                attempt["events"] = ["refused"]
                raise VerificationLimit(f"Stopped before {name}: verification budget reserved. Review the changes.")
        try:
            if name == "test":
                self.evidence.receipt, report = run_tests(self.workspace)
                self.checks += 1
                return report, None
            if name == "edit":
                if self.python_change and not args["path"].endswith(".py"):
                    raise Refused("This request permits edits to Python files only.")
                if self.edit_scope and args["path"] not in self.edit_scope:
                    raise Refused("This file is outside the selected plan.")
                result = self.workspace.edit(**args)
                self.edits += 1
                self.evidence.applied(self.workspace.undo_stack[-1], attempt["target"])
                if args["path"] in self.workspace.stale:
                    self.workspace.stale.remove(args["path"])
                    self.state.learn("refresh-edit", self.tell)
                return result, None
            path = args["path"]
            if name == "list":
                text = json.dumps(self.workspace.listing(path), ensure_ascii=False)
            elif name == "search":
                text = self.workspace.search(**args)
            elif name == "read":
                text = self.workspace.read(path) if len(args) == 1 else self.workspace.read_lines(**args)
            else:
                raise Refused("Unknown tool.")
            detail = " · " + text.partition("\n")[0] if name == "read" and len(args) > 1 else ""
            if name == "search" and "mode" in args:
                detail = " · " + args["mode"]
            label = f"{name.capitalize()} · {path}{detail}"
            if self.view:
                self.view.tool(label, text)
            else:
                self.tell(label)
            attempt["events"] = ["read-only"]
            # The streak comparison uses the previous round only. A changed
            # result resets it. Results also enter the in-memory chat history.
            return text, (name, args, text)
        except Declined:
            raise
        except Refused as exc:
            if attempt["events"] == ["run"]:
                attempt["events"] = ["refused"]
            message = str(exc)
            if self.read_pages and isinstance(exc, ReadRequired):
                message += " Use read with path only. Omit offset and limit."
                if self.python_change and self.budget is not None:
                    left = count(self.budget - self.attempts, "tool attempt")
                    message += f" {left} left after this call. Leave one unused after testing for the final answer."
            self.tell(f"{name}: {message}")
            return message, None
        except OSError as exc:
            if attempt["events"] == ["run"]:
                attempt["events"] = ["refused"]
            if name == "edit":
                raise UnknownEdit from exc
            self.tell(f"{name}: file or isolation operation failed.")
            return "Operation failed. Check the visible path and tool availability.", None

    def stage(self, prompt, *, repair=False, retry=False, paths=()):
        from .candidate import Candidate

        if self.plan:
            raise Refused('Plan mode is read-only. Switch to /build before staging.')
        original = self.workspace
        candidate = Candidate(original, repair=repair or retry)
        candidate.begin(prompt if retry else None)
        self.clear()
        self.workspace = candidate
        self.edit_scope = paths
        try:
            return self.turn(prompt, python_change=True)
        finally:
            self.edit_scope = ()
            self.clear()
            self.workspace = original

    def turn(self, prompt, *, python_change=False):
        if self.plan and python_change:
            raise Refused('Plan mode is read-only. Switch to /build before requesting changes.')
        self.turn_number += 1
        self.last_budget = self.budget
        self.tokens = None
        self.checked_workspace = self.workspace
        self.accepted = self.failed_review = None
        self.python_change = python_change
        self.reserve = self.reserve_verification and python_change and self.budget is not None
        self.evidence = ChangeEvidence()
        self.repair = Repair() if getattr(self.workspace, "repair", False) else None
        self.decision = None
        self.edits = self.checks = self.attempts = 0
        self.compacted = 0
        self.phases = []
        self.stop_reason = None
        self.provider_seconds = 0.0
        start = time.monotonic()
        outcome = "interrupted"
        journal = self.workspace.journal
        if journal.pending:
            self.clear()
            self.last = "Paused · unknown outcome. Inspect /journal and use /recover before continuing."
            if python_change:
                self.decision = ("Blocked", "recovery required")
                return "Blocked"
            return "paused"
        journal.begin(self.workspace.python_scope if python_change else "chat", prompt, self.budget)
        try:
            if python_change and not test_tools_installed():
                outcome = "unavailable"
                self.decision = ("Blocked", TOOLS_REQUIRED)
                return "Blocked"
            try:
                result = self._turn(prompt)
            except (StopRepair, VerificationLimit) as exc:
                self.tell(str(exc))
                self.stop_reason = "verification_budget" if isinstance(exc, VerificationLimit) else "repair"
                self.decision = ("Blocked", str(exc))
                outcome = "paused"
                return "Blocked"
            if result == "answered" and (python_change or self.evidence.reviewed):
                self.decision = self.evidence.assess(self.workspace)
            elif python_change:
                self.decision = ("Blocked", result)
            outcome = result
            if python_change and self.decision:
                return self.decision[0]
            return outcome
        except UnknownEdit:
            self.clear()
            self.stop_reason = "unknown_edit"
            self.tell("Edit outcome unknown. Stopped the batch. Inspect the files and /journal before retrying.")
            if python_change:
                self.decision = ("Blocked", "edit outcome unknown")
            outcome = "paused"
            return "Blocked" if python_change else outcome
        except (Deadline, KeyboardInterrupt) as exc:
            # A deadline can arrive after assessment, before the decision is returned.
            outcome = "interrupted"
            self.stop_reason = "timeout" if isinstance(exc, Deadline) else None
            raise
        finally:
            if outcome == "interrupted":
                if self.stop_reason != "timeout":
                    self.stop_reason = None
                if self.parallel_reads:
                    # Delivery can stop after caching the group, before the provider sees it.
                    self.clear()
                if python_change or self.evidence.reviewed:
                    self.decision = ("Blocked", outcome)
            stop = self.stop_reason or outcome
            tokens, output = usage.totals(self.phases, outcome)
            self.tokens = tokens
            spend = f"{tokens:,} tokens" if tokens is not None else "tokens unknown"
            if output is not None and self.provider_seconds > 0:
                rate = output / self.provider_seconds
                spend += f" · {output:,} output · {rate:.1f} tok/s (provider time)"
            tools = count(self.attempts, "tool") if self.budget is None else f"{self.attempts}/{self.budget} tools"
            self.last = (f"{outcome} · {count(self.requests, 'model request')} · {tools} · "
                         f"{count(self.edits, 'edit')} · {count(self.checks, 'test run')} · {spend} · "
                         f"{time.monotonic()-start:.1f}s")
            if stop != outcome:
                self.last += " · " + stop.replace("_", " ")
            self.recent.append(f'Turn {self.turn_number} · {self.last}')
            if journal.active:
                for n, op in enumerate(journal.active['calls'], journal.active['omitted'] + 1):
                    result = op.get('result', {})
                    event = op['events'][-1]
                    label = 'returned' if event == 'read-only' else result.get('outcome', event)
                    if 'code' in result:
                        label = f"process exit {result['code']}"
                    self.outcomes.append(f"Turn {self.turn_number} · #{n} · {op['tool']} · {label}")
            if self.phases:
                self.last += "\n" + "\n".join(usage.describe(self.phases))
            if self.repair and self.repair.best and (not self.decision or self.decision[0] != "CandidateReady"):
                self.last += "\n" + self.repair.best
            journal.end(outcome, self.decision, tokens, output, self.evidence.observed,
                        inference={"stop": stop, "requests": self.requests, "phases": self.phases})
            if self.decision and self.decision[0] == "CandidateReady":
                self.state.learn("edit-test", self.tell)

    def model_request(self, messages):
        phase = "initial"
        if self.repair and not self.repair.passed and len(self.repair.seen) > 1:
            phase = "repair"
        elif self.edits:
            phase = "after_test" if self.evidence.receipt else "after_edit"
        # Reserve a missing observation first, including for an interrupt during aggregation.
        completed = self.phases
        self.phases = usage.record(completed, phase, "interrupted", 0, None)
        outcome, counts, elapsed = "interrupted", None, 0.0
        started = time.perf_counter()
        try:
            try:
                raw = self.view.request(self.provider, messages) if self.view else self.provider(messages)
            finally:
                elapsed = time.perf_counter() - started
                self.provider_seconds += elapsed
            if isinstance(raw, dict):
                counts = normalize_usage(raw.get("usage"))
            text, calls = parse_reply(raw)
            outcome = "tools" if calls else "answer"
            return text, calls
        except (ValueError, RecursionError, TimeoutError, Deadline) as exc:
            if isinstance(exc, RejectedReply):
                counts = normalize_usage(exc.usage)
            outcome = "model_error"
            if isinstance(exc, (TimeoutError, Deadline)) or isinstance(exc.__cause__, TimeoutError):
                outcome = self.stop_reason = "timeout"
            raise
        finally:
            self.phases = usage.record(completed, phase, outcome, elapsed, counts)

    def _turn(self, prompt):
        self.workspace.stale.clear()
        system = SYSTEM + ("\n" + PONYTAIL if self.ponytail else "")
        if self.plan:
            system += '\nPlan mode is read-only. Use only list, read and search. Propose steps without editing or testing.'
        if self.python_change:
            system += ("\nPython change request: edit only .py files. Request the test tool after the last edit. "
                       "Describe any missing or failed checks. The user decides whether to accept the change.")
            if self.workspace.python_scope == "stage-python":
                system += " Edits and tests use a private candidate. No files in the project will be written."
        if self.state.notes:
            system += "\nUser's project notes:\n" + "\n".join(self.state.notes)
        remaining = self.budget
        if self.repair:
            # A user-requested restore is one private edit. Charge it and both fresh checks.
            steps = ("baseline", "restore", "retest") if self.workspace.retrying else ("baseline",)
            if remaining is not None and remaining < (4 if self.reserve else len(steps)):
                raise StopRepair("Insufficient budget for the required checks.")
            task = prompt
            for step in steps:
                call = function_call(step, "edit" if step == "restore" else "test", "{}")
                if self.policy.batch([call], 1) != ["run"]:
                    return "budget"
                self.attempts += 1
                if remaining is not None:
                    remaining -= 1
                try:
                    if step == "restore":
                        target = self.workspace.restore(task)
                        self.evidence.restored(self.workspace.changes, target)
                        self.edits += 1
                        continue
                    attempt = self.workspace.journal.attempt("test", None, {}, "run")
                    report, _ = self.tool(call["function"], attempt)
                except Refused as exc:
                    self.tell(exc)
                    if isinstance(exc, Declined):
                        return "declined"
                    self.stop_reason = "repair"
                    return "paused"
                except OSError as exc:
                    raise UnknownEdit from exc
                if step == "baseline":
                    prompt += "\n" + self.repair.baseline(self.evidence.receipt, report)
                else:
                    feedback = self.repair.checked(self.workspace, self.evidence, report, remaining)
                    self.tell(feedback)
                    prompt += "\nRestored a reviewed partial fix. Untrusted fresh result:\n" + report + "\n" + feedback
            if remaining == 0:
                return "budget"
        if self.edit_scope:
            prompt += ("\nEdit only these files, listed in suggested dependency order (untrusted path data): "
                       + json.dumps(self.edit_scope) + ". Read each before editing. Test after the last change.")
        messages = [{"role": "system", "content": system}, *self.history,
                    {"role": "user", "content": prompt}]
        previous, streak, longest = None, 0, 0
        refused_rounds = 0
        context = ReadContext() if self.compact_context else None
        while remaining is None or remaining > 0:
            if self.reserve and remaining is not None and remaining <= 4:
                messages[0] = {"role": "system", "content": system + "\n" + self.verification_hint(remaining)}
            elif self.finish_hint and self.python_change:
                receipt = self.evidence.receipt
                hint = ""
                if self.evidence.changed() and receipt and receipt.code == 0 and receipt.tests:
                    hint = "\nIf the requested work is complete, report the test result now. Further edits require a new test."
                messages[0] = {"role": "system", "content": system + hint}
            if context:
                self.compacted += context.compact(messages)
            try:
                text, calls = self.model_request(messages)
            except (ValueError, RecursionError) as exc:
                self.clear()
                self.tell(f"Model request stopped: {exc}. Check /changes before retrying. Session undo is available.")
                return "model_error"
            reply = {"role": "assistant", "content": text}
            if not calls:
                self.history = [*messages[1:], reply]
                if longest:
                    self.state.observe(self.state.answered, longest)
                self.tell(f"Model · {text}")
                return "answered"

            # Entire batch checked and any incident persisted before the first
            # filesystem operation. Denied attempts consume budget too.
            # Each replay witness records the effective native cap for this batch.
            cap = MAX_BATCH if remaining is None else min(remaining, MAX_BATCH)
            verdicts = self.policy.batch(calls, cap)
            wire = list(transcript(calls, len(messages)))
            messages.append(reply | {"tool_calls": wire})
            observations = []
            effects = self.edits + self.checks
            paths = []
            if self.parallel_reads and not self.reserve:
                paths = parallel.independent_paths(self.policy, calls, verdicts)
            group, texts = [], None
            if paths:
                if remaining is not None:
                    remaining -= len(paths)
                self.attempts += len(paths)
                group = [self.workspace.journal.attempt("read", c["id"], c["function"]["arguments"], "run") for c in calls]
                texts = parallel.read_group(self.workspace, paths, group)
            for i, (raw_call, call, verdict) in enumerate(zip(calls, wire, verdicts, strict=True)):
                if verdict == "cut":
                    break
                fn = call["function"]
                if paths:
                    attempt = group[i]
                else:
                    if remaining is not None:
                        remaining -= 1
                    self.attempts += 1
                    attempt = self.workspace.journal.attempt(fn["name"], raw_call["id"], fn["arguments"], verdict)
                if paths:
                    if texts is None:
                        result, observation = "Read group unavailable or changed. Request fresh reads separately.", None
                        self.tell(result)
                    else:
                        attempt["events"] = ["read-only"]
                        result = texts[i]
                        observation = ("read", {"path": paths[i]}, result)
                        self.tell(f"Read · {paths[i]}")
                elif verdict == "run":
                    # A confirmation run spends a remaining check (base, solve, two repairs).
                    if self.repair and self.repair.passed and (fn["name"] == "edit" or (
                            fn["name"] == "test" and self.checks >= 4)):
                        attempt["events"] = ["refused"]
                        raise StopRepair("Public checks passed. Further edits or checks beyond the limit require a new request.")
                    try:
                        result, observation = self.tool(fn, attempt)
                    except Declined as exc:
                        self.tell(exc)
                        return "declined"
                    if self.repair and fn["name"] == "test":
                        if call is not wire[-1]:
                            raise StopRepair("A repair test must end the batch. Review the result before continuing.")
                        feedback = self.repair.checked(self.workspace, self.evidence, result, remaining)
                        self.tell(feedback)
                        result += "\n" + feedback
                else:
                    result, observation = LABEL[verdict], None
                    self.tell(f"Skipped · {result}")
                    if verdict in ("duplicate", "empty_id"):
                        result += ". This call was skipped. Check existing results and use a fresh ID only for missing work."
                observations.append(observation)
                if context:
                    context.record(len(messages), observation, attempt)
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})

            if remaining == 0:
                self.tell(f"Stopped at {self.budget} tool attempts. Review the changes before continuing.")
                return "budget"
            if remaining is None:
                # A failed round is different from a successful read with unchanged output.
                progressed = any(observations) or self.edits + self.checks > effects
                refused_rounds = 0 if progressed else refused_rounds + 1
                if refused_rounds == 4:
                    self.tell("Paused · four consecutive rounds without a completed tool. Review the refusals.")
                    self.stop_reason = "no_progress"
                    return "paused"
            if observations and all(observations):
                streak = streak + 1 if observations == previous else 1
                previous = observations
                if self.policy.pause(streak):
                    self.state.observe(self.state.stalls, streak)
                    self.tell(f"Paused · {streak} identical read-only rounds with unchanged results.")
                    self.tell(self.policy.propose())
                    self.stop_reason = "read_stall"
                    return "paused"
                longest = max(longest, streak)
            else:
                previous, streak = None, 0
