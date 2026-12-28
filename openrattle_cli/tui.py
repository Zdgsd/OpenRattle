"""Full-screen workspace. Only the foreground thread touches curses, dispatch and review."""
import curses
import os
import re
import textwrap
import threading
import time
from collections import deque
from concurrent.futures import Future
from typing import NamedTuple

from . import dialogs, panels
from .dialogs import Item, select
from .render import fit, flow, markdown, width, wrap
from .session import Session, count
from .settings import SETTINGS, THEMES, Preferences, palette
from .terminal import visible
from .workspace import Refused

MAX_DRAFT = 16384
GROUPS = {
    'Workspace': {
        '/settings': 'Open settings', '/models': 'Choose a model connection', '/dashboard': 'Inspect this workspace',
        '/diff': 'Browse applied edits', '/tasks': 'Manage the checklist', '/keys': 'Keyboard shortcuts',
    },
    'Chats': {
        '/new': 'Start a new chat', '/sessions': 'Switch chats from this run', '/rename': 'Rename this tab',
        '/close': 'Close this chat', '/find': 'Find in transcript', '/clear': 'Clear all chats and read snapshots',
    },
    'Agent': {
        '/plan': 'Inspect with read-only model tools', '/build': 'Allow reviewed edits and tests',
        '/changes': 'Print session edits', '/undo': 'Review reversing the last edit',
        '/status': 'Last request, usage and time', '/activity': 'Request and tool outcomes',
        '/context': 'Inspect model context', '/check': 'Replay local checks offline',
        '/todo': 'Add a task', '/done': 'Toggle a task by number', '/model': 'Set a direct model ID',
        '/journal': 'Inspect the last request', '/recover': 'Reconcile interrupted work',
        '/tools': 'Show available tools and test prerequisites', '/ponytail': 'Inspect compact coding guidance',
    },
    'Python changes': {
        '/map': 'Inspect imports and definitions', '/python-change': 'Edit and verify in place',
        '/stage-python': 'Stage and test a private candidate', '/stage-plan': 'Stage within /plan FILE.py ...',
        '/candidate': 'Inspect the combined diff', '/discard-candidate': 'Discard the private checkpoint',
        '/review-python': 'Grade and review a staged candidate', '/rollback-candidate': 'Review a rollback',
        '/repair-python': 'Reproduce a failure and repair it', '/retry-repair': 'Reopen a saved partial fix',
    },
    'Project memory': {
        '/guard': 'Review the repeated-read policy', '/memory': 'Show project notes',
        '/remember': 'Save a note for future model requests', '/forget': 'Remove notes and clear chat',
        '/skills': 'Show project workflows', '/skill': 'Save a reusable prompt',
        '/use': 'Run a project workflow', '/drop': 'Delete a saved workflow',
    },
    'Interface': {
        '/sidebar': 'Show or hide workspace details', '/details': 'Expand or fold tool output',
        '/theme': 'Preview and select a color theme', '/help': 'Show all commands',
        '/about': 'Licenses and OpenCode credits', '/quit': 'Exit OpenRattle',
    },
}
COMMANDS = {cmd: desc for group in GROUPS.values() for cmd, desc in group.items()}
NEED_TEXT = {'/todo', '/done', '/remember', '/skill', '/use', '/drop', '/model', '/rename'}
SHORTCUTS = {'\x02': '/sidebar', '\x14': '/theme', '\x19': '/details'}
PANELS = {'/dashboard': 'Session', '/context': 'Context', '/activity': 'Activity', '/keys': 'Keys', '/about': 'About'}
HOTKEYS = {curses.KEY_F1: '/keys', curses.KEY_F2: '/settings', curses.KEY_F3: '/dashboard',
           curses.KEY_F4: '/diff', '\x06': '/find'}
HINTS = {'/new': 'Ctrl-X N', '/sessions': 'Ctrl-X L', '/settings': 'F2', '/dashboard': 'F3', '/diff': 'F4',
         '/models': 'Tab', '/keys': 'F1', '/find': 'Ctrl-F', '/details': 'Ctrl-Y', '/sidebar': 'Ctrl-B', '/quit': 'Ctrl-D'}
WORDMARK = (
    ('█▀▀█ █▀▀█ █▀▀ █▀▀▄', '█▀▀█ █▀▀█ ▀█▀ ▀█▀ █   █▀▀'),
    ('█  █ █▄▄█ █▀▀ █  █', '█▄▄▀ █▄▄█  █   █  █   █▀▀'),
    ('▀▀▀▀ █    ▀▀▀ ▀  ▀', '▀  ▀ ▀  ▀  ▀   ▀  ▀▀▀ ▀▀▀'),
)
NARROW_WORDMARK = (
    ('█▀█ █▀█ █▀▀ █▀▄', '█▀█ █▀█ ▀█▀ ▀█▀ █   █▀▀'),
    ('█ █ █▄█ █▀▀ █ █', '█▄▀ █▄█  █   █  █   █▀▀'),
    ('▀▀▀ █   ▀▀▀ ▀ ▀', '▀ ▀ ▀ ▀  ▀   ▀  ▀▀▀ ▀▀▀'),
)
WING = (
    '⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⡠⠴⠒⢲',
    '⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⡤⠖⠉⠀⢀⡴⠋',
    '⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣠⠴⠚⣁⠀⠀⣀⡴⠟⣪⠇',
    '⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣠⠴⠚⣉⠤⢒⣩⠴⠒⠉⢁⡠⣚⢥⠀',
    '⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣀⣤⣖⠪⠭⠈⣉⠽⣐⠮⢕⣊⡤⠤⠒⠋⢉⡤⠊⠀',
    '⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣴⠏⡰⢅⣖⡲⠾⠍⣩⢯⣒⣋⠥⢤⣒⠠⠤⠐⢛⡶⠂⠀',
    '⠀⠀⠀⠀⠀⠀⠀⠀⠀⢰⡏⠀⣹⢥⡗⠶⠌⣉⠯⠔⣒⣊⠩⠁⠀⣀⣠⣖⣏⠀⠀⠀',
    '⠀⠀⠀⠀⠀⠀⠀⠀⠀⣸⠁⣈⣷⡲⡏⠉⣙⡯⠭⠥⠒⠒⠊⠉⠉⠀⢀⡴⠃⠀⠀⠀',
    '⠀⠀⠀⠀⠀⠀⢀⡤⠚⡁⢠⡾⣟⣍⡎⠭⢖⣏⣉⡥⠤⠤⠤⠤⠴⠭⡅⠀⠀⠀⠀⠀',
    '⠀⠀⠀⡖⣺⠻⣏⣰⣄⣿⣟⡼⡿⣾⣞⣉⠿⠭⢐⣀⣀⣀⣀⣤⡴⠚⠁⠀⠀⠀⠀⠀',
    '⠀⠀⡼⣽⣟⡟⢿⢛⣎⡏⣾⢮⣟⣽⡷⡛⠧⢖⣒⣂⢀⣀⣀⠴⠃⠀⠀⠀⠀⠀⠀⠀',
    '⢀⣜⡗⣏⣹⡏⢻⣯⣻⢹⢱⣟⢼⢻⣳⡌⠑⠄⠑⣄⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀',
    '⢸⣪⡎⡰⣫⢷⣻⢳⢻⠒⡿⡝⡍⣆⠱⠜⣶⠤⠄⡸⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀',
    '⠀⠘⠦⢞⡇⢪⠇⠘⣸⠀⡗⣧⢳⢸⠙⠦⠼⠆⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀',
    '⠀⠀⠀⠈⠧⠾⡄⣠⠋⢧⣠⠎⠣⡼⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀',
    '⠀⠀⠀⠀⠀⠀⠈⠁⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀',
)
SMALL_WING = (
    '⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⠤⠒⡹', '⠀⠀⠀⠀⠀⠀⠀⠀⢀⡠⣔⢮⡢⠔⣪⡋',
    '⠀⠀⠀⠀⠀⡠⣒⣯⡧⣿⣾⣛⡖⡉⢵⠁', '⠀⠀⠀⠀⢰⢃⣷⡿⣼⣇⠿⠥⠔⢚⠇⠀',
    '⠀⢠⡤⣔⣡⣾⣿⣿⣿⢓⣒⣒⡺⠂⠀⠀', '⢠⣿⣿⣯⣿⣿⣿⣏⠟⢗⠐⠒⠁⠀⠀⠀',
    '⠻⣳⣿⠿⡏⣿⣷⢍⡗⠘⠀⠀⠀⠀⠀⠀', '⠀⠀⠛⠒⠙⠊⠙⠀⠀⠀⠀⠀⠀⠀⠀⠀',
)
TINY_WING = ('⠀⠀⠀⠀⣀⡤⢒⡽', '⠀⠀⣴⣾⣯⣭⡵⠃', '⣠⢾⡿⣿⡭⠭⠃⠀', '⠻⠭⠳⠜⠧⠀⠀⠀')


def welcome_wing(cols, rows):
    for art, min_cols in ((WING, 76), (SMALL_WING, 56), (TINY_WING, 48)):
        if cols >= min_cols and rows >= len(art):
            return art
    return ()


class Chat(NamedTuple):
    title: str
    messages: list
    draft: str = ''
    cursor: int = 0


# A multiplexer can send a different Home/End or arrow sequence from terminfo.
NAVIGATION = {'[1~': curses.KEY_HOME, '[4~': curses.KEY_END, '[7~': curses.KEY_HOME, '[8~': curses.KEY_END,
              '[H': curses.KEY_HOME, '[F': curses.KEY_END, '[A': curses.KEY_UP, '[B': curses.KEY_DOWN,
              '[C': curses.KEY_RIGHT, '[D': curses.KEY_LEFT, '[5~': curses.KEY_PPAGE, '[6~': curses.KEY_NPAGE,
              '[Z': curses.KEY_BTAB, '[3~': curses.KEY_DC}


def paste(win):
    """After Escape return a navigation key, paste text, or None for a plain Escape."""
    win.timeout(80)
    try:
        seq = ''
        while seq != '[200~':
            try:
                key = win.get_wch()
            except curses.error:
                return None
            if not seq and key != '[':
                curses.unget_wch(key)
                return None
            if not isinstance(key, str):
                return None
            seq += key
            if seq in NAVIGATION:
                return NAVIGATION[seq]
            if not '[200~'.startswith(seq) and not any(s.startswith(seq) for s in NAVIGATION):
                return None
        win.timeout(2000)
        chars = []
        end = list('\x1b[201~')
        while chars[-len(end):] != end:
            key = win.get_wch()
            if not isinstance(key, str) or len(chars) >= MAX_DRAFT + len(end):
                raise RuntimeError('Paste interrupted or too large. Use at most 16,384 characters.')
            chars.append(key)
        text = ''.join(chars[:-len(end)]).replace('\r\n', '\n').replace('\r', '\n')
        return visible(text.expandtabs(4))
    finally:
        win.timeout(-1)


class Screen:
    dialogs = {*PANELS, '/settings', '/theme', '/tasks', '/diff', '/find'}

    def __init__(self, win, root, model, budget):
        self.win = win
        self.project = visible(root.name).replace('\n', ' ')
        self.model = visible(model)
        self.budget: int | None = budget
        self.session: Session | None = None
        self.history = deque(maxlen=64)
        self.entries = deque(maxlen=200)
        self.pending = None
        self.form: tuple[str, str, str] | None = None
        self.tour = False
        self.chats: list[Chat] = []
        self.tab_hits = {}
        self.preview = self.activity = ''
        self.configure(None)
        self.clear()

    def configure(self, root):
        self.pref = Preferences(root)
        self.apply_options()

    def set_option(self, key, value):
        self.pref.set(key, value)
        self.apply_options()

    def apply_options(self):
        options = self.pref.values
        self.theme = options['theme']
        self.sidebar = options['sidebar'] == 'auto'
        self.details = options['details']
        self.cached = self.top = None
        self.colors()
        try:
            mask = curses.BUTTON1_CLICKED | curses.BUTTON4_PRESSED | getattr(curses, 'BUTTON5_PRESSED', 0)
            curses.mousemask(mask if options['mouse'] else 0)
        except curses.error:
            pass

    def colors(self):
        self.normal = self.panel = 0
        self.muted = self.panel_hint = curses.A_DIM
        self.accent = self.info = self.add = self.remove = self.panel_accent = self.panel_info = curses.A_BOLD
        self.selected = curses.A_REVERSE
        if not curses.has_colors() or 'NO_COLOR' in os.environ:
            return
        name = 'terminal' if curses.COLORS < 256 else self.theme
        mode = self.pref.values['mode']
        bg, raised, fg, hint, accent, info, add, remove = palette(name, mode)
        contrast = 231 if name != 'terminal' and mode == 'light' else 0
        try:
            curses.use_default_colors()
            for i, (name, color, back) in enumerate((
                    ('normal', fg, bg), ('muted', hint, bg), ('accent', accent, bg), ('info', info, bg),
                    ('add', add, bg), ('remove', remove, bg), ('panel', fg, raised), ('panel_hint', hint, raised),
                    ('panel_accent', accent, raised), ('selected', contrast, accent), ('panel_info', info, raised)), 1):
                if i < curses.COLOR_PAIRS:
                    curses.init_pair(i, color, back)
                    setattr(self, name, curses.color_pair(i))
            if name == 'terminal':
                self.muted |= curses.A_DIM
                self.panel_hint |= curses.A_DIM
            self.win.bkgd(' ', self.normal)
        except curses.error:
            pass  # Bold labels and the prompts also work in monochrome.

    def toggle(self, command):
        if command == '/sidebar':
            self.set_option('sidebar', 'hide' if self.sidebar else 'auto')
        elif command == '/details':
            self.set_option('details', not self.details)
        else:
            self.set_option('theme', THEMES[(THEMES.index(self.theme) + 1) % len(THEMES)])

    def clear(self):
        self.chats.clear()
        self.title = self.draft = ''
        self.active = self.draft_cursor = 0
        self.clear_view()

    def clear_view(self):
        self.history.clear()
        self.entries.clear()
        self.cached = self.top = None
        self.lines = []

    def chat_title(self):
        if self.title:
            return self.title
        if self.session and self.session.history:
            return ' '.join(visible(self.session.history[0]['content'][:160]).split()) or 'New session'
        return 'New session'

    def switch_chat(self, session, new, target=None, close=False):
        """Stable tab order. Only completed dialogue crosses a tab switch; approvals never do."""
        if new and len(self.chats) >= 6:
            raise Refused('Seven tabs open. Use /close to free a tab.')
        if not new and not close and target is None:
            options = [(fit(c.title, 40), f'{len(c.messages)//2} turns') for c in self.chats]
            index = self.pick('Recent chats · this run only', options + [(self.chat_title(), 'current')])
            if index is None or index == len(self.chats):
                return
            target = index + (index >= self.active)
        if close:
            target = min(self.active, max(0, len(self.chats)-1))
        else:
            if not new and (target == self.active or target is None or not 0 <= target <= len(self.chats)):
                return
            current = [m for m in session.history if m['role'] in ('user', 'assistant') and not m.get('tool_calls')]
            self.chats.insert(self.active, Chat(self.chat_title(), current, self.draft, self.draft_cursor))
        self.active = len(self.chats) if new or target is None else target
        saved = Chat('', []) if new or not self.chats else self.chats.pop(self.active)
        self.title = '' if saved.title == 'New session' else saved.title
        self.draft, self.draft_cursor = saved.draft, saved.cursor
        session.clear()
        session.planned = ()
        self.clear_view()
        session.history = saved.messages
        for message in saved.messages:
            prefix = 'You · ' if message['role'] == 'user' else 'Model · '
            self.entries.append((prefix + visible(message['content']), ''))
        self.tell(('New chat. /sessions to switch back.' if new or (close and not saved.messages) else
                   'Reopened chat. Read files again before editing.')
                  + ' Edits and undo are shared.')

    def tell(self, text, detail=''):
        self.entries.append((visible(text), detail))
        total = sum(len(t) + len(d) for t, d in self.entries)
        while len(self.entries) > 1 and total > 1024 * 1024:
            old, extra = self.entries.popleft()
            total -= len(old) + len(extra)
        self.cached = self.top = None
        self.draw(busy=True)

    def tool(self, label, result):
        snippet = visible(result[:2048]) or '(empty)'
        self.tell(label, snippet + ('\n… preview truncated' if len(result) > 2048 else ''))

    def request(self, provider, messages):
        """Wait for inference only. Discard late replies after an interrupt, before parsing any calls."""
        if self.pending and not self.pending.done():
            raise ValueError('previous model request still closing; wait before retrying')
        future = self.pending = Future()
        chunks = deque(maxlen=2048)

        def generate():
            try:
                reply = provider(messages, chunks.append) if getattr(provider, 'stream', False) else provider(messages)
                future.set_result(reply)
            except BaseException as exc:
                future.set_exception(exc)

        started = time.monotonic()
        threading.Thread(target=generate, daemon=True).start()
        try:
            while not future.done():
                elapsed = time.monotonic() - started
                spin = '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'[int(elapsed * 10) % 10] if self.pref.values['animations'] else '●'
                preview = visible(''.join(chunks)[-2048:])
                if self.preview != preview:
                    self.top = None
                self.preview = preview
                verb = 'Receiving' if self.preview else 'Thinking'
                self.activity = f'{spin} {verb}  ·  {elapsed:.1f}s'
                self.draw(busy=True)
                self.win.timeout(100)
                try:
                    key = self.win.get_wch()
                except curses.error:
                    continue
                if key == '\x1b':
                    paste(self.win)
                    raise KeyboardInterrupt
                if key in (curses.KEY_PPAGE, curses.KEY_NPAGE, curses.KEY_MOUSE):
                    self.scroll(key, self.page)
            return future.result()
        finally:
            self.win.timeout(-1)
            self.preview = self.activity = ''
            self.top = None
            if not future.done() and hasattr(provider, 'cancel'):
                provider.cancel()
            if future.done():
                self.pending = None

    def put(self, y, x, text, style=None, limit=None):
        room = self.cols - x - 1
        if limit is not None:
            room = min(room, limit)
        if room > 0 and text and 0 <= y < self.rows:
            clipped = next(wrap(text, room))
            if clipped:
                self.win.addstr(y, x, clipped, self.normal if style is None else style)

    def center(self, y, text, style=None):
        text = fit(text, self.cols - 4)
        self.put(y, (self.cols - width(text)) // 2, text, style)

    def frame(self):
        self.rows, self.cols = self.win.getmaxyx()
        self.win.erase()
        if self.rows < 12 or self.cols < 48:
            self.put(0, 0, 'Resize to 48×12 · Ctrl-D exits', curses.A_BOLD)
            self.win.refresh()
            return False
        return True

    def transcript(self, review, columns):
        key = (columns, review)
        if self.cached == key:
            return self.lines
        entries = self.entries
        if review:
            # No Markdown, past proposals, tool excerpts or model text in an approval view.
            entries = [entries[-1]] if entries and review.startswith(('Apply ', 'Run ', 'Restore ', 'Acknowledge ', 'Discard ')) else []
        lines = []
        for message, detail in entries:
            if not review and message.startswith(('You · ', 'Model · ')) and lines:
                lines.append([])
            if not review and message.startswith('Model · ') and self.pref.values['markdown'] == 'rendered':
                for row in markdown(message[8:], self):
                    lines.extend(flow(row, columns))
                continue
            diff = message.startswith(('Edit ', 'Create ', 'Remove '))
            if detail:
                message += '  ▾' if self.details else '  ▸'
            for i, line in enumerate(message.split('\n')):
                style = self.normal
                if diff:
                    if not i:
                        style = self.accent | curses.A_BOLD
                    elif line.startswith(('+', '-')):
                        style = self.add if line.startswith('+') else self.remove
                    elif line.startswith('@@'):
                        style = self.info
                elif message.startswith('You · '):
                    style = self.panel_accent | curses.A_BOLD
                elif message.startswith(('Applied: ', 'Local checks passed')):
                    style = self.add
                elif message.startswith(('Skipped · ', 'Model request stopped', 'Interrupted.', 'Stopped at ',
                                         'Change declined', 'Test declined', 'File changed.', 'Paused · ')):
                    style = self.remove
                elif detail or message.startswith('Test /work'):
                    style = self.info
                elif not review and ' model request' in message and ' tools · ' in message:
                    lines.extend(flow([(line, self.muted)], columns))
                    continue
                lines.extend([(s, style)] for s in wrap(line, columns))
            if detail and self.details and not review:
                lines.extend([('  │ ' + s, self.muted)] for s in wrap(detail, columns - 4))
        self.cached, self.lines = key, lines
        return lines

    def header(self, review):
        heading = 'Review' if review else 'OpenRattle'
        self.put(0, 2, '◆ ' + heading, self.accent | curses.A_BOLD)
        right = fit(self.model, max(14, self.cols // 3))
        if review:
            right = 'Approval required'
        x = self.cols - width(right) - 3
        self.put(0, x, right, self.info if not review else self.accent)
        self.put(0, 16, fit(' /  ' + self.project, x - 18), self.muted)

    def tabs(self):
        # OpenCode session-tabs-model.ts: keep a stable order and the active tab in view.
        mode = self.pref.values['tabs']
        if mode == 'off' or (mode == 'auto' and not self.chats):
            return
        names = [c.title for c in self.chats]
        names.insert(self.active, self.chat_title())
        count = min(len(names), max(1, (self.cols-10)//18))
        first = max(0, min(self.active-count//2, len(names)-count))
        hidden = len(names)-first-count
        size = min(32, (self.cols-4-3*bool(first)-3*bool(hidden))//count)
        x = 2
        if first:
            self.put(1, x, f'‹{first}', self.muted)
            self.tab_hits[x] = self.tab_hits[x+1] = first-1
            x += 3
        for i in range(first, first+count):
            label = f' {i+1} ' + fit(names[i], size-5)
            self.put(1, x, label + ' '*(size-1-width(label)), self.selected if i == self.active else self.panel)
            self.tab_hits.update(dict.fromkeys(range(x, x+size-1), i))
            x += size
        if hidden:
            self.put(1, x, f'{hidden}›', self.muted)
            self.tab_hits[x] = self.tab_hits[x+1] = first+count

    def workspace(self, x):
        session = self.session
        for y in range(2, self.rows - 2):
            self.put(y, x, '│', self.muted)
        y = 2

        def row(text, color=None):
            nonlocal y
            if y < self.rows - 2:
                self.put(y, x + 3, fit(text, self.cols - x - 5), color)
            y += 1

        row('Workspace             F3', self.accent | curses.A_BOLD)
        row(self.project)
        if session:
            row(visible(session.provider.host), self.muted)
        y += 1
        used = session.attempts if session else 0
        budget = (session.last_budget if session.requests else session.budget) if session else self.budget
        row(f'Tools   {used} / {budget or "unlimited"}', self.normal | curses.A_BOLD)
        if budget is not None:
            filled = min(18, used * 18 // budget)
            row('━' * filled + '┄' * (18 - filled), self.info)
        else:
            row('Ctrl-C to interrupt', self.muted)
        if not session:
            return
        usage = f'{session.tokens:,} tokens' if session.tokens is not None and not self.activity else 'tokens unknown'
        row(f'{session.requests} call{"" if session.requests == 1 else "s"} · {usage}', self.muted)
        if self.rows >= 29:
            row(f'{len(session.workspace.seen)} cached · {count(session.checks, "test run")}', self.muted)
        y += 1
        row('Local checks', self.normal | curses.A_BOLD)
        row('✓ Native replay', self.add)
        row('AnTT dispatch model' if session.policy.verify else 'Native only', self.muted)
        if self.rows >= 26:
            row('Agent unproved', self.muted)
        changes = session.workspace.undo_stack
        y += 1
        row(f'Session edits  {len(changes)}', self.normal | curses.A_BOLD)
        limit = min(4, max(1, self.rows - 23))
        for change in reversed(changes[-limit:]):
            row(('~ ' if change.before else '+ ') + visible(change.path), self.add)
        if len(changes) > limit:
            row(f'+{len(changes)-limit} more · /diff', self.muted)
        if not changes:
            row('No edits yet', self.muted)
        y += 1
        tasks = session.tasks
        row(f'Tasks  {sum(done for done, _ in tasks)}/{len(tasks)}', self.normal | curses.A_BOLD)
        if not tasks:
            row('/todo to add a task', self.muted)
        for i, (done, task) in enumerate(tasks, 1):
            if y >= self.rows - 3 and i < len(tasks):
                row(f'+{len(tasks)-i+1} more · /tasks', self.muted)
                break
            row(f'{"✓" if done else "○"} {i}  {task}', self.add if done else self.normal)
        y += 1
        row(f'{len(session.state.notes)} notes · {len(session.state.skills)} skills', self.muted)

    def home(self, height, choices):
        """Keep the wing and introduction together above the editable prompt."""
        if self.form and self.session:
            box = min(self.rows - height - 2, self.rows // 2 - 1)
            self.center(box - 2, self.form[2], self.muted)
            return box
        # Anchor the single-line prompt first. Completions use the space above it.
        preferred = welcome_wing(self.cols, self.rows - 8)  # Header, tabs, gap, four prompt rows, footer.
        box = min((self.rows + len(preferred) - 2) // 2, self.rows - height - 1)
        wing = welcome_wing(self.cols, box - choices - 3)
        if not wing:
            return box
        top = box - choices - len(wing) - 1
        span = len(wing[0]) + 5  # Two spaces either side of the vertical rule.
        room = min(44, self.cols - span - 4)
        left = (self.cols - span - room) // 2
        x = left + span
        for i, row in enumerate(wing):
            self.put(top + i, left, row, self.accent)
            self.put(top + i, x - 3, '│', self.muted)

        if self.form:
            label, note = 'Getting started', self.form[2]
        elif self.tour:
            label, note = 'Try an edit in a temporary project', 'Ask to change the greeting.\nScripted replies · no network'
        else:
            label = 'Before you start'
            note = 'Use a disposable project. The model may see files, notes and test results.'
        if wing is WING:
            if room >= 39:
                for i, (first, last) in enumerate(WORDMARK if room >= 44 else NARROW_WORDMARK):
                    self.put(top + 1 + i, x, first, self.normal | curses.A_BOLD)
                    self.put(top + 1 + i, x + len(first) + 1, last, self.accent | curses.A_BOLD)
            else:
                self.put(top + 2, x, 'OpenRattle', self.accent | curses.A_BOLD)
            self.put(top + 5, x, 'A coding agent for your terminal', self.normal | curses.A_BOLD)
            self.put(top + 6, x, 'Review edits and approve test runs.')
            self.put(top + 7, x, 'Replay tool decisions offline.')
            self.put(top + 9, x, label, self.info | curses.A_BOLD)
            y = top + 10
        else:
            self.put(top, x, 'OpenRattle · coding agent', self.accent | curses.A_BOLD)
            if wing is SMALL_WING:
                self.put(top + 1, x, 'Review edits. Replay decisions.')
            y = top + (1 if wing is TINY_WING else 3)
        for line in note.splitlines():
            for part in textwrap.wrap(line, room):
                self.put(y, x, part, self.muted)
                y += 1
        if self.session and not self.form and wing is not TINY_WING:
            self.put(top + len(wing) - 2, x, '✓ Local checks passed · /check', self.add)
            if wing is WING and self.pref.values['hints']:
                self.put(top + 15, x, 'F1 shortcuts   Ctrl-X N new chat', self.info)
        return box

    def draw(self, value='', cursor=0, review='', busy=False, choices=()):
        self.page = 0
        if not self.frame():
            return 0
        self.header(review)
        self.tab_hits.clear()
        if not (review or self.form):
            self.tabs()
        home = bool(self.form) or not (self.entries or review or busy)
        side = self.sidebar and self.cols >= 106 and self.rows >= 20 and not home and not review
        edge = self.cols - 31 if side else self.cols
        if side:
            self.workspace(edge)
        left = max(2, (edge - 82) // 2) if home else max(2, (edge - 104) // 2) if review else 2
        size = edge - 2 * left
        field = size - 6
        before = list(wrap(value[:cursor] + ' ', field))
        line, column = len(before) - 1, width(before[-1]) - 1
        offset = max(0, line - 3)
        prompt = list(wrap(value + ' ', field))[offset:offset + 4]
        hints = list(wrap(review, size - 4)) if review else []
        options = choices[:min(5, self.rows - len(prompt) - 7)]
        height = len(prompt) + 3 + len(hints)
        box = self.home(height, len(options)) if home else self.rows - height - 2
        lines = [] if home else self.transcript(review, size - 2)
        if self.preview:
            preview = [[('  ' + s, self.info)] for s in wrap(self.preview, edge - 8)]
            lines = [*lines, [('Preview · incomplete', self.muted)], *preview]
        page = self.page = max(1, box - 3 - len(options))
        first_row = 2
        if review and len(lines) < page:
            first_row += (page - len(lines)) // 3
            box = first_row + len(lines) + 1
        last = max(0, len(lines) - page)
        self.top = last if self.top is None else min(max(0, self.top), last)
        for y, row in enumerate(lines[self.top:self.top + page], first_row):
            x = left + 1
            if row and row[0][1] == self.panel_accent | curses.A_BOLD and row[0][0].startswith('You · '):
                self.put(y, 2, ' ' * (edge - 4), self.panel)
            for part, color in row:
                self.put(y, x, part, color)
                x += width(part)
        if last and not options:
            self.put(box - 1, left + 1, f'{self.top+1}–{self.top+page}/{len(lines)} · PgUp/PgDn', self.muted)
            if self.pref.values['scrollbar'] and not review:
                thumb = max(1, page * page // len(lines))
                pos = (page - thumb) * self.top // last
                for i in range(page):
                    self.put(first_row+i, edge-2, '┃' if pos <= i < pos+thumb else '│',
                             self.info if pos <= i < pos+thumb else self.muted)
        for i, cmd in enumerate(options):
            style = self.selected if not i else self.panel
            label = f' {cmd:<13} {COMMANDS[cmd]}' if cmd in COMMANDS else f'  {cmd}'
            self.put(box - len(options) + i, left, fit(label, size).ljust(size), style, size)
        for y in range(box, box + height):
            self.put(y, left, ' ' * size, self.panel)
            self.put(y, left, '▌', self.panel_accent)
        for y, hint in enumerate(hints, box + 1):
            self.put(y, left + 3, hint, self.panel_accent | curses.A_BOLD)
        y = box + 1 + len(hints)
        self.put(y, left + 2, '›', self.panel_accent | curses.A_BOLD)
        placeholder = 'Ask about this project or type /'
        if self.form:
            placeholder = self.form[1]
        elif review:
            placeholder = 'Type yes to approve'
        if busy:
            self.put(y, left + 4, self.activity or 'Working…', self.panel_accent, field)
        elif not value:
            self.put(y, left + 4, placeholder, self.panel_hint, field)
        else:
            for i, row_text in enumerate(prompt):
                self.put(y + i, left + 4, row_text, self.panel, field)
        mode = 'Plan' if self.session and self.session.plan else 'Build'
        host = visible(self.session.provider.host) if self.session and not self.tour else ''
        info = f'{mode}  ·  {self.model}'
        if host and width(info + host) + 5 <= size - 6:
            info += '  ·  ' + host
        if self.session and getattr(self.session.provider, 'stream', False):
            info += '  ·  SSE'
        keys = 'Ctrl-P commands   F2 settings   F3 dashboard   Tab models   Ctrl-O newline   Ctrl-D exit'
        if self.form:
            info, keys = self.form[0], 'Enter continue   Esc cancel'
            if self.session is None:
                keys = 'F2 settings   Enter continue   Esc cancel'
        elif review:
            info = 'Approval · default no'
            keys = 'PgDn to review the rest · Esc declines' if self.top < last else 'Enter confirms · default no · Esc declines'
        elif busy:
            keys = 'Esc stop   Ctrl-C interrupt' if self.activity else 'Ctrl-C interrupt'
        elif choices:
            keys = '↑↓ select   Tab complete   Enter choose   Esc clear'
        elif home:
            keys = 'Ctrl-P commands   F2 settings   Tab models   Shift-Tab mode   @ files   Ctrl-D exit'
        if not (self.form or review) and self.session:
            cap = self.session.budget
            tools = f'{cap} tools max' if cap is not None else 'unlimited tools'
            if self.session.requests:
                tools = f'{self.session.attempts}/{self.session.last_budget or "unlimited"} tools'
            if width(info) + len(tools) + 9 <= size:
                self.put(box + height - 1, left + size - 3 - len(tools), tools, self.panel_hint)
        self.put(box + height - 1, left + 3, fit(info, size - 6), self.panel_accent | curses.A_BOLD)
        if not (review or busy or choices or self.form):
            if self.tour:
                keys = 'Ctrl-P commands   F2 settings   /undo revert   F3 dashboard   Ctrl-D exit'
            if not self.pref.values['hints']:
                keys = ''
            if self.pref.warning:
                keys = self.pref.warning
        # Drop secondary hints as whole units on compact terminals (OpenCode prompt footer).
        while width(keys) > self.cols - 4 and '   ' in keys:
            keys = keys.rsplit('   ', 1)[0]
        self.center(self.rows - 1, keys, self.accent if review else self.muted)
        self.win.move(y + line - offset, left + 4 + column)
        self.win.refresh()
        return page

    def pick(self, title, options):
        return select(self, title, [Item(name, desc) for name, desc in options])

    def commands(self):
        items = [Item(cmd, desc, group, HINTS.get(cmd, ''))
                 for group, commands in GROUPS.items() for cmd, desc in commands.items()]
        if self.session:
            items.extend(Item(opt.title, group='Settings', hint=opt.category, detail=opt.description) for opt in SETTINGS)
        index = select(self, 'Commands', items)
        if index is None:
            return None
        if index >= len(COMMANDS):
            dialogs.settings(self, index-len(COMMANDS))
            return None
        return items[index].title

    def open_dialog(self, cmd):
        if cmd == '/theme':
            dialogs.themes(self)
        elif cmd == '/settings':
            dialogs.settings(self)
        elif cmd == '/tasks':
            dialogs.tasks(self)
        elif cmd == '/diff':
            panels.diff(self)
        elif cmd == '/find':
            self.draw()
            start = max(0, len(self.lines)-4096)
            items = [Item(''.join(part for part, _ in row), hint=str(n+1))
                     for n, row in enumerate(self.lines[start:], start) if row]
            index = select(self, 'Find in chat · recent lines', items, help_text='Enter jump to line   Esc cancel')
            if index is not None:
                self.top = int(items[index].hint)-1
        else:
            panels.dashboard(self, PANELS[cmd])

    def dialog_key(self):
        key = self.win.get_wch()
        if key == '\x1b':
            block = paste(self.win)
            if isinstance(block, int):
                return block
        return key

    def mouse(self):
        try:
            _, x, y, _, state = curses.getmouse()
        except curses.error:
            return None, 0
        if not self.pref.values['mouse']:
            return None, 0
        if state & curses.BUTTON1_CLICKED:
            return (x, y), 0
        speed = self.pref.values['speed']
        assert isinstance(speed, int)
        if state & curses.BUTTON4_PRESSED:
            return None, -speed
        if state & getattr(curses, 'BUTTON5_PRESSED', 0):
            return None, speed
        return None, 0

    def field(self, title, placeholder, hint):
        self.form = (title, placeholder, hint)
        try:
            return self.read()
        finally:
            self.form = None

    def confirm(self, question):
        if self.pref.values['bell']:
            try:
                curses.beep()
            except curses.error:
                pass
        try:
            return self.read(question) == 'yes'
        except EOFError:
            return False

    def scroll(self, key, page, wheel=None):
        distance = max(1, page - 1) * (1 if key == curses.KEY_NPAGE else -1)
        if key == curses.KEY_MOUSE:
            distance = self.mouse()[1] if wheel is None else wheel
            distance = min(abs(distance), max(page - 1, 1)) * (1 if distance > 0 else -1)
        self.top = (self.top or 0) + distance

    def leader(self):
        self.put(self.rows-1, 0, ' '*(self.cols-1))
        self.center(self.rows-1, 'Ctrl-X   N new   L list   1–7 tab   Esc back', self.accent)
        self.win.refresh()
        self.win.timeout(2000)
        try:
            key = self.dialog_key()
        except curses.error:
            return None
        finally:
            self.win.timeout(-1)
        if isinstance(key, str) and key in '1234567':
            return int(key)-1
        if key in ('n', 'N', 'l', 'L'):
            return key.lower()
        return None

    def read(self, review=''):
        value = draft = ''
        cursor = selected = 0
        index = len(self.history)
        self.top = 0 if review else None
        fresh = bool(review)
        chat = not review and not self.form
        if chat:
            value, cursor = self.draft, self.draft_cursor
            self.draft, self.draft_cursor = '', 0
        folder, names = None, []
        while True:
            choices = []
            mention = None
            if chat and value.startswith('/') and ' ' not in value:
                choices = [cmd for cmd in COMMANDS if cmd.startswith(value)]
                choices.sort(key=lambda cmd: cmd != value)
            elif chat and self.session and (mention := re.search(r'(?<!\S)@([^\s@]*)$', value[:cursor])):
                directory, _, prefix = mention[1].rpartition('/')
                if directory != folder:
                    folder = directory
                    try:
                        names = self.session.workspace.listing(folder or '.')
                    except (Refused, OSError):
                        names = []
                choices = ['@' + (folder + '/' if folder else '') + n for n in names if n.startswith(prefix)]
            if choices:
                choices = choices[selected:] + choices[:selected]
            page = self.draw(value, cursor, review, choices=choices)
            if fresh and page:
                curses.flushinp()  # A queued answer belongs to the previous prompt.
                fresh = False
            key = self.win.get_wch()
            if key == '\x04':
                raise EOFError
            picked = None
            if chat and page and key == '\x10':
                picked = self.commands()
                index = len(self.history)
                if picked is None:
                    continue
                if self.session and picked in self.dialogs:
                    self.open_dialog(picked)
                    index = len(self.history)
                    continue
                if self.session and picked in ('/new', '/sessions'):
                    key = '\x18'
                elif self.session and picked == '/models':
                    key, choices, mention = '\t', [], None
            if key == '\x1b':
                block = paste(self.win)
                if review:
                    return ''
                if isinstance(block, int):
                    key = block
                elif block is None:
                    if self.form:
                        return None
                    value, cursor, selected = '', 0, 0
                elif page:
                    if len(value) + len(block) > MAX_DRAFT:
                        raise Refused('Draft too long. Use at most 16,384 characters.')
                    value = value[:cursor] + block + value[cursor:]
                    cursor += len(block)
                    selected = 0
            if key == curses.KEY_RESIZE or not page:
                if review:
                    value, cursor, fresh, self.top = '', 0, True, 0
            elif chat and self.session and key in ('\x18', curses.KEY_MOUSE):
                if key == curses.KEY_MOUSE:
                    click, wheel = self.mouse()
                    target = self.tab_hits.get(click[0]) if click and click[1] == 1 else None
                    if wheel:
                        self.scroll(key, page, wheel)
                elif picked:
                    target = 'n' if picked == '/new' else 'l'
                else:
                    target = self.leader()
                if target is not None:
                    self.draft, self.draft_cursor = value, cursor
                    try:
                        self.switch_chat(self.session, target == 'n', target if isinstance(target, int) else None)
                    except Refused as exc:
                        self.tell(exc)
                    value, cursor = self.draft, self.draft_cursor
                    self.draft, self.draft_cursor = '', 0
                    index, selected, draft = len(self.history), 0, ''
            elif key in (curses.KEY_PPAGE, curses.KEY_NPAGE, curses.KEY_MOUSE):
                self.scroll(key, page)
            elif self.form and self.session is None and key == curses.KEY_F2:
                self.open_dialog('/settings')
            elif chat and self.session and key in HOTKEYS:
                self.open_dialog(HOTKEYS[key])
                index = len(self.history)
            elif chat and key in SHORTCUTS:
                self.toggle(SHORTCUTS[key])
            elif chat and key == curses.KEY_BTAB and self.session and not self.tour:
                self.session.plan = not self.session.plan
            elif mention and choices and key in ('\t', '\n', '\r', curses.KEY_ENTER) and choices[0] != mention[0]:
                completion = choices[0]
                if len(value) - len(mention[0]) + len(completion) <= MAX_DRAFT:
                    value = value[:mention.start()] + completion + value[cursor:]
                    cursor, selected = mention.start() + len(completion), 0
            elif chat and key == '\t' and not choices and not mention and self.session:
                from .terminal import choose_model
                try:
                    choose_model(self.session, '', self)
                except Refused as exc:
                    self.tell(exc)
                index = len(self.history)
            elif key in ('\n', '\r', curses.KEY_ENTER) or (chat and key == '\x10'):
                if review:
                    return value if (self.top or 0) + page >= len(self.lines) else ''
                if self.form:
                    return value.strip()
                if picked:
                    value = picked
                elif choices and not mention:
                    value = choices[0]
                if value in NEED_TEXT:
                    value += ' '
                    cursor, selected = len(value), 0
                    continue
                if value.strip():
                    if self.session and value.strip() in self.dialogs:
                        self.open_dialog(value.strip())
                        value, cursor, selected, index = '', 0, 0, len(self.history)
                        continue
                    self.history.append(value)
                    self.tell('You · ' + value)
                    return value
            elif key in (curses.KEY_UP, curses.KEY_DOWN) and chat:
                direction = 1 if key == curses.KEY_DOWN else -1
                if choices and len(choices) > 1:
                    selected = (selected + direction) % len(choices)
                else:
                    if index == len(self.history):
                        draft = value
                    index = max(0, min(len(self.history), index + direction))
                    value = draft if index == len(self.history) else self.history[index]
                    cursor = len(value)
            elif key == '\t' and choices:
                value = choices[0]
                cursor, selected = len(value), 0
            elif key in (curses.KEY_HOME, '\x01'):
                cursor = 0
            elif key in (curses.KEY_END, '\x05'):
                cursor = len(value)
            elif key in (curses.KEY_LEFT, curses.KEY_RIGHT):
                cursor = max(0, min(len(value), cursor + (1 if key == curses.KEY_RIGHT else -1)))
            elif key in (curses.KEY_BACKSPACE, '\x7f', '\b', '\x15', curses.KEY_DC):
                start = 0 if key == '\x15' else max(0, cursor - (key != curses.KEY_DC))
                value = value[:start] + value[cursor + (key == curses.KEY_DC):]
                cursor, selected = start, 0
            elif isinstance(key, str) and (key.isprintable() or (chat and key == '\x0f')):
                if len(value) < MAX_DRAFT:
                    value = value[:cursor] + ('\n' if key == '\x0f' else key) + value[cursor:]
                    cursor += 1
                    selected = 0
