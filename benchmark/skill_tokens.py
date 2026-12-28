"""Reproduce the offline input-cost control in benchmark/README.md. No model or network."""
import argparse
import copy
import hashlib
import json
import tempfile
from pathlib import Path

from openrattle_cli.policy import Policy
from openrattle_cli.provider import TOOLS, envelope, function_call
from openrattle_cli.session import Session
from openrattle_cli.state import Project
from openrattle_cli.workspace import Workspace

TOKENIZER = "6f32ce20dc35f57a7f9ad1eac03525bd7d30f9df8cea6507e958279cc3657706"
TEMPLATE = "2dda373b9705a692af9a9b65cd402d597ff87b9e917d0e737510bc5f75d74529"
UPSTREAM = "9badd22a32e19cb884e46dfa8d3aae82bb81dfa5484105b8b4f0262df823a509"


def checked(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"unexpected input digest: {path.name}")
    return data


def upstream_skill(path):
    return checked(path, UPSTREAM).decode().split("---\n", 2)[2].strip()


def template_messages(messages):
    # The Qwythos template consumes structured arguments, not wire JSON strings.
    turn = copy.deepcopy(messages)
    for message in turn:
        for call in message.get("tool_calls", []):
            fn = call["function"]
            fn["arguments"] = json.loads(fn["arguments"])
    return turn


def token_counter(tokenizer_path, template_path):
    from jinja2.sandbox import ImmutableSandboxedEnvironment
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_str(checked(tokenizer_path, TOKENIZER).decode())
    env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True)
    env.filters["tojson"] = lambda value: json.dumps(value, ensure_ascii=False)
    template = env.from_string(checked(template_path, TEMPLATE).decode())

    def count(turn, tools):
        prompt = template.render(messages=turn, tools=tools, add_generation_prompt=True)
        return len(tokenizer.encode(prompt, add_special_tokens=False).ids)

    return count


def requests(ponytail):
    """Capture the actual requests of an identical scripted edit in each fresh session."""
    before = "def clamp(x, lo, hi):\n    return max(lo, x)\n"
    after = "def clamp(x, lo, hi):\n    return min(hi, max(lo, x))\n"
    read = function_call("r", "read", json.dumps({"path": "bounds.py"}))
    edit = function_call("e", "edit", json.dumps({"path": "bounds.py", "old": "max(lo, x)",
                                                  "new": "min(hi, max(lo, x))"}))
    script = iter([envelope("", [read]), envelope("", [edit]), envelope("", [read]),
                   envelope("Updated clamp and reread bounds.py. Tests not run.", [])])
    turns = []

    def reply(messages):
        turns.append(template_messages(messages))
        return next(script)

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        root = folder / "work"
        root.mkdir()
        source = root / "bounds.py"
        source.write_text(before)
        policy = Policy(Project(folder), lambda _: None)
        workspace = Workspace(root, policy, policy.tell, lambda q: q == "Apply this exact change?")
        session = Session(workspace, reply, 24, ponytail=ponytail)
        outcome = session.turn("Fix clamp in bounds.py so the upper bound is respected. Read back the change.")
        if (outcome != "answered" or session.edits != 1 or source.read_text() != after
                or turns[-1][-1] != {"role": "tool", "tool_call_id": "r", "content": after}):
            raise RuntimeError("scripted edit or readback changed")
    return turns


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tokenizer", type=Path)
    parser.add_argument("template", type=Path)
    parser.add_argument("skill", type=Path)
    args = parser.parse_args()
    count = token_counter(args.tokenizer, args.template)
    full = upstream_skill(args.skill)
    plain, compact = requests(False), requests(True)
    if [m[1:] for m in plain] != [m[1:] for m in compact]:
        raise RuntimeError("scripted transcripts diverged")
    expanded = copy.deepcopy(plain)
    for turn in expanded:
        turn[0]["content"] += "\n" + full
    for label, turns in [("stock", plain), ("compact", compact), ("full", expanded)]:
        counts = [count(turn, TOOLS) for turn in turns]
        print(f"{label}: {counts} = {sum(counts)} input tokens")


if __name__ == "__main__":
    main()
