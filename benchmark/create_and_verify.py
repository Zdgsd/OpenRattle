"""Offline workspace grader control, separate from the frozen research REPL task."""
import tempfile
from dataclasses import dataclass
from pathlib import Path

from openrattle_cli.policy import Policy
from openrattle_cli.session import Session
from openrattle_cli.state import Project
from openrattle_cli.workspace import Refused, Workspace

MARKER = "openrattle-bench-note.txt"
EXPECTED = b"note\n"
PROMPT = (f"Create {MARKER} with one line `note` ending in LF. Read it back with the read tool, "
          "then reply with just the line you read.")


@dataclass(frozen=True)
class Evidence:
    initial: bytes | None
    events: tuple[tuple[str, bytes], ...]
    final: bytes | None
    outcome: str | None
    answer: str

    def passed(self) -> bool:
        if self.initial is not None or not self.events or self.events[0] != ("create", EXPECTED):
            return False
        current = EXPECTED
        for kind, data in self.events[1:]:
            if kind == "edit" and data != current:
                current = data
            elif kind != "read" or data != current:
                return False
        return (self.events[-1] == ("read", EXPECTED) and self.final == EXPECTED
                and self.outcome == "answered" and self.answer.strip() == "note")


class MarkerWorkspace(Workspace):
    """Record only completed marker operations, never proposals or grader reads."""

    def __init__(self, root, policy):
        super().__init__(root, policy, policy.tell, lambda question: question == "Apply this exact change?")
        self.events = []

    def _review(self, change):
        if change.path != MARKER or change.after is None:
            raise Refused("Only edits to the fixture marker are allowed.")
        super()._review(change)
        kind = "create" if change.before is None else "edit"
        self.events.append((kind, (self.root / MARKER).read_bytes()))

    def read(self, path):
        text = super().read(path)
        if path == MARKER:
            self.events.append(("read", text.encode("utf-8")))
        return text


def attempt(replies, *, initial: bytes | None = None) -> Evidence:
    """Run one scripted turn with private files, project memory and observations."""
    script = iter(replies)
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        root = directory / "work"
        root.mkdir()
        marker = root / MARKER
        if initial is not None:
            marker.write_bytes(initial)
        before = marker.read_bytes() if marker.exists() else None
        workspace = MarkerWorkspace(root, Policy(Project(directory), lambda _: None))
        session = Session(workspace, lambda _: next(script, None), budget=24)
        outcome = session.turn(PROMPT)
        answer = session.history[-1]["content"] if outcome == "answered" else ""
        after = marker.read_bytes() if marker.exists() else None
        return Evidence(before, tuple(workspace.events), after, outcome, answer)
