"""Interactive agent turns. The model has no memory, policy or approval commands."""
import json
import re

from .policy import LABEL
from .provider import SYSTEM, arguments, parse_reply
from .runner import run_tests
from .workspace import Declined, Refused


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
    def __init__(self, workspace, provider, budget):
        self.workspace = workspace
        self.policy = workspace.policy
        self.state = self.policy.state
        self.tell = workspace.tell
        self.provider, self.budget = provider, budget
        self.history = []

    def clear(self):
        self.history.clear()
        self.workspace.seen.clear()

    def tool(self, fn):
        name = fn["name"]
        try:
            args = arguments(fn)
        except (ValueError, RecursionError):
            return "Invalid arguments. Follow the tool schema.", None
        try:
            if name == "test":
                code, report = run_tests(self.workspace)
                if self.edited and code == 0 and re.search(r"^Ran [1-9]\d* tests? in ", report, re.M):
                    self.state.learn("edit-test", self.tell)
                return report, None
            if name == "edit":
                result = self.workspace.edit(**args)
                self.edited = True
                if args["path"] in self.workspace.stale:
                    self.workspace.stale.remove(args["path"])
                    self.state.learn("refresh-edit", self.tell)
                return result, None
            path = args["path"]
            if name == "list":
                text = json.dumps(self.workspace.listing(path), ensure_ascii=False)
            elif name == "read":
                text = self.workspace.read(path)
            else:
                raise Refused("Unknown tool.")
            self.tell(f"{name.capitalize()} · {path}")
            # The streak comparison uses the previous round only. A changed
            # result resets it. Results also enter the in-memory chat history.
            return text, (name, path, text)
        except Declined:
            raise
        except Refused as exc:
            self.tell(f"{name}: {exc}")
            return str(exc), None
        except OSError:
            self.tell(f"{name}: file or isolation operation failed.")
            return "Operation failed. Check the visible path and tool availability.", None

    def turn(self, prompt):
        self.edited = False
        self.workspace.stale.clear()
        system = SYSTEM
        if self.state.notes:
            system += "\nUser's project notes:\n" + "\n".join(self.state.notes)
        messages = [{"role": "system", "content": system}, *self.history,
                    {"role": "user", "content": prompt}]
        remaining = self.budget
        previous, streak, longest = None, 0, 0
        while remaining:
            text, calls = parse_reply(self.provider(messages))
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
                if verdict == "run":
                    try:
                        result, observation = self.tool(call["function"])
                    except Declined as exc:
                        self.tell(exc)
                        return "declined"
                else:
                    result, observation = LABEL[verdict], None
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
