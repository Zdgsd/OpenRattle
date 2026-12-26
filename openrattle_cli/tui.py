"""Full-screen workspace. Only the foreground thread touches curses, dispatch and review."""
import curses
import os
import re
import threading
import time
from collections import deque
from concurrent.futures import Future

from .render import fit, flow, markdown, width, wrap
from .session import Session
from .terminal import visible
from .workspace import Refused

MAX_DRAFT = 16384
COMMANDS = {
    '/help': 'Show commands and shortcuts', '/models': 'Choose a model connection',
    '/new': 'Start a new chat in this project', '/sessions': 'Reopen a chat from this run',
    '/plan': 'Inspect with read-only model tools', '/build': 'Allow reviewed edits and tests',
    '/changes': 'Review session edits', '/undo': 'Review reversing the last edit',
    '/status': 'Last request, usage and time', '/check': 'Replay local checks offline',
    '/tasks': 'Show this session’s checklist', '/todo': 'Add a task', '/done': 'Toggle a task by number',
    '/sidebar': 'Show or hide workspace details', '/details': 'Expand or fold tool output',
    '/theme': 'Cycle charcoal, paper and terminal colors', '/model': 'Set a model ID on the direct endpoint',
    '/guard': 'Review the repeated-read policy', '/memory': 'Show project notes',
    '/remember': 'Save a note for future model requests', '/forget': 'Remove notes and clear chat',
    '/skills': 'Show project workflows', '/skill': 'Save a reusable prompt',
    '/use': 'Run a project workflow', '/drop': 'Delete a saved workflow',
    '/clear': 'Clear chat and read snapshots', '/quit': 'Exit OpenRattle',
}
NEED_TEXT = {'/todo', '/done', '/remember', '/skill', '/use', '/drop', '/model'}
SHORTCUTS = {'\x02': '/sidebar', '\x14': '/theme', '\x19': '/details'}
WORDMARK = (
    ('█▀▀█ █▀▀█ █▀▀ █▀▀▄', '█▀▀█ █▀▀█ ▀█▀ ▀█▀ █   █▀▀'),
    ('█  █ █▄▄█ █▀▀ █  █', '█▄▄▀ █▄▄█  █   █  █   █▀▀'),
    ('▀▀▀▀ █    ▀▀▀ ▀  ▀', '▀  ▀ ▀  ▀  ▀   ▀  ▀▀▀ ▀▀▀'),
)
THEMES = {
    # Canvas, raised panel, text, hint, accent, secondary, positive, negative.
    'charcoal': (233, 235, 230, 247, 209, 110, 114, 203),
    'paper': (255, 253, 234, 241, 166, 25, 28, 124),
    'terminal': (-1, -1, -1, -1, 3, 6, 2, 1),
}


def paste(win):
    """After Escape, distinguish an ordinary key from a bracketed paste."""
    win.timeout(80)
    try:
        for expected in '[200~':
            try:
                key = win.get_wch()
            except curses.error:
                return None
            if key != expected:
                curses.unget_wch(key)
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
    def __init__(self, win, root, model, budget):
        self.win = win
        self.project = visible(root.name).replace('\n', ' ')
        self.model, self.budget = visible(model), budget
        self.session: Session | None = None
        self.sidebar, self.details = True, False
        self.history = deque(maxlen=64)
        self.entries = deque(maxlen=200)
        self.theme = os.environ.get('OPENRATTLE_THEME', 'charcoal')
        if self.theme not in THEMES:
            self.theme = 'charcoal'
        self.pending = None
        self.form: tuple[str, str, str] | None = None
        self.tour = False
        self.chats = deque(maxlen=6)
        self.preview = self.activity = ''
        self.colors()
        self.clear()

    def colors(self):
        self.normal = self.panel = 0
        self.muted = self.panel_hint = curses.A_DIM
        self.accent = self.info = self.add = self.remove = self.panel_accent = curses.A_BOLD
        self.selected = curses.A_REVERSE
        if not curses.has_colors() or 'NO_COLOR' in os.environ:
            return
        if curses.COLORS < 256:
            self.theme = 'terminal'
        bg, raised, fg, hint, accent, info, add, remove = THEMES[self.theme]
        try:
            curses.use_default_colors()
            for i, (name, color, back) in enumerate((
                    ('normal', fg, bg), ('muted', hint, bg), ('accent', accent, bg), ('info', info, bg),
                    ('add', add, bg), ('remove', remove, bg), ('panel', fg, raised), ('panel_hint', hint, raised),
                    ('panel_accent', accent, raised), ('selected', 0, accent)), 1):
                if i < curses.COLOR_PAIRS:
                    curses.init_pair(i, color, back)
                    setattr(self, name, curses.color_pair(i))
            if self.theme == 'terminal':
                self.muted |= curses.A_DIM
                self.panel_hint |= curses.A_DIM
            self.win.bkgd(' ', self.normal)
        except curses.error:
            pass  # Bold labels and the prompts also work in monochrome.

    def toggle(self, command):
        if command == '/sidebar':
            self.sidebar = not self.sidebar
        elif command == '/details':
            self.details = not self.details
        else:
            names = list(THEMES)
            self.theme = names[(names.index(self.theme) + 1) % len(names)]
            self.colors()
        self.cached = self.top = None

    def clear(self):
        self.chats.clear()
        self.clear_view()

    def clear_view(self):
        self.history.clear()
        self.entries.clear()
        self.cached = self.top = None
        self.lines = []

    def switch_chat(self, session, new):
        """Keep only completed dialogue in memory. Workspace changes and undo are shared."""
        saved = []
        if not new:
            if not self.chats:
                raise Refused('No other chats yet. Use /new after a conversation.')
            options = [(fit(visible(c[0]['content']).replace('\n', ' '), 40), f'{len(c)//2} turns') for c in self.chats]
            index = self.pick('Recent chats · this run only', options)
            if index is None:
                return
            saved = self.chats[index]
            del self.chats[index]
        current = [m for m in session.history if m['role'] in ('user', 'assistant') and not m.get('tool_calls')]
        if current:
            self.chats.appendleft(current)
        session.clear()
        self.clear_view()
        session.history = saved
        for message in saved:
            prefix = 'You · ' if message['role'] == 'user' else 'Model · '
            self.entries.append((prefix + visible(message['content']), ''))
        self.tell(('Reopened chat. Read files again before editing.' if saved else 'New chat. /sessions to switch back.')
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
                spin = '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'[int(elapsed * 10) % 10]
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
            entries = [entries[-1]] if entries and review.startswith(('Apply ', 'Run ')) else []
        lines = []
        for message, detail in entries:
            if not review and message.startswith(('You · ', 'Model · ')) and lines:
                lines.append([])
            if not review and message.startswith('Model · '):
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

        row('Workspace', self.accent | curses.A_BOLD)
        row(self.project)
        if session:
            row(visible(session.provider.host), self.muted)
        y += 1
        used = session.attempts if session else 0
        row(f'Tools   {used} / {self.budget}', self.normal | curses.A_BOLD)
        filled = used * 18 // self.budget
        row('━' * filled + '┄' * (18 - filled), self.info)
        if not session:
            return
        usage = f'{session.tokens:,} tokens' if session.requests and session.complete_usage and not self.activity else 'tokens unknown'
        row(f'{session.requests} call{"" if session.requests == 1 else "s"} · {usage}', self.muted)
        y += 1
        row('Local checks', self.normal | curses.A_BOLD)
        row('✓ Native replay', self.add)
        row('AnTT dispatch model' if session.policy.verify else 'Native only', self.muted)
        if self.rows >= 26:
            row('Agent unproved', self.muted)
        changes = session.workspace.undo_stack
        y += 1
        row(f'Session edits  {len(changes)}', self.normal | curses.A_BOLD)
        for change in reversed(changes[-min(4, max(1, self.rows - 23)) :]):
            row(('~ ' if change.before else '+ ') + visible(change.path), self.add)
        if not changes:
            row('No edits yet', self.muted)
        y += 1
        tasks = session.tasks
        row(f'Tasks  {sum(done for done, _ in tasks)}/{len(tasks)}', self.normal | curses.A_BOLD)
        if not tasks:
            row('/todo to add a task', self.muted)
        for i, (done, task) in enumerate(tasks, 1):
            row(f'{"✓" if done else "○"} {i}  {task}', self.add if done else self.normal)
        y += 1
        row(f'{len(session.state.notes)} notes · {len(session.state.skills)} skills', self.muted)

    def home(self, y, bottom):
        if y >= 5:
            start = (self.cols - 44) // 2
            for n, (left, right) in enumerate(WORDMARK):
                self.put(y - 4 + n, start, left, self.normal | curses.A_BOLD)
                self.put(y - 4 + n, start + 19, right, self.accent | curses.A_BOLD)
        if self.form:
            hints = [self.form[2]]
        elif self.tour:
            hints = ['Send a request to review a greeting edit.', 'Scripted replies · temporary files · no network']
        else:
            hints = ['Visible files, notes and results may reach the model.', 'Use a disposable project. Edits and tests require review.']
        for n, hint in enumerate(hints):
            if bottom + n < self.rows - 1:
                self.center(bottom + n, hint, self.muted)
        if bottom + 3 < self.rows - 1 and self.session and not self.form:
            self.center(bottom + 3, '✓  Local checks passed   ·   /check for details', self.add)

    def draw(self, value='', cursor=0, review='', busy=False, choices=()):
        self.page = 0
        if not self.frame():
            return 0
        self.header(review)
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
        box = self.rows - height - 2
        if home:
            box = min(box, max(2 + len(options), self.rows // 2 - 1))
            self.home(box - len(options), box + height + 1)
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
        info = f'{mode}   ·   {self.model}' + (f'   ·   {host}' if host else '')
        keys = 'Tab models   Ctrl-P commands   Ctrl-O newline   Ctrl-D exit'
        if self.form:
            info, keys = self.form[0], 'Enter continue   Esc cancel'
        elif review:
            info = 'Approval · default no'
            keys = 'PgDn to review the rest · Esc declines' if self.top < last else 'Enter confirms · default no · Esc declines'
        elif busy:
            keys = 'Esc stop   Ctrl-C interrupt' if self.activity else 'Ctrl-C interrupt'
        elif choices:
            keys = '↑↓ select   Tab complete   Enter choose   Esc clear'
        elif home:
            keys = 'Tab models   Shift-Tab mode   @ files   Ctrl-P commands   Ctrl-D exit'
        self.put(box + height - 1, left + 3, fit(info, size - 6), self.panel_accent | curses.A_BOLD)
        if not (home or review or busy or choices) and edge >= 78:
            keys = 'Ctrl-P commands   Tab models   Ctrl-B sidebar   Ctrl-Y details   Ctrl-D exit'
        if self.tour and not (review or busy or choices or self.form):
            keys = 'Ctrl-P commands   /undo revert   Ctrl-D exit'
        if width(keys) > self.cols - 4:
            keys = keys.replace('   ', '  ').replace('Ctrl-O newline  ', '').replace('Ctrl-Y details  ', '')
            if home and not (self.form or choices or self.tour):
                keys = 'Tab models   Ctrl-P commands   Ctrl-D exit'
        self.center(self.rows - 1, keys, self.accent if review else self.muted)
        self.win.move(y + line - offset, left + 4 + column)
        self.win.refresh()
        return page

    def pick(self, title, options):
        """Searchable keyboard picker; selection only happens on Enter."""
        query, selected = '', 0
        while True:
            matches = [i for i, (name, desc) in enumerate(options) if query.casefold() in f'{name} {desc}'.casefold()]
            selected %= max(1, len(matches))
            ready = self.frame()
            if ready:
                self.header('')
                size, height = min(74, self.cols - 6), min(11, self.rows - 8, len(options))
                x, y = (self.cols - size) // 2, (self.rows - height - 5) // 2
                for i in range(height + 5):
                    self.put(y + i, x, ' ' * size, self.panel)
                self.put(y, x + 2, title, self.panel_accent | curses.A_BOLD, size - 4)
                shown = fit(query, size - 8)
                self.put(y + 1, x + 2, '› ' + (shown or 'Search…'), self.panel if query else self.panel_hint)
                first = max(0, selected - height + 1)
                for i, idx in enumerate(matches[first:first+height]):
                    name, desc = options[idx]
                    label = f'  {name:<15} {desc}'
                    self.put(y + i + 3, x, fit(label, size - 1).ljust(size),
                             self.selected if i + first == selected else self.panel, size)
                if not matches:
                    self.put(y + 3, x + 2, 'No matches', self.panel_hint)
                self.put(y + height + 4, x + 2, '↑↓ move   Enter choose   Esc cancel', self.panel_hint)
                self.win.move(y + 1, x + 4 + width(shown))
                self.win.refresh()
            key = self.win.get_wch()
            if key == '\x04':
                raise EOFError
            if key == '\x1b':
                paste(self.win)
                return None
            if not ready:
                continue
            if key in ('\r', '\n', curses.KEY_ENTER) and matches:
                return matches[selected]
            if key in (curses.KEY_DOWN, '\t', curses.KEY_UP):
                selected += -1 if key == curses.KEY_UP else 1
            elif key in (curses.KEY_BACKSPACE, '\x7f', '\b', '\x15'):
                query, selected = ('' if key == '\x15' else query[:-1]), 0
            elif isinstance(key, str) and key.isprintable() and len(query) < 80:
                query, selected = query + key, 0

    def field(self, title, placeholder, hint):
        self.form = (title, placeholder, hint)
        try:
            return self.read()
        finally:
            self.form = None

    def confirm(self, question):
        try:
            return self.read(question) == 'yes'
        except EOFError:
            return False

    def scroll(self, key, page):
        distance = max(1, page - 1) * (1 if key == curses.KEY_NPAGE else -1)
        if key == curses.KEY_MOUSE:
            try:
                state = curses.getmouse()[-1]
            except curses.error:
                return
            distance = 3 if state & getattr(curses, 'BUTTON5_PRESSED', 0) else -3
            distance = min(abs(distance), max(page - 1, 1)) * (1 if distance > 0 else -1)
        self.top = (self.top or 0) + distance

    def read(self, review=''):
        value = draft = ''
        cursor = selected = 0
        index = len(self.history)
        self.top = 0 if review else None
        fresh = bool(review)
        chat = not review and not self.form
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
            if key == '\x1b':
                block = paste(self.win)
                if review:
                    return ''
                if block is None:
                    if self.form:
                        return None
                    value, cursor, selected = '', 0, 0
                elif page:
                    if len(value) + len(block) > MAX_DRAFT:
                        raise Refused('Draft too long. Use at most 16,384 characters.')
                    value = value[:cursor] + block + value[cursor:]
                    cursor += len(block)
                    selected = 0
            elif key == curses.KEY_RESIZE or not page:
                if review:
                    value, cursor, fresh, self.top = '', 0, True, 0
            elif key in (curses.KEY_PPAGE, curses.KEY_NPAGE, curses.KEY_MOUSE):
                self.scroll(key, page)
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
                if key == '\x10':
                    picked = self.pick('Commands', list(COMMANDS.items()))
                    if picked is None:
                        continue
                    value = list(COMMANDS)[picked]
                elif choices and not mention:
                    value = choices[0]
                if value in NEED_TEXT:
                    value += ' '
                    cursor, selected = len(value), 0
                    continue
                if value.strip():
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
