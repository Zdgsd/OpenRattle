"""Scripted search and read control for M4. No inference, writes to the project by tools or network."""
import argparse
import copy
import json
import tempfile
from pathlib import Path

from benchmark.skill_tokens import TEMPLATE, TOKENIZER, checked
from openrattle_cli.policy import Policy
from openrattle_cli.provider import PAGE_TOOLS, envelope, function_call
from openrattle_cli.session import Session
from openrattle_cli.state import Project
from openrattle_cli.workspace import Workspace


def requests(size, page):
    offset = size // 2
    lines = [f"item_{i} = {i}\n" for i in range(size)]
    function = "def normalize(x):\n    return x + 17\n"
    lines[offset - 1:offset + 1] = [function]
    source = "".join(lines)
    turns = []

    def respond(messages):
        turns.append(copy.deepcopy(messages))
        if len(turns) == 1:
            return envelope("", [function_call("s", "search", '{"path":".","text":"def normalize("}')])
        result = messages[-1]["content"]
        if len(turns) == 2:
            if result != f"sample.py:{offset}: def normalize(x):":
                raise ValueError("missing or ambiguous search result")
            args: dict[str, str | int] = {"path": "sample.py"}
            if page:
                args.update(offset=int(result.split(":")[1]), limit=2)
            return envelope("", [function_call("r", "read", json.dumps(args))])
        if result != (f"Lines {offset}-{offset + 1} of {size}:\n" + function if page else source):
            raise ValueError("read did not return the expected source")
        return envelope("17", [])

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "work"
        root.mkdir()
        (root / "sample.py").write_text(source)
        policy = Policy(Project(root.parent), lambda _: None)
        workspace = Workspace(root, policy, policy.tell, lambda _: False)
        session = Session(workspace, respond, 3, read_pages=True)
        if session.turn("Find normalize in this project. What does it add to x?") != "answered" or session.attempts != 2:
            raise ValueError("incomplete search and read")
    return turns


def main():
    from jinja2.sandbox import ImmutableSandboxedEnvironment
    from tokenizers import Tokenizer

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tokenizer", type=Path)
    parser.add_argument("template", type=Path)
    parser.add_argument("--page", action="store_true")
    args = parser.parse_args()
    tokenizer = Tokenizer.from_str(checked(args.tokenizer, TOKENIZER).decode())
    env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True)
    env.filters["tojson"] = lambda value: json.dumps(value, ensure_ascii=False)
    template = env.from_string(checked(args.template, TEMPLATE).decode())
    for size in (8, 100, 1000):
        counts = []
        for messages in requests(size, args.page):
            for message in messages:
                for call in message.get("tool_calls", []):
                    fn = call["function"]
                    fn["arguments"] = json.loads(fn["arguments"])
            prompt = template.render(messages=messages, tools=PAGE_TOOLS, add_generation_prompt=True)
            counts.append(len(tokenizer.encode(prompt, add_special_tokens=False).ids))
        print(f"{size} lines: {counts} = {sum(counts)} input tokens")


if __name__ == "__main__":
    main()
