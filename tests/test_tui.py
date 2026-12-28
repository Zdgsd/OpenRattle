"""Drive the full-screen front end with terminal keys, real commands and a local model fixture."""
import curses
import json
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

from openrattle_cli import parallel, runner, terminal
from openrattle_cli.policy import GATE, ROOT
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.session import Session
from openrattle_cli.state import Project
from openrattle_cli.tui import Screen, wrap
from openrattle_cli.workspace import Change, File, Refused, Workspace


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
        env = patch.dict(os.environ, XDG_CONFIG_HOME=str(self.folder / 'config'), OPENRATTLE_THEME='')
        env.start()
        self.addCleanup(env.stop)
        self.config = self.folder / 'config/openrattle/cli.json'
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

    def test_wing_and_agent_description_share_the_welcome_screen(self):
        for cols, rows in ((80, 24), (110, 28), (140, 42)):
            with self.subTest(size=(cols, rows)):
                ui = self.screen([], width=cols, height=rows)
                self.attach(ui)
                ui.set_option('tabs', 'on')
                with patch.object(self.window, 'addstr', wraps=self.window.addstr) as put:
                    ui.draw()
                cells = [call.args[:3] for call in put.call_args_list]
                art = [(y, x, s) for y, x, s in cells if any('⠁' <= ch <= '⣿' for ch in s)]
                self.assertEqual(len(art), 16)
                self.assertIn('⡠⠴⠒⢲', art[0][2])
                self.assertIn('⠈⠁', art[-1][2])
                divider = [(y, x) for y, x, s in cells if s == '│']
                self.assertEqual(len(divider), len(art))
                self.assertEqual(divider, [(y, divider[0][1]) for y, _, _ in art])
                self.assertTrue(all(x + len(s) < divider[0][1] for _, x, s in art))
                self.assertTrue(any(art[0][0] <= y <= art[-1][0] and x > divider[0][1] and 'coding agent' in s
                                    for y, x, s in cells))
                self.assertGreater(art[0][0], 1)  # Leave room for the header and tabs.
                self.assertGreater(next(y for y, _, s in cells if 'Ask about' in s), art[-1][0])
                for text in ('disposable project', 'model', 'Local checks passed', 'New session'):
                    self.assertIn(text, self.window.frames[-1])

    def test_wing_leaves_the_prompt_in_place_as_completions_change(self):
        ui = self.screen([], width=80, height=24)
        self.attach(ui)
        ui.draw()
        welcome = self.window.frames[-1]
        self.assertIn('█▀', welcome)
        self.assertIn('Ctrl-X N', welcome)
        prompt = next(i for i, row in enumerate(welcome.splitlines()) if 'Ask about' in row)
        for text, options in [('/', ('/settings', '/diff', '/models', '/tasks', '/about')), ('/di', ('/diff',))]:
            ui.draw(text, len(text), choices=options)
            self.assertIn('›' + text, self.window.frames[-1].splitlines()[prompt])
        ui.set_option('hints', False)
        ui.draw()
        self.assertNotIn('Ctrl-X N', self.window.frames[-1])
        self.assertIn('disposable project', self.window.frames[-1])

    def test_wing_adapts_to_small_windows_and_stays_out_of_review(self):
        ui = self.screen([], width=48, height=12)
        self.attach(ui)
        ui.tour = True
        for cols, rows in ((48, 12), (64, 16), (80, 24), (112, 32)):
            self.window.width, self.window.height = cols, rows
            ui.draw()
            frame = self.window.frames[-1]
            for text in ('│', 'coding agent', 'no network', 'Ask about this project'):
                self.assertIn(text, frame)
            ui.draw('/', 1, choices=('/settings', '/diff', '/models', '/tasks', '/about'))
            self.assertIn('/settings', self.window.frames[-1])
            ui.draw('one\ntwo\nthree\nfour', 18)
            self.assertIn('four', self.window.frames[-1])
        ui.tell('Edit file\n-one\n+two')
        ui.draw(review='Apply this exact change?')
        for frame in self.window.frames[-2:]:
            self.assertNotIn('⡠⠴⠒⢲', frame)
            self.assertNotIn('coding agent', frame)
        self.assertIn('Type yes to approve', self.window.frames[-1])

    def test_wing_at_project_chooser_does_not_claim_checks_ran(self):
        ui = self.screen(['\n'], width=96, height=26)
        self.assertEqual(ui.field('Open a project', 'Project path', 'Choose a disposable project without secrets.'), '')
        frame = self.window.frames[0]
        for text in ('⡠⠴⠒⢲', '│', 'coding agent', 'Project path', 'without secrets', 'F2 settings'):
            self.assertIn(text, frame)
        self.assertNotIn('Local checks passed', frame)

    def test_settings_from_palette_apply_live_save_only_preferences_and_restore_draft(self):
        ui = self.screen([*'keep draft', '\x10', *'settings\nmarkdown', curses.KEY_RIGHT, '\x1b', None, '\n'])
        session = self.attach(ui)
        ui.configure(self.root)
        ui.tell('Model · **literal**')
        self.assertEqual(ui.read(), 'keep draft')
        self.assertTrue(any('Appearance' in f and 'Theme' in f for f in self.window.frames))
        self.assertIn('**literal**', self.window.frames[-1])
        self.assertFalse(session.history)
        self.assertEqual(json.loads(self.config.read_text()), {'markdown': 'source'})
        self.assertEqual(self.config.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.config.parent.stat().st_mode & 0o777, 0o700)
        ui = self.screen([curses.KEY_F2, *'markdown', '\x12', '\x1b', None, '\x04'])
        self.attach(ui)
        ui.configure(self.root)
        ui.tell('Model · **literal**')
        self.assertIn('**literal**', self.window.frames[-1])
        with self.assertRaises(EOFError):
            ui.read()
        self.assertNotIn('**literal**', self.window.frames[-1])
        self.assertEqual(json.loads(self.config.read_text()), {})

    def test_bad_or_linked_config_never_overwritten_or_echoed(self):
        self.config.parent.mkdir(parents=True, mode=0o700)
        for text in ['{"permissions":"autoaccept"}', '{"sidebar":3}', '{"mouse":1}',
                     '{"mouse":true,"mouse":false}', 'private-fixture', '[' * 10000]:
            self.config.write_text(text)
            self.config.chmod(0o600)
            ui = self.screen([])
            ui.configure(self.root)
            ui.toggle('/details')
            ui.draw()
            self.assertTrue(ui.details)
            self.assertIn('Settings not saved', self.window.frames[-1])
            self.assertNotIn('private-fixture', self.window.frames[-1])
            self.assertEqual(self.config.read_text(), text)
        target = self.folder / 'outside'
        self.config.rename(target)
        self.config.symlink_to(target)
        ui = self.screen([])
        ui.configure(self.root)
        ui.toggle('/sidebar')
        self.assertTrue(self.config.is_symlink())
        self.assertEqual(target.read_text(), '[' * 10000)
        with patch.dict(os.environ, XDG_CONFIG_HOME=str(self.root)):
            ui.configure(self.root)
            ui.toggle('/sidebar')
            self.assertFalse((self.root / 'openrattle').exists())

    def test_preferences_merge_and_theme_preview_reverts_on_escape(self):
        ui = self.screen([*'nord', '\x1b', None, *'tokyo\n'])
        session = self.attach(ui)
        other = Screen(Window([]), self.root, 'other', 6)
        for view in (ui, other):
            view.configure(self.root)
        original = ui.theme
        terminal.command(session, '/theme', ui)
        self.assertEqual(ui.theme, original)
        self.assertFalse(self.config.exists())
        terminal.command(session, '/theme', ui)
        other.toggle('/details')
        self.assertEqual(json.loads(self.config.read_text()), {'theme': 'tokyonight', 'details': True})
        self.assertEqual(ui.theme, 'tokyonight')

    def test_settings_runtime_controls_respect_budget_transport_and_approval_boundary(self):
        ui = self.screen([*'mode', curses.KEY_RIGHT, '\x15', *'tool limit', curses.KEY_RIGHT,
                          curses.KEY_LEFT, '\x15', *'streaming\n', '\x1b', None,
                          *'streaming\n', '\x1b', None], width=48, height=12)
        session = self.attach(ui)
        ui.configure(self.root)
        terminal.command(session, '/settings', ui)
        self.assertTrue(session.plan)
        self.assertEqual(session.budget, 11)
        self.assertTrue(session.provider.stream)
        self.assertFalse(self.config.exists())
        session.provider = terminal.Provider('https://example.org/v1/responses', 'other', '')
        terminal.command(session, '/settings', ui)
        self.assertFalse(session.provider.stream)
        self.assertTrue(any('unavailable' in f for f in self.window.frames))

    def test_dashboard_reports_real_turns_checks_context_and_attribution_without_credentials(self):
        ui = self.screen([curses.KEY_F3, *'\t\t\t\t\t', '\x1b', None, '\x04'], width=112, height=32)
        session = self.attach(ui)
        session.provider = terminal.Provider('https://example.org/private/v1', 'fixture', 'never-display-me')
        with patch.object(terminal.Provider, '__call__', return_value=envelope('answer', [], {'total_tokens': 123})):
            session.turn('prompt')
        with self.assertRaises(EOFError):
            ui.read()
        frames = '\n'.join(self.window.frames)
        for text in ('Dashboard', 'Session', '123 tokens', 'Chat Completions', 'Context', 'Activity',
                     'Agent unproved', 'Read snapshots', 'Bubblewrap', 'Ctrl-X', 'OpenCode', 'MIT'):
            self.assertIn(text, frames)
        self.assertNotIn('never-display-me', frames)
        self.assertNotIn('/private/v1', frames)
        self.assertFalse(self.config.exists())

    def test_tab_shortcuts_rename_close_overflow_and_draft_isolation(self):
        ui = self.screen([*'draft one', '\x18', 'n', *'other', '\x18', '1', '\n',
                          '\x18', '2', '\n', *'yes\n'], width=56, height=16)
        session = self.attach(ui)
        session.history = [{'role': 'user', 'content': 'question'}, {'role': 'assistant', 'content': 'answer'}]
        terminal.command(session, '/rename First chat', ui)
        self.assertEqual(ui.read(), 'draft one')
        self.assertEqual(session.history[-1]['content'], 'answer')
        self.assertEqual(ui.read(), 'other')
        self.assertFalse(session.history)
        terminal.command(session, '/close', ui)
        self.assertEqual(session.history[-1]['content'], 'answer')
        for _ in range(6):
            terminal.command(session, '/new', ui)
        with self.assertRaises(Refused):
            terminal.command(session, '/new', ui)
        ui.draw()
        self.assertIn('‹', self.window.frames[-1])
        self.assertIn('7 ', self.window.frames[-1])
        self.assertTrue(any('First chat' in frame for frame in self.window.frames))
        self.assertFalse(self.config.exists())

    def test_diff_browser_switches_edits_and_layout_without_changing_work_or_approving(self):
        ui = self.screen(['u', '[', ']', 'p', curses.KEY_NPAGE, curses.KEY_RESIZE, 'n', 'q'], width=148, height=32)
        session = self.attach(ui)
        changes = [Change('a.py', None, File('created\n', 0o600)),
                   Change('a.py', File('before\n', 0o600), File('**literal**\x1b', 0o600))]
        session.workspace.undo_stack.extend(changes)
        with patch.object(session.workspace, 'load') as load, patch.object(session.workspace, 'confirm') as approve:
            terminal.command(session, '/diff', ui)
        for method in (load, approve):
            method.assert_not_called()
        frames = '\n'.join(self.window.frames)
        for text in ('Session edits', 'split', 'unified', '1/2', '2/2', '+created', '-before',
                     '+**literal**', 'No newline at end of file'):
            self.assertIn(text, frames)
        self.assertEqual(session.workspace.undo_stack, changes)
        self.assertFalse(session.history)

    def test_search_transcript_and_interactive_tasks_are_local(self):
        ui = self.screen(['\n', '\x1b', None, '\x06', *'needle\n', '\x04'], width=64, height=18)
        session = self.attach(ui)
        terminal.command(session, '/todo Add test', ui)
        terminal.command(session, '/tasks', ui)
        self.assertEqual(session.tasks, [(True, 'Add test')])
        ui.tell('Model · a needle in text')
        ui.tell('later\n' * 40)
        with self.assertRaises(EOFError):
            ui.read()
        self.assertIn('needle in text', self.window.frames[-1])
        self.assertFalse(session.history or session.state.path.exists())

    def test_dialogs_cannot_open_during_review(self):
        ui = self.screen([curses.KEY_F1, curses.KEY_F2, curses.KEY_F3, curses.KEY_F4,
                          '\x06', '\x18', 'n', '\n'])
        self.attach(ui)
        ui.tell('Edit test\n-a\n+b')
        self.assertFalse(ui.confirm('Apply this exact change?'))
        self.assertFalse(ui.chats)
        for frame in self.window.frames[1:]:
            self.assertIn('Approval required', frame)
            self.assertNotIn('Settings', frame)

    def test_alternate_terminal_sequences_navigate_instead_of_leaking_into_draft(self):
        ui = self.screen('bc\x1b[1~a\x1b[4~d\x1b[D-\n')
        with patch('curses.unget_wch'):
            self.assertEqual(ui.read(), 'abc-d')
        ui = self.screen([curses.KEY_F2, *'\x1b[4~\x1b[1~', '\x1b', None, *'ok\n'])
        self.attach(ui)
        self.assertEqual(ui.read(), 'ok')
        self.assertTrue(any('18/18' in row for row in self.window.frames))

    def test_menu_and_tab_clicks_do_not_supply_approval(self):
        ui = self.screen([curses.KEY_F2, *'markdown', curses.KEY_MOUSE, '\x1b', None,
                          '\x18', 'n', curses.KEY_MOUSE, *'question\n', curses.KEY_MOUSE, '\n'], width=96, height=28)
        self.attach(ui)
        click = curses.BUTTON1_CLICKED
        with patch('curses.getmouse', side_effect=[(0, 16, 4, 0, click), (0, 5, 1, 0, click), (0, 10, 12, 0, click)]):
            self.assertEqual(ui.read(), 'question')
            self.assertEqual(ui.active, 0)
            self.assertEqual(ui.pref.values['markdown'], 'source')
            ui.tell('Edit file\n-before\n+after')
            self.assertFalse(ui.confirm('Apply this exact change?'))

    def test_storage_fails_safely_preserving_draft_and_atomic_config(self):
        ui = self.screen([*'draft', '\x10', *'settings\nside', curses.KEY_RIGHT, '\x1b', None, '\n'])
        self.attach(ui)
        ui.configure(self.root)
        ui.set_option('details', True)
        previous = self.config.read_bytes()
        with patch('os.replace', side_effect=OSError):
            self.assertEqual(ui.read(), 'draft')
        self.assertIn('Settings not saved', self.window.frames[-2])
        self.assertEqual(self.config.read_bytes(), previous)
        self.assertEqual(list(self.config.parent.iterdir()), [self.config])

    def test_palette_switch_keeps_unsent_text_while_search_finds_deep_matches(self):
        ui = self.screen([*'my draft', '\x10', *'new\n', '\x18', '1', '\n', '\x06', *'needle\n', '\x04'],
                         width=70, height=16)
        self.attach(ui)
        self.assertEqual(ui.read(), 'my draft')
        ui.tell('Model · ' + ('other line\n'*30) + 'needle in text\n' + ('later\n'*30))
        with self.assertRaises(EOFError):
            ui.read()
        self.assertIn('needle in text', self.window.frames[-1])

    def test_theme_variants_use_xterm_colors_and_keep_preferences_in_no_color_mode(self):
        from openrattle_cli.settings import THEMES, palette
        ui = self.screen([])
        with patch('curses.has_colors', return_value=True), patch('curses.COLORS', 256, create=True), \
                patch('curses.COLOR_PAIRS', 64, create=True), patch('curses.use_default_colors'), \
                patch('curses.init_pair'), patch('curses.color_pair', side_effect=lambda i: i), \
                patch.object(self.window, 'bkgd', create=True):
            for name in THEMES:
                for mode in ('dark', 'light'):
                    ui.set_option('theme', name)
                    ui.set_option('mode', mode)
                    colors = palette(name, mode)
                    self.assertEqual(len(colors), 8)
                    self.assertTrue(all(-1 <= x <= 255 for x in colors))
                    if name != 'terminal':
                        self.assertNotEqual(colors[0], colors[1])
            with patch.dict(os.environ, NO_COLOR='1'):
                ui.set_option('theme', 'opencode')
                self.assertEqual(ui.normal, 0)
                self.assertEqual(ui.theme, 'opencode')

    def test_dashboard_reports_usage_split_per_turn_and_counts_real_attempts(self):
        ui = self.screen([curses.KEY_F3, '\t', 'q', '\x04'], width=116, height=34)
        session = self.attach(ui)
        (self.root/'a.py').write_text('hello')
        session.policy.batch.return_value = ['run']
        session.policy.pause.return_value = False
        read = function_call('r', 'read', '{"path":"a.py"}')
        usage = {'prompt_tokens': 5, 'completion_tokens': 3, 'total_tokens': 8}
        with patch.object(terminal.Provider, '__call__', side_effect=[envelope('', [read], usage), envelope('ok', [], usage)]):
            self.assertEqual(session.turn('please read'), 'answered')
        session.workspace.seen.clear()
        with self.assertRaises(EOFError):
            ui.read()
        frames = '\n'.join(self.window.frames)
        for text in ('10 input · 6 output', 'Turn 1', 'read · returned', '0 cached'):
            self.assertIn(text, frames)
        self.assertNotIn('0 reads ·', frames)
        self.assertNotIn('hello', frames)

    def test_unlimited_budget_is_visible_and_can_be_limited_and_reset(self):
        ui = self.screen([*'tool limit', curses.KEY_LEFT, '\x1b', None, *'tool limit', '\x12', '\x1b', None],
                         width=116, height=34)
        session = self.attach(ui)
        session.budget = ui.budget = None
        ui.tell('Ready')
        self.assertIn('unlimited', self.window.frames[-1])
        terminal.command(session, '/settings', ui)
        self.assertEqual(session.budget, 24)
        terminal.command(session, '/settings', ui)
        self.assertIsNone(session.budget)

    def test_standalone_settings_and_project_selector_work_without_a_model(self):
        win = Window([*'scrollbar', curses.KEY_RIGHT, '\x1b', None], width=56, height=16)
        with patch.dict(os.environ, HOME=str(self.folder), TERM='xterm'), \
                patch('sys.stdin.isatty', return_value=True), patch('sys.stdout.isatty', return_value=True), \
                patch('curses.wrapper', side_effect=lambda fn: fn(win)), patch('sys.stdout.write'), \
                patch.object(terminal, 'model_checker') as checker, patch.object(terminal, 'Provider') as api, \
                patch('sys.argv', ['openrattle', '--settings']):
            self.assertEqual(terminal.main(), 0)
            self.assertEqual(json.loads(self.config.read_text()), {'scrollbar': False})
            self.assertFalse((self.folder/'.local').exists())
            self.assertFalse(any('Agent ·' in frame for frame in win.frames))
            win = Window([*'/settings\nscrollbar', '\x1b', None, *'missing\n', curses.KEY_F2, '\x1b', None, '\x04'])
            with patch('sys.argv', ['openrattle']), patch('pathlib.Path.cwd', return_value=self.folder):
                self.assertEqual(terminal.main(), 0)
            self.assertTrue(any('Choose an existing' in frame for frame in win.frames))
            self.assertTrue(any('Scrollbar' in frame and 'off' in frame for frame in win.frames))
            self.assertEqual(checker.call_count, 1)
            api.assert_not_called()

    def test_settings_requires_interactive_input_and_cannot_be_piped(self):
        result = subprocess.run([ROOT/'openrattle', '--settings'], cwd=self.root,
                                env={'TERM': 'xterm', 'PATH': '/usr/bin:/bin', 'HOME': str(self.folder)},
                                input='markdown\n', text=True, capture_output=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('interactive terminal', result.stderr)
        self.assertFalse((self.folder/'.config').exists())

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
