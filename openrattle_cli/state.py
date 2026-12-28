"""Bounded project state outside the work tree. Never persist a chat or a tool result."""
import fcntl
import hashlib
import json
import os
import re
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path

from benchmark.replay import read_witness, require, unique_fields

MAX_CASES = 128
MAX_BATCH = 64
MAX_BYTES = 512 * 1024
SKILL = re.compile(r"[a-z][a-z0-9_-]{0,31}")

# Observations can select an inert recipe, never supply its text or grant
# permission. A local skill needs an explicit /use from the human every time.
RECIPES = {
    "refresh-edit": "Read the latest file immediately before proposing a small edit. Preserve other edits, "
                    "and if review reports a conflict, reread before preparing a new proposal.",
    "edit-test": "Read the relevant files, propose the smallest edit, then request the Python test tool. "
                 "Report the actual test count, failures and anything left untested.",
}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


def read_private(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                and info.st_nlink == 1 and not info.st_mode & 0o077, "unsafe project state file")
        raw = f.read(MAX_BYTES + 1)
    require(len(raw) <= MAX_BYTES, "project state too large")
    data = json.loads(raw, object_pairs_hook=unique_fields)
    require(isinstance(data, dict), "invalid project state")
    return data


def sync_directory(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def save_private(path, data):
    text = json.dumps(data, separators=(",", ":")) + "\n"
    require(len(text) <= MAX_BYTES, "project state too large")
    fd, temp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="ascii") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
        sync_directory(path.parent)
    finally:
        Path(temp).unlink(missing_ok=True)


class Project:
    def __init__(self, directory):
        self.directory = directory
        self.path = directory / "project.json"
        self.cases = set()
        self.conflicts = set()
        self.answered = set()
        self.stalls = set()
        self.early = False
        self.notes = []
        self.skills = {}
        data = read_private(self.path)
        if data is None:
            return
        require(data.keys() == self.record().keys()
                and data["schema"] == "openrattle/project-v1", "unsupported project record")
        cases = data["cases"]
        require(isinstance(cases, list) and len(cases) <= MAX_CASES, "invalid case library")
        for obj in cases:
            case = read_witness(json.dumps(obj))
            require(case.reason and case.budget <= MAX_BATCH and len(case.steps) <= MAX_BATCH
                    and not any(s.new_batch for s in case.steps[1:]), "invalid workspace decision")
            self.cases.add(case)
        require(len(self.cases) == len(cases), "duplicate case")
        for key, allowed in [("conflicts", (False, True)), ("stalls", (3, 4)), ("answered", (1, 2, 3))]:
            values = data[key]
            require(isinstance(values, list) and all(type(v) is type(allowed[0]) and v in allowed
                    for v in values) and len(set(values)) == len(values), "invalid project observations")
            getattr(self, key).update(values)
        self.early = data["early"]
        require(type(self.early) is bool and (not self.early or self.can_tighten), "invalid read policy")
        self.notes, self.skills = data["notes"], data["skills"]
        require(isinstance(self.notes, list) and isinstance(self.skills, dict)
                and len(self.notes) <= 12 and len(self.skills) <= 12
                and all(SKILL.fullmatch(k) for k in self.skills)
                and all(valid_text(t) for t in [*self.notes, *self.skills.values()]), "invalid project memory")

    @property
    def can_tighten(self):
        # A turn that eventually answered after a triple read is a counterexample.
        return 4 in self.stalls and 3 not in self.answered

    def record(self):
        return {"schema": "openrattle/project-v1", "early": self.early,
                "cases": [json.loads(w.export()) for w in sorted(self.cases, key=lambda x: x.export())],
                "conflicts": sorted(self.conflicts), "stalls": sorted(self.stalls),
                "answered": sorted(self.answered), "notes": self.notes, "skills": self.skills}

    def save(self):
        save_private(self.path, self.record())

    def observe(self, group, item):
        if item in group:
            return False
        if group is self.cases and len(group) >= MAX_CASES:
            raise RuntimeError("Case library full (128). Archive the project record before continuing.")
        group.add(item)
        self.save()
        return True

    def learn(self, name, tell):
        if name not in self.skills and len(self.skills) < 12:
            self.skills[name] = RECIPES[name]
            self.save()
            tell(f"Saved a reusable workflow · /use {name} TASK · inspect it with /skills")


def valid_text(text):
    return isinstance(text, str) and 0 < len(text) <= 512 and text.isprintable()


@contextmanager
def project(root):
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    require(base.is_absolute(), "XDG_STATE_HOME must be absolute")
    key = hashlib.sha256(os.fsencode(root)).hexdigest()
    parent = base.resolve() / "openrattle"
    require(not parent.is_relative_to(root) and not root.is_relative_to(parent),
            "choose a project separate from the state directory")
    directory = parent / key
    missing = []
    for path in directory.parents:
        if path.exists():
            break
        missing.append(path)
    if not directory.exists():
        missing.insert(0, directory)
    for path in (parent, directory):
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = path.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077,
                "OpenRattle state directories must be private (0700)")
    for path in missing:
        sync_directory(path.parent)
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("Another OpenRattle session is using this project.") from exc
        yield Project(directory)
    finally:
        os.close(fd)
