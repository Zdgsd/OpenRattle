"""Drive the full-screen front end with terminal keys, real commands and a local model fixture."""
import curses
import json
import os
import select
import signal
import subprocess
import tempfile
import termios
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from openrattle_cli import parallel, runner, terminal
from openrattle_cli.policy import GATE, ROOT
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.tui import Screen, wrap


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
        if key is KeyboardInterrupt:
            raise KeyboardInterrupt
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

    def test_width_and_untrusted_output(self):
        self.assertEqual(list(wrap('a界b\n\n0123', 3)), ['a界', 'b', '', '012', '3'])
        ui = self.screen(['\x04'])
        ui.tell('Model · /undo\n\x1b[2J\r\u202e')
        with self.assertRaises(EOFError):
            ui.read()
        self.assertIn(r'\x1b[2J\r\u202e', self.window.frames[-1])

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

    def test_complete_staged_review_commands(self):
        ui = self.screen('/rev\t\n/roll\t\n/retr\t\n')
        self.assertEqual(ui.read(), '/review-python')
        self.assertEqual(ui.read(), '/rollback-candidate')
        self.assertEqual(ui.read(), '/retry-repair')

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

    def test_restore_requires_displaying_the_current_partial_diff_through_its_last_page(self):
        ui = self.screen([*'yes\n', *([curses.KEY_NPAGE] * 4), *'yes\n'])
        ui.tell('Model · earlier proposal')
        ui.tell('Replace this private candidate:\n' + '-old\n' * 18 + 'With this earlier partial fix (still failing):\n+restored')
        question = 'Restore this partial fix privately for a new repair request?'
        self.assertFalse(ui.confirm(question))
        self.assertIn('Replace this private candidate:', self.window.frames[-1])
        self.assertNotIn('earlier proposal', self.window.frames[-1])
        self.assertTrue(ui.confirm(question))
        self.assertIn('+restored', self.window.frames[-1])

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
    def test_parallel_approvals_and_interruptions_match_across_workspace_clients(self):
        for mode in ('ask', 'python-change', 'stage-python'):
            for client in ('tui', 'plain', 'once', 'pipe'):
                for answer in ('yes', 'no', ' yes ', 'deny test', 'interrupt') if client != 'pipe' else ('yes',):
                    with self.subTest(mode=mode, client=client, answer=answer):
                        self.review_case(mode, client, answer)

    def review_case(self, mode, client, answer):
        path = self.root / 'app.py'
        path.write_text('value = 0\n')
        (self.root / 'lib.py').write_text('other = 2\n')
        pair = [function_call(p, 'read', json.dumps({'path': p})) for p in ('app.py', 'lib.py')]
        edit = function_call('e', 'edit', '{"path":"app.py","old":"0","new":"1"}')
        replies = [envelope('', pair), envelope('', [edit]), envelope('', [function_call('t', 'test', '{}')]),
                   envelope('done', [])]
        args = ['openrattle', '--workspace', str(self.root), '--parallel-reads', '--budget', '5']
        task = 'fix' if mode == 'ask' else f'/{mode} fix'
        interactive = client in ('tui', 'plain')
        args += ['--' + client] if interactive else ['--' + mode, 'fix']
        approved = client != 'pipe' and answer in ('yes', 'deny test')
        tested = approved and answer == 'yes'
        interrupted = answer == 'interrupt'
        answers = ['yes', 'no' if answer == 'deny test' else 'yes'] if approved else [answer]
        keys = [KeyboardInterrupt] if interrupted else list('\n'.join(answers) + '\n')
        win = Window([*task, '\n', *keys, *'/quit\n'])
        lines = [KeyboardInterrupt] if interrupted else answers
        lines = [task, *lines, '/quit'] if interactive else lines
        report = '.\n' + '-' * 70 + '\nRan 1 test in 0.001s\n\nOK\n'
        with tempfile.TemporaryDirectory() as state, patch.dict(os.environ, XDG_STATE_HOME=state, TERM='xterm'), \
                patch('sys.stdin.isatty', return_value=client != 'pipe'), patch('sys.stdout.isatty', return_value=True), \
                patch('curses.wrapper', side_effect=lambda fn: fn(win)), patch('sys.stdout.write'), \
                patch('sys.argv', args), patch('builtins.input', side_effect=lines) as stdin, \
                patch.object(terminal.Provider, '__call__', side_effect=replies) as ask, \
                patch.object(parallel, 'ordered', wraps=parallel.ordered) as groups, \
                patch.object(runner, 'BWRAP', Path('/usr/bin/true')), patch.object(runner, 'sandbox', return_value=(0, report)) as run:
            status = terminal.main()
            data = json.loads(next(Path(state).rglob('journal.json')).read_bytes())['requests'][-1]
            self.assertEqual(path.read_text(), 'value = 1\n' if approved and mode != 'stage-python' else 'value = 0\n')
            self.assertEqual(any(Path(state).rglob('candidate.json')), approved and mode == 'stage-python')
            self.assertEqual(run.call_count, int(tested))
            self.assertEqual(groups.call_count, 1)
            self.assertEqual(ask.call_count, 2 + approved + tested)
            if client in ('pipe', 'tui'):
                stdin.assert_not_called()
            end = 'answered' if tested else 'interrupted' if interrupted else 'declined'
            self.assertEqual(data['end']['outcome'], end)
            events = [call['events'][-1] for call in data['calls']]
            expected = ['completed', 'completed' if tested else 'declined'] if approved else ['cancelled' if interrupted else 'declined']
            self.assertEqual(events, ['read-only', 'read-only', *expected])
            self.assertEqual(status, 0 if interactive or tested else 130 if interrupted else 1)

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
