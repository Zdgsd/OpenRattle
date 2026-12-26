"""Interactive agent turns. The model has no memory, policy or approval commands."""
import json
import re
import time
from collections import deque

from .policy import LABEL
from .provider import SYSTEM, arguments, parse_reply
from .runner import run_tests
from .workspace import Declined, Refused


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


class Session:
    def __init__(self, workspace, provider, budget, view=None):
        self.workspace = workspace
        self.policy = workspace.policy
        self.state = self.policy.state
        self.tell = workspace.tell
        self.provider, self.budget = provider, budget
        self.view = view
        self.plan = False
        self.tasks: list[tuple[bool, str]] = []
        self.history = []
        self.last = "No requests yet."
        self.recent = deque(maxlen=32)
        self.outcomes = deque(maxlen=96)
        self.turn_number = self.input_tokens = self.output_tokens = 0
        self.split_usage = False
        self.last_budget = budget
        self.edits = self.checks = self.attempts = self.requests = self.tokens = 0
        self.complete_usage = False

    def status(self):
        return self.last

    def clear(self):
        self.history.clear()
        self.workspace.seen.clear()

    def tool(self, fn):
        name = fn["name"]
        if self.plan and name in ('edit', 'test'):
            refusal = 'Plan mode is read-only. Only the user can switch to /build.'
            self.tell(f'Skipped · {name} · {refusal}')
            return refusal, None, 'blocked in Plan'
        try:
            args = arguments(fn)
        except (ValueError, RecursionError):
            return "Invalid arguments. Follow the tool schema.", None, 'invalid arguments'
        try:
            if name == "test":
                code, report = run_tests(self.workspace)
                self.checks += 1
                if self.edits and code == 0 and re.search(r"^Ran [1-9]\d* tests? in ", report, re.M):
                    self.state.learn("edit-test", self.tell)
                return report, None, f'process exit {code}'
            if name == "edit":
                result = self.workspace.edit(**args)
                self.edits += 1
                if args["path"] in self.workspace.stale:
                    self.workspace.stale.remove(args["path"])
                    self.state.learn("refresh-edit", self.tell)
                return result, None, 'applied'
            path = args["path"]
            if name == "list":
                text = json.dumps(self.workspace.listing(path), ensure_ascii=False)
            elif name == "search":
                text = self.workspace.search(**args)
            elif name == "read":
                text = self.workspace.read(path)
            else:
                raise Refused("Unknown tool.")
            label = f"{name.capitalize()} · {path}"
            if self.view:
                self.view.tool(label, text)
            else:
                self.tell(label)
            # The streak comparison uses the previous round only. A changed
            # result resets it. Results also enter the in-memory chat history.
            return text, (name, path, args.get("text"), text), 'returned'
        except Declined:
            raise
        except Refused as exc:
            self.tell(f"{name}: {exc}")
            return str(exc), None, 'refused'
        except OSError:
            self.tell(f"{name}: file or isolation operation failed.")
            return "Operation failed. Check the visible path and tool availability.", None, 'operation failed'

    def turn(self, prompt):
        self.turn_number += 1
        self.last_budget = self.budget
        self.edits = self.checks = self.attempts = self.requests = 0
        self.tokens = self.input_tokens = self.output_tokens = 0
        self.complete_usage = self.split_usage = True
        start = time.monotonic()
        outcome = "interrupted"
        try:
            outcome = self._turn(prompt)
            return outcome
        finally:
            usage = f"{self.tokens:,} tokens" if self.complete_usage and self.requests else "tokens unknown"
            self.last = (f"{outcome} · {count(self.requests, 'model request')} · {self.attempts}/{self.budget} tools · "
                          f"{count(self.edits, 'edit')} · {count(self.checks, 'test run')} · {usage} · "
                          f"{time.monotonic()-start:.1f}s")
            self.recent.append(f'Turn {self.turn_number} · {self.last}')

    def record_usage(self, usage):
        if not isinstance(usage, dict) or type(usage.get('total_tokens')) is not int or usage['total_tokens'] <= 0:
            self.complete_usage = False
            return
        self.tokens += usage['total_tokens']
        incoming = usage.get('prompt_tokens', usage.get('input_tokens'))
        outgoing = usage.get('completion_tokens', usage.get('output_tokens'))
        if (type(incoming) is int and type(outgoing) is int and min(incoming, outgoing) >= 0
                and incoming + outgoing == usage['total_tokens']):
            self.input_tokens += incoming
            self.output_tokens += outgoing
        else:
            self.split_usage = False

    def _turn(self, prompt):
        self.workspace.stale.clear()
        system = SYSTEM
        if self.plan:
            system += '\nPlan mode is read-only. Use only list, read and search. Propose steps without editing or testing.'
        if self.state.notes:
            system += "\nUser's project notes:\n" + "\n".join(self.state.notes)
        messages = [{"role": "system", "content": system}, *self.history,
                    {"role": "user", "content": prompt}]
        remaining = self.budget
        previous, streak, longest = None, 0, 0
        while remaining:
            self.requests += 1
            try:
                raw = self.view.request(self.provider, messages) if self.view else self.provider(messages)
                text, calls = parse_reply(raw)
            except KeyboardInterrupt:
                self.complete_usage = False
                raise
            except (ValueError, RecursionError) as exc:
                self.complete_usage = False
                self.clear()
                self.tell(f"Model request stopped: {exc}. Check /changes before retrying. Use /models for setup.")
                return "model_error"
            self.record_usage(raw.get('usage'))
            reply = {"role": "assistant", "content": text}
            if not calls:
                self.history = [*messages[1:], reply]
                if longest:
                    self.state.observe(self.state.answered, longest)
                self.tell(f"Model · {text}")
                return "answered"

            # Entire batch checked and any incident persisted before the first
            # filesystem operation. Denied attempts consume budget too.
            verdicts = self.policy.batch(calls, remaining)
            wire = list(transcript(calls, len(messages)))
            messages.append(reply | {"tool_calls": wire})
            observations = []
            for call, verdict in zip(wire, verdicts, strict=True):
                if verdict == "cut":
                    break
                remaining -= 1
                self.attempts += 1
                prefix = f'Turn {self.turn_number} · #{self.attempts} · '
                if verdict == "run":
                    name = call['function']['name']
                    try:
                        result, observation, outcome = self.tool(call["function"])
                    except Declined as exc:
                        self.outcomes.append(f'{prefix}{name} · declined')
                        self.tell(exc)
                        return "declined"
                    self.outcomes.append(f'{prefix}{name} · {outcome}')
                else:
                    result, observation = LABEL[verdict], None
                    self.outcomes.append(f'{prefix}Skipped · {result}')
                    self.tell(f"Skipped · {result}")
                    if verdict in ("duplicate", "empty_id"):
                        result += ". This call was skipped. Check existing results and use a fresh ID only for missing work."
                observations.append(observation)
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})

            if not remaining:
                self.tell(f"Stopped at {self.budget} tool attempts. Review the changes before continuing.")
                return "budget"
            if observations and all(observations):
                streak = streak + 1 if observations == previous else 1
                previous = observations
                if self.policy.pause(streak):
                    self.state.observe(self.state.stalls, streak)
                    self.tell(f"Paused · {streak} identical read-only rounds with unchanged results.")
                    self.tell(self.policy.propose())
                    return "paused"
                longest = max(longest, streak)
            else:
                previous, streak = None, 0
