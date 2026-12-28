"""First-party terminal tests. All projects, state, models and test code are fixtures."""
import io
import json
import os
import subprocess
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

from benchmark.replay import read_witness
from openrattle_cli import runner
from openrattle_cli.policy import GATE, ROOT, Policy
from openrattle_cli.provider import Provider, arguments, parse_reply
from openrattle_cli.session import Session
from openrattle_cli.state import Project, project
from openrattle_cli.terminal import command, confirm, main, visible
from openrattle_cli.workspace import Change, Refused, Workspace


def call(name="read", key="private_id", **kwargs):
    return {"id": key, "type": "function", "function": {"name": name, "arguments": json.dumps(kwargs)}}


def response(*calls, text=""):
    return {"choices": [{"finish_reason": "tool_calls" if calls else "stop", "message": {
        "role": "assistant", "content": text, "tool_calls": list(calls)}}]}


ANSWER = response(text="Finished.")
READ = response(call(path="source.txt"))
ONE_TEST = ".\n" + "-" * 70 + "\nRan 1 test in 0.001s\n\nOK\n"


class Fixture(unittest.TestCase):
    workspace: Workspace

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.root = self.folder / "work"
        self.root.mkdir()
        self.path = self.root / "source.txt"
        self.path.write_text("Private fixture\n")
        self.state = Project(self.folder)
        self.log, self.requests = [], []

    def session(self, replies, budget: int | None = 12, *, read_pages=False, repo_search=None):
        source = iter(replies)

        def provider(messages):
            self.requests.append(list(messages))
            return next(source)

        return Session(self.workspace, provider, budget, read_pages=read_pages, repo_search=repo_search)


class BoundaryTests(Fixture):
    def test_range_reads_keep_lf_line_numbers_and_do_not_authorize_edits(self):
        w = Workspace(self.root, None, self.log.append, lambda _: self.fail("unexpected approval"))
        self.path.write_bytes("first\r\n\n三\u2028four\nlast".encode())
        self.assertEqual(w.read_lines("source.txt", limit=2), "Lines 1-2 of 4:\nfirst\r\n\n")
        self.assertEqual(w.read_lines("source.txt", offset=3), "Lines 3-4 of 4:\n三\u2028four\nlast")
        with self.assertRaisesRegex(Refused, "4 lines"):
            w.read_lines("source.txt", offset=5)
        self.assertFalse(w.seen)
        with self.assertRaisesRegex(Refused, "Read this file"):
            w.edit("source.txt", "first", "other")
        w.read("source.txt")
        self.path.write_text("changed\n" * 201)
        self.assertTrue(w.read_lines("source.txt", offset=2, limit=200).startswith("Lines 2-201 of 201:"))
        self.assertFalse(w.seen)
        self.path.write_text("")
        self.assertEqual(w.read_lines("source.txt"), "Empty file.")

    def test_range_parameters_are_optional_bounded_integers_for_read_only(self):
        for extra in ({"offset": 0}, {"limit": -1}, {"offset": False}, {"limit": None}, {"offset": "4"},
                      {"limit": 1.0}, {"limit": 201}, {"offset": 65537}, {"offset": 1, "more": "yes"}):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                arguments({"name": "read", "arguments": json.dumps({"path": "source.txt", **extra})}, read_pages=True)
        with self.assertRaises(ValueError):
            arguments(call("list", path=".", limit=1)["function"], read_pages=True)
        self.assertEqual(arguments(call(path="a", offset=1)["function"], read_pages=True), {"path": "a", "offset": 1})

    def test_search_modes_require_the_right_tool_and_opt_in(self):
        for setting, name, mode in [(None, "search", "literal"), (None, "search", "glob"),
                                    ("files", "search", "reference"), ("python", "search", "regex"),
                                    ("python", "search", None), ("python", "search", ["definition"]),
                                    ("python", "edit", "reference"), ("python", "read", "glob")]:
            fn = call(name, path=".", text="app", mode=mode)["function"]
            with self.subTest(setting=setting, name=name, mode=mode), self.assertRaises(ValueError):
                arguments(fn, read_pages=True, repo_search=setting)
        glob = call("search", path=".", text="*.py", mode="glob")["function"]
        self.assertEqual(arguments(glob, repo_search="files")["mode"], "glob")
        with self.assertRaises(ValueError):
            arguments(call(path="source.txt", offset=1)["function"], repo_search="python")

    def test_workspace_rejects_invalid_pages_before_loading_any_file(self):
        workspace = Workspace(self.root, None, self.log.append, lambda _: False)
        with patch.object(workspace, "load", side_effect=AssertionError("unexpected file access")):
            for offset, limit in [(0, 10), (1, 201), (1, True), (1.5, 5)]:
                with self.assertRaises(Refused):
                    workspace.read_lines("source.txt", offset, limit)

    def test_literal_search_is_bounded_and_does_not_authorize_edits(self):
        folder = self.root / "pkg"
        folder.mkdir()
        target = folder / "example.py"
        target.write_text("heading\nneedle.* literal\n")
        (folder / ".secret").write_text("needle.* hidden\n")
        (self.root / "binary").write_bytes(b"needle.*\0")
        (self.root / "link").symlink_to(target)
        w = Workspace(self.root, None, self.log.append, lambda _: self.fail("approval"))
        self.assertEqual(w.search(".", "needle.*"), "pkg/example.py:2: needle.* literal")
        self.assertEqual(w.search("pkg", "nope"), "No matches in visible text files.")
        self.assertFalse(w.seen)
        for path, text in (("../", "x"), (".", ""), (".", "a\nb"), (".", "x" * 161)):
            with self.subTest(path=path, text=text), self.assertRaises(Refused):
                w.search(path, text)
        target.write_text("needle\n" * 50)
        self.assertIn("truncated", w.search("pkg", "needle"))
        with self.assertRaisesRegex(Refused, "Read this file"):
            w.edit("pkg/example.py", "heading", "fix")

    def test_recursive_glob_uses_visible_basenames_without_loading_files(self):
        w = Workspace(self.root, None, self.log.append, lambda _: False)
        for folder in ("src", "src/lib", ".local", "node_modules"):
            (self.root / folder).mkdir()
            (self.root / folder / "test_a.py").write_text("sample")
        (self.root / "src/link.py").symlink_to(self.path)
        (self.root / "src/outside").symlink_to(self.folder)
        for name in (".hidden.py", "local.env", "test_A.py", "test_b.pyc"):
            (self.root / "src" / name).touch()
        with patch.object(w, "load", side_effect=AssertionError("unexpected file access")):
            self.assertEqual(w.search(".", "test_[a-z].p?", mode="glob"), "src/test_a.py\nsrc/lib/test_a.py")
            self.assertEqual(w.search("src/lib", "*", mode="glob"), "src/lib/test_a.py")
            self.assertEqual(w.search("src", "*.py", mode="glob").splitlines(),
                             ["src/test_A.py", "src/test_a.py", "src/lib/test_a.py"])
            self.assertEqual(w.search("src", "*.env", mode="glob"), "No matching visible files.")
        self.assertFalse(w.seen)

    def test_python_search_finds_name_tokens_and_separates_declarations(self):
        w = Workspace(self.root, None, self.log.append, lambda _: False)
        text = ('\ufeff# def pick():\r\ns = "pick()"\nclass Box:\n    async def pick(self):\n'
                '        return self.pick() + pick()\nclass pick: pass\npicker = "a\u2028b"\nfrom tree import pick')
        (self.root / "app.py").write_bytes(text.encode())
        (self.root / "notes.md").write_text("def pick(x): pass")
        (self.root / "link.py").symlink_to(self.path)
        (self.root / "large.py").write_text("def pick(x): pass\n" + " " * 65536)
        (self.root / "binary.py").write_bytes(b"pick\x00")
        self.assertEqual(w.search(".", "pick", mode="definition").splitlines(),
                         ["app.py:4:     async def pick(self):", "app.py:6: class pick: pass"])
        self.assertEqual(w.search(".", "pick", mode="reference").splitlines(),
                         ["app.py:5:         return self.pick() + pick()", "app.py:8: from tree import pick"])
        self.assertEqual(w.search(".", "pick", mode="literal"), w.search(".", "pick"))
        self.assertIn("notes.md:1:", w.search(".", "pick"))
        self.assertFalse(w.seen)
        with self.assertRaisesRegex(Refused, "Read this file"):
            w.edit("app.py", "Box", "Thing")

    def test_python_search_discards_lexing_errors_without_hiding_valid_neighbors(self):
        w = Workspace(self.root, None, self.log.append, lambda _: False)
        for i, tail in enumerate(("(", "'unterminated", "\rnew", "if True:\n    pass\n  pass")):
            (self.root / f"bad{i}.py").write_bytes(("def find(): pass\n" + tail).encode())
        (self.root / "good.py").write_bytes(b"def find(): pass\r\n")
        found = w.search(".", "find", mode="definition")
        self.assertIn("good.py:1: def find(): pass", found)
        self.assertNotIn("bad", found)
        self.assertIn("Skipped 4", found)

    def test_bad_search_modes_and_patterns_fail_before_listing(self):
        w = Workspace(self.root, None, self.log.append, lambda _: False)
        with patch.object(w, "listing", side_effect=AssertionError("unexpected traversal")):
            for mode, text in [("glob", "../*.py"), ("glob", "src\\*"), ("glob", ".."), ("glob", "*\n"),
                               ("definition", "a.b"), ("reference", "class"), ("unknown", "find")]:
                with self.subTest(mode=mode, text=text), self.assertRaises(Refused):
                    w.search(".", text, mode=mode)
            with self.assertRaises(Refused):
                w.search("../src", "*", mode="glob")

    def test_search_caps_match_count_visited_entries_and_python_input(self):
        w = Workspace(self.root, None, self.log.append, lambda _: False)
        for i in range(33):
            (self.root / f"file{i}.py").write_text("x = 1\n" * 35)
        for mode, needle in (("glob", "*.py"), ("reference", "x")):
            found = w.search(".", needle, mode=mode).splitlines()
            self.assertEqual(len(found), 33)
            self.assertIn("truncated", found[-1])
        for i in range(5):
            (self.root / f"big{i}.py").write_text("# pick" + " " * 65000)
        self.assertIn("truncated", w.search(".", "pick", mode="definition"))
        with patch.object(w, "listing", side_effect=[["a/", "b/", "c/"], *[["f.txt"] * 200] * 3]):
            self.assertIn("truncated", w.search(".", "*.py", mode="glob"))

    def test_verification_files_are_readable_but_never_offered_for_approval(self):
        w = Workspace(self.root, None, self.log.append, lambda _: self.fail("asked for permission"))
        for path in ("specs/message.antt", "specs/tool-loop.antt", "proofs/Invariants.antt", "rattle.toml",
                     "pkg/SpEcs/nested/input.json", "proofs/notes", "pkg/RATTLE.TOML", "rule.ANTT",
                     "antt-project.json", "BUILD.bazel", "MODULE.bazel", "tools/check-specs.sh",
                     "negative-control/sample.txt"):
            with self.subTest(path=path):
                target = self.root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                with self.assertRaisesRegex(Refused, "read-only"):
                    w.edit(path, "", "new")
                self.assertFalse(target.exists())
                target.write_bytes(b"original\n")
                self.assertEqual(w.read(path), "original\n")
                with self.assertRaisesRegex(Refused, "read-only"):
                    w.edit(path, "original", "changed")
                self.assertFalse(w.undo_stack)
                w.undo_stack.append(Change(path, None, w.seen[path]))
                with self.assertRaisesRegex(Refused, "read-only"):
                    w.undo()
                self.assertEqual(target.read_bytes(), b"original\n")
                w.undo_stack.clear()

    def test_provider_rejects_incomplete_or_ambiguous_input(self):
        for bad in [{}, {"choices": [None]}, response({}), response({"function": {}}),
                    {"choices": [ANSWER["choices"][0] | {"finish_reason": "length"}]},
                    response(*([call()] * 65))]:
            with self.subTest(reply=bad), self.assertRaises(ValueError):
                parse_reply(bad)
        for text in ['{"path":"a","path":"b"}', '{"path":"a","extra":"b"}',
                     '{"path":2}', '[]', '{"path":"\\ud800"}']:
            with self.subTest(args=text), self.assertRaises(ValueError):
                arguments({"name": "read", "arguments": text})

    def test_provider_url_and_display(self):
        for uri in ("http://example.org", "https://a:b@example.org", "file:///tmp", "https://example.org?q=x"):
            with self.assertRaises(ValueError):
                Provider(uri, "fixture", "")
        self.assertEqual(Provider("https://example.org/v1", "fixture", "").path, "/v1/chat/completions")
        self.assertEqual(visible("a\x1b[2J\rb\u202e"), "a\\x1b[2J\\rb\\u202e")
        with patch("sys.stdin", io.StringIO("yes\n")), redirect_stdout(io.StringIO()):
            self.assertFalse(confirm("Test?"))

    def test_budget_defaults_and_overrides_reach_the_workspace(self):
        argv = ["openrattle", "--workspace", str(self.root), "--plain"]
        with patch.dict(os.environ, {"XDG_STATE_HOME": str(self.folder / "state")}, clear=True), \
                patch("openrattle_cli.terminal.workspace_session", return_value=0) as launch, \
                patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True):
            for extra, expected in [([], None), (["--ask", "question"], 24), (["--budget", "125"], 125),
                                    (["--ask", "question", "--budget", "unlimited"], None)]:
                with patch("sys.argv", [*argv, *extra]):
                    self.assertEqual(main(), 0)
                    self.assertEqual(launch.call_args.args[0].budget, expected)
            with patch.dict(os.environ, OPENRATTLE_BUDGET="3"), patch("sys.argv", argv):
                self.assertEqual(main(), 0)
                self.assertEqual(launch.call_args.args[0].budget, 3)

    def test_state_is_private_locked_and_project_scoped(self):
        with patch.dict(os.environ, XDG_STATE_HOME=str(self.folder / "local")):
            with project(self.root) as db:
                db.observe(db.answered, 2)
                self.assertEqual(db.path.stat().st_mode & 0o777, 0o600)
                self.assertEqual(db.directory.stat().st_mode & 0o777, 0o700)
                with self.assertRaises(RuntimeError), project(self.root):
                    self.fail("lock bypassed")
            with project(self.root) as db:
                self.assertEqual(db.answered, {2})
            with project(self.folder / "other") as db:
                self.assertFalse(db.answered)
            with self.assertRaises(ValueError), project(self.folder):
                self.fail("state inside workspace")

    def test_corrupt_or_linked_history_is_never_silently_reset(self):
        for change in [{"early": True}, {"stalls": [True]}, {"conflicts": [1]}, {"notes": ["a\nb"]},
                       {"schema": "v2"}, {"cases": [{}]}, {"unknown": 2}]:
            self.state.save()
            self.state.path.write_text(json.dumps(self.state.record() | change))
            with self.subTest(change=change), self.assertRaises(ValueError):
                Project(self.folder)
        self.state.path.unlink()
        self.state.path.symlink_to(self.path)
        with self.assertRaises(OSError):
            Project(self.folder)

    def test_workspace_excludes_links_special_files_and_hidden_paths(self):
        outside = self.folder / "other"
        outside.write_text("outside")
        (self.root / "link").symlink_to(outside)
        (self.root / "dir").symlink_to(self.folder)
        os.link(outside, self.root / "hard")
        os.mkfifo(self.root / "pipe")
        (self.root / ".env").write_text("private")
        (self.root / "huge").write_bytes(b"x" * 65537)
        (self.root / "binary").write_bytes(b"\0")
        workspace = Workspace(self.root, None, self.log.append, lambda _: False)
        self.assertNotIn(".env", workspace.listing("."))
        for path in ["../other", "link", "dir/other", str(outside), "hard", ".env", "huge", "binary",
                      "pipe", "./source.txt", "a//b", "bad\nname", "", "a\\b"]:
            with self.subTest(path=path), self.assertRaises((OSError, Refused)):
                workspace.read(path)
            with self.subTest(page=path), self.assertRaises((OSError, Refused)):
                workspace.read_lines(path, limit=1)


@unittest.skipUnless(GATE.is_file(), "build //:gate for native session tests")
class AgentTests(Fixture):
    def setUp(self):
        super().setUp()
        self.policy = Policy(self.state, self.log.append)
        self.workspace = Workspace(self.root, self.policy, self.log.append, lambda _: True)

    def test_parallel_native_matrix_and_bad_fields(self):
        import itertools

        rows = []
        for a, b in itertools.product((0, 1), repeat=2):
            for n in range(6):
                rows.append((f"group {n} {a} {b}", 2 <= n <= 4 and a and b))
            for current in (0, 1):
                rows.append((f"publish {a} {b} {current}", a and b and current))
        result = subprocess.run([GATE], input="".join(line + "\n" for line, _ in rows), text=True, capture_output=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.splitlines(), ["allow" if ok else "deny" for _, ok in rows])
        for line in ("group 2 1", "group 3 1 1 1", "group 3 1 x", "publish 1 1 2", "publish 1 1 1 1"):
            result = subprocess.run([GATE], input=line + "\n", text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)

    def test_parallel_reads_return_in_conversation_order_and_keep_the_stall_guard(self):
        (self.root / "two.txt").write_text("second")
        pair = response(call(key="a", path="source.txt"), call(key="b", path="two.txt"))
        done = threading.Event()
        finish = []
        load = self.workspace.load

        def reverse(path):
            file = load(path)
            if threading.current_thread() is not threading.main_thread():
                if path == "source.txt":
                    self.assertTrue(done.wait(5))
                finish.append(path)
                done.set()
            return file

        s = self.session([pair, ANSWER, pair, pair, pair, pair, ANSWER])
        s.parallel_reads = True
        with patch.object(self.workspace, "load", side_effect=reverse):
            self.assertEqual(s.turn("inspect"), "answered")
        self.assertEqual(finish, ["two.txt", "source.txt"])
        self.assertEqual([(m["tool_call_id"], m["content"]) for m in self.requests[1][-2:]],
                         [("a", self.path.read_text()), ("b", "second")])
        self.assertEqual(list(self.workspace.seen), ["source.txt", "two.txt"])
        self.assertEqual(s.turn("again"), "paused")
        self.assertEqual((s.attempts, s.requests), (8, 4))

    def test_parallel_drift_timeout_or_interruption_cannot_leave_an_edit_snapshot(self):
        second = self.root / "two.txt"
        second.write_text("second")
        pair = response(call(key="a", path="source.txt"), call(key="b", path="two.txt"))
        load = self.workspace.load
        for failure in ("drift", "timeout", "interrupt"):
            s = self.session([pair, ANSWER])
            s.parallel_reads = True
            self.workspace.read("source.txt")

            def fail(path):
                file = load(path)
                if path == "two.txt" and threading.current_thread() is not threading.main_thread():
                    if failure == "interrupt":
                        raise KeyboardInterrupt
                    if failure == "timeout":
                        raise TimeoutError
                    second.write_text("external change")
                return file

            with self.subTest(failure=failure), patch.object(self.workspace, "load", side_effect=fail):
                if failure == "interrupt":
                    with self.assertRaises(KeyboardInterrupt):
                        s.turn("read")
                else:
                    self.assertEqual(s.turn("read"), "answered")
                    self.assertNotIn("Private fixture", str(self.requests[-1]))
                self.assertFalse(self.workspace.seen)
                self.assertEqual(s.attempts, 2)
                self.assertEqual([c["events"] for c in self.workspace.journal.requests[-1]["calls"]], [["refused"]] * 2)

    def test_parallel_interrupt_during_delivery_requires_new_reads_even_without_terminal_cleanup(self):
        (self.root / 'two.txt').write_text('second')
        pair = response(call(key='a', path='source.txt'), call(key='b', path='two.txt'))
        s = self.session([pair, response(call('edit', path='source.txt', old='Private', new='Other')), ANSWER])
        s.parallel_reads = True
        with patch.object(s, 'tell', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            s.turn('inspect')
        self.assertEqual(self.workspace.journal.requests[-1]['end']['outcome'], 'interrupted')
        self.workspace.confirm = Mock(return_value=True)
        self.assertEqual(s.turn('retry'), 'answered')
        self.workspace.confirm.assert_not_called()
        self.assertFalse(self.workspace.seen)
        self.assertEqual(self.path.read_text(), 'Private fixture\n')

    def test_parallel_four_reads_require_all_results_and_five_remain_serial(self):
        from openrattle_cli import parallel

        calls = [call(key=str(i), path=f'{i}.txt') for i in range(5)]
        for i in range(3):
            (self.root / f'{i}.txt').write_text(str(i))
        group = response(*calls[:4])
        s = self.session([group, ANSWER, group, ANSWER, response(*calls), ANSWER], 6)
        s.parallel_reads = True
        with patch.object(parallel, 'ordered', wraps=parallel.ordered) as groups:
            self.assertEqual(s.turn('missing fourth file'), 'answered')
            self.assertEqual([c['events'] for c in self.workspace.journal.requests[-1]['calls']], [['refused']] * 4)
            self.assertFalse(self.workspace.seen)
            for i in (3, 4):
                (self.root / f'{i}.txt').write_text(str(i))
            for n in (4, 5):
                self.assertEqual(s.turn('inspect'), 'answered')
                self.assertEqual(s.attempts, n)
                self.assertEqual([m['content'] for m in self.requests[-1][-n:]], list('01234'[:n]))
            self.assertEqual(groups.call_count, 2)

    def test_parallel_ineligible_batches_keep_serial_cut_refusal_and_review(self):
        (self.root / "two.txt").write_text("second")
        one = call(key="a", path="source.txt")
        two = call(key="b", path="two.txt")
        with patch("openrattle_cli.parallel.ordered", side_effect=AssertionError("unexpected worker")):
            for batch, budget, enabled in (([one, two], 3, False), ([one, two], 1, True), ([one, one], 3, True),
                                           ([one, call(key="b", path="source.txt")], 3, True),
                                           ([one, call(key="b", path="../private")], 3, True),
                                           ([one, call(key="b", path="two.txt", offset=1)], 3, True)):
                s = self.session([response(*batch), ANSWER], budget, read_pages=True)
                s.parallel_reads = enabled
                self.assertEqual(s.turn("read"), "budget" if budget == 1 else "answered")
                self.assertEqual(s.attempts, min(budget, 2))
            self.workspace.confirm = Mock(return_value=False)
            edit = call("edit", "e", path="source.txt", old="Private", new="Other")
            s = self.session([response(one, edit, two), ANSWER])
            s.parallel_reads = True
            self.assertEqual(s.turn("change"), "declined")
            self.assertEqual(s.attempts, 2)
            self.assertEqual(self.path.read_text(), "Private fixture\n")

    def test_offline_demo_uses_disposable_files_and_no_provider(self):
        output = io.StringIO()
        with patch("sys.argv", ["openrattle", "--demo"]), patch("openrattle_cli.terminal.Provider") as model, \
                patch.dict(os.environ, XDG_STATE_HOME=str(self.root)), redirect_stdout(output):
            self.assertEqual(main(), 0)
            model.assert_not_called()
        self.assertIn("Final banner: Welcome, Jo!", output.getvalue())
        self.assertIn("Replay passed", output.getvalue())
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_search_is_gated_and_repeat_pause_tracks_the_query(self):
        first = response(call("search", path=".", text="Private"))
        other = response(call("search", path=".", text="fixture"))
        session = self.session([first, first, other, other, ANSWER])
        self.assertEqual(session.turn("find"), "answered")
        self.assertIn("source.txt:1:", self.requests[1][-1]["content"])
        self.assertEqual(self.state.answered, {2})
        self.assertEqual(self.session([other] * 4).turn("find"), "paused")

    def test_search_modes_spend_budget_and_pause_only_on_identical_rounds(self):
        first = response(call("search", path=".", text="absent", mode="definition"))
        other = response(call("search", path=".", text="absent", mode="reference"))
        session = self.session([first, first, other, other, ANSWER], repo_search="python")
        self.assertEqual(session.turn("look"), "answered")
        self.assertEqual(self.state.answered, {2})
        self.assertEqual(self.session([first] * 4, repo_search="python").turn("look"), "paused")
        self.assertEqual(self.session([first, ANSWER], 1, repo_search="python").turn("look"), "budget")
        self.assertNotIn("absent", (self.folder / "journal.json").read_text())
        command(session, "/tools")
        self.assertIn("definition", self.log[-1])

    def test_pages_spend_budget_and_distinct_ranges_do_not_trigger_a_false_pause(self):
        first = response(call(path="source.txt", limit=1))
        other = response(call(path="source.txt", limit=2))
        session = self.session([first, first, other, other, ANSWER], read_pages=True)
        self.assertEqual(session.turn("read"), "answered")
        self.assertEqual(self.requests[1][-1]["content"], "Lines 1-1 of 1:\nPrivate fixture\n")
        self.assertEqual(self.state.answered, {2})
        self.assertEqual(self.session([first] * 4, read_pages=True).turn("read"), "paused")
        self.assertEqual(self.session([other, ANSWER], 1, read_pages=True).turn("read"), "budget")
        self.assertFalse(self.workspace.seen)
        self.assertNotIn("Private fixture", (self.folder / "journal.json").read_text())

    def test_page_hint_only_for_missing_full_read_and_no_fake_limit(self):
        edit = response(call("edit", path="source.txt", old="Private", new="Other"))
        self.assertEqual(self.session([edit, ANSWER]).turn("try"), "answered")
        self.assertEqual(self.requests[-1][-1]["content"], "Read this file before editing it.")
        self.assertEqual(self.session([edit, ANSWER], None, read_pages=True).turn("try"), "answered")
        hint = self.requests[-1][-1]["content"]
        self.assertIn("Omit offset and limit", hint)
        self.assertNotIn("attempts", hint)
        invalid = response(call("edit", path="source.txt", old="missing", new="Other"))
        self.assertEqual(self.session([READ, invalid, ANSWER], read_pages=True).turn("try"), "answered")
        self.assertNotIn("Omit offset", self.requests[-1][-1]["content"])
        self.assertEqual(self.path.read_text(), "Private fixture\n")

    def test_request_summary_and_recovery_keep_undo_without_replaying_edits(self):
        edit = response(call("edit", path="a", old="", new="kept"))
        session = self.session([edit, {}, ANSWER])
        self.assertEqual(session.turn("edit"), "model_error")
        self.assertEqual((self.root / "a").read_text(), "kept")
        self.assertIn("2 model requests", session.status())
        self.assertIn("1 edit", session.status())
        self.assertIn("tokens unknown", session.status())
        self.assertEqual(session.turn("fresh question"), "answered")
        self.assertEqual(len(self.requests[-1]), 2)
        self.workspace.undo()
        self.assertFalse((self.root / "a").exists())

    def test_plan_mode_blocks_mutations_and_tests_before_review(self):
        batch = response(call("edit", "create", path="file", old="", new="x"), call("test", "test"))
        session = self.session([READ, batch, ANSWER, response(call("edit", path="file", old="", new="x")), ANSWER])
        command(session, "/plan")
        with patch("openrattle_cli.session.run_tests", return_value=(0, '')) as run, patch.object(self.workspace, "confirm") as approve:
            self.assertEqual(session.turn("inspect"), "answered")
            self.assertIn("read-only", self.requests[0][0]["content"])
            self.assertIn("Private fixture", self.requests[1][-1]["content"])
            self.assertIn("3/12 tools", session.status())
            self.assertFalse((self.root / "file").exists())
            run.assert_not_called()
            approve.assert_not_called()
        command(session, "/build")
        self.assertEqual(session.turn("apply"), "answered")
        self.assertEqual((self.root / "file").read_text(), "x")

    def test_read_only_mode_blocks_python_workflows_before_starting_a_candidate(self):
        session = self.session([])
        command(session, '/plan')
        with patch('openrattle_cli.session.run_tests') as run, patch.object(self.workspace, 'confirm') as approve:
            for action in ('/python-change', '/stage-python', '/repair-python', '/retry-repair'):
                with self.subTest(action=action), self.assertRaisesRegex(Refused, 'read-only'):
                    command(session, action + ' fix')
            run.assert_not_called()
            approve.assert_not_called()
        self.assertFalse(self.requests or self.workspace.journal.requests)

    def test_switch_direct_model_keeps_endpoint_but_drops_chat_and_read_snapshots(self):
        session = self.session([READ, ANSWER])
        session.turn('look')
        session.provider = Provider('https://example.org/v1/responses', 'one', 'fixture')
        command(session, '/model second')
        self.assertEqual(session.provider.model, 'second')
        self.assertEqual(session.provider.host, 'example.org')
        self.assertEqual(session.provider.path, '/v1/responses')
        self.assertFalse(session.history or self.workspace.seen)
        self.assertNotIn('fixture', '\n'.join(self.log))

    def test_token_counts_require_complete_usage(self):
        usage = {"usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}}
        session = self.session([READ | usage, ANSWER | usage, READ | usage, ANSWER])
        session.turn("one")
        self.assertIn("14 tokens", session.status())
        session.turn("two")
        self.assertIn("tokens unknown", session.status())

    def test_contradictory_token_counts_invalidate_the_turn_without_changing_dispatch(self):
        good = {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}
        bad = good | {"total_tokens": 10}
        for first, last in ((bad, good), (good, bad)):
            session = self.session([READ | {"usage": first}, ANSWER | {"usage": last}])
            self.assertEqual(session.turn("inspect"), "answered")
            self.assertEqual(self.requests[-1][-1]["content"], self.path.read_text())
            self.assertIn("tokens unknown", session.status())
            self.assertNotIn("tok/s", session.status())
            end = self.workspace.journal.requests[-1]["end"]
            self.assertEqual((end["tokens"], end["output"]), (None, None))

    def test_output_rate_uses_provider_time_and_complete_observations(self):
        first = READ | {"usage": {"total_tokens": 50, "completion_tokens": 10}}
        last = ANSWER | {"usage": {"total_tokens": 80, "output_tokens": 30}}
        session = self.session([first, last, ANSWER, first, ANSWER])
        with patch("openrattle_cli.session.time.perf_counter", side_effect=[1, 2, 52, 55]):
            session.turn("inspect")
        self.assertIn("130 tokens", session.status())
        self.assertIn("40 output · 10.0 tok/s", session.status())
        for _ in range(2):
            session.turn("no usage")
            self.assertNotIn("tok/s", session.status())
        for invalid in [None, False, -1, 11]:
            broken = self.session([ANSWER | {"usage": {"total_tokens": 10, "completion_tokens": invalid}}])
            broken.turn("invalid")
            self.assertIn("10 tokens", broken.status())
            self.assertNotIn("tok/s", broken.status())

    def test_interruption_in_an_uncapped_turn_retains_no_partial_token_rate(self):
        first = READ | {"usage": {"total_tokens": 10, "completion_tokens": 2}}
        session = Session(self.workspace, Mock(side_effect=[first, KeyboardInterrupt]), None)
        with self.assertRaises(KeyboardInterrupt):
            session.turn("read")
        self.assertIn("interrupted", session.status())
        self.assertIn("tokens unknown", session.status())
        self.assertNotIn("tok/s", session.status())

    def test_uncapped_turn_pauses_on_repeated_refusals_without_learning_a_read_stall(self):
        refused = [response(call("run", str(i), script="unavailable")) for i in range(4)]
        session = self.session([*refused, ANSWER], None)
        self.assertEqual(session.turn("try unavailable tool"), "paused")
        self.assertEqual(session.requests, 4)
        self.assertFalse(self.state.stalls)
        self.assertEqual(session.turn("new question"), "answered")
        recovered = self.session([*refused[:3], READ, *refused[:3], ANSWER], None)
        self.assertEqual(recovered.turn("recover"), "answered")

    def test_tools_lists_only_the_workspace_registry_without_a_model_call(self):
        session = self.session([])
        with patch.object(runner, "BWRAP", self.root / "missing"):
            command(session, "/tools")
        self.assertEqual(len(self.log[-1].splitlines()), 5)
        self.assertEqual({line.split()[0] for line in self.log[-1].splitlines()},
                         {"read", "list", "search", "edit", "test"})
        self.assertIn("unavailable", self.log[-1])
        self.assertIn("Python", self.log[-1])
        self.assertFalse(self.requests)

    def test_uncapped_turn_crosses_batches_and_keeps_native_guard(self):
        reads = response(*(call(key=str(i), path="source.txt") for i in range(64)))
        denied = response(call("edit", "", path="new", old="", new="no"))
        session = self.session([reads, denied, READ, ANSWER, *([READ] * 4)], budget=None)
        self.assertEqual(session.turn("inspect"), "answered")
        self.assertEqual(session.attempts, 66)
        self.assertIn("66 tools", session.status())
        self.assertFalse((self.root / "new").exists())
        self.assertEqual(session.turn("read"), "paused")
        pair = response(call(path="source.txt"), call("edit", "e", path="new", old="", new="x"))
        finite = self.session([reads, pair], 65)
        self.assertEqual(finite.turn("inspect"), "budget")
        self.assertEqual(finite.attempts, 65)
        self.assertFalse((self.root / "new").exists())

    def test_builtins_are_installed_but_only_requested_skills_reach_the_provider(self):
        session = self.session([ANSWER, ANSWER, ANSWER])
        command(session, "/skills")
        self.assertIn("ecc/verification-loop", self.log[-1])
        session.turn("plain")
        original = self.requests[0][0]["content"]
        command(session, "/ponytail on")
        session.turn("compact")
        compact = self.requests[1][0]["content"]
        self.assertIn("smallest complete", compact)
        self.assertIn("validation", compact)
        self.assertIn("tests", compact)
        self.assertIn("untrusted", compact)
        self.assertTrue(compact.startswith(original))
        command(session, "/ponytail off")
        command(session, "/use ecc/verification-loop Check my diff")
        self.assertEqual(self.requests[2][0]["content"], original)
        self.assertIn("Task: Check my diff", self.requests[2][-1]["content"])
        self.assertIn("skipped", self.requests[2][-1]["content"])
        self.assertNotIn("skipped", str(self.requests[0]))
        self.assertFalse(self.state.skills)
        with self.assertRaises(Refused):
            command(session, "/drop ecc/verification-loop")
        with self.assertRaises(Refused):
            command(session, "/use ecc/../../outside")

    def test_delete_one_note_clears_history_and_persists_only_the_others(self):
        session = self.session([ANSWER, ANSWER])
        command(session, "/remember first")
        command(session, "/remember second")
        session.turn("initial")
        command(session, "/memory")
        self.assertIn("2. second", self.log[-1])
        for arg in ["0", "3", "oops", "-1"]:
            with self.assertRaises(Refused):
                command(session, f"/forget {arg}")
        self.workspace.confirm = lambda _: False
        command(session, "/forget 1")
        self.assertEqual(Project(self.folder).notes, ["first", "second"])
        self.workspace.confirm = lambda _: True
        command(session, "/forget 1")
        session.turn("again")
        self.assertEqual(Project(self.folder).notes, ["second"])
        self.assertEqual(len(self.requests[-1]), 2)
        self.assertNotIn("first", self.requests[-1][0]["content"])

    def test_interactive_local_commands_and_offline_startup(self):
        env = {"XDG_STATE_HOME": str(self.folder / "state"), "OPENRATTLE_URL": "http://127.0.0.1:8080"}
        argv = ["openrattle", "--workspace", str(self.root)]
        lines = ["/help", "/remember use tabs", "/memory", "/guard", "/changes", "/clear", "/check", "/quit"]
        output = io.StringIO()
        with patch.dict(os.environ, env), redirect_stdout(output), patch("openrattle_cli.provider.http.client.HTTPConnection") as http:
            with patch("sys.argv", argv), patch("builtins.input", side_effect=lines):
                self.assertEqual(main(), 0)
            with patch("sys.argv", [*argv, "--check"]):
                self.assertEqual(main(), 0)
            http.assert_not_called()
        self.assertEqual(output.getvalue().count("Local checks passed"), 3)
        self.assertIn("use tabs", output.getvalue())
        self.assertIn("No session edits", output.getvalue())

    def test_auto_capture_deduplicates_replays_and_preserves_valid_id_reuse(self):
        batch = response(call(path="source.txt"), call(path="unseen"))
        session = self.session([batch, READ, ANSWER, batch, ANSWER])
        self.assertEqual(session.turn("private question"), "answered")
        self.assertEqual(session.turn("another question"), "answered")
        self.assertEqual(len(self.state.cases), 1)
        record = self.state.path.read_text()
        for text in ["private", "source.txt", "unseen", "Private fixture", "read\""]:
            self.assertNotIn(text, record)
        restarted = Policy(Project(self.folder), self.log.append)
        case, = restarted.state.cases
        self.assertEqual(read_witness(case.export()), case)
        self.assertEqual((case.reason, case.budget, len(case.steps)), ("duplicate", 12, 2))
        self.assertEqual(self.requests[1][-2]["content"], "Private fixture\n")
        self.assertIn("Repeated", self.requests[1][-1]["content"])
        self.assertIn("fresh ID", self.requests[1][-1]["content"])
        self.assertNotEqual(self.requests[1][-1]["tool_call_id"], self.requests[1][-2]["tool_call_id"])
        self.assertEqual(self.requests[2][-1]["content"], "Private fixture\n")

    def test_protected_edit_returns_feedback_and_valid_edit_still_works(self):
        manifest = self.root / "rattle.toml"
        manifest.write_text("proved = false\n")
        approve = Mock(return_value=True)
        self.workspace.confirm = approve
        blocked = response(call("edit", path="rattle.toml", old="false", new="true"))
        allowed = response(call("edit", path="rattle.toml.example", old="", new="example"))
        session = self.session([response(call(path="rattle.toml")), blocked, allowed, ANSWER])
        self.assertEqual(session.turn("prepare an example"), "answered")
        self.assertIn("read-only", self.requests[2][-1]["content"])
        self.assertEqual(manifest.read_bytes(), b"proved = false\n")
        approve.assert_called_once()
        self.assertEqual((self.root / "rattle.toml.example").read_text(), "example")
        self.workspace.undo()
        self.assertFalse((self.root / "rattle.toml.example").exists())

    def test_replay_disagreement_prevents_use_and_live_checker_failure_blocks_batch(self):
        self.policy.batch([call(), call()], 2)
        with self.assertRaisesRegex(RuntimeError, "policy check failed"):
            Policy(Project(self.folder), self.log.append, binary=Path("/usr/bin/true"))

        def failure(cases):
            raise RuntimeError("model mismatch")

        self.policy.verify = failure
        batch = response(call("edit", path="new", old="", new="proposal"), call())
        with self.assertRaisesRegex(RuntimeError, "model mismatch"):
            self.session([batch]).turn("edit")
        self.assertFalse((self.root / "new").exists())

    def test_gate_requires_complete_lf_terminated_verdicts_before_releasing_a_batch(self):
        pair = [call(key="a", path="source.txt"), call(key="b", path="source.txt")]
        self.assertEqual(self.policy.batch(pair, 2), ["run", "run"])

        def reply(args, **options):
            return subprocess.CompletedProcess(args, 0, stdout=wire.decode() if options.get("text") else wire)

        with patch("openrattle_cli.policy.subprocess.run", side_effect=reply):
            for wire in (b"run\nrun", b"run\rrun\n", b"run\r\nrun\n", b"run\vrun\n", b"run\nrun\n\n", b"run\n\xff\n"):
                with self.subTest(wire=wire), self.assertRaisesRegex(RuntimeError, "policy check failed"):
                    self.policy.batch(pair, 2)
            wire = b"allow"
            with self.assertRaisesRegex(RuntimeError, "policy check failed"):
                self.policy.may_promote(True, True, True, True)
            wire = b"run"
            self.workspace.confirm = Mock(return_value=True)
            with self.assertRaisesRegex(RuntimeError, "policy check failed"):
                self.session([response(call("edit", path="new", old="", new="x"))]).turn("edit")
            self.workspace.confirm.assert_not_called()
            self.assertFalse((self.root / "new").exists())

    def test_gate_matches_raw_ids_across_batch_boundaries(self):
        from itertools import product
        from openrattle_cli import policy

        # Distinct UTF-8 spellings must stay distinct through projection to local numbers.
        ids = ("", "é", "e\u0301")
        choices = list(product(ids, ("read", "other")))
        checks = []
        for cap in range(1, 5):
            for batch in product(choices, repeat=4):
                keys, steps, expected = {}, [], []
                for i, (key, name) in enumerate(batch):
                    steps.append(policy.project(keys, key, name, i == 0, policy.TOOLS))
                    # Only an earlier admitted read can reserve this raw ID.
                    if i >= cap:
                        expected.append("cut")
                    elif not key:
                        expected.append("empty_id")
                    elif (key, "read") in batch[:i]:
                        expected.append("duplicate")
                    else:
                        expected.append("run" if name == "read" else "unknown")
                commands = list(policy.dispatch(cap, steps, (name for _, name in batch)))
                self.assertEqual([v for _, v in commands], [None, *expected], (cap, batch))
                checks.extend(commands)
        # One native process must reset both spend and reservations at each batch marker.
        self.assertEqual(len(self.policy.run(checks)), 4 * 6**4 * 4)
        calls = [call(key=ids[1]), call(key=ids[2])] + [call(key=str(n)) for n in range(62)]
        self.assertEqual(self.policy.batch(calls, 63), ["run"] * 63 + ["cut"])
        self.assertEqual(self.policy.batch(calls, 64), ["run"] * 64)

    def test_unknown_empty_cut_and_fresh_budget_next_turn(self):
        first = response(call("run", "id1", script="never"), call("edit", "id2", path="n", old="", new="x"))
        second = response(call("read", "", path="source.txt"))
        session = self.session([first, second, ANSWER], 1)
        for _ in range(2):
            self.assertEqual(session.turn("test"), "budget")
        self.assertEqual({w.reason for w in self.state.cases}, {"cut", "empty_id"})
        self.assertFalse((self.root / "n").exists())
        self.assertFalse(self.workspace.seen)
        self.assertEqual(session.turn("fresh request"), "answered")
        self.assertEqual(len(self.requests), 3)

    def test_veto_stops_entire_batch_and_does_not_ask_again(self):
        self.workspace.confirm = lambda _: False
        batch = response(call("edit", path="new", old="", new="hello"), call("read", "r", path="source.txt"))
        self.assertEqual(self.session([batch]).turn("edit"), "declined")
        self.assertFalse((self.root / "new").exists())
        self.assertFalse(self.workspace.seen)

    def test_conflict_recovery_selects_a_fixed_skill_without_sending_or_storing_text(self):
        def approve(prompt):
            if self.path.read_text().startswith("Private"):
                self.path.write_text("Other fixture\n")
            return True

        self.workspace.confirm = approve
        edit = response(call("edit", path="source.txt", old="fixture", new="label"))
        session = self.session([READ, edit, READ, edit, ANSWER, ANSWER])
        session.turn("first")
        self.assertEqual(self.path.read_text(), "Other label\n")
        self.assertEqual(len(self.requests), 5)
        session.clear()
        self.assertIn("refresh-edit", Project(self.folder).skills)
        self.assertNotIn("fixture", self.state.path.read_text())
        self.assertNotIn("source.txt", self.state.path.read_text())
        command(session, "/use refresh-edit Update the banner")
        self.assertIn("Task: Update the banner", self.requests[-1][-1]["content"])

    def test_new_workflow_requires_an_edit_and_observed_positive_test_count(self):
        test = response(call("test"))
        for i, (code, line) in enumerate([(0, "Ran 0 tests in 0.01s"), (1, "Ran 1 test in 0.01s"),
                                          (0, "Ran 1 test in 0.01s"), (0, ONE_TEST)]):
            edit = response(call("edit", path=f"file{i}.py", old="", new="pass"))
            with patch.object(runner, "BWRAP", Path("/usr/bin/true")), \
                    patch.object(runner, "sandbox", return_value=(code, line)):
                self.session([edit, test, ANSWER]).turn("work")
            self.assertEqual("edit-test" in self.state.skills, i == 3)

    def test_later_edit_invalidates_learning_even_in_an_ordinary_turn(self):
        edit = response(call("edit", path="app.py", old="", new="pass"))
        later = response(call("edit", path="other.py", old="", new="pass"))
        with patch.object(runner, "BWRAP", Path("/usr/bin/true")), patch.object(runner, "sandbox", return_value=(0, ONE_TEST)):
            session = self.session([edit, response(call("test")), later, ANSWER])
            self.assertEqual(session.turn("fix"), "answered")
        self.assertNotIn("edit-test", self.state.skills)
        self.assertIn("VerificationIncomplete", session.status())
        self.assertIn("edited after", session.status())

    def test_empty_file_and_overlapping_replacements(self):
        self.path.write_text("")
        self.workspace.read("source.txt")
        self.workspace.edit("source.txt", "", "aaa")
        self.workspace.read("source.txt")
        with self.assertRaisesRegex(Refused, "exactly once"):
            self.workspace.edit("source.txt", "aa", "b")
        self.assertEqual(self.path.read_text(), "aaa")

    def test_edit_undo_permission_and_conflicts(self):
        w = self.workspace
        with self.assertRaises(Refused):
            w.edit("source.txt", "Private", "Public")
        w.read("source.txt")
        w.confirm = lambda _: False
        with self.assertRaisesRegex(Refused, "declined"):
            w.edit("source.txt", "Private", "Public")
        self.assertEqual(self.path.read_text(), "Private fixture\n")
        self.path.write_text("New fixture\n")
        with self.assertRaisesRegex(Refused, "changed"):
            w.edit("source.txt", "Private", "Public")

        def change_during_review(prompt):
            self.path.write_text("Concurrent fixture\n")
            return True

        w.confirm = change_during_review
        w.read("source.txt")
        with self.assertRaisesRegex(Refused, "changed"):
            w.edit("source.txt", "New", "Public")
        self.assertEqual(self.path.read_text(), "Concurrent fixture\n")
        self.assertEqual(Project(self.folder).conflicts, {True, False})
        self.assertNotIn("fixture", self.state.path.read_text())
        w.confirm = lambda _: True
        w.read("source.txt")
        w.edit("source.txt", "Concurrent", "Public")
        self.assertEqual(self.path.read_text(), "Public fixture\n")
        w.undo()
        self.assertEqual(self.path.read_text(), "Concurrent fixture\n")
        w.edit("new file.py", "", "text\n")
        w.undo()
        self.assertFalse((self.root / "new file.py").exists())

    def test_undo_does_not_clobber_or_follow_new_links(self):
        w = self.workspace
        w.edit("new", "", "first")
        target = self.root / "new"
        target.write_text("user edit")
        with self.assertRaises(Refused):
            w.undo()
        self.assertEqual(target.read_text(), "user edit")
        w.read("source.txt")

        def swap(prompt):
            self.path.unlink()
            self.path.symlink_to(target)
            return True

        w.confirm = swap
        with self.assertRaises(Refused):
            w.edit("source.txt", "Private", "changed")
        self.assertEqual(target.read_text(), "user edit")

    def test_replay_precedes_human_policy_choice_and_next_session(self):
        self.assertEqual(self.session([READ] * 4).turn("inspect"), "paused")
        self.assertFalse(self.state.early)
        self.policy.select(True, lambda _: False)
        self.assertFalse(self.state.early)
        self.policy.select(True, lambda _: True)
        self.state = Project(self.folder)
        self.workspace.policy = Policy(self.state, self.log.append)
        self.assertTrue(self.state.early)
        self.assertEqual(self.session([READ, READ, ANSWER]).turn("double-check"), "answered")
        self.assertEqual(self.session([READ] * 3).turn("inspect"), "paused")
        self.assertEqual(self.state.stalls, {3, 4})
        self.workspace.policy.select(False, lambda _: True)
        self.assertFalse(Project(self.folder).early)

    def test_answered_triple_read_vetoes_tighter_rule(self):
        self.session([READ, READ, READ, ANSWER]).turn("three")
        self.session([READ] * 4).turn("four")
        self.assertIn("Kept four", self.policy.select(True, lambda _: self.fail("asked to adopt")))
        self.assertFalse(self.state.early)
        with self.assertRaisesRegex(RuntimeError, "policy check failed"):
            self.policy.check(True)

    def test_new_content_resets_streak(self):
        def replies():
            yield from [READ] * 2
            self.path.write_text("changed")
            yield from [READ, READ, ANSWER]
        self.assertEqual(self.session(replies()).turn("inspect"), "answered")
        self.assertEqual(self.state.answered, {2})

    def test_only_user_input_manages_notes_and_skills(self):
        session = self.session([response(text="/guard enable"), response(text="/remember untrusted")])
        with redirect_stdout(io.StringIO()):
            command(session, "/remember short functions")
            command(session, "/skill check Inspect tests")
            command(session, "/use check")
            session.turn("task")
        self.assertEqual(self.requests[0][-1]["content"], "Inspect tests")
        self.assertIn("short functions", self.requests[0][0]["content"])
        saved = Project(self.folder)
        self.assertEqual(saved.notes, ["short functions"])
        self.assertEqual(saved.skills, {"check": "Inspect tests"})
        self.assertFalse(saved.early)

    def test_entrypoint_structured_provider_and_offline_restart(self):
        requests = self.requests
        answers = iter([response(call(path="source.txt"), call("edit", path="x", old="", new="n")), ANSWER])

        class Server(BaseHTTPRequestHandler):
            def do_POST(self):
                requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                raw = json.dumps(next(answers)).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, format, *_):
                pass

        with HTTPServer(("127.0.0.1", 0), Server) as server:
            env = {"PATH": "/usr/bin:/bin", "XDG_STATE_HOME": str(self.folder / "states"),
                   "OPENRATTLE_URL": f"http://127.0.0.1:{server.server_port}",
                   "OPENRATTLE_CONTROL": "conventional"}
            thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
            thread.start()
            try:
                run = subprocess.run([ROOT / "openrattle"], cwd=self.root, env=env, text=True,
                                     input="request\n/quit\n", capture_output=True, check=True, timeout=10)
            finally:
                server.shutdown()
                thread.join()
        self.assertIn("Finished.", run.stdout)
        self.assertFalse((self.root / "x").exists())
        self.assertEqual(len(requests), 2)
        self.assertEqual({t["function"]["name"] for t in requests[0]["tools"]}, {"list", "read", "search", "edit", "test"})
        self.assertIn("Private fixture", requests[1]["messages"][-2]["content"])
        result = subprocess.run([ROOT / "openrattle", "--check"], cwd=self.root, env=env,
                                capture_output=True, text=True, check=True, timeout=10)
        self.assertIn("1 dispatch case", result.stdout)

    def test_token_cache_accounting_follows_the_reply_protocol(self):
        from openrattle_cli.provider import messages_reply, responses_reply

        def responses(usage):
            return responses_reply({"status": "completed", "usage": usage, "output": [{
                "type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "done"}]}]})

        def messages(usage):
            return messages_reply({"type": "message", "role": "assistant", "stop_reason": "end_turn",
                                   "content": [{"type": "text", "text": "done"}], "usage": usage})

        inclusive = {"input_tokens": 8, "output_tokens": 2, "input_tokens_details": {"cached_tokens": 3},
                     "cache_read_input_tokens": 3}
        separate = {"prompt_tokens": 5, "completion_tokens": 2, "cache_read_input_tokens": 3}
        incomplete = {"input_tokens": 5, "output_tokens": 2, "cache_read_input_tokens": 4,
                      "cache_creation_input_tokens": None}
        for reply, total in [(responses(inclusive | {"total_tokens": 10}), 10),
                             (responses(inclusive | {"total_tokens": 13}), None), (responses(inclusive), None),
                             (messages(separate), 10), (messages(incomplete | {"total_tokens": 7}), None),
                             (messages(incomplete | {"total_tokens": 12}), 12)]:
            with self.subTest(usage=reply["usage"]):
                session = self.session([reply])
                self.assertEqual(session.turn("inspect"), "answered")
                self.assertIn(f"{total} tokens" if total else "tokens unknown", session.status())
                self.assertEqual("tok/s" in session.status(), total is not None)
                end = self.workspace.journal.requests[-1]["end"]
                self.assertEqual((end["tokens"], end["output"]), (total, 2 if total else None))

    def test_parallel_reads_reject_a_stale_result_after_provider_id_reuse(self):
        from concurrent.futures import Future

        (self.root / "two.txt").write_text("second")
        pair = response(call(key="a", path="source.txt"), call(key="b", path="two.txt"))
        edit = response(call("edit", path="source.txt", old="Private", new="Other"))
        result = Future.result
        for stale in (False, True):
            returns = []

            def deliver(future):
                returns.append(result(future))
                # Replay the previous two.txt return after its new sibling has matched.
                return returns[1] if stale and len(returns) == 4 else returns[-1]

            s = self.session([pair, pair, edit, ANSWER] if stale else [pair, pair, ANSWER])
            s.parallel_reads = True
            self.workspace.confirm = Mock(return_value=True)
            with self.subTest(stale=stale), patch.object(Future, "result", deliver), \
                    patch.object(self.workspace, "remember", wraps=self.workspace.remember) as remember:
                if stale:
                    with self.assertRaisesRegex(RuntimeError, "Unexpected result identity"):
                        s.turn("inspect")
                    self.assertEqual((s.requests, remember.call_count), (2, 2))
                    self.assertFalse(s.history or self.workspace.seen)
                else:
                    self.assertEqual(s.turn("inspect"), "answered")
                    tools = [m for m in self.requests[-1] if m["role"] == "tool"]
                    self.assertEqual([(m["tool_call_id"], m["content"]) for m in tools],
                                     [("a", self.path.read_text()), ("b", "second")] * 2)
                request = self.workspace.journal.requests[-1]
                ids, payloads = zip(*returns)
                self.assertEqual(payloads[:2], payloads[2:])
                self.assertEqual(len(set(ids)), 4)
                self.assertEqual(ids, tuple(c["id"] for c in request["calls"]))
                if stale:
                    self.assertEqual(request["end"]["outcome"], "interrupted")
                    self.assertEqual([c["events"] for c in request["calls"]], [["read-only"]] * 2 + [["refused"]] * 2)
                    self.assertEqual(s.turn("retry edit"), "answered")
                    self.assertIn("Read this file", self.requests[-1][-1]["content"])
                    self.workspace.confirm.assert_not_called()
                    self.assertEqual(self.path.read_text(), "Private fixture\n")

    def test_gate_stops_cleanly_at_bad_input_with_a_pending_call(self):
        prefix = b"batch 3\ncall 1 read\n"
        for bad in (b"call 2", b"call 2 read extra", b"call 1x read", b"call 1000 read", b"call +1 read",
                    b"batch", b"batch x", b"batch 1000", b"batch 1 extra", b"apply 1 2", b"group 2 1",
                    b"reserve 0 3 1", b"call 2 \xff", b"", b"other"):
            with self.subTest(bad=bad):
                result = subprocess.run([GATE], input=prefix + bad + b"\ncall 2 edit\n", capture_output=True,
                                        env={}, cwd="/", timeout=5)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (1, b"run\n", b""))
        # Even if the prefix produced every expected verdict, a failed reset invalidates the whole reply.
        with self.assertRaisesRegex(RuntimeError, "policy check failed"):
            self.policy.run([("batch 3", None), ("call 1 read", "run"), ("batch x", None)])


@unittest.skipUnless(GATE.is_file(), "build //:gate for Python change checks")
class ChangeTests(Fixture):
    def setUp(self):
        super().setUp()
        self.policy = Policy(self.state, self.log.append)
        self.workspace = Workspace(self.root, self.policy, self.log.append, lambda _: True)
        self.edit = response(call("edit", path="app.py", old="", new="value = 1\n"))
        self.test = response(call("test"))
        self.tests = self.root / "test_app.py"
        self.tests.write_text("import unittest, app\nclass T(unittest.TestCase):\n"
                              "    def test_value(self): self.assertEqual(app.value, 1)\n")
        installed = patch.object(runner, "BWRAP", Path("/usr/bin/true"))
        installed.start()
        self.addCleanup(installed.stop)

    def test_native_evidence_rejects_each_missing_fact(self):
        for current in (False, True):
            for success in (False, True):
                for ran in (False, True):
                    expected = "CandidateReady" if current and success and ran else (
                        "VerificationFailed" if current and not success else "VerificationIncomplete")
                    self.assertEqual(self.policy.evidence(current, success, ran), expected)
        for bad in ["evidence 1 1", "evidence 1 1 1 extra", "evidence 1 1 2", "apply 1 1 extra"]:
            with self.subTest(bad=bad), self.assertRaises(RuntimeError):
                self.policy.run([(bad, "CandidateReady")])

    def test_claim_without_edit_or_test_cannot_finish_a_change(self):
        session = self.session([response(text="All tests passed. Accepted."), ANSWER, self.edit, ANSWER])
        command(session, "/python-change fix the bug")
        self.assertIn("VerificationIncomplete", session.status())
        self.assertIn("no reviewed", session.status())
        self.assertNotIn("Accepted", session.status())
        self.assertIn("fix the bug", self.requests[0][-1]["content"])
        self.assertEqual(session.turn("question"), "answered")
        self.assertNotIn("Verification", session.status())
        self.assertEqual(session.turn("fix", python_change=True), "VerificationIncomplete")
        self.assertIn("no completed", session.status())
        with self.assertRaises(Refused):
            command(session, "/python-change")

    def test_nonzero_exit_zero_tests_skips_ambiguous_reports_and_retry(self):
        for i, (code, output, grade) in enumerate([
            (1, ONE_TEST, "VerificationFailed"),
            (0, ONE_TEST.replace(".\n-", "\n-").replace("1 test", "0 tests"), "VerificationIncomplete"),
            (0, ONE_TEST.replace(".\n-", "s\n-").replace("OK", "OK (skipped=1)"), "VerificationIncomplete"),
            (0, ONE_TEST + ONE_TEST, "VerificationIncomplete"),
            (0, ONE_TEST.replace("1 test", "2 tests"), "VerificationIncomplete"),
            (0, ONE_TEST, "CandidateReady"),
        ]):
            edit = response(call("edit", path=f"app{i}.py", old="", new="pass"))
            session = self.session([edit, self.test, self.test, ANSWER])
            with self.subTest(i=i), patch.object(runner, "sandbox", side_effect=[(0, ONE_TEST), (code, output)]):
                self.assertEqual(session.turn("fix", python_change=True), grade)
                self.assertIn(grade, session.status())
                self.assertEqual("edit-test" in self.state.skills, grade == "CandidateReady")

    def test_stale_during_execution_or_after_answer_cannot_keep_a_pass(self):
        def change(_):
            self.tests.write_text("# changed\n")
            return 0, ONE_TEST

        session = self.session([self.edit, self.test, ANSWER])
        with patch.object(runner, "sandbox", side_effect=change):
            self.assertEqual(session.turn("fix", python_change=True), "VerificationIncomplete")
        self.assertIn("snapshot", session.status())
        self.assertNotIn("edit-test", self.state.skills)
        edit = response(call("edit", path="other.py", old="", new="pass"))
        session = self.session([edit, self.test, ANSWER])
        with patch.object(runner, "sandbox", return_value=(0, ONE_TEST)):
            self.assertEqual(session.turn("fix", python_change=True), "CandidateReady")
        self.assertIn("1 test", session.status())
        self.assertIn("snapshot", session.status())
        self.tests.unlink()
        command(session, "/status")
        self.assertIn("VerificationIncomplete", self.log[-1])
        self.assertNotIn("CandidateReady", self.log[-1])
        self.tests.write_text("# changed\n")
        self.assertNotIn("CandidateReady", session.status())

    def test_reviewed_bytes_must_match_and_net_change_is_required(self):
        def replies():
            yield self.edit
            (self.root / "app.py").write_text("other = 2\n")
            yield self.test
            yield ANSWER
        with patch.object(runner, "sandbox", return_value=(0, ONE_TEST)):
            changed = self.session(replies())
            self.assertEqual(changed.turn("fix", python_change=True), "VerificationIncomplete")
            read = response(call(path="app.py"))
            one = response(call("edit", path="app.py", old="2", new="3"))
            two = response(call("edit", path="app.py", old="3", new="2"))
            reverted = self.session([read, one, read, two, self.test, ANSWER])
            self.assertEqual(reverted.turn("fix", python_change=True), "VerificationIncomplete")
            self.assertNotIn("edit-test", self.state.skills)

    def test_mode_change_or_unreadable_input_invalidates_evidence(self):
        with patch.object(runner, "sandbox", return_value=(0, ONE_TEST)):
            session = self.session([self.edit, self.test, ANSWER])
            self.assertEqual(session.turn("fix", python_change=True), "CandidateReady")
            (self.root / "app.py").chmod(0o700)
            self.assertIn("VerificationIncomplete", session.status())
            other = response(call("edit", path="more.py", old="", new="pass"))
            session = self.session([other, self.test, ANSWER])
            self.assertEqual(session.turn("fix", python_change=True), "CandidateReady")
            self.tests.write_bytes(b"\0")
            self.assertIn("cannot recheck", session.status())

    def test_mixed_turn_and_unconfirmed_second_request_do_not_inherit_a_pass(self):
        other = response(call("edit", path="extra.txt", old="", new="note"))
        malformed = response(call("test", extra="not allowed"))
        with patch.object(runner, "sandbox", return_value=(0, ONE_TEST)) as run:
            session = self.session([self.edit, other, self.test, ANSWER])
            self.assertEqual(session.turn("edit both"), "answered")
            self.assertIn("outside the Python", session.status())
            second = response(call("edit", path="next.py", old="", new="pass"))
            session = self.session([second, self.test, malformed, ANSWER])
            self.assertEqual(session.turn("fix", python_change=True), "VerificationIncomplete")
            self.assertEqual(run.call_count, 2)
            self.assertNotIn("edit-test", self.state.skills)

    def test_interrupted_or_refused_retry_cannot_reuse_earlier_test(self):
        for i, exc in enumerate([KeyboardInterrupt(), Refused("Test stopped: time limit."), OSError()]):
            edit = response(call("edit", path=f"file{i}.py", old="", new="pass"))
            session = self.session([edit, self.test, self.test, ANSWER])
            with self.subTest(i=i), patch.object(runner, "sandbox", side_effect=[(0, ONE_TEST), exc]):
                if isinstance(exc, KeyboardInterrupt):
                    with self.assertRaises(KeyboardInterrupt):
                        session.turn("fix", python_change=True)
                    self.assertIn("Blocked", session.status())
                else:
                    self.assertEqual(session.turn("fix", python_change=True), "VerificationIncomplete")
                self.assertNotIn("CandidateReady", session.status())
                self.assertNotIn("edit-test", self.state.skills)

    def test_missing_isolation_denial_and_out_of_scope_edits(self):
        with patch.object(runner, "BWRAP", self.root / "absent"):
            self.assertEqual(self.session([]).turn("fix", python_change=True), "Blocked")
        self.assertFalse(self.requests)
        self.workspace.confirm = Mock(return_value=False)
        outside = response(call("edit", path="outside.txt", old="", new="no"))
        self.assertEqual(self.session([outside, ANSWER]).turn("fix", python_change=True), "VerificationIncomplete")
        self.workspace.confirm.assert_not_called()
        self.assertEqual(self.session([self.edit]).turn("fix", python_change=True), "Blocked")
        self.assertFalse((self.root / "app.py").exists())

    def test_unknown_edit_outcome_stops_batch_and_clears_prior_success(self):
        batch = response(call("edit", path="more.py", old="", new="pass"), call("test", "again"))
        session = self.session([self.edit, self.test, batch, ANSWER])
        commit = self.workspace._commit

        def write(parent, name, change):
            if name == "more.py":
                raise OSError("write outcome unavailable")
            return commit(parent, name, change)

        with patch.object(self.workspace, "_commit", side_effect=write), \
                patch.object(runner, "sandbox", return_value=(0, ONE_TEST)) as run:
            self.assertEqual(session.turn("fix", python_change=True), "Blocked")
        run.assert_called_once()
        self.assertEqual(session.requests, 3)
        self.assertIn("unknown", session.status())
        self.assertFalse(session.history)
        self.assertNotIn("edit-test", self.state.skills)

    def test_interrupted_final_assessment_does_not_publish_readiness(self):
        session = self.session([self.edit, self.test, ANSWER])
        with patch.object(runner, "sandbox", return_value=(0, ONE_TEST)), \
                patch.object(self.policy, "evidence", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            session.turn("fix", python_change=True)
        self.assertIn("Blocked", session.status())
        self.assertNotIn("CandidateReady", session.status())
        self.assertNotIn("edit-test", self.state.skills)

    def test_ordinary_non_python_edit_keeps_plain_answer_status(self):
        session = self.session([response(call("edit", path="more.txt", old="", new="ok")), ANSWER])
        self.assertEqual(session.turn("add prose"), "answered")
        self.assertNotIn("Python change", session.status())

    def test_one_shot_change_requires_evidence_for_exit_zero(self):
        argv = ["openrattle", "--workspace", str(self.root), "--python-change", "fix"]
        with patch.dict(os.environ, {"XDG_STATE_HOME": str(self.folder / "state")}, clear=True), \
                patch("sys.argv", argv), patch("openrattle_cli.terminal.Provider") as provider, \
                patch("openrattle_cli.terminal.confirm", return_value=True), redirect_stdout(io.StringIO()) as output:
            provider.return_value.side_effect = [ANSWER, self.edit, self.test, ANSWER]
            self.assertEqual(main(), 1)
            self.assertIn("VerificationIncomplete", output.getvalue())
            with patch.object(runner, "sandbox", return_value=(0, ONE_TEST)):
                self.assertEqual(main(), 0)
            self.assertIn("CandidateReady", output.getvalue())
            self.assertIn("2/24 tools", output.getvalue())

    @unittest.skipUnless(os.environ.get("OPENRATTLE_TEST_BWRAP"), "set a trusted OPENRATTLE_TEST_BWRAP")
    def test_real_discovery_then_undo_and_next_request(self):
        session = self.session([self.edit, self.test, ANSWER, ANSWER])
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])):
            self.assertEqual(session.turn("fix", python_change=True), "CandidateReady")
            self.assertIn("edit-test", Project(self.folder).skills)
            command(session, "/undo")
            self.assertNotIn("CandidateReady", session.status())
            self.assertEqual(session.turn("fix again", python_change=True), "VerificationIncomplete")


@unittest.skipUnless(GATE.is_file(), "build //:gate for reviewed test execution")
class TestRunner(Fixture):
    def setUp(self):
        super().setUp()
        self.workspace = Workspace(self.root, Policy(self.state, self.log.append), self.log.append, lambda _: True)
        self.test_file = self.root / "test_fixture.py"
        self.test_file.write_text("import unittest\n")

    def test_no_unsandboxed_fallback_and_no_stale_test_approval(self):
        with patch.object(runner, "BWRAP", self.root / "missing"), patch.object(runner, "sandbox") as spawn:
            with self.assertRaisesRegex(Refused, "unavailable"):
                runner.run_tests(self.workspace)
            spawn.assert_not_called()

        def change(_):
            self.test_file.write_text("# changed\n")
            return True

        with patch.object(runner, "BWRAP", Path("/usr/bin/true")), patch.object(runner, "sandbox") as spawn:
            self.workspace.confirm = lambda _: False
            with self.assertRaisesRegex(Refused, "declined"):
                runner.run_tests(self.workspace)
            self.workspace.confirm = change
            with self.assertRaisesRegex(Refused, "changed"):
                runner.run_tests(self.workspace)
            spawn.assert_not_called()

    @unittest.skipUnless(os.environ.get("OPENRATTLE_TEST_BWRAP"), "set a trusted OPENRATTLE_TEST_BWRAP")
    def test_actual_isolation_and_limits(self):
        self.test_file.write_text('''import os, unittest
from pathlib import Path
class Example(unittest.TestCase):
    def test_scope(self):
        self.assertNotIn("OPENRATTLE_KEY", os.environ)
        self.assertFalse(Path("source.txt").exists())
        self.assertFalse(Path("/home").exists())
        with self.assertRaises(OSError):
            Path("test_fixture.py").write_text("text")
''')
        with patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"])), \
                patch.dict(os.environ, OPENRATTLE_KEY="fixture"):
            receipt, result = runner.run_tests(self.workspace)
            self.assertEqual((receipt.code, receipt.tests), (0, 1))
            self.assertEqual(receipt.snapshot, runner.snapshot_id(runner.sources(self.workspace)))
            self.assertIn("exit 0", result)
            self.assertIn("Ran 1 test", result)
            self.test_file.write_text('print("x" * 20000)\n')
            with self.assertRaisesRegex(Refused, "output"):
                runner.run_tests(self.workspace)
            self.test_file.write_text("import time\ntime.sleep(5)\n")
            with patch.object(runner, "SECONDS", 0.3), self.assertRaisesRegex(Refused, "time limit"):
                runner.run_tests(self.workspace)


@unittest.skipUnless(GATE.is_file(), "build //:gate for model accounting")
class InferenceTests(Fixture):
    def setUp(self):
        super().setUp()
        policy = Policy(self.state, self.log.append)
        self.workspace = Workspace(self.root, policy, policy.tell, lambda _: True)
        self.counts = {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7,
                       "prompt_tokens_details": {"cached_tokens": 3}, "completion_tokens_details": {"reasoning_tokens": 1}}

    def end(self):
        return self.workspace.journal.requests[-1]["end"]

    def test_token_phases_count_batches_once_and_separate_the_actual_answer(self):
        batch = response(call(path="source.txt"), call("edit", "other", path="app.py", old="", new="x = 1"))
        script = [batch, response(call("test")), READ, ANSWER]
        session = self.session([reply | {"usage": self.counts} for reply in script])
        with patch.object(runner, "BWRAP", Path("/usr/bin/true")), patch.object(runner, "sandbox", return_value=(0, ONE_TEST)), \
                patch("openrattle_cli.session.time.perf_counter", side_effect=[1, 2, 10, 12, 13, 16, 20, 24]):
            self.assertEqual(session.turn("fix", python_change=True), "CandidateReady")
        self.assertEqual((session.attempts, session.requests, session.provider_seconds), (4, 4, 10))
        end = self.end()
        self.assertEqual((end["tokens"], end["output"]), (28, 8))
        usage = end["inference"]
        self.assertEqual((usage["stop"], usage["requests"]), ("answered", 4))
        self.assertEqual([(r["phase"], r["outcome"], r["requests"], r["provider_us"]) for r in usage["phases"]], [
            ("initial", "tools", 1, 1000000), ("after_edit", "tools", 1, 2000000),
            ("after_test", "tools", 1, 3000000), ("after_test", "answer", 1, 4000000)])
        for row in usage["phases"]:
            self.assertEqual(row["counts"], {"input_tokens": 5, "cached_tokens": 3, "output_tokens": 2,
                                             "reasoning_tokens": 1, "total_tokens": 7})
        self.assertIn("after test · answer", session.status())
        self.assertIn("8 output · 0.8 tok/s", session.status())

    def test_token_partial_phase_preserves_only_observed_counts_and_complete_details(self):
        first = READ | {"usage": self.counts}
        session = self.session([first, READ, READ | {"usage": {"total_tokens": 12}}, ANSWER | {"usage": self.counts}])
        self.assertEqual(session.turn("inspect"), "answered")
        end = self.end()
        self.assertEqual((end["tokens"], end["output"]), (None, None))
        tools, answer = end["inference"]["phases"]
        self.assertEqual((tools["requests"], tools["missing"], tools["counts"]), (3, 1, {"total_tokens": 19}))
        self.assertEqual((answer["phase"], answer["outcome"], answer["counts"]["total_tokens"]), ("initial", "answer", 7))
        self.assertIn("19 observed", session.status())
        self.assertIn("1 missing", session.status())
        self.assertNotIn("tok/s", session.status())

    def test_token_errors_and_interruptions_charge_invocations_and_time(self):
        for failure, outcome in [(ValueError("connection failed"), "model_error"), (KeyboardInterrupt(), "interrupted")]:
            api = Mock(side_effect=[READ | {"usage": self.counts}, failure])
            session = Session(self.workspace, api, None)
            with self.subTest(outcome=outcome), patch("openrattle_cli.session.time.perf_counter", side_effect=[1, 3, 6, 9]):
                if outcome == "interrupted":
                    with self.assertRaises(KeyboardInterrupt):
                        session.turn("read")
                else:
                    self.assertEqual(session.turn("read"), outcome)
                self.assertEqual((session.provider_seconds, session.requests, api.call_count), (5, 2, 2))
                end = self.end()
                self.assertEqual((end["tokens"], end["output"], end["outcome"]), (None, None, outcome))
                rows = end["inference"]["phases"]
                self.assertEqual([(r["outcome"], r["missing"], r["provider_us"]) for r in rows],
                                 [("tools", 0, 2000000), (outcome, 1, 3000000)])
                self.assertEqual(rows[0]["counts"]["total_tokens"], 7)
                self.assertEqual(rows[1]["counts"], {})
                self.assertNotIn("tok/s", session.status())

    def test_token_usage_survives_rejected_replies_without_dispatch(self):
        chat = {"choices": [READ["choices"][0] | {"finish_reason": "length"}], "usage": self.counts}
        messages = {"type": "message", "role": "assistant", "stop_reason": "max_tokens", "content": [],
                    "usage": {"input_tokens": 5, "cache_creation_input_tokens": 4, "cache_read_input_tokens": 3,
                              "output_tokens": 2}}
        for path, raw, total in [("/v1", chat, 7), ("/v1/responses", {"status": "incomplete", "usage": self.counts}, 7),
                                 ("/v1/messages", messages, 14), ("/v1/messages", messages | {"usage": {}}, None)]:
            with self.subTest(path=path, total=total), patch("openrattle_cli.provider.post", return_value=raw):
                session = Session(self.workspace, Provider("http://localhost" + path, "fixture", None), 12)
                self.assertEqual(session.turn("inspect"), "model_error")
                self.assertEqual((session.attempts, session.requests), (0, 1))
                end = self.end()
                self.assertEqual(end["tokens"], total)
                row, = end["inference"]["phases"]
                self.assertEqual((row["outcome"], row["counts"].get("total_tokens")), ("model_error", total))
                if total == 14:
                    self.assertEqual((row["counts"]["input_tokens"], row["counts"]["cache_creation_tokens"]), (12, 4))

    def test_token_stop_distinguishes_pauses_budget_and_local_interruption(self):
        for reply, budget, stop in [(READ, None, "read_stall"), (response(call("unknown")), None, "no_progress"),
                                    (READ, 2, "budget")]:
            session = self.session([reply | {"usage": self.counts}] * 4, budget)
            self.assertEqual(session.turn("inspect"), "budget" if budget else "paused")
            self.assertEqual(self.end()["inference"]["stop"], stop)
            self.assertIn(stop.replace("_", " "), session.status())
        session = self.session([READ | {"usage": self.counts}])
        with patch.object(session, "tell", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            session.turn("local interruption")
        end = self.end()
        row, = end["inference"]["phases"]
        self.assertEqual((end["inference"]["stop"], row["outcome"], row["counts"]["total_tokens"]), ("interrupted", "tools", 7))
        self.assertIsNone(end["tokens"])
        self.assertNotIn("tok/s", session.status())

    def test_token_timeout_preserves_the_provider_and_benchmark_error_paths(self):
        error = ValueError("model connection failed")
        error.__cause__ = TimeoutError()
        for failure, outcome in [(error, "model_error"), (TimeoutError(), "interrupted")]:
            session = Session(self.workspace, Mock(side_effect=[READ | {"usage": self.counts}, failure]), 4)
            with self.subTest(outcome=outcome):
                if outcome == "model_error":
                    self.assertEqual(session.turn("slow"), outcome)
                else:
                    with self.assertRaises(TimeoutError):
                        session.turn("slow")
                end = self.end()
                self.assertEqual((end["outcome"], end["inference"]["stop"]), (outcome, "timeout"))
                self.assertEqual(end["inference"]["phases"][-1]["outcome"], "timeout")
                self.assertIn("timeout", session.status())
                self.assertIsNone(end["tokens"])
                self.assertIsNone(end["output"])
                self.assertNotIn("tok/s", session.status())
                reopened = Workspace(self.root, self.workspace.policy, self.log.append, Mock())
                self.assertIn("timeout", reopened.journal.summary())

    def test_token_messages_cache_creation_and_reads_must_fit_in_inclusive_input(self):
        counts = {"input_tokens": 1, "output_tokens": 2, "cache_creation_input_tokens": 3,
                  "input_tokens_details": {"cached_tokens": 2}}
        reply = {"type": "message", "role": "assistant", "stop_reason": "end_turn",
                 "content": [{"type": "text", "text": "done"}]}
        api = Provider("http://localhost/v1/messages", "fixture", None)
        for raw, total in [(counts, None), (counts | {"cache_read_input_tokens": 2}, 8)]:
            with patch("openrattle_cli.provider.post", return_value=reply | {"usage": raw}):
                self.assertEqual(Session(self.workspace, api, 1).turn("inspect"), "answered")
            self.assertEqual(self.end()["tokens"], total)
            self.workspace.journal.check()
