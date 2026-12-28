"""Fixed Python discovery and private checks. No shell, user argv or host fallback."""
import hashlib
import os
import re
import selectors
import signal
import stat
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from .state import digest
from .workspace import Declined, Refused

# A self-contained local install may have an extracted distro binary. Do
# not search PATH or the working tree for a replacement sandbox.
BWRAP = Path("/usr/bin/bwrap")
if not BWRAP.exists():
    BWRAP = Path(__file__).resolve().parents[1] / "runtime/bwrap"
PRLIMIT = Path("/usr/bin/prlimit")
MAX_EXECUTABLE = 64 * 1024 * 1024
TOOLS_REQUIRED = "Check Bubblewrap, prlimit (util-linux) and Python 3. All must be readable and executable."
LIMIT = 16384
SECONDS = 15
RECIPE = ("/usr/bin/python3", "-I", "-B", "-S", "-m", "unittest", "discover", "-s", ".")
# Only inputs enter the sandbox. The host compares the entire response with
# independently supplied expected values, without importing candidate code.
PROBE = ("/usr/bin/python3", "-I", "-B", "-S", "-c", """import importlib, json, sys
with open('/work/.inputs', encoding='utf-8') as stream:
    cases = json.load(stream)
sys.path.insert(0, '/work')
results = []
for name, function, args in cases:
    module = importlib.import_module(name)
    if getattr(module, '__file__', None) != '/work/' + name + '.py':
        raise SystemExit(1)
    results.append(getattr(module, function)(*args))
print(repr(results))
""")


@dataclass(frozen=True)
class TestReceipt:
    snapshot: str
    recipe: str
    code: int
    tests: int | None


def clean_count(output):
    """Only count a single, unambiguous unittest success report. Output remains untrusted."""
    match = re.fullmatch(r"(\.*)\n-{70}\nRan ([0-9]{1,5}) (tests?) in [0-9]+\.[0-9]+s\n\nOK\n", output)
    if match:
        count = len(match[1])
        if match[2] == str(count) and match[3] == ("test" if count == 1 else "tests"):
            return count
    return None


def file_id(file):
    return hashlib.sha256(file.mode.to_bytes(2, "big") + file.text.encode("utf-8")).digest()


def snapshot_id(files):
    digest = hashlib.sha256()
    for name, file in sorted(files.items()):
        digest.update(os.fsencode(name) + b"\0" + file_id(file))
    return digest.hexdigest()


def sources(workspace, *, allow_empty=False):
    """Collect exactly the visible Python sources the test interpreter will see."""
    files, folders, size, visited = {}, ["."], 0, 0
    while folders:
        directory = folders.pop()
        visited += 1
        if visited > 128:
            raise Refused("Too many project directories for the test snapshot.")
        for name in workspace.listing(directory):
            relative = name if directory == "." else f"{directory}/{name}"
            if name.endswith("/"):
                folders.append(relative[:-1])
            elif name.endswith(".py"):
                file = workspace.load(relative)
                if file is None:
                    raise Refused("Project changed during test preparation.")
                size += len(file.text.encode("utf-8"))
                if size > 4 * 1024 * 1024 or len(files) >= 512:
                    raise Refused("Test snapshot limit is 512 files and 4 MiB.")
                files[relative] = file
    if not files and not allow_empty:
        raise Refused("No Python sources found.")
    return files


def sandbox_argv(folder, *, probe=False):
    # No bind of the host work tree, home directory, /etc or the host network.
    return [str(BWRAP), "--unshare-all",
            "--die-with-parent", "--new-session", "--clearenv", "--setenv", "PATH", "/usr/bin",
            "--ro-bind", "/usr/bin", "/usr/bin", "--ro-bind", "/usr/lib", "/usr/lib",
            "--ro-bind", "/usr/lib64", "/usr/lib64", "--symlink", "usr/lib", "/lib",
            "--symlink", "usr/lib64", "/lib64", "--ro-bind", "/dev/null", "/dev/null",
            "--ro-bind", folder, "/work", "--chdir", "/work", "--remount-ro", "/",
            "--cap-drop", "ALL", "--", str(PRLIMIT), "--cpu=8", "--as=536870912",
            "--fsize=1048576", "--nofile=64", "--nproc=16", "--core=0", "--", *(PROBE if probe else RECIPE)]


def sandbox(folder, *, probe=False):
    with subprocess.Popen(sandbox_argv(folder, probe=probe), env={}, cwd="/", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, start_new_session=True) as proc:
        try:
            assert proc.stdout is not None  # PIPE above
            deadline = time.monotonic() + SECONDS
            result = bytearray()
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                while selector.select(max(0, deadline - time.monotonic())):
                    chunk = os.read(proc.stdout.fileno(), 4096)
                    if not chunk:
                        code = proc.wait(timeout=max(0, deadline - time.monotonic()))
                        return code, result.decode("utf-8", "surrogateescape" if probe else "replace")
                    result.extend(chunk)
                    if len(result) > LIMIT:
                        raise Refused("Test stopped: exceeded 16 KiB of output.")
                    if time.monotonic() >= deadline:
                        break
            raise Refused("Test stopped: time limit.")
        except subprocess.TimeoutExpired as exc:
            raise Refused("Test stopped: time limit.") from exc
        finally:
            if proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()


def _executable_id(path, info):
    # Follow the system python3 link, but never wait for a FIFO or read a device.
    if (not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_EXECUTABLE
            or not info.st_mode & 0o444 or not os.access(path, os.R_OK | os.X_OK)):
        return None
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        if not os.path.samestat(info, os.fstat(fd)):
            return None
        checksum = hashlib.sha256()
        remaining = info.st_size
        while remaining:
            chunk = stream.read(min(remaining, 256 * 1024))
            if not chunk:
                return None
            checksum.update(chunk)
            remaining -= len(chunk)
    return checksum.hexdigest()


def recipe_id(*, probe=False) -> str | None:
    """None means unavailable: it cannot authorize a launch or identify a receipt."""
    argv = sandbox_argv("<snapshot>", probe=probe)
    paths = (BWRAP, PRLIMIT, Path((PROBE if probe else RECIPE)[0]))
    if not all(path.is_absolute() for path in paths):
        return None
    try:
        inputs = [(path, path.stat()) for path in paths]
        tools = [_executable_id(path, info) for path, info in inputs]
        if None in tools:
            return None
        # Recheck the whole set after hashing. The OS still resolves paths at launch.
        for path, info in inputs:
            current = path.stat()
            if not os.path.samestat(info, current) or info.st_ctime_ns != current.st_ctime_ns:
                return None
    except (OSError, ValueError):
        return None
    return digest(["probe" if probe else "unittest", argv, SECONDS, LIMIT, tools])


def test_tools_installed():
    return recipe_id() is not None


def copy_sources(files, folder):
    for name, file in files.items():
        path = Path(folder) / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(file.text.encode("utf-8"))


def run_tests(workspace):
    recipe = recipe_id()
    if recipe is None:
        raise Refused(f"Tests unavailable. {TOOLS_REQUIRED} No host fallback.")
    files = sources(workspace)
    snapshot = snapshot_id(files)
    journal = workspace.journal
    reviewed = {"snapshot": snapshot, "recipe": recipe}
    with journal.operation("test", reviewed) as ticket:
        workspace.tell(f"Test /work · {len(files)} Python files · snapshot {snapshot[:16]}\nLocal recipe · {recipe}\n"
                       f"{' '.join(RECIPE)}\nRead-only copy, isolated network. Output goes to the model.")
        if not journal.approve(ticket, "Run this project's Python code in Bubblewrap?"):
            raise Declined("Test declined. Request stopped.")
        if sources(workspace) != files:
            raise Refused("Snapshot changed. Request fresh test approval.")
        with tempfile.TemporaryDirectory() as tmp:
            copy_sources(files, tmp)
            journal.start(ticket, {"snapshot": snapshot, "recipe": recipe_id()})
            try:
                if recipe_id() != recipe:
                    raise Refused("Test recipe changed before launch. Request fresh test approval.")
                journal.require_live(ticket)
                code, output = sandbox(tmp)
            except (Refused, OSError, KeyboardInterrupt):
                journal.result(ticket, {"outcome": "no-report"})
                raise
            receipt = TestReceipt(snapshot, recipe, code, clean_count(output))
            journal.result(ticket, {"code": code, "tests": receipt.tests})
    workspace.tell(f"Test process exited {code}.\n{output}")
    return receipt, f"Test process exit {code}. Inspect output for discovery and failures:\n{output}"
