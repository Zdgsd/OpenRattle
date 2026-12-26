"""Drive the full-screen front end with terminal keys, real commands and a local model fixture."""
import curses
import os
import select
import signal
import subprocess
import tempfile
import termios
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from openrattle_cli import terminal
from openrattle_cli.policy import GATE, ROOT
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.session import Session
from openrattle_cli.state import Project
from openrattle_cli.tui import Screen, wrap
from openrattle_cli.workspace import Workspace


class Window:
    def __init__(self, keys, height=24, width=96):
        self.keys = iter(keys)
        self.height, self.width = height, width
        self.frames = []

    def getmaxyx(self):
        return self.height, self.width

    def erase(self):
        self.rows = [[] for _ in range(self.height)]

    def addstr(self, y, x, text, attr=0):
        assert 0 <= y < self.height and 0 <= x < self.width
        assert '\n' not in text and '\x1b' not in text
        self.rows[y].append(text)

    def move(self, y, x):
        assert 0 <= y < self.height and 0 <= x < self.width

    def refresh(self):
        self.frames.append('\n'.join(''.join(row) for row in self.rows))

    def get_wch(self):
        key = next(self.keys)
        if key is None:
            raise curses.error('timeout')
        if key == curses.KEY_RESIZE:
            self.width, self.height = 64, 16
        return key

    def timeout(self, value):
        self.wait = value


class TerminalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.root = self.folder / 'work'
        self.root.mkdir()
        colors = patch('curses.has_colors', return_value=False)
        colors.start()
        self.addCleanup(colors.stop)
        flush = patch('curses.flushinp')
        self.flushinp = flush.start()
        self.addCleanup(flush.stop)

    def screen(self, keys, **size):
        self.window = Window(keys, **size)
        return Screen(self.window, self.root, 'fixture', 12)

    def attach(self, ui):
        policy = Mock(state=Project(self.folder), verify=None)
        provider = terminal.Provider('https://example.org', 'fixture', 'example')
        ui.session = Session(Workspace(self.root, policy, ui.tell, ui.confirm), provider, 12, view=ui)
        return ui.session

    def test_filename_completion_respects_workspace_and_does_not_read_a_file(self):
        folder = self.root / 'pkg'
        folder.mkdir()
        (folder / 'file.py').write_text('not read')
        (folder / '.env').write_text('hidden')
        ui = self.screen('explain @pk\tfi\t\n')
        session = self.attach(ui)
        self.assertEqual(ui.read(), 'explain @pkg/file.py')
        self.assertFalse(session.workspace.seen)
        self.assertNotIn('.env', '\n'.join(self.window.frames))

    def test_models_tasks_themes_sidebar_and_folded_detail_keep_their_bounds(self):
        ui = self.screen([*'draft', '\t', curses.KEY_DOWN, '\n', '\x02', '\x14', '\x19', '\n'], width=120, height=36)
        session = self.attach(ui)
        with patch.dict(os.environ, OPENRATTLE_MODELS='fixture,second'):
            self.assertEqual(ui.read(), 'draft')
        self.assertEqual(session.provider.model, 'second')
        self.assertFalse(ui.sidebar)
        self.assertTrue(ui.details)
        ui.tool('Read · file.py', '\x1b[2J' + 'a' * 4000)
        self.assertIn('preview truncated', self.window.frames[-1])
        self.assertNotIn('\x1b', self.window.frames[-1])
        terminal.command(session, '/sidebar', ui)
        terminal.command(session, '/todo Write test', ui)
        terminal.command(session, '/done 1', ui)
        self.assertIn('Tasks  1/1', self.window.frames[-1])
        self.assertFalse(session.state.path.exists())

    def test_new_connection_never_inherits_credentials_or_drafts_as_chat(self):
        ui = self.screen(['\t', *'another endpoint\nhttp://127.0.0.1:9999\nother\n', *'question\n'])
        session = self.attach(ui)
        session.history.append({'role': 'user', 'content': 'previous'})
        self.assertEqual(ui.read(), 'question')
        self.assertEqual(session.provider.endpoint.port, 9999)
        self.assertIsNone(session.provider.authorization)
        self.assertFalse(session.history)
        self.assertEqual(list(ui.history), ['question'])

    def test_chat_switch_restores_dialog_but_never_read_authority_or_tool_contents(self):
        ui = self.screen(['\n'])
        session = self.attach(ui)
        (self.root / 'a.py').write_text('older version')
        session.workspace.read('a.py')
        session.history = [{'role': 'user', 'content': 'first task'},
                           {'role': 'assistant', 'content': '', 'tool_calls': [{}]},
                           {'role': 'tool', 'content': 'older version'}, {'role': 'assistant', 'content': 'summary'}]
        ui.tell('You · first task')
        terminal.command(session, '/new', ui)
        self.assertFalse(session.history or session.workspace.seen)
        terminal.command(session, '/sessions', ui)
        self.assertEqual([x['content'] for x in session.history], ['first task', 'summary'])
        self.assertFalse(session.workspace.seen or session.state.path.exists())
        terminal.command(session, '/clear', ui)
        self.assertFalse(ui.chats)

    def test_interrupt_discards_late_model_calls_before_the_gate(self):
        ui = self.screen(['\x1b', None])
        session = self.attach(ui)
        release = threading.Event()

        def delayed(messages):
            release.wait(timeout=3)
            return envelope('', [function_call('late', 'edit', '{"path":"late","old":"","new":"x"}')])

        provider = Mock(side_effect=delayed, host='fixture', stream=False)
        try:
            with patch.object(session, 'provider', provider), self.assertRaises(KeyboardInterrupt):
                session.turn('wait')
        finally:
            release.set()
        self.assertIsNotNone(ui.pending)
        if ui.pending:
            ui.pending.result(timeout=3)
        session.policy.batch.assert_not_called()
        self.assertFalse((self.root / 'late').exists())
        self.assertIn('tokens unknown', session.status())
        self.assertTrue(any('Thinking' in f for f in self.window.frames))

    def test_short_review_near_diff_instead_of_below_a_blank_page(self):
        ui = self.screen('\n', height=48, width=144)
        ui.tell('Edit note\n-one\n+two')
        self.assertFalse(ui.confirm('Apply this exact change?'))
        frame = self.window.frames[-1].splitlines()
        gap = next(i for i, s in enumerate(frame) if 'Apply this' in s) - next(i for i, s in enumerate(frame) if '+two' in s)
        self.assertLessEqual(gap, 5)

    def test_width_and_untrusted_output(self):
        self.assertEqual(list(wrap('a界b\n\n0123', 3)), ['a界', 'b', '', '012', '3'])
        ui = self.screen(['\x04'])
        ui.tell('Model · /undo\n\x1b[2J\r\u202e')
        with self.assertRaises(EOFError):
            ui.read()
        self.assertIn(r'\x1b[2J\r\u202e', self.window.frames[-1])

    def test_palette_search_keyboard_selection_and_draft_restore(self):
        ui = self.screen([*'draft', '\x10', *'undo', '\x1b', None, '\n', '\x10', *'usage', '\n',
                          *'/cha', '\n', *'/rem', '\t', *' my note', '\n'])
        self.assertEqual(ui.read(), 'draft')
        self.assertTrue(any('Commands' in f and '/undo' in f for f in self.window.frames))
        self.assertEqual(ui.read(), '/status')
        self.assertEqual(ui.read(), '/changes')
        self.assertEqual(ui.read(), '/remember my note')

    def test_wide_sidebar_compact_layout_markdown_and_literal_review(self):
        ui = self.screen([*'yes\n'], height=32, width=126)
        ui.tell('Model · ## Summary\n- **Read** `app.py`\n```python\nreturn 42\n```')
        frame = self.window.frames[-1]
        for text in ('Workspace', 'Tools', 'Summary', 'Read', 'app.py', 'return 42'):
            self.assertIn(text, frame)
        for text in ('**Read**', '```', '## Summary'):
            self.assertNotIn(text, frame)
        self.window.width = 70
        ui.draw()
        self.assertNotIn('Workspace', self.window.frames[-1])
        self.window.width = 126
        ui.tell('Edit note.md\n-**Read**\n+`literal`')
        self.assertTrue(ui.confirm('Apply this exact change?'))
        frame = self.window.frames[-1]
        self.assertIn('-**Read**', frame)
        self.assertIn('+`literal`', frame)
        self.assertNotIn('Summary', frame)
        self.assertNotIn('Workspace', frame)

    def test_review_does_not_accept_palette_or_shortcuts_or_skip_long_content(self):
        ui = self.screen([*'yes\n', '\x10', '\t', '\x02', '\x14', '\n'], width=52, height=12)
        ui.tell('Edit file\n' + '+line\n' * 50)
        self.assertFalse(ui.confirm('Apply this exact change?'))
        self.assertFalse(ui.confirm('Apply this exact change?'))
        self.assertFalse(any('Commands' in f for f in self.window.frames))

    @unittest.skipUnless(GATE.is_file(), 'build //:gate for native sessions')
    def test_offline_tour_is_interactive_and_leaves_home_untouched(self):
        win = Window('show me\nyes\n/changes\n/undo\nyes\n/quit\n', height=32, width=124)
        with patch.dict(os.environ, HOME=str(self.folder), TERM='xterm'), patch('sys.stdin.isatty', return_value=True), \
                patch('sys.stdout.isatty', return_value=True), patch('curses.wrapper', side_effect=lambda fn: fn(win)), \
                patch('sys.stdout.write'), patch('openrattle_cli.terminal.Provider') as api, \
                patch('sys.argv', ['openrattle', '--tour']):
            self.assertEqual(terminal.main(), 0)
        api.assert_not_called()
        frames = '\n'.join(win.frames)
        for text in ('Offline tour', 'Apply this exact change?', 'Applied: banner.txt', '+Welcome', '+Hello'):
            self.assertIn(text, frames)
        self.assertEqual(list(self.folder.iterdir()), [self.root])

    def test_composer_completion_editing_history_and_resize(self):
        ui = self.screen([*'/cha', '\t', '\n', *'fixx', curses.KEY_LEFT, curses.KEY_DC,
                          '\x0f', *'this', '\n', curses.KEY_UP, curses.KEY_RESIZE, '\n',
                          *'draft', curses.KEY_UP, curses.KEY_DOWN, '\n'])
        self.assertEqual(ui.read(), '/changes')
        self.assertEqual(ui.read(), 'fix\nthis')
        self.assertEqual(ui.read(), 'fix\nthis')
        self.assertEqual(ui.read(), 'draft')
        self.assertIn('OpenRattle', self.window.frames[0])
        self.assertIn('fixture', self.window.frames[0])

    def test_approval_is_fresh_exact_and_separate_from_history(self):
        ui = self.screen([*'yes\n', curses.KEY_UP, '\n', *'YES\n', 'y', '\x1b', None, *'yes\n', '\x04'])
        self.assertEqual(ui.read(), 'yes')
        ui.tell('Edit code.py\n--- before\n+++ after\n-old\n+new')
        for expected in (False, False, False, True, False):
            self.assertEqual(ui.confirm('Apply this exact change?'), expected)
        self.assertEqual(self.flushinp.call_count, 5)
        self.assertIn('+new', self.window.frames[-1])
        self.assertIn('Apply this exact change?', self.window.frames[-1])

    def test_multiline_paste_is_one_draft_and_never_answers_a_review(self):
        def paste(text):
            return '\x1b[200~' + text + '\x1b[201~'

        ui = self.screen('fix ' + paste('this\r/quit\nend') + '\n' + paste('yes\r') + '/status\n')
        self.assertEqual(ui.read(), 'fix this\n/quit\nend')
        ui.tell('Edit example\n-old\n+new')
        self.assertFalse(ui.confirm('Apply this exact change?'))
        self.assertEqual(ui.read(), '/status')
        self.assertEqual(self.window.wait, -1)

    def test_small_screen_suspends_input_and_long_review_is_pageable(self):
        ui = self.screen([*'yes\n', curses.KEY_RESIZE, curses.KEY_NPAGE, curses.KEY_NPAGE,
                          curses.KEY_NPAGE, *'yes\n'], width=25, height=6)
        ui.tell('Edit code.py\n' + '\n'.join(f'+line {n}' for n in range(18)))
        self.assertTrue(ui.confirm('Apply this exact change?'))
        self.assertIn('Resize', self.window.frames[0])
        self.assertTrue(any('+line 0\n' in f for f in self.window.frames))
        self.assertIn('+line 17', self.window.frames[-1])

    def test_pipes_never_enter_full_screen_or_approve(self):
        env = {'TERM': 'xterm', 'PATH': '/usr/bin:/bin', 'XDG_STATE_HOME': str(self.folder / 'state')}
        result = subprocess.run([ROOT / 'openrattle', '--tui'], cwd=self.root, env=env,
                                capture_output=True, input='yes\n', text=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('interactive terminal', result.stderr)
        self.assertNotIn('\x1b', result.stdout)

    @unittest.skipUnless(GATE.is_file(), 'build //:gate for native sessions')
    def test_real_terminal_survives_interrupt_and_restores_keyboard(self):
        master, slave = os.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        original = termios.tcgetattr(slave)
        env = {'TERM': 'xterm-256color', 'LANG': 'C.UTF-8', 'PATH': '/usr/bin:/bin',
               'XDG_STATE_HOME': str(self.folder / 'state')}

        def read_until(marker):
            data = bytearray()
            deadline = time.monotonic() + 5
            while marker not in data:
                ready, _, _ = select.select([master], [], [], max(0, deadline - time.monotonic()))
                self.assertTrue(ready, f'Missing terminal event {marker!r}')
                data.extend(os.read(master, 8192))

        with subprocess.Popen([ROOT / 'openrattle', '--tui'], cwd=self.root, env=env,
                              stdin=slave, stdout=slave, stderr=slave) as process:
            try:
                read_until(b'Ask about this project')
                process.send_signal(signal.SIGINT)
                read_until(b'Interrupted.')
                os.write(master, b'/quit\r')
                self.assertEqual(process.wait(timeout=5), 0)
                self.assertEqual(termios.tcgetattr(slave), original)
            finally:
                if process.poll() is None:
                    process.kill()

    @unittest.skipUnless(GATE.is_file(), 'build //:gate for native sessions')
    def test_auto_tui_runs_real_review_and_commands_once_and_plain_remains_available(self):
        path = self.root / 'greeting.txt'
        path.write_text('old')
        win = Window('update\nyes\n/changes\n/undo\nyes\n/status\n/clear\n/quit\n')
        replies = [envelope('', [function_call('1', 'read', '{"path":"greeting.txt"}')]),
                   envelope('', [function_call('2', 'edit', '{"path":"greeting.txt","old":"old","new":"new"}')]),
                   envelope('/remember model output', [])]
        args = ['openrattle', '--workspace', str(self.root)]
        with patch.dict(os.environ, XDG_STATE_HOME=str(self.folder / 'state'), TERM='xterm'), \
                patch('sys.stdin.isatty', return_value=True), patch('sys.stdout.isatty', return_value=True), \
                patch('curses.wrapper', side_effect=lambda fn, *a: fn(win, *a)) as start, \
                patch('sys.stdout.write'), \
                patch('openrattle_cli.terminal.Provider.__call__', side_effect=replies) as ask, \
                patch('sys.argv', args), patch('builtins.print') as output:
            self.assertEqual(terminal.main(), 0)
            output.assert_not_called()
            self.assertEqual(ask.call_count, 3)
            self.assertEqual(path.read_text(), 'old')
            frames = '\n'.join(win.frames)
            for text in ('Read · greeting.txt', 'Applied: greeting.txt', '3 model requests',
                         'Apply this exact change?', '+new', '+old', 'Model · /remember model output'):
                self.assertIn(text, frames)
            self.assertNotIn('Saved. This note', frames)
            self.assertNotIn('1 edits', frames)
            self.assertNotIn('model output', win.frames[-1])
            with patch('sys.argv', [*args, '--plain']), patch('builtins.input', return_value='/quit'):
                self.assertEqual(terminal.main(), 0)
            start.assert_called_once()
            output.assert_called()
