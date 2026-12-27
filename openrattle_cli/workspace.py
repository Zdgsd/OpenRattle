"""Workspace-relative UTF-8 files, exact replacements and reviewed session undo."""
import difflib
import io
import keyword
import os
import secrets
import stat
import tokenize
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from fnmatch import fnmatchcase

MAX_FILE = 64 * 1024
MAX_MATCHES = 32
SEARCH_MODES = {"files": ("literal", "glob"), "python": ("literal", "glob", "definition", "reference")}
PAGE_LIMITS = {"offset": MAX_FILE, "limit": 200}
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
IGNORED = {"node_modules", "__pycache__", "venv", "id_rsa", "id_ed25519", "credentials.json"}
READ_ONLY_DIRS = {"specs", "proofs", "negative-control"}
READ_ONLY_FILES = {"rattle.toml", "antt-project.json", "build.bazel", "module.bazel"}


class Refused(Exception):
    """A scoped tool refusal that is safe to send to the provider."""


class Declined(Refused):
    """A human veto ends the request, including the rest of the batch."""


class ReadRequired(Refused):
    """An exact replacement needs a snapshot from a full read."""


def valid_page_arg(key, value):
    return type(value) is int and 1 <= value <= PAGE_LIMITS[key]


def name_positions(source, name, mode):
    """First matching column per LF line. Discard the file if tokenization fails."""
    if "\r" in source.replace("\r\n", ""):
        return None
    positions = {}
    declaration = False
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.ERRORTOKEN:
                return None
            if (token.type == tokenize.NAME and token.string == name and declaration == (mode == "definition")
                    and len(positions) < MAX_MATCHES):
                positions.setdefault(*token.start)
            declaration = token.type == tokenize.NAME and token.string in ("def", "class")
    except (tokenize.TokenError, SyntaxError):
        return None
    return positions


def allowed(name):
    return (name and name.isprintable() and name == name.strip() and not name.startswith(".")
            and "\\" not in name and name.lower() not in IGNORED
            and not name.lower().endswith((".pem", ".key", ".p12", ".pfx", ".env")))


def parts(path):
    fields = path.split("/")
    if len(fields) > 24 or len(path) > 512 or not all(map(allowed, fields)):
        raise Refused("Use a visible, relative project path with no traversal.")
    return fields


def writable(path):
    *folders, name = parts(path)
    leaf = name.casefold()
    if (any(folder.casefold() in READ_ONLY_DIRS for folder in folders)
            or leaf in READ_ONLY_FILES or leaf.endswith(".antt")
            or (folders and folders[-1].casefold() == "tools" and leaf == "check-specs.sh")):
        raise Refused("This verification file is read-only. Leave it unchanged and explain the constraint.")
    return folders, name


@dataclass(frozen=True)
class File:
    text: str
    mode: int


@dataclass(frozen=True)
class Change:
    path: str
    before: File | None
    after: File | None

    def preview(self):
        # Split on LF only, so control characters cannot hide lines or a
        # change to the trailing newline. The terminal escapes controls.
        def lines(file):
            if file is None or not file.text:
                return []
            rows = file.text.split("\n")
            if not rows[-1]:
                rows.pop()
            else:
                rows[-1] += "\n\\ No newline at end of file"
            return rows

        op = "Create" if not self.before else "Remove" if not self.after else "Edit"
        diff = difflib.unified_diff(lines(self.before), lines(self.after), "before", "after", lineterm="")
        return "\n".join([f"{op} {self.path}", *diff])


def snapshot(parent, name):
    try:
        info = os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise Refused("Only ordinary, single-link text files are available.")
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    with os.fdopen(fd, "rb") as f:
        opened = os.fstat(fd)
        if not os.path.samestat(info, opened) or opened.st_nlink != 1:
            raise Refused("File changed during read.")
        data = f.read(MAX_FILE + 1)
    if len(data) > MAX_FILE or b"\0" in data:
        raise Refused("Text files up to 64 KiB only.")
    try:
        return File(data.decode("utf-8"), stat.S_IMODE(opened.st_mode))
    except UnicodeDecodeError as exc:
        raise Refused("Only UTF-8 text is supported.") from exc


class Workspace:
    python_scope = "python-change"

    def __init__(self, root, policy, tell, confirm: Callable[[str], bool], *, journal=None):
        self.root = root
        self.identity = root.stat()
        self.policy = policy
        self.tell = tell
        self.confirm = confirm
        self.seen = {}
        self.undo_stack = []
        self.stale = set()
        if journal is not None:
            self.journal = journal
        elif policy is not None:
            from .journal import Journal
            self.journal = Journal(self)

    @contextmanager
    def directory(self, names):
        fd = os.open(self.root, DIR_FLAGS)
        try:
            if not os.path.samestat(self.identity, os.fstat(fd)):
                raise Refused("Workspace changed. Restart OpenRattle.")
            for name in names:
                child = os.open(name, DIR_FLAGS, dir_fd=fd)
                os.close(fd)
                fd = child
            yield fd
        finally:
            os.close(fd)

    def listing(self, path):
        found = []
        with self.directory([] if path == "." else parts(path)) as fd, os.scandir(fd) as entries:
            for i, entry in enumerate(entries):
                if i >= 4096 or len(found) >= 256:
                    raise Refused("Directory too large. Choose a smaller subdirectory.")
                if allowed(entry.name):
                    if entry.is_dir(follow_symlinks=False):
                        found.append(entry.name + "/")
                    elif entry.is_file(follow_symlinks=False):
                        found.append(entry.name)
        return sorted(found)

    def load(self, path):
        *folders, name = parts(path)
        with self.directory(folders) as parent:
            return snapshot(parent, name)

    def read(self, path):
        return self.remember(path, self.load(path))

    def remember(self, path, file):
        if file is None:
            raise Refused("File does not exist.")
        if len(self.seen) >= 128 and path not in self.seen:
            self.seen.pop(next(iter(self.seen)))
        self.seen[path] = file
        return file.text

    def read_lines(self, path, offset=1, limit=100):
        """Return a page of a visible file without granting an edit snapshot."""
        if not valid_page_arg("offset", offset) or not valid_page_arg("limit", limit):
            raise Refused("Use a positive line offset and 1–200 lines.")
        file = self.load(path)
        if self.seen.get(path) != file:
            self.seen.pop(path, None)
        if file is None:
            raise Refused("File does not exist.")
        if not file.text:
            return "Empty file."
        # Count LF only, like search. Keep CRLF, blank lines and the final newline intact.
        lines = file.text.split("\n")
        total = len(lines) - int(lines[-1] == "")
        if offset > total:
            raise Refused(f"Past end of file ({total} lines). Choose an earlier offset.")
        end = min(total, offset + limit - 1)
        text = "\n".join(lines[offset - 1:end]) + ("\n" if end < len(lines) else "")
        return f"Lines {offset}-{end} of {total}:\n{text}"

    def search(self, path, text, mode="literal"):
        """Bounded search. Only a full read can establish an edit snapshot."""
        if not text.isprintable() or not text.strip() or len(text) > 160:
            raise Refused("Search for 1–160 printable characters on one line.")
        if mode not in SEARCH_MODES["python"]:
            raise Refused("Unknown search mode.")
        if mode == "glob" and ("/" in text or "\\" in text or text in (".", "..")):
            raise Refused("Use a filename pattern without directories. Set path to the directory to search.")
        python = mode in ("definition", "reference")
        if python and (not text.isidentifier() or keyword.iskeyword(text)):
            raise Refused("Use one Python identifier.")
        if path != ".":
            parts(path)
        pending, matches = [path], []
        visited = skipped = 0
        remaining = 256 * 1024  # Bound tokenizer work across matching files.

        def result(truncated=False):
            if skipped:
                matches.append(f"Skipped {skipped} Python files with tokenization or line ending errors.")
            if truncated:
                matches.append("Search truncated. Narrow the directory or query.")
            return "\n".join(matches) or ("No matching visible files." if mode == "glob" else "No matches in visible text files.")

        while pending:
            folder = pending.pop()
            for name in self.listing(folder):
                visited += 1
                if visited > 512:
                    return result(True)
                relative = name if folder == "." else f"{folder}/{name}"
                if name.endswith("/"):
                    pending.append(relative[:-1])
                    continue
                if mode == "glob":
                    if fnmatchcase(name, text):
                        matches.append(relative)
                        if len(matches) == MAX_MATCHES:
                            return result(True)
                    continue
                if python and not name.endswith(".py"):
                    continue
                try:
                    file = self.load(relative)
                except (Refused, OSError):
                    continue  # Binary, oversized or unavailable entry.
                if not file or text not in file.text:
                    continue
                source = file.text
                positions = None
                if python:
                    remaining -= len(source.encode())
                    if remaining < 0:
                        return result(True)
                    source = source.removeprefix("\ufeff")
                    positions = name_positions(source, text, mode)
                    if positions is None:
                        skipped += 1
                        continue
                for number, line in enumerate(source.split("\n"), 1):
                    pos = positions.get(number, -1) if positions is not None else line.find(text)
                    if pos != -1:
                        start = max(0, pos - 60)
                        matches.append(f"{relative}:{number}: {line[start:start+240]}")
                        if len(matches) == MAX_MATCHES:
                            return result(True)
        return result()

    def edit(self, path, old, new):
        parts(path)
        if "\0" in new or new == old:
            raise Refused("Provide a distinct text replacement.")
        if old or (path in self.seen and not self.seen[path].text):
            before = self.seen.get(path)
            if before is None:
                raise ReadRequired("Read this file before editing it.")
            if before.mode & 0o7000:
                raise Refused("Special file permissions are unsupported.")
            position = before.text.find(old)
            if position < 0 or before.text.find(old, position + 1) >= 0:
                raise Refused("The original text must match exactly once. Read the file again.")
            after = File(before.text.replace(old, new, 1), before.mode)
        else:
            if self.load(path) is not None:
                raise Refused("An empty original is only for new files. Read the existing file first.")
            before, after = None, File(new, 0o600)
        if len(after.text.encode("utf-8")) > MAX_FILE:
            raise Refused("Result would exceed 64 KiB.")
        change = Change(path, before, after)
        self._review(change)
        self.undo_stack.append(change)
        del self.undo_stack[:-32]
        return "Staged the reviewed change privately." if self.python_scope == "stage-python" else "Applied the reviewed change."

    def undo(self):
        if not self.undo_stack:
            raise Refused("No session edits to undo.")
        change = self.undo_stack[-1]
        self._apply(Change(change.path, change.after, change.before), "undo")
        self.undo_stack.pop()

    def _conflict(self, change, approved):
        self.seen.pop(change.path, None)
        self.stale.add(change.path)
        self.policy.may_apply(approved, False)
        self.tell("File changed. Kept the current version. A new edit needs fresh review.")
        raise Refused("File changed. Read it again and prepare a new proposal.")

    def _review(self, change):
        self._apply(change, "edit")

    def _apply(self, change, tool):
        # Creation, replacement and undo all pass here. Ordinary diff approval
        # cannot grant permission to rewrite the verification inputs.
        folders, name = writable(change.path)
        if self.load(change.path) != change.before:
            self._conflict(change, False)
        journal = self.journal
        target = journal.edit_target(change)
        with journal.operation(tool, target) as ticket:
            self.tell(change.preview())
            if not journal.approve(ticket, "Apply this exact change?"):
                self.policy.may_apply(False, True)
                raise Declined("Change declined. Request stopped.")
            with self.directory(folders) as parent:
                try:
                    current = snapshot(parent, name)
                except Refused:
                    self._conflict(change, True)
                if current != change.before:
                    self._conflict(change, True)
                if not self.policy.may_apply(True, True):
                    raise Refused("Change refused.")
                journal.start(ticket, journal.edit_target(change))
                try:
                    self._commit(parent, name, change)
                except Refused:
                    journal.result(ticket, {"outcome": "conflict"})
                    raise
                os.fsync(parent)
                journal.result(ticket, {"outcome": "applied"})
        self.seen.pop(change.path, None)
        self.tell(f"Applied: {change.path}")

    def _commit(self, parent, name, change):
        if change.after is None:  # Undo a session creation only.
            if snapshot(parent, name) != change.before:
                self._conflict(change, True)
            os.unlink(name, dir_fd=parent)
            return
        tmp = ".openrattle-" + secrets.token_hex(16)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(change.after.text.encode("utf-8"))
                f.flush()
                os.fchmod(fd, change.after.mode)
                os.fsync(fd)
            if change.before is None:
                try:
                    os.link(tmp, name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
                except FileExistsError:
                    self._conflict(change, True)
            else:
                # Atomic replacement, not a kernel compare-and-swap. This
                # last check narrows but cannot eliminate a concurrent write.
                if snapshot(parent, name) != change.before:
                    self._conflict(change, True)
                os.replace(tmp, name, src_dir_fd=parent, dst_dir_fd=parent)
        finally:
            try:
                os.unlink(tmp, dir_fd=parent)
            except FileNotFoundError:
                pass
