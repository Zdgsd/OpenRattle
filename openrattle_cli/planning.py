"""Advisory Python import order. Never import project code or populate edit snapshots."""
import ast
import io
import keyword
import shlex
import symtable
import tokenize
import warnings
from graphlib import CycleError, TopologicalSorter

from . import runner
from .candidate import Candidate, protect_tests
from .workspace import Refused, writable


def imports(tree, path):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom):
            parts = path.split("/")[:-node.level] if node.level else []
            if node.module:
                parts.append(node.module)
            yield ".".join(parts)
            for item in node.names:
                yield ".".join([*parts, item.name])


def references(table, name, parent=""):
    scope = parent + table.get_name() if table.get_type() != "module" else ""
    if name in table.get_identifiers():
        symbol = table.lookup(name)
        if symbol.is_referenced():
            kind = ("parameter" if symbol.is_parameter() else "free" if symbol.is_free() else
                    "global" if symbol.is_global() else "local")
            yield f"{table.get_lineno() or 1} {scope or '<module>'} · {kind}"
    for child in table.get_children():
        yield from references(child, name, scope + "." if scope else "")


def inspect_files(work, name=""):
    if name and (not name.isidentifier() or keyword.iskeyword(name)):
        raise Refused("Use /map or /map NAME with one Python identifier.")
    files = runner.sources(work)
    modules = {p[:-3].removesuffix("/__init__").replace("/", "."): p for p in files}
    if len(modules) != len(files):
        raise Refused("Ambiguous Python module paths.")
    graph, lines = {}, []
    for path, file in sorted(files.items()):
        text = file.text.removeprefix("\ufeff")
        try:
            # Bound parser depth even on long chains of operators in a small file.
            if any(i >= 8192 for i, _ in enumerate(tokenize.generate_tokens(io.StringIO(text).readline))):
                lines.append(f"{path} · unparsed (token limit)")
                continue
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                if name:
                    table = symtable.symtable(text, "<project>", "exec")
                    lines.extend(f"{path}:{ref}" for ref in references(table, name))
                    continue
                tree = ast.parse(text)
        except (SyntaxError, tokenize.TokenError, ValueError, RecursionError, OverflowError):
            lines.append(f"{path} · unparsed")
            continue
        deps = {modules[m] for m in imports(tree, path) if m in modules} - {path}
        graph[path] = sorted(deps)
        names = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
        lines.append(f"{path} <- {', '.join(sorted(deps)) or '—'} · {', '.join(names) or '—'}")
    if files != runner.sources(work):
        raise Refused("Python sources changed during planning. Refresh the map.")
    return graph, lines


def show_map(work, name):
    _, rows = inspect_files(work, name)
    title = "Referencing scopes · scope start lines" if name else "Project Python files <- local imports · definitions"
    text = "\n".join(rows) or "No referencing scopes."
    return title + "\n" + (text if len(text) <= 16384 else text[:16384] + "\nMap truncated.")


def plan(session, paths="", *, start=False):
    try:
        chosen = tuple(shlex.split(paths)) if paths else session.planned
    except ValueError as exc:
        raise Refused("Quote each path containing spaces.") from exc
    if not 1 <= len(chosen) <= 32 or len(set(chosen)) != len(chosen):
        raise Refused("Use /plan with 1–32 distinct existing Python files first.")
    for path in chosen:
        writable(path)
        protect_tests(path)
    candidate = Candidate(session.workspace)
    if candidate.journal.pending or candidate.journal.failed:
        raise Refused("Resolve the interrupted operation before planning. See /journal.")
    graph, _ = inspect_files(candidate if candidate.saved else session.workspace)
    if not set(chosen) <= graph.keys():
        raise Refused("Plan requires visible, parsed Python files. Inspect /map.")
    selected = {p: [dep for dep in graph[p] if dep in chosen] for p in chosen}
    try:
        order = tuple(TopologicalSorter(selected).static_order())
    except CycleError as exc:
        raise Refused("Import cycle in this selection. Inspect /map and plan manually.") from exc
    minimum = 2 * len(order) + 2
    problems = []
    if candidate.saved:
        problems.append("Private checkpoint exists. Inspect /candidate before a new request.")
    if not runner.test_tools_installed():
        problems.append("Missing Bubblewrap or prlimit.")
    if session.budget is not None and session.budget < minimum:
        problems.append(f"Insufficient budget: need at least {minimum} slots for this plan.")
    if start:
        if problems:
            raise Refused("\n".join(problems))
        return order
    session.planned = chosen
    changed = {change.path for change in candidate.net()}
    lines = ["Staged edits · read each file before proposing a change:"]
    for path in order:
        deps = " after " + ", ".join(selected[path]) if selected[path] else ""
        lines.append(f"[{'x' if path in changed else ' '}] {path}{deps}")
    lines.append(f"Test after editing → answer → separate developer review. New request: {minimum} slots minimum.")
    if candidate.saved:
        lines.append(candidate.decision())
    session.tell("\n".join([*lines, *problems]))
    return order
