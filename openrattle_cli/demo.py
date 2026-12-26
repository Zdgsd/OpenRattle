"""Offline first run: exercise real gates and file operations against a disposable fixture."""
import json
import tempfile
from pathlib import Path

from .policy import Policy
from .provider import envelope, function_call
from .session import Session
from .state import Project
from .workspace import Workspace


class Tour:
    """A single guided edit, always on a disposable workspace with normal approvals."""
    model = 'Offline tour'
    host = 'scripted · no network'

    def __call__(self, messages):
        last = messages[-1]
        args = {'path': 'banner.txt'}
        if last['role'] == 'user':
            return envelope('', [function_call('inspect', 'read', json.dumps(args))])
        if last['content'] == 'Hello, Jo!\n':
            args.update(old='Hello', new='Welcome')
            return envelope('', [function_call('change', 'edit', json.dumps(args))])
        return envelope('## Try the controls\n- `/changes` shows the reviewed diff.\n'
                        '- `/undo` lets you restore the original greeting.\n'
                        '- `/quit` removes this practice project.', [])


def demonstrate(tell, verify):
    def call(key, name, **args):
        return {"type": "function", "id": key,
                "function": {"name": name, "arguments": json.dumps({"path": "banner.txt", **args})}}

    read = call("example", "read")
    edit = call("change", "edit", old="Hello", new="Welcome")
    script = iter([[read, read], [edit], [read], [edit], [], *[[read]] * 4])

    def reply(messages):
        calls = next(script)
        return {"choices": [{"finish_reason": "tool_calls" if calls else "stop", "message": {
            "role": "assistant", "content": "" if calls else "Updated the greeting and preserved the name.",
            "tool_calls": calls}}]}

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        root = folder / "sample"
        root.mkdir()
        banner = root / "banner.txt"
        banner.write_text("Hello, Sam!\n")

        def simulated_approval(question):
            tell(f"{question} [demo: yes]")
            if banner.read_text() == "Hello, Sam!\n":
                tell("Another editor changed Sam to Jo during review.")
                banner.write_text("Hello, Jo!\n")
            return True

        tell("OpenRattle · offline demo · scripted replies and approvals · temporary files")
        policy = Policy(Project(folder), tell, verify=verify)
        workspace = Workspace(root, policy, tell, simulated_approval)
        session = Session(workspace, reply, 12)
        tell("Request: Change Hello to Welcome in the banner.")
        session.turn("Update the greeting.")
        if banner.read_text() != "Welcome, Jo!\n":
            raise RuntimeError("Demo did not preserve the concurrent edit.")
        tell("\nNext request: simulate a model stuck reading the same file.")
        if session.turn("Inspect the banner.") != "paused":
            raise RuntimeError("Expected the read guard to pause.")
        tell(policy.select(True, simulated_approval))
        tell("\nReopening project and checking saved decisions…")
        restarted = Policy(Project(folder), tell, verify=verify)
        state = restarted.state
        if len(state.cases) != 1 or state.conflicts != {True} or not state.early:
            raise RuntimeError("Demo replay did not recover the expected cases.")
        tell("Replay passed · duplicate ID, stale approval, read stall and contrasting inputs.")
        tell("AnTT dispatch model checked." if verify else "Native replay only. AnTT was not configured.")
        tell("Final banner: " + banner.read_text().strip())
