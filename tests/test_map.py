"""Offline checks for advisory Python locations. The fixtures are never imported."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from openrattle_cli import runner
from openrattle_cli.candidate import Candidate
from openrattle_cli.planning import plan, show_map
from openrattle_cli.workspace import Change, File, ReadRequired, Refused, Workspace


class MapTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "project"
        self.root.mkdir()
        policy = SimpleNamespace(state=SimpleNamespace(directory=Path(tmp.name)))
        self.work = Workspace(self.root, policy, self.fail, self.fail)
        self.source = self.root / "right.py"
        self.source.write_text("# header\ndef pick(): pass\n")
        self.app = self.root / "app.py"
        self.app.write_text("from right import pick as choose\ndef caller():\n    return choose()\n")

    def test_alias_points_to_the_imported_definition_among_duplicates(self):
        (self.root / "left.py").write_text("class pick: pass\nraise AssertionError\n")
        self.app.write_text(self.app.read_text() + "other.choose()\n# choose()\nchoose()\n")
        result = show_map(self.work, "pick")
        self.assertIn("No referencing scopes.", result)
        self.assertIn("Static locations · advisory", result)
        self.assertIn("left.py:1 defines pick", result)
        self.assertIn("right.py:2 defines pick", result)
        self.assertIn("app.py:1 imports pick as choose from right.py:2", result)
        self.assertNotIn("from left.py", result)
        self.assertEqual([s for s in result.splitlines() if "uses choose" in s],
                         ["app.py:3 uses choose", "app.py:6 uses choose"])
        alias = show_map(self.work, "choose")
        self.assertIn("app.py:2 caller · global", alias)
        self.assertIn("app.py:1 imports pick as choose from right.py:2", alias)

    def test_ambiguous_definition_keeps_both_locations_without_linking(self):
        self.source.write_text("def pick(): pass\nasync def pick(): pass\n")
        result = show_map(self.work, "pick")
        self.assertIn("right.py:1 defines pick", result)
        self.assertIn("right.py:2 defines pick", result)
        self.assertNotIn("imports pick", result)
        self.assertNotIn("uses choose", result)

    def test_dotted_import_requires_an_unshadowed_module_path(self):
        (self.root / "pkg").mkdir()
        (self.root / "pkg/right.py").write_text("def pick(): pass\n")
        self.app.write_text("from pkg.right import pick as choose\nchoose()\n")
        self.assertIn("imports pick as choose from pkg/right.py:1", show_map(self.work, "pick"))
        (self.root / "pkg.py").write_text("pass\n")
        self.assertNotIn("imports pick", show_map(self.work, "pick"))

    def test_package_definition_is_located_without_following_reexports(self):
        (self.root / "pkg").mkdir()
        init = self.root / "pkg/__init__.py"
        init.write_text("def pick(): pass\n")
        self.app.write_text("from pkg import pick as choose\nchoose()\n")
        self.assertIn("imports pick as choose from pkg/__init__.py:1", show_map(self.work, "pick"))
        init.write_text("from right import pick\n")
        self.assertNotIn("uses choose", show_map(self.work, "pick"))

    def test_relative_aliases_resolve_from_the_importing_package(self):
        sub = self.root / "pkg/sub"
        sub.mkdir(parents=True)
        (sub.parent / "__init__.py").write_text("class pick: pass\n")
        (sub.parent / "right.py").write_text("raise AssertionError\n\nasync def pick(): pass\n")
        (sub / "right.py").write_text("def pick(): pass\n")
        init = sub / "__init__.py"
        init.write_text("from ..right import pick as parent\nparent()\n\ndef pick(): pass\n")
        self.assertIn("pkg/sub/__init__.py:1 imports pick as parent from pkg/right.py:3",
                      show_map(self.work, "parent"))
        for module, source in ((".right", "pkg/sub/right.py:1"), ("..right", "pkg/right.py:3"),
                               ("..sub.right", "pkg/sub/right.py:1"), (".", "pkg/sub/__init__.py:4"),
                               ("..", "pkg/__init__.py:1")):
            with self.subTest(module=module):
                (sub / "app.py").write_text(f"from {module} import pick as local\ndef run(): return local()\n")
                for spelling in ("local", "pick"):
                    result = show_map(self.work, spelling)
                    self.assertIn(f"pkg/sub/app.py:1 imports pick as local from {source}", result)
                    self.assertIn("pkg/sub/app.py:2 uses local", result)
                self.assertIn("pkg/sub/app.py:2 run · global", show_map(self.work, "local"))

    def test_relative_imports_cannot_escape_or_override_competing_bindings(self):
        (self.root / "pkg").mkdir()
        (self.root / "pkg/right.py").write_text("def pick(): pass\n")
        self.app.write_text("from .right import pick as local\nlocal()\n")
        for module, arg in (("..right", ""), ("...right", ""), (".missing", ""), (".right", "local")):
            with self.subTest(module=module):
                (self.root / "pkg/app.py").write_text(f"from {module} import pick as local\n"
                                                      f"def run({arg}): return local()\n")
                result = show_map(self.work, "local")
                self.assertIn("pkg/app.py:2 run · " + ("parameter" if arg else "global"), result)
                self.assertNotIn("imports pick", result)
                self.assertNotIn("uses local", result)

    def test_absolute_script_imports_keep_explicit_initializer_links_and_reject_dotted_lookalikes(self):
        (self.root / "pkg").mkdir()
        (self.root / "pkg/__init__.py").write_text("def pick(): pass\n")
        (self.root / "pkg.sub.py").write_text("def pick(): pass\n")
        (self.root / "pkg/not.a.module.py").write_text("from . import pick as relative\nrelative()\n")
        (self.root / "cmd-line.py").write_text("from pkg import pick as direct\ndirect()\n")
        self.app.write_text("from pkg.__init__ import pick as explicit\nexplicit()\n"
                            "from pkg.sub import pick as missing\nmissing()\n")
        result = show_map(self.work, "pick")
        self.assertIn("cmd-line.py:1 imports pick as direct from pkg/__init__.py:1", result)
        self.assertIn("app.py:1 imports pick as explicit from pkg/__init__.py:1", result)
        self.assertNotIn("uses missing", result)
        self.assertNotIn("uses relative", result)
        (self.root / "pkg/__init__").mkdir()
        (self.root / "pkg/__init__/__init__.py").write_text("def pick(): pass\n")
        result = show_map(self.work, "pick")
        self.assertIn("uses direct", result)
        self.assertNotIn("uses explicit", result)

    def test_duplicate_modules_keep_definitions_scopes_and_unrelated_links_but_block_planning(self):
        (self.root / "dup").mkdir()
        (self.root / "dup.py").write_text("def pick(): pass\n")
        (self.root / "dup/__init__.py").write_text("class pick: pass\n")
        (self.root / "use.py").write_text("from dup import pick as local\ndef run(): return local()\n")
        with self.assertRaisesRegex(Refused, "Ambiguous Python module paths"):
            plan(SimpleNamespace(workspace=self.work), "app.py right.py", start=True)
        result = show_map(self.work, "pick")
        self.assertIn("dup.py:1 defines pick", result)
        self.assertIn("dup/__init__.py:1 defines pick", result)
        self.assertIn("app.py:1 imports pick as choose from right.py:2", result)
        self.assertNotIn("imports pick as local", result)
        alias = show_map(self.work, "local")
        self.assertIn("use.py:2 run · global", alias)
        self.assertNotIn("uses local", alias)
        self.assertIn("use.py:2: def run(): return local()", self.work.search(".", "local()"))

    def test_ambiguous_parent_blocks_links_into_and_out_of_the_package(self):
        sub = self.root / "pkg/sub"
        sub.mkdir(parents=True)
        (sub / "__init__.py").touch()
        (sub / "right.py").write_text("def pick(): pass\n")
        (sub.parent / "left.py").write_text("def pick(): pass\n")
        (sub / "use.py").write_text("from ..left import pick as local\nlocal()\n")
        self.app.write_text("from pkg.sub.right import pick as choose\nchoose()\n")
        for path in ("pkg.py", "pkg/sub.py", "pkg.sub.py", "pkg.sub.right.py"):
            with self.subTest(path=path):
                other = self.root / path
                other.write_text("def broken(:\n")
                try:
                    result = show_map(self.work, "pick")
                finally:
                    other.unlink()
                self.assertIn(f"{path} · unparsed", result)
                self.assertNotIn("uses choose", result)
                self.assertEqual("uses local" in result, path == "pkg.sub.right.py")
        result = show_map(self.work, "pick")
        self.assertIn("uses local", result)
        self.assertIn("uses choose", result)

    def test_children_can_rebind_package_members_and_initializer_aliases(self):
        pkg = self.root / "p"
        pkg.mkdir()
        (pkg / "__init__.py").write_text("from .src import pick as local\nfrom .local import token\n"
                                        "print(local)\ndef pick(): pass\n")
        (pkg / "src.py").write_text("def pick(): pass\n")
        (pkg / "use.py").write_text("from .pick.inner import token\nfrom . import pick as entry\nprint(entry)\n")
        (pkg / "other.py").write_text("def token(): pass\n")
        self.assertIn("p/__init__.py:3 uses local", show_map(self.work, "pick"))
        (pkg / "local.py").write_text("def token(): pass\n")
        (pkg / "pick").mkdir()
        (pkg / "pick/inner.py").write_text("def token(): pass\n")
        result = show_map(self.work, "pick")
        self.assertIn("p/__init__.py:4 defines pick", result)
        self.assertNotIn("uses entry", result)
        self.assertNotIn("uses local", result)
        self.assertIn("p/use.py:1 <module> · global", show_map(self.work, "entry"))

    def test_no_forward_self_link_or_dependency_above_package_root(self):
        pkg = self.root / "p"
        pkg.mkdir()
        mod = pkg / "mod.py"
        binding = "from .mod import pick as local\n"
        definition = "def pick(): pass\n"
        mod.write_text(binding + definition + "local()\n")
        self.assertNotIn("uses local", show_map(self.work, "pick"))
        mod.write_text(definition + binding + "local()\n")
        self.assertIn("p/mod.py:3 uses local", show_map(self.work, "pick"))
        mod.write_text("from ..right import pick as local\nlocal()\n")
        self.assertNotIn("p/mod.py <- right.py", show_map(self.work, ""))

    def test_relative_links_follow_only_visible_current_sources_and_private_overlay(self):
        pkg = self.root / "pkg"
        pkg.mkdir()
        (pkg / "app.py").write_text("from .right import pick\npick()\n")
        (pkg / ".hidden.py").write_text("def pick(): pass\n")
        source = pkg / "right.py"
        source.symlink_to(self.source)
        result = show_map(self.work, "pick")
        self.assertNotIn("pkg/right.py", result)
        self.assertNotIn(".hidden", result)
        source.unlink()
        source.write_text("def pick(): pass\n" + "x = 1\n" * 2100)
        result = show_map(self.work, "pick")
        self.assertIn("pkg/right.py · unparsed (token limit)", result)
        self.assertNotIn("pkg/app.py:2 uses pick", result)
        self.assertIn("pkg/right.py:1: def pick", self.work.search("pkg", "def pick"))
        source.write_text("def pick(): pass\n")
        private = Candidate(self.work)
        with patch.object(private, "tell"):
            private.begin()
        path = "pkg/right.py"
        before = self.work.load(path)
        assert before is not None
        private.changes[path] = Change(path, before, File("\n\ndef pick(): pass\n", before.mode))
        self.assertIn("pkg/app.py:1 imports pick from pkg/right.py:3", show_map(private, "pick"))
        private.changes["pkg.py"] = Change("pkg.py", None, File("pass\n", 0o600))
        self.assertNotIn("pkg/app.py:2 uses pick", show_map(private, "pick"))
        self.assertIn("pkg/app.py:1 imports pick from pkg/right.py:1", show_map(self.work, "pick"))
        for work in (private, self.work):
            self.assertFalse(work.seen)
            with self.assertRaises(ReadRequired):
                work.edit(path, "pass", "return 1")
        source.write_text("def renamed(): pass\n")
        self.assertNotIn("pkg/app.py:2 uses pick", show_map(self.work, "pick"))
        with self.assertRaisesRegex(Refused, "snapshot changed"):
            show_map(private, "pick")

    def test_mangled_parameter_cannot_be_linked_to_the_import(self):
        self.app.write_text("from right import pick as _A__choose\nclass A:\n"
                            "    def f(self, __choose):\n        return _A__choose()\n")
        result = show_map(self.work, "_A__choose")
        self.assertIn("app.py:3 A.f · parameter", result)
        self.assertNotIn("uses _A__choose", result)

    def test_line_numbers_match_workspace_reads_and_respect_token_limit(self):
        lines = ["# hello", "from right import pick as choose", "choose()", ""]
        for newline in ("\n", "\r\n", "\r"):
            with self.subTest(newline=newline):
                self.app.write_bytes(newline.join(lines).encode())
                result = show_map(self.work, "pick")
                self.assertEqual("app.py:3 uses choose" in result, newline != "\r")
                self.app.write_bytes(newline.join(lines + ["choose()"] * 2200).encode())
                result = show_map(self.work, "pick")
                self.assertIn("app.py · unparsed", result)
                self.assertNotIn("uses choose", result)

    def test_truncation_keeps_only_complete_locations(self):
        self.source.write_text("\n" * 122 + "def pick(): pass\n")
        row = "app.py:1 imports pick as choose from right.py:123"
        body = show_map(self.work, "pick").partition("\n")[2]
        limit = body.index(row) + len(row)
        for cut in (limit - 2, limit - 1, limit):
            with self.subTest(cut=cut), patch("openrattle_cli.planning.MAP_LIMIT", cut):
                result = show_map(self.work, "pick")
                self.assertTrue(result.endswith("\nMap truncated."))
                self.assertEqual([line for line in result.splitlines() if "imports pick" in line],
                                 [row] if cut == limit else [])

    def test_unresolved_or_shadowed_alias_keeps_scopes_without_claiming_uses(self):
        for code in ("from missing import pick as choose", "from right import pick as choose\nchoose = other",
                     "from right import pick as choose\nfrom elsewhere import *",
                     "from right import pick as choose\nfrom elsewhere import pick as choose",
                     "if flag: from right import pick as choose"):
            with self.subTest(code=code):
                self.app.write_text(code + "\ndef caller(): return choose()\n")
                self.assertIn("caller · global", show_map(self.work, "choose"))
                self.assertNotIn("uses choose", show_map(self.work, "pick"))
        self.app.write_text("from right import pick as choose\ndef caller(choose): return choose()\n")
        self.assertIn("app.py:2 caller · parameter", show_map(self.work, "choose"))
        self.assertNotIn("uses choose", show_map(self.work, "pick"))
        self.app.write_text("from right import pick as __class__\nclass A:\n    def f(self): return __class__\n")
        self.assertNotIn("uses __class__", show_map(self.work, "pick"))

    def test_drift_refuses_stale_locations_and_refresh_grants_no_read(self):
        collect = runner.sources

        def change(work):
            snapshot = collect(work)
            self.source.write_text("def pick(): pass\n")
            return snapshot

        with patch.object(runner, "sources", change), self.assertRaisesRegex(Refused, "sources changed"):
            show_map(self.work, "pick")
        self.assertIn("from right.py:1", show_map(self.work, "pick"))
        self.assertFalse(self.work.seen)
        with self.assertRaises(ReadRequired):
            self.work.edit("right.py", "pass", "return 1")

    def test_location_output_and_parser_work_stay_bounded(self):
        (self.root / "bad.py").write_text("def pick(:\n")
        (self.root / "large.py").write_text("def pick(): pass\n" + "x = 1\n" * 2100)
        self.app.write_text("from right import pick as choose\n" + "choose()\n" * 1000)
        result = show_map(self.work, "pick")
        self.assertIn("bad.py · unparsed", result)
        self.assertIn("large.py · unparsed (token limit)", result)
        self.assertNotIn("large.py:1 defines", result)
        self.assertTrue(result.endswith("\nMap truncated."))
        self.assertLessEqual(len(result.partition("\n")[2]), 16384 + len("\nMap truncated."))

    def test_unnamed_map_keeps_imports_and_top_level_names(self):
        self.assertEqual(show_map(self.work, ""), "Project Python files <- local imports · definitions\n"
                         "app.py <- right.py · caller\nright.py <- — · pick")
