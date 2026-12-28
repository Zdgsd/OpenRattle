"""M4.3: qualify each fault in isolation, then grade both files together."""
import json
from hashlib import sha256
from pathlib import Path

from benchmark.context_tasks import Module
from benchmark.replay import require
from benchmark.retrieval_tasks import audit, fixture, in_scope
from openrattle_cli.provider import envelope, function_call

STRATA = ("plan-cold", "plan-returning")
PATHS = ("core.py", "label.py")
PINS = {
    "isleap": ("calendar", "69bce110ecb19bf03d90fceddeb4f6704091c6f615ed6e8870fce5116ea2130e", "common"),
    "basename": ("posixpath", "b7fe3db38f32ea2cf16945b6e7d0c09265e0f73306387cc3d53c3f53aea92959", "(root)"),
    "capwords": ("string", "bc57c407a8397ee2bea8683d0ce0a563a060c74c785ff36fc6555d66a9c7a566", "Untitled"),
}


class Pair(Module):
    @property
    def prompt(self):
        return (f"Fix {self.name} in core.py and display in label.py. {self.request} "
                f"In display, use {PINS[self.name][2]!r} instead of 'missing' for a false or empty result. "
                "Change only these two function bodies. Preserve other behavior and run the public tests.")

    def files(self):
        module, pin, _ = PINS[self.name]
        raw = (Path("/usr/lib/python3.10") / (module + ".py")).read_bytes()
        require(sha256(raw).hexdigest() == pin, "unexpected CPython source")
        label = (f"from core import {self.name}\n\ndef display(x):\n    result = {self.name}(x)\n"
                 "    return str(result) if result else 'missing'\n")
        return {"core.py": raw.decode(), "label.py": label}

    def adapter(self):
        return f"import core, label\n\ndef check(x):\n    return [core.{self.name}(x), label.display(x)]\n"


TASKS = (
    Pair("isleap", "core.py", 102, "A century year must be divisible by 400 to be a leap year.",
         "year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)", "year % 4 == 0",
         ((1900, [False, "common"]), (2023, [False, "common"]), (2024, [True, "True"]), (2000, [True, "True"]))),
    Pair("basename", "core.py", 140, "Return the final path component with its original case, including empty names.",
         "return p[i:]", "return p[i:].lower()",
         (("src/README", ["README", "README"]), ("a/", ["", "(root)"]), ("a/b", ["b", "b"]), ("file", ["file", "file"]))),
    Pair("capwords", "core.py", 37, "Capitalize each word instead of uppercasing every letter. Preserve separator handling.",
         "x.capitalize()", "x.upper()",
         (("a BC", ["A Bc", "A Bc"]), ("   ", ["", "Untitled"]), ("a", ["A", "A"]), ("b   c", ["B C", "B C"]))),
)


def label_scope(before, after):
    prefix = before.partition("\n    result")[0] + "\n"
    return (before != after and after.startswith(prefix) and after.endswith("\n") and after[len(prefix):].strip()
            and all(not line.strip() or line.startswith((" ", "\t")) for line in after[len(prefix):].split("\n")))


def qualify(task):
    files = fixture(task)
    core = task.files()[task.path]
    fixed = files["label.py"].replace("'missing'", repr(PINS[task.name][2]))
    require(in_scope(task, files[task.path]) and label_scope(files["label.py"], fixed), "invalid planned scope")
    for source in (files[task.path], core):
        for label in (files["label.py"], fixed):
            ok = source == core and label == fixed
            require(audit(task, source, {"label.py": label}) == ["pass" if ok else "mismatch", "pass"], "bad planned fault")


def read_hit(files, actions, accepted):
    seen, edited = set(), set()
    for tool, event, data in actions:
        if event == "read-only" and tool == "read":
            path, offset, limit, digest = data
            require(path in files and offset == 1 and limit == 0, "bad planned read")
            if path not in edited:
                require(sha256(files[path].encode()).hexdigest() == digest, "planned read mismatch")
                seen.add(path)
        if event == "completed" and tool == "edit":
            require(data in PATHS and data in seen, "missing full read for planned edit")
            edited.add(data)
    require(not accepted or edited == set(PATHS), "missing planned edit")
    return set(PATHS) <= seen


def scripted(task):
    def call(name, **args):
        return envelope("", [function_call("id", name, json.dumps(args))])

    script = iter([call("read", path="core.py"), call("edit", path="core.py", old=task.broken, new=task.correct),
                   call("read", path="label.py"), call("edit", path="label.py", old="'missing'", new=repr(PINS[task.name][2])),
                   call("test"), envelope("Done", [])])
    return lambda messages, seed, *, tools: next(script)
