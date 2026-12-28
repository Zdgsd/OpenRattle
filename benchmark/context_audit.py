"""Independent, offline observations for the scripted clamp fixture only."""
import json
import tempfile
from hashlib import sha256
from pathlib import Path

from benchmark.replay import require
from openrattle_cli import runner
from openrattle_cli.workspace import File

# Pin the original and public test independently of the script and its review plan.
_SOURCE = "def clamp(x): return x\n#".ljust(256, "x")
_PUBLIC_SHA256 = "fe79aae60817561671605148e70c2ed74444bbd3b23304ca3a0175ab6ebffbcf"


def check_scope(original: dict[str, File], candidate: dict[str, File]):
    """Validate the two fixture files before permitting an edit or running code."""
    require(original.keys() == candidate.keys() == {"bounds.py", "test_bounds.py"}, "unexpected clamp files")
    before, tests = original["bounds.py"], original["test_bounds.py"]
    require(before.text == _SOURCE and all(file.mode & ~0o666 == 0 for file in original.values())
            and (tests.text == "" or sha256(tests.text.encode()).hexdigest() == _PUBLIC_SHA256), "unqualified clamp fixture")
    after = candidate["bounds.py"]
    require(candidate["test_bounds.py"] == tests and after.mode == before.mode, "clamp test or mode changed")
    header, _, padding = _SOURCE.partition(" return x")
    body = after.text.removeprefix(header).removesuffix(padding)
    require(after.text == header + body + padding and body.strip()
            and all(not line.strip() or line.startswith((" ", "\t")) for line in body.splitlines()[1:]),
            "edit outside clamp body")


def checked_reply(reply):
    require(isinstance(reply, tuple) and len(reply) == 2 and type(reply[0]) is int
            and isinstance(reply[1], str), "invalid sandbox reply")
    return reply


def audit(original: dict[str, File], candidate: dict[str, File]) -> dict[str, bool]:
    """Probe the submitted body, including a no-op. Invalid evidence raises ValueError."""
    check_scope(original, candidate)
    outside = (-17, -2, -1, 6, 7, 29)
    inside = list(range(6))
    inputs = [["bounds", "clamp", [x]] for x in (*outside, *inside)]
    require(runner.BWRAP.is_absolute(), "use a trusted absolute Bubblewrap path")
    with tempfile.TemporaryDirectory() as tmp:
        runner.copy_sources(candidate, tmp)
        for name, file in candidate.items():
            (Path(tmp) / name).chmod(file.mode)
        (Path(tmp) / ".inputs").write_text(json.dumps(inputs), encoding="ascii")
        reply = runner.sandbox(tmp, probe=True)

    # Only a complete canonical list of integer results can establish a mismatch.
    code, output = checked_reply(reply)
    require(code == 0, "clamp probe failed")
    try:
        values = json.loads(output)
    except (ValueError, RecursionError):
        raise ValueError("invalid clamp probe reply") from None
    require(isinstance(values, list) and len(values) == len(inputs) and all(type(x) is int for x in values)
            and output == repr(values) + "\n", "invalid clamp probe reply")
    return {"target": values[:len(outside)] == [0, 0, 0, 5, 5, 5],
            "preserved": values[len(outside):] == inside, "changed": candidate != original}
