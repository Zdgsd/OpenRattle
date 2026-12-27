"""Full-screen view of the same synchronous workspace session as --plain."""
import curses
import os
import textwrap
import unicodedata
from collections import deque

from .terminal import visible
from .workspace import Refused

MAX_DRAFT = 16384
COMMANDS = ("/help", "/changes", "/undo", "/journal", "/recover", "/check", "/status", "/tools", "/guard", "/remember", "/memory",
            "/forget", "/ponytail", "/skill", "/skills", "/use", "/drop", "/python-change", "/stage-python",
            "/candidate", "/discard-candidate", "/review-python", "/rollback-candidate", "/repair-python", "/retry-repair",
            "/map", "/plan", "/stage-plan", "/clear", "/quit")
WORDMARK = (
    ("█▀▀█ █▀▀█ █▀▀ █▀▀▄", "█▀▀█ █▀▀█ ▀█▀ ▀█▀ █   █▀▀"),
    ("█  █ █▄▄█ █▀▀ █  █", "█▄▄▀ █▄▄█  █   █  █   █▀▀"),
    ("▀▀▀▀ █    ▀▀▀ ▀  ▀", "▀  ▀ ▀  ▀  ▀   ▀  ▀▀▀ ▀▀▀"),
)


def cells(ch):
    if unicodedata.combining(ch):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def width(text):
    return len(text) if text.isascii() else sum(map(cells, text))


def wrap(text, columns):
    """Keep leading spaces, trailing newlines and every character of a reviewed diff."""
    for line in text.split("\n"):
        start = used = 0
        for i, ch in enumerate(line):
            size = cells(ch)
            if used + size > columns:
                yield line[start:i]
                start, used = i, 0
            used += size
        yield line[start:]


def paste(win):
    """After Escape, distinguish an ordinary key from a bracketed paste."""
    win.timeout(80)
    try:
        for expected in "[200~":
            try:
                key = win.get_wch()
            except curses.error:
                return None
            if key != expected:
                curses.unget_wch(key)
                return None
        win.timeout(2000)
        chars = []
        end = list("\x1b[201~")
        while chars[-len(end):] != end:
            key = win.get_wch()
            if not isinstance(key, str) or len(chars) >= MAX_DRAFT + len(end):
                raise RuntimeError("Paste interrupted or too large. Use at most 16,384 characters.")
            chars.append(key)
        text = "".join(chars[:-len(end)]).replace("\r\n", "\n").replace("\r", "\n")
        return visible(text.expandtabs(4))
    finally:
        win.timeout(-1)


class Screen:
    def __init__(self, win, root, model, budget):
        self.win = win
        self.project = visible(root.name).replace("\n", " ")
        self.model = visible(model)
        self.budget = budget
        self.welcome = ()
        self.history = deque(maxlen=64)
        self.entries = deque(maxlen=200)
        self.accent = self.add = self.remove = self.info = curses.A_BOLD
        if curses.has_colors() and "NO_COLOR" not in os.environ:
            try:
                curses.use_default_colors()
                for n, color in enumerate((208 if curses.COLORS >= 256 else curses.COLOR_YELLOW,
                                           curses.COLOR_GREEN, curses.COLOR_RED, curses.COLOR_CYAN), 1):
                    curses.init_pair(n, color, -1)
                self.accent, self.add, self.remove, self.info = map(curses.color_pair, range(1, 5))
            except curses.error:
                pass  # Bold labels still distinguish sections on monochrome terminals.
        self.clear()

    def clear(self):
        self.history.clear()
        self.entries.clear()
        self.cached = None
        self.lines = []

    def tell(self, text):
        self.entries.append(visible(text))
        while len(self.entries) > 1 and sum(map(len, self.entries)) > 1024 * 1024:
            self.entries.popleft()
        self.cached = None
        self.top = None
        self.draw(busy=True)

    def put(self, y, x, text, style=0):
        room = self.cols - x - 1
        if room > 0 and text:
            self.win.addstr(y, x, next(wrap(text, room)), style)

    def transcript(self, review):
        key = (self.cols, review)
        if self.cached == key:
            return self.lines
        # Review only the current proposal, never earlier model or tool output.
        entries = self.entries
        if review:
            entries = [entries[-1]] if entries and review.startswith(("Apply ", "Run ", "Restore ", "Acknowledge ", "Discard ")) else []
        lines = []
        for message in entries:
            diff = message.startswith(("Edit ", "Create ", "Remove "))
            label = 0
            if message.startswith(("You · ", "Model · ")):
                if lines:
                    lines.append(("", 0))
                label = self.accent if message.startswith("You · ") else self.info
            elif message.startswith(("Read · ", "List · ", "Search · ", "Test /work", "Skipped · ")):
                label = self.info
            elif message.startswith("Applied: "):
                label = self.add
            for line in message.split("\n"):
                if diff and line.startswith(("+", "-")):
                    label = self.add if line.startswith("+") else self.remove
                lines.extend((row, label) for row in wrap(line, self.cols - 4))
                label = 0
        self.cached, self.lines = key, lines
        return lines

    def home(self, height):
        details = [*self.welcome, "", "Use a disposable project. Files, results and notes may reach the model.",
                   "Review each edit and test run.  /help for commands."]
        rows = [row for line in details for part in textwrap.wrap(visible(line), self.cols - 4) or [""]
                for row in wrap(part, self.cols - 4)]
        top = 2 + max(0, (height - len(rows) - 5) // 2)
        if height >= len(rows) + 5:
            start = (self.cols - 44) // 2
            for left, right in WORDMARK:
                self.put(top, start, left, curses.A_BOLD)
                self.put(top, start + 19, right, self.accent | curses.A_BOLD)
                top += 1
            top += 1
        for row in rows[-height:]:
            self.put(top, (self.cols - width(row)) // 2, row)
            top += 1

    def draw(self, value="", cursor=0, review="", busy=False, choices=()):
        win = self.win
        rows, self.cols = win.getmaxyx()
        win.erase()
        if rows < 12 or self.cols < 48:
            self.put(0, 0, "Resize to 48×12 · Ctrl-D exits", curses.A_BOLD)
            win.refresh()
            return 0
        heading = "Review" if review else "OpenRattle"
        limit = "no tool count cap" if self.budget is None else f"{self.budget} tools/turn"
        badge = f"{self.model}  ·  {limit}"
        self.put(0, 2, heading, self.accent | curses.A_BOLD)
        x = max(16, self.cols - width(badge) - 2)
        self.put(0, 15, self.project[:max(0, x - 18)] if x > 18 else "", curses.A_BOLD)
        self.put(0, x, badge, self.info)
        self.put(1, 1, "─" * (self.cols - 2), curses.A_DIM)

        field = self.cols - 7
        prompt = list(wrap(value + " ", field))
        before = list(wrap(value[:cursor] + " ", field))
        line, column = len(before) - 1, width(before[-1]) - 1
        offset = max(0, line - 3)
        prompt = prompt[offset:offset + 4]
        hints = list(wrap(review, self.cols - 4)) if review else []
        if choices:
            hints = ["   ".join(choices[:5])]
        divider = rows - len(prompt) - len(hints) - 3
        page = divider - 2
        lines = self.transcript(review)
        last = max(0, len(lines) - page)
        self.top = last if self.top is None else min(max(0, self.top), last)
        if not lines and not review:
            self.home(page)
        for y, (text, style) in enumerate(lines[self.top:self.top + page], 2):
            self.put(y, 2, text, style)
        self.put(divider, 1, "─" * (self.cols - 2), self.accent if review else curses.A_DIM)
        more = self.top + page < len(lines)
        if len(lines) > page:
            self.put(divider, 3, f" {self.top+1}–{self.top+page}/{len(lines)} · PgUp/PgDn ", self.info)
        for y, hint in enumerate(hints, divider + 1):
            self.put(y, 2, hint, self.accent | curses.A_BOLD)
        y = divider + 1 + len(hints)
        self.put(y, 2, "›", self.accent | curses.A_BOLD)
        if busy:
            self.put(y, 5, "Working…", self.info)
            keys = "Ctrl-C interrupt"
        else:
            if not value:
                self.put(y, 5, "Type yes to approve" if review else "Ask about this project or type /", curses.A_DIM)
            else:
                for i, row in enumerate(prompt):
                    self.put(y + i, 5, row)
            keys = "Enter send   Ctrl-O newline   ↑↓ history   PgUp/PgDn scroll   Ctrl-D quit"
            if review:
                keys = "PgDn to review the rest · Esc declines" if more else "Enter confirms · default no · Esc declines"
            elif choices:
                keys = "Tab complete   ↑↓ select   Esc dismiss"
        self.put(rows - 1, 2, keys, self.accent if review else curses.A_DIM)
        win.move(y + line - offset, 5 + column)
        win.refresh()
        return page

    def confirm(self, question):
        try:
            return self.read(question) == "yes"
        except EOFError:
            return False

    def read(self, review=""):
        value = draft = ""
        cursor = selected = 0
        index = len(self.history)
        self.top = 0 if review else None
        fresh = bool(review)
        while True:
            choices = []
            if not review and value.startswith("/") and " " not in value:
                choices = [cmd for cmd in COMMANDS if cmd.startswith(value)]
                choices = choices[selected:] + choices[:selected]
            page = self.draw(value, cursor, review, choices=choices)
            if fresh and page:
                curses.flushinp()  # A queued answer belongs to the previous prompt.
                fresh = False
            key = self.win.get_wch()
            if key == "\x04":
                raise EOFError
            if key == "\x1b":
                block = paste(self.win)
                if review:
                    return ""
                if block is None:
                    value, cursor, selected = "", 0, 0
                elif page:
                    if len(value) + len(block) > MAX_DRAFT:
                        raise Refused("Draft too long. Use at most 16,384 characters.")
                    value = value[:cursor] + block + value[cursor:]
                    cursor += len(block)
                    selected = 0
            elif key == curses.KEY_RESIZE or not page:
                if review:
                    value, cursor, fresh = "", 0, True
            elif key in (curses.KEY_PPAGE, curses.KEY_NPAGE):
                self.top = (self.top or 0) + (page - 1) * (1 if key == curses.KEY_NPAGE else -1)
            elif key in ("\n", "\r", curses.KEY_ENTER):
                if review:
                    return value if (self.top or 0) + page >= len(self.lines) else ""
                if value.strip():
                    self.history.append(value)
                    self.tell("You · " + value)
                    return value
            elif key in (curses.KEY_UP, curses.KEY_DOWN) and not review:
                direction = 1 if key == curses.KEY_DOWN else -1
                if choices and len(choices) > 1:
                    selected = (selected + direction) % len(choices)
                else:
                    if index == len(self.history):
                        draft = value
                    index = max(0, min(len(self.history), index + direction))
                    value = draft if index == len(self.history) else self.history[index]
                    cursor = len(value)
            elif key == "\t" and choices:
                value = choices[0]
                cursor, selected = len(value), 0
            elif key in (curses.KEY_HOME, "\x01"):
                cursor = 0
            elif key in (curses.KEY_END, "\x05"):
                cursor = len(value)
            elif key in (curses.KEY_LEFT, curses.KEY_RIGHT):
                cursor = max(0, min(len(value), cursor + (1 if key == curses.KEY_RIGHT else -1)))
            elif key in (curses.KEY_BACKSPACE, "\x7f", "\b", "\x15", curses.KEY_DC):
                start = 0 if key == "\x15" else max(0, cursor - (key != curses.KEY_DC))
                value = value[:start] + value[cursor + (key == curses.KEY_DC):]
                cursor, selected = start, 0
            elif isinstance(key, str) and (key.isprintable() or (not review and key == "\x0f")):
                if len(value) < MAX_DRAFT:
                    value = value[:cursor] + ("\n" if key == "\x0f" else key) + value[cursor:]
                    cursor += 1
                    selected = 0
