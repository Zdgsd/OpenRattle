"""Offline CPython 3.10.12/x86-64 fixture: python3 -B -m benchmark.recipe_inputs.

Compare two fixed projects on a trusted install, one also importing sqlite3.
An import origin or bytecode cache name doesn't establish which bytes were read.
The ELF paths are candidates from DT_NEEDED. Loader resolution remains unmeasured.
Other mounted files, other projects' imports, shadowing and launch races remain
outside the check. A match grants no authority. No project or command arguments.
"""
import hashlib
import json
import os
import stat
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from benchmark.replay import require
from openrattle_cli import journal, runner
from openrattle_cli.state import digest

BWRAP = Path.home() / ".local/opt/openrattle/runtime/bwrap"
MAX_FILES = 160
MAX_BYTES = 16 * 1024 * 1024
PYTHON = Path("/usr/lib/python3.10")
LIB = Path("/usr/lib/x86_64-linux-gnu")

# Freeze each project/recipe profile. Never open paths reported by the child.
COMMON = """_collections_abc abc codecs collections/__init__ copyreg encodings/__init__ encodings/aliases
encodings/utf_8 enum functools importlib/__init__ io keyword operator re reprlib sre_compile sre_constants
sre_parse types warnings"""
PROBE = "json/__init__ json/decoder json/encoder json/scanner"
DISCOVERY = """_compression _weakrefset argparse ast bz2 collections/abc contextlib copy dataclasses difflib
dis fnmatch genericpath gettext heapq importlib/_abc importlib/machinery importlib/util inspect linecache
locale lzma opcode os posixpath pprint runpy shutil signal stat token tokenize traceback unittest/__init__
unittest/__main__ unittest/case unittest/loader unittest/main unittest/result unittest/runner unittest/signals
unittest/suite unittest/util weakref"""


def _cache(source):
    # -B still allows cache reads. Require both files on this installation.
    return source.parent / "__pycache__" / (source.stem + ".cpython-310.pyc")


def _layout(probe, sqlite=False):
    names = (COMMON + " " + (PROBE if probe else DISCOVERY)).split()
    extensions = ["_json"] if probe else ["_bz2", "_lzma", "_opcode"]
    if sqlite:
        names.extend(("datetime", "sqlite3/__init__", "sqlite3/dbapi2"))
        if probe:  # Discovery already imports collections.abc.
            names.append("collections/abc")
        extensions.append("_sqlite3")
    files = []
    for name in names:
        source = PYTHON / (name + ".py")
        files.extend((source, _cache(source)))
    for name in extensions:
        files.append(PYTHON / "lib-dynload" / (name + ".cpython-310-x86_64-linux-gnu.so"))

    # Interpreter, prlimit, Bubblewrap and the above extension modules.
    files.extend(LIB / name for name in ("ld-linux-x86-64.so.2", "libc.so.6", "libm.so.6", "libselinux.so.1"))
    links = {LIB / "libexpat.so.1": "libexpat.so.1.8.7", LIB / "libz.so.1": "libz.so.1.2.11",
             LIB / "libsmartcols.so.1": "libsmartcols.so.1.1.0", LIB / "libcap.so.2": "libcap.so.2.44",
             LIB / "libpcre2-8.so.0": "libpcre2-8.so.0.10.4"}
    if not probe:
        links.update({LIB / "libbz2.so.1.0": "libbz2.so.1.0.4", LIB / "liblzma.so.5": "liblzma.so.5.2.5"})
    if sqlite:
        links[LIB / "libsqlite3.so.0"] = "libsqlite3.so.0.8.6"
    files.extend(LIB / name for name in links.values())
    links[Path("/usr/lib64/ld-linux-x86-64.so.2")] = "/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2"
    links[Path("/usr/bin/python3")] = "python3.10"
    return files, links


@dataclass(frozen=True)
class Inventory:
    recipe: str
    dependencies: str
    size: int
    files: frozenset[tuple[str, str]]
    links: frozenset[tuple[str, str]]


def _contents(entries):
    rows = []
    for path, info in entries:
        if not stat.S_ISREG(info.st_mode) or not info.st_mode & 0o444 or not info.st_size:
            return None
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as stream:
            if not os.path.samestat(info, os.fstat(fd)):
                return None
            data = stream.read(info.st_size)
            if len(data) != info.st_size:
                return None
            rows.append((str(path), hashlib.sha256(data).hexdigest()))
    return rows


def inventory(*, probe=False, sqlite=False) -> Inventory | None:
    """Compare two samples, each with at most 16 MiB of dependencies."""
    files, links = _layout(probe, sqlite)
    if not 0 < len(files) <= MAX_FILES:
        return None
    try:
        entries = [(path, path.lstat()) for path in files]
        size = sum(info.st_size for _, info in entries)
        if size > MAX_BYTES:
            return None
        rows = _contents(entries)
        if rows is None:
            return None
        recipe = runner.recipe_id(probe=probe)
        if recipe is None or any(os.readlink(path) != target for path, target in links.items()):
            return None
        # Same-size writes can share a ctime tick. This still isn't an atomic snapshot.
        if (rows != _contents(entries) or runner.recipe_id(probe=probe) != recipe
                or any(os.readlink(path) != target for path, target in links.items())):
            return None
        for path, info in entries:
            after = path.lstat()
            if not os.path.samestat(info, after) or info.st_ctime_ns != after.st_ctime_ns or info.st_size != after.st_size:
                return None
    except OSError:
        return None
    targets = {str(p): target for p, target in links.items()}
    return Inventory(recipe, digest([rows, targets]), size, frozenset(rows), frozenset(targets.items()))


def recheck(reviewed: Inventory | None, expires: int, *, probe=False, sqlite=False) -> bool:
    try:
        return (reviewed is not None and journal.clock() < expires and inventory(probe=probe, sqlite=sqlite) == reviewed
                and journal.clock() < expires)
    except OSError:
        return False


# Snapshot module paths before the observation itself imports os and json. Never
# return arbitrary environment values, even if the sandbox changes.
_OBSERVE = """import sys
def observe():
    paths = set()
    for module in tuple(sys.modules.values()):
        spec = getattr(module, '__spec__', None)
        if spec is None or spec.origin in ('built-in', 'frozen', '/work/test_observation.py', '/work/catalogue.py'):
            continue
        if spec.origin != module.__file__ or spec.cached != getattr(module, '__cached__', None):
            raise RuntimeError('inconsistent module paths')
        paths.add((spec.origin, spec.cached))
    import os, json
    mounts = ('/', '/usr/bin', '/usr/lib', '/usr/lib64', '/dev/null', '/work')
    read_only = {p: bool(os.statvfs(p).f_flag & os.ST_RDONLY) for p in mounts}
    environment = {'PATH': '/usr/bin', 'PWD': '/work', 'LC_CTYPE': 'C.UTF-8'}
    if dict(os.environ) != environment:
        raise RuntimeError('unexpected environment')
    flags = [key for key in ('isolated', 'dont_write_bytecode', 'no_site') if getattr(sys.flags, key)]
    facts = dict(origins=sorted(p for p, _ in paths), caches={p: c for p, c in paths if c is not None},
                 read_only=read_only, executable=sys.executable, version=sys.version.split()[0],
                 flags=flags, zip_present=os.path.lexists('/usr/lib/python310.zip'),
                 path=sys.path, cwd=os.getcwd(), environment=environment)
    print(json.dumps(facts, sort_keys=True), flush=True)
    return 1
"""
_CATALOGUE = """import sqlite3
if sqlite3.sqlite_version_info[0] != 3:
    raise RuntimeError('unexpected database engine')
"""
_TEST = """import unittest
class Observation(unittest.TestCase):
    def test_runtime(self): self.assertEqual(observe(), 1)
"""


def _expected(probe, sqlite):
    files, _ = _layout(probe, sqlite)
    origins = [p for p in files if p.is_relative_to(PYTHON) and p.suffix != ".pyc"]
    return {"executable": "/usr/bin/python3", "version": "3.10.12", "cwd": "/work", "zip_present": False,
            "flags": ["isolated", "dont_write_bytecode", "no_site"],
            "environment": {"PATH": "/usr/bin", "PWD": "/work", "LC_CTYPE": "C.UTF-8"},
            "path": ["/work", "/usr/lib/python310.zip", str(PYTHON), str(PYTHON / "lib-dynload")],
            "read_only": dict.fromkeys(("/", "/usr/bin", "/usr/lib", "/usr/lib64", "/dev/null", "/work"), True),
            "origins": sorted(map(str, origins)),
            "caches": {str(p): str(_cache(p)) for p in origins if p.suffix == ".py"}}


def observe(*, probe=False, sqlite=False):
    require(runner.BWRAP == BWRAP and BWRAP.is_absolute(), "fixed trusted Bubblewrap required")
    with tempfile.TemporaryDirectory() as tmp:
        source = _OBSERVE + ("" if probe else _TEST)
        if sqlite:
            Path(tmp, "catalogue.py").write_text(_CATALOGUE, encoding="ascii")
            source = "import catalogue\n" + source
        Path(tmp, "test_observation.py").write_text(source, encoding="ascii")
        if probe:
            Path(tmp, ".inputs").write_text('[["test_observation","observe",[]]]', encoding="ascii")
        code, output = runner.sandbox(tmp, probe=probe)
    line, _, report = output.partition("\n")
    require(type(code) is int and code == 0 and (report == "[1]\n" if probe else runner.clean_count(report) == 1),
            "failed observation")
    require(line == json.dumps(_expected(probe, sqlite), sort_keys=True),
            "unexpected interpreter, environment, mounts or imports")
    return json.loads(line)


def _measure(reviewed: Inventory, expires: int, *, probe, sqlite):
    """Twelve warm pairs in alternating order. Exclude fixture execution."""
    observed = observe(probe=probe, sqlite=sqlite)
    pairs = []
    for trial in range(12):
        pair = [0.0, 0.0]
        for extended in ((1, 0) if trial % 2 else (0, 1)):
            start = perf_counter_ns()
            ok = (recheck(reviewed, expires, probe=probe, sqlite=sqlite) if extended
                  else runner.recipe_id(probe=probe) == reviewed.recipe)
            pair[extended] = (perf_counter_ns() - start) / 1e6
            require(ok, "inputs changed or expired during measurement")
            require(pair[extended] > 0, "invalid measurement duration")
        pairs.append(pair)
    require(recheck(reviewed, expires, probe=probe, sqlite=sqlite), "inputs changed or expired during measurement")
    argv = runner.sandbox_argv("<snapshot>", probe=probe)
    return {"observed": observed, "read_only_mounts": [argv[i + 2] for i, arg in enumerate(argv) if arg == "--ro-bind"],
            "covered": sorted(path for path, _ in reviewed.files), "links": dict(sorted(reviewed.links)),
            "dependency_bytes": reviewed.size, "recipe_id": reviewed.recipe, "dependency_id": reviewed.dependencies,
            "pairs_ms": pairs, "medians_ms": {"executables": median(x for x, y in pairs),
                                             "combined": median(y for x, y in pairs),
                                             "paired_added": median(y - x for x, y in pairs)}}


def measure(*, probe=False):
    # Pin both inventories up front so shared inputs cannot be rebaselined between projects.
    original = inventory(probe=probe)
    extended = inventory(probe=probe, sqlite=True)
    if original is None or extended is None:
        raise ValueError("fixed dependency inventory unavailable")
    require(original.recipe == extended.recipe, "recipe changed between projects")
    require(original.files <= extended.files and original.links <= extended.links, "shared inputs changed between projects")
    expires = journal.clock() + journal.WINDOW_NS
    baseline = _measure(original, expires, probe=probe, sqlite=False)
    second = _measure(extended, expires, probe=probe, sqlite=True)
    second["added_origins"] = sorted(set(second["observed"]["origins"]) - set(baseline["observed"]["origins"]))
    return baseline | {"sqlite3": second}


if __name__ == "__main__":
    if len(sys.argv) != 1:
        raise SystemExit("no arguments supported")
    if os.environ.get("OPENRATTLE_TEST_BWRAP") != str(BWRAP):
        raise SystemExit("set OPENRATTLE_TEST_BWRAP to the trusted fixed installation")
    runner.BWRAP = BWRAP
    print(json.dumps({"unittest": measure(), "probe": measure(probe=True)}, indent=2))
