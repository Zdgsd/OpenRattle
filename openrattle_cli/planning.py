"""Advisory Python import order. Never import project code or populate edit snapshots."""
import ast
import io
import keyword
import shlex
import symtable
import tokenize
import warnings
from collections import Counter, defaultdict
from graphlib import CycleError, TopologicalSorter
from pathlib import PurePosixPath

from . import runner
from .candidate import Candidate, protect_tests
from .workspace import Refused, writable

DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
MAP_LIMIT = 16384


def from_parts(node, path):
    if node.level > path.count("/"):
        return None
    parts = path.split("/")[:-node.level] if node.level else []
    if node.module:
        parts.append(node.module)
    return parts


def imports(tree, path):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom):
            parts = from_parts(node, path)
            if parts is None:
                continue
            yield ".".join(parts)
            for item in node.names:
                yield ".".join([*parts, item.name])


def module_name(path):
    return path[:-3].removesuffix("/__init__").replace("/", ".")


def unambiguous(path, modules):
    if modules[module_name(path)] != path:
        return False
    # A missing initializer can be a namespace package. A competing module blocks its descendants.
    for parent in PurePosixPath(path).parents:
        name = str(parent).replace("/", ".")
        if name in modules and modules[name] != f"{parent}/__init__.py":
            return False
    return True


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


def index_names(tree, path, name, definitions, aliases, children):
    # Conservatively disqualify a link on any competing binding, even in a nested scope.
    # Loading a child module also binds its name on the parent package.
    bound, loads = Counter(children), defaultdict(set)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Load):
                loads[node.id].add(node.lineno)
            else:
                bound[node.id] += 1
        elif isinstance(node, ast.alias):
            bound[node.asname or node.name.partition(".")[0]] += 1
        elif isinstance(node, ast.arg):
            bound[node.arg] += 1
        elif isinstance(node, ast.MatchMapping):
            bound[node.rest] += 1
        elif isinstance(binding := getattr(node, "name", None), str):
            # Definitions, exception targets, match captures and type parameters.
            bound[binding] += 1

    parts = path[:-3].split("/")
    importable = all(part.isidentifier() for part in parts)
    targets = {}
    for node in tree.body:
        if isinstance(node, DEFINITIONS):
            if node.name == name:
                definitions.append((path, node.lineno))
            if bound[node.name] == 1 and "*" not in bound:
                targets[node.name] = node.lineno
        elif isinstance(node, ast.ImportFrom) and "*" not in bound:
            base = from_parts(node, path)
            if base is None or (node.level and not importable):
                continue
            module = ".".join(base)
            for item in node.names:
                alias = item.asname or item.name
                # The AST retains __x where the compiler may bind _Class__x.
                if alias.startswith("_") and "__" in alias:
                    continue
                if name in (item.name, alias) and bound[alias] == 1:
                    aliases.append((path, item, module, loads[alias]))
    return targets


def locations(name, definitions, aliases, targets, modules):
    for path, line in definitions:
        yield f"{path}:{line} defines {name}"
    for path, item, module, loads in aliases:
        source = modules.get(module)
        if path not in targets or source not in targets or "." in source[:-3]:
            continue
        line = targets[source].get(item.name)
        if line is None or (source == path and line >= item.lineno):
            continue
        label = f" as {item.asname}" if item.asname else ""
        yield f"{path}:{item.lineno} imports {item.name}{label} from {source}:{line}"
        for use in sorted(loads):
            if use > item.lineno:
                yield f"{path}:{use} uses {item.asname or item.name}"


def inspect_files(work, name=""):
    if name and (not name.isidentifier() or keyword.iskeyword(name)):
        raise Refused("Use /map or /map NAME with one Python identifier.")
    files = runner.sources(work)
    modules, children = {}, defaultdict(set)
    for path in files:
        keys = {module_name(path)}
        if name:  # Also recognize explicit imports of pkg.__init__ without changing the plan graph.
            keys.add(path[:-3].replace("/", "."))
            member = PurePosixPath(path[:-3])
            while member.parent != member:
                children[str(member.parent / "__init__.py")].add(member.name)
                member = member.parent
        for key in keys:
            modules[key] = None if key in modules else path
    if not name and len(modules) != len(files):
        raise Refused("Ambiguous Python module paths.")
    graph, lines = {}, []
    definitions, aliases, targets = [], [], {}
    for path, file in sorted(files.items()):
        text = file.text.removeprefix("\ufeff")
        # Workspace line numbers use LF. A bare CR can hide tokens from readline().
        if "\r" in text.replace("\r\n", ""):
            lines.append(f"{path} · unparsed (line endings)")
            continue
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
                    local = index_names(ast.parse(text), path, name, definitions, aliases, children[path])
                    if unambiguous(path, modules):
                        targets[path] = local
                    continue
                tree = ast.parse(text)
        except (SyntaxError, tokenize.TokenError, ValueError, RecursionError, OverflowError):
            lines.append(f"{path} · unparsed")
            continue
        deps = {modules[m] for m in imports(tree, path) if m in modules} - {path}
        graph[path] = sorted(deps)
        names = [n.name for n in tree.body if isinstance(n, DEFINITIONS)]
        lines.append(f"{path} <- {', '.join(sorted(deps)) or '—'} · {', '.join(names) or '—'}")
    if name and not lines:
        lines.append("No referencing scopes.")
    size = 0
    for row in locations(name, definitions, aliases, targets, modules):
        if not size:
            lines.append("Static locations · advisory; ambiguous links omitted")
        lines.append(row)
        size += len(row) + 1
        if size > MAP_LIMIT:
            break
    if files != runner.sources(work):
        raise Refused("Python sources changed during planning. Refresh the map.")
    return graph, lines


def show_map(work, name):
    _, rows = inspect_files(work, name)
    title = "Referencing scopes · scope start lines" if name else "Project Python files <- local imports · definitions"
    text = "\n".join(rows)
    if len(text) > MAP_LIMIT:
        # Cutting a location mid-number can point to a different line.
        text = text[:MAP_LIMIT + 1].rpartition("\n")[0] + "\nMap truncated."
    return title + "\n" + text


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
        problems.append(runner.TOOLS_REQUIRED)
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
