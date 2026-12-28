"""Searchable dialogs, ported from the OpenCode TUI. See notices/opencode/LICENSE."""
import curses
from typing import NamedTuple

from .provider import Provider
from .render import fit, width
from .settings import BY_KEY, SETTINGS, THEMES, Setting
from .terminal import choose_model
from .workspace import Refused


class Item(NamedTuple):
    title: str
    description: str = ''
    group: str = ''
    hint: str = ''
    detail: str = ''


ENTER = ('\r', '\n', curses.KEY_ENTER)
BACKSPACE = (curses.KEY_BACKSPACE, '\x7f', '\b', '\x15')


def matches(items, query):
    """Prefer title matches to descriptions, categories and shortcuts."""
    if not query:
        return list(range(len(items)))
    query = query.casefold().strip()
    found = []
    for i, item in enumerate(items):
        name = item.title.casefold().lstrip('/')
        if query in name:
            found.append((0 if query == name else 1 if name.startswith(query) else 2, i))
        elif all(word in ' '.join(item).casefold() for word in query.split()):
            found.append((3, i))
    return [i for _, i in sorted(found)]


def select(ui, title, items, focus=0, *, change=None, value=None, preview=None, help_text=''):
    """Arrow changes stay in the dialog. Enter returns an index for ordinary pickers."""
    query, position = '', focus
    found = matches(items, query)
    while True:
        position %= max(1, len(found))
        current = found[position] if found else None
        if preview and current is not None:
            preview(current)
        ready = ui.frame()
        hits = {}
        x = y = size = height = 0
        if ready:
            ui.header('')
            size = min(80, ui.cols - 4)
            rows = []
            group = ''
            selected = 0
            for i in found:
                item = items[i]
                if not query and item.group and item.group != group:
                    group = item.group
                    rows.append((None, group))
                if i == current:
                    selected = len(rows)
                rows.append((i, ''))
            height = min(18, ui.rows - 9, max(3, len(items) + len({i.group for i in items if i.group})))
            x, y = (ui.cols - size) // 2, (ui.rows - height - 7) // 2
            for n in range(height + 7):
                ui.put(y + n, x, ' ' * size, ui.panel)
            ui.put(y, x + 2, fit(title, size - 17), ui.panel_accent | curses.A_BOLD)
            counter = f'{position + 1 if found else 0}/{len(found)}  esc'
            ui.put(y, x + size - 2 - len(counter), counter, ui.panel_hint)
            shown = fit(query, size - 7)
            ui.put(y + 1, x + 2, '› ' + (shown or 'Search…'), ui.panel if query else ui.panel_hint)
            start = min(max(0, selected - height + 2), max(0, len(rows) - height))
            for n, (index, category) in enumerate(rows[start:start+height], y + 3):
                if index is None:
                    ui.put(n, x + 3, category, ui.panel_info | curses.A_BOLD)
                    continue
                hits[n] = index
                item = items[index]
                active = index == current
                right = fit(value(index) if value else item.hint, size // 3)
                room = size - 6 - width(right)
                label = item.title
                if item.description:
                    label += ' ' * max(2, 16 - width(label)) + item.description
                label = fit(label, room)
                if active:
                    ui.put(n, x + 1, ' ' * (size - 2), ui.selected)
                    ui.put(n, x + 1, '›', ui.selected | curses.A_BOLD)
                ui.put(n, x + 3, label, ui.selected if active else ui.panel)
                ui.put(n, x + size - 2 - width(right), right, ui.selected if active else ui.panel_hint)
            if current is None:
                ui.put(y + 3, x + 3, 'No matches', ui.panel_hint)
            else:
                detail = items[current].detail or items[current].description
                if change and ui.pref.warning:
                    detail = ui.pref.warning
                ui.put(y + height + 4, x + 2, fit(detail, size - 4), ui.panel_hint)
            hint = help_text or '↑↓ move   Enter choose   Esc cancel'
            if change and width(hint) > size - 4:
                hint = '←→ change  Enter select  ^R reset'
            ui.put(y + height + 5, x + 2, fit(hint, size - 4), ui.panel_accent)
            ui.win.move(y + 1, x + 4 + width(shown))
            ui.win.refresh()
        key = ui.dialog_key()
        if key == '\x04':
            raise EOFError
        if key == '\x1b':
            return None
        if not ready:
            continue
        if key == curses.KEY_MOUSE:
            click, wheel = ui.mouse()
            if wheel:
                position = max(0, min(len(found)-1, position + wheel))
            if not click or not x <= click[0] < x + size:
                continue
            if click[1] == y and click[0] >= x + size - 6:
                return None
            if click[1] not in hits:
                continue
            current = hits[click[1]]
            position = found.index(current)
            key = '\n'
        if current is not None and change and key in (*ENTER, curses.KEY_LEFT, curses.KEY_RIGHT, '\x12'):
            change(current, key)
        elif current is not None and key in ENTER:
            return current
        elif key in (curses.KEY_DOWN, '\t', '\x0e', curses.KEY_UP, curses.KEY_BTAB, '\x10'):
            position += -1 if key in (curses.KEY_UP, curses.KEY_BTAB, '\x10') else 1
        elif key in (curses.KEY_HOME, curses.KEY_END):
            position = 0 if key == curses.KEY_HOME else len(found) - 1
        elif key in (curses.KEY_NPAGE, curses.KEY_PPAGE):
            position = max(0, min(len(found)-1, position + (height if key == curses.KEY_NPAGE else -height)))
        elif key in BACKSPACE or (isinstance(key, str) and key.isprintable() and len(query) < 80):
            query = ('' if key == '\x15' else query[:-1]) if key in BACKSPACE else query + key
            found, position = matches(items, query), 0


def themes(ui):
    original = ui.theme

    def preview(index):
        if ui.theme != THEMES[index]:
            ui.theme = THEMES[index]
            ui.colors()

    options = [Item(name, hint='current' if name == original else '') for name in THEMES]
    try:
        index = select(ui, 'Themes', options, THEMES.index(original), preview=preview,
                       help_text='↑↓ preview   Enter apply   Esc restore')
    finally:
        preview(THEMES.index(original))
    if index is not None:
        ui.set_option('theme', THEMES[index])


def settings(ui, focus=0):
    session = ui.session
    options = list(SETTINGS)
    if session is not None:
        group = 'Agent · this run only'
        options += (Setting('plan', 'Mode', group, 'Plan permits only list, read and search', False),
                    Setting('budget', 'Tool limit', group, f'Attempts per request · launch cap {ui.budget or "unlimited"}', ui.budget),
                    Setting('stream', 'Streaming', group, 'Preview text from Chat Completions only', False),
                    Setting('model', 'Model', group, 'Offline tour · exit to connect' if ui.tour else
                            'Open connections · switching clears chats', None))

    def streaming():
        return isinstance(session.provider, Provider) and session.provider.path.endswith('/chat/completions')

    def display(index):
        key = options[index].key
        if key == 'plan':
            return 'Plan' if session.plan else 'Build'
        if key == 'budget':
            return str(session.budget or 'unlimited')
        if key == 'model':
            return ui.model
        if key == 'stream' and not streaming():
            return 'unavailable'
        value = session.provider.stream if key == 'stream' else ui.pref.values[key]
        if type(value) is bool:
            return 'on' if value else 'off'
        return str(value)

    def change(index, event):
        opt = options[index]
        key = opt.key
        reset = event == '\x12'
        direction = -1 if event == curses.KEY_LEFT else 1
        if key == 'theme' and event in ENTER:
            themes(ui)
        elif key in BY_KEY:
            current = opt.values.index(ui.pref.values[key])
            following = current + direction
            if key == 'speed':
                following = max(0, min(following, len(opt.values) - 1))
            ui.set_option(key, opt.default if reset else opt.values[following % len(opt.values)])
        elif key == 'model' and event in ENTER and not ui.tour:
            choose_model(session, '', ui)
        elif key == 'budget':
            if reset:
                session.budget = ui.budget
            elif session.budget is None:
                session.budget = 24
            else:
                limit = max(1, session.budget + direction)
                session.budget = min(ui.budget, limit) if ui.budget is not None else limit
        elif key == 'plan' and not reset:
            session.plan = not session.plan
        elif key == 'stream' and streaming():
            session.provider.stream = False if reset else not session.provider.stream

    title = 'Settings · ' + ('local' if ui.pref.directory and not ui.pref.warning else 'this run only')
    return select(ui, title, [Item(s.title, group=s.category, detail=s.description) for s in options], focus,
                  value=display, change=change, help_text='↑↓ move  ←→ change  Enter select  Ctrl-R reset')


def tasks(ui):
    from .terminal import command
    current = 0
    while True:
        tasks = ui.session.tasks
        options = [Item(('✓ ' if done else '○ ') + text, hint=str(i)) for i, (done, text) in enumerate(tasks, 1)]
        options.append(Item('+ Add a task'))
        index = select(ui, 'Tasks · this run only', options, current, help_text='Enter toggle or add   Esc close')
        if index is None:
            return
        if index == len(tasks):
            if len(tasks) >= 24:
                raise Refused('This checklist already has 24 tasks.')
            text = ui.field('Add task', 'Task description', 'Local checklist · up to 512 characters')
            if text:
                command(ui.session, '/todo ' + text, ui)
        else:
            done, text = tasks[index]
            tasks[index] = (not done, text)
        current = index
