"""Read-only session information and edit inspection, separate from approval input."""
import curses
from itertools import zip_longest

from .provider import Astra, Provider
from .render import fit, flow, width, wrap
from .session import count
from .terminal import test_tools_available, visible

PAGES = ('Session', 'Activity', 'Context', 'Checks', 'Keys', 'About')


def sections(ui, page):
    session = ui.session
    state, workspace = session.state, session.workspace
    provider = session.provider
    if page == 'Session':
        protocol = 'Scripted · no network'
        if isinstance(provider, Provider):
            protocol = ('Messages' if provider.path.endswith('/v1/messages') else
                        'Responses' if provider.path.endswith('/responses') else 'Chat Completions')
            protocol += ' · streaming' if provider.stream else ' · complete replies'
        elif isinstance(provider, Astra):
            protocol = 'Stateless generation · complete replies'
        yield 'Workspace', [str(workspace.root), f'{count(len(ui.chats)+1, "open chat")} · {count(len(workspace.undo_stack), "session edit")}',
                            f'{sum(done for done, _ in session.tasks)}/{len(session.tasks)} tasks done']
        yield 'Model', ([ui.model, protocol] if ui.tour else
                        [f'{ui.model} · {provider.host}', protocol, 'No connection probe · /models to switch'])
        mode = 'Plan · list, read, search' if session.plan else 'Build · edits and tests require review'
        yield 'Agent', [mode, f'{session.budget or "unlimited"} attempts per request · launch cap {ui.budget or "unlimited"}',
                        'Approvals require typed yes. No shell tool.']
        usage = [session.status()]
        if session.tokens is not None and all('input_tokens' in phase['counts'] and 'output_tokens' in phase['counts']
                                              for phase in session.phases):
            incoming = sum(phase['counts']['input_tokens'] for phase in session.phases)
            outgoing = sum(phase['counts']['output_tokens'] for phase in session.phases)
            usage.append(f'{incoming:,} input · {outgoing:,} output')
        yield 'Last request', usage
        yield 'Preferences', [ui.pref.warning or (str(ui.pref.directory / 'cli.json') if ui.pref.directory else 'This run only')]
    elif page == 'Activity':
        yield 'Requests · newest first · last 32', list(reversed(session.recent)) or ['No requests yet.']
        yield 'Tool attempts · newest first · last 96', list(reversed(session.outcomes)) or ['No tool attempts yet.']
    elif page == 'Context':
        history = session.history
        yield 'Current chat', [f'{sum(m["role"] == "user" for m in history)} completed turns · '
                               f'{sum(m["role"] == "tool" for m in history)} tool results',
                               'Switching chats keeps completed dialogue only. Chats expire on exit.']
        yield 'Project memory', [f'{len(state.notes)} saved notes sent with each request · /memory',
                                 f'{len(state.skills)} saved skills sent only on /use · /skills',
                                 'The model may receive visible files and test output.']
        yield f'Read snapshots · {len(workspace.seen)}/128', [
            f'{path} · {len(file.text.encode())} bytes' for path, file in workspace.seen.items()
        ] or ['No cached reads.']
    elif page == 'Checks':
        yield 'Local checks', ['Native replay passed at startup · /check to run again',
                               'AnTT dispatch model enabled' if session.policy.verify else 'Native replay only',
                               f'{len(state.cases)} dispatch cases · {len(state.conflicts)} conflicts · {len(state.stalls)} read stalls',
                               f'Read guard pauses after {3 if state.early else 4} identical rounds.']
        yield 'Python tests', [('Bubblewrap tools available · namespaces untested' if test_tools_available() else
                                'Bubblewrap tools unavailable · no host fallback'),
                               'Reviewed Python snapshot · unittest discovery · 15 s limit']
        yield 'Agent unproved', ['Replay checks decisions. AnTT checks statements about a dispatch model.',
                                 'The terminal, file operations, provider and OS remain trusted.',
                                 'Inspect generated changes and test output. Use disposable projects.']
    elif page == 'Keys':
        yield 'Workspace', ['Ctrl-P  Commands     F2  Settings     F3  Dashboard',
                            'Tab  Models     Shift-Tab  Plan / Build     @  Files',
                            'Ctrl-B  Sidebar     Ctrl-T  Theme     Ctrl-Y  Tool details',
                            'Ctrl-F  Find in chat     F4  Session diffs     /tasks  Checklist']
        yield 'Chats', ['Ctrl-X then N  New     L  List     1–7  Select tab',
                        '/rename TITLE     /close     /clear clears all chats']
        yield 'Input', ['Ctrl-O  Newline     Ctrl-U  Clear to left     ↑↓  History',
                        'PgUp/PgDn  Scroll     Esc  Cancel     Ctrl-D  Exit']
        yield 'Review', ['Page through the entire proposal, then type yes and Enter.',
                         'Esc declines. Ctrl-C interrupts. Applied edits remain on disk.']
    else:
        yield 'OpenRattle · experimental', ['Independent Rattle coding agent · Apache-2.0',
                                            'github.com/Zdgsd/OpenRattle']
        yield 'OpenCode · MIT License', ['Copyright (c) 2025 opencode', 'github.com/anomalyco/opencode · f6527bae',
                                       'Adapted settings, picker, tabs, footer and color palettes.',
                                       'License: notices/opencode/LICENSE']
        yield 'Execution', ['OpenRattle runs the tools, reviews and policy checks.',
                            'The optional Astra adapter uses OpenCode for model replies only.',
                            'No official affiliation with OpenCode.']


def scroll(key, top, height, last, wheel):
    if key == curses.KEY_HOME:
        return 0
    if key == curses.KEY_END:
        return last
    steps = {curses.KEY_PPAGE: 1-height, curses.KEY_NPAGE: height-1, 'j': 1, 'k': -1,
             curses.KEY_DOWN: 1, curses.KEY_UP: -1}
    return max(0, min(last, top + steps.get(key, wheel)))


def panel_input(ui):
    key = ui.dialog_key()
    if key == '\x04':
        raise EOFError
    if key == '\x1b':
        return 'q', None, 0
    if key == curses.KEY_MOUSE:
        return key, *ui.mouse()
    return key, None, 0


def dashboard(ui, page='Session'):
    index, top = PAGES.index(page), 0
    while True:
        if not ui.frame():
            if panel_input(ui)[0] == 'q':
                return
            continue
        size = min(90, ui.cols - 4)
        x = (ui.cols - size) // 2
        height = ui.rows - 6
        ui.put(0, x, '◆ Dashboard', ui.accent | curses.A_BOLD)
        ui.put(0, x + size - 9, 'Esc close', ui.muted)
        hits = {}
        pos = x
        for i, name in enumerate(PAGES):
            label = f' {name} ' if size >= 56 else f' {i+1} '
            ui.put(2, pos, label, ui.selected if i == index else ui.panel)
            hits.update(dict.fromkeys(range(pos, pos + len(label)), i))
            pos += len(label)
        if size < 56:
            ui.put(2, pos+2, PAGES[index], ui.info | curses.A_BOLD)
        lines = []
        for title, values in sections(ui, PAGES[index]):
            lines.append([(title, ui.accent | curses.A_BOLD)])
            for value in values:
                for line in visible(value).split('\n'):
                    lines.extend(flow([(line, ui.normal)], size))
            lines.append([])
        last = max(0, len(lines)-height)
        top = min(top, last)
        for row, line in enumerate(lines[top:top+height], 4):
            if line:
                ui.put(row, x, line[0][0], line[0][1])
        ui.put(ui.rows-1, x, f'←→ Tab pages   ↑↓ scroll   {top+1}–{min(top+height,len(lines))}/{len(lines)}', ui.muted)
        ui.win.move(2, next(col for col, idx in hits.items() if idx == index))
        ui.win.refresh()
        key, click, wheel = panel_input(ui)
        if key == 'q' or (click and click[1] == 0 and click[0] >= x + size - 9):
            return
        if click and click[1] == 2 and click[0] in hits:
            index, top = hits[click[0]], 0
        elif key in ('\t', curses.KEY_RIGHT, curses.KEY_LEFT, curses.KEY_BTAB):
            index = (index + (-1 if key in (curses.KEY_LEFT, curses.KEY_BTAB) else 1)) % len(PAGES)
            top = 0
        elif isinstance(key, str) and key in '123456':
            index, top = int(key)-1, 0
        else:
            top = scroll(key, top, height, last, wheel)


def split_rows(lines):
    """Pair removed and added blocks, keeping newline markers on the affected side."""
    left, right = [], []
    for line in lines:
        if line.startswith('-'):
            left.append(line)
        elif line.startswith('+'):
            right.append(line)
        elif line.startswith('\\') and (left or right):
            (right if right else left).append(line)
        else:
            yield from zip_longest(left, right, fillvalue='')
            left.clear()
            right.clear()
            yield line, line
    yield from zip_longest(left, right, fillvalue='')


def diff_lines(preview, columns, split):
    src = visible(preview).split('\n')[1:]
    lines, hunks = [], []
    for left, right in split_rows(src) if split else ((line, '') for line in src):
        if left.startswith('@@'):
            hunks.append(len(lines))
        lines.extend(zip_longest(wrap(left, columns), wrap(right, columns), fillvalue=''))
    return lines, hunks


def diff(ui):
    changes = ui.session.workspace.undo_stack
    if not changes:
        ui.tell('No session edits. /diff shows applied edits still available to undo.')
        return
    index, top = len(changes)-1, 0
    layout = ui.pref.values['diff']
    cached, lines, hunks = None, [], []
    while True:
        if not ui.frame():
            if panel_input(ui)[0] == 'q':
                return
            continue
        height = ui.rows - 6
        tree = ui.cols >= 112 and ui.pref.values['tree']
        x = 30 if tree else 2
        size = ui.cols - x - 2
        split = layout != 'unified' and size >= (82 if layout == 'auto' else 64)
        columns = (size-3)//2 if split else size
        if cached != (index, columns, split):
            cached = index, columns, split
            lines, hunks = diff_lines(changes[index].preview(), columns, split)
        last = max(0, len(lines)-height)
        top = min(top, last)
        heading = f'Session edits  {index+1}/{len(changes)}  ·  {"split" if split else "unified"}'
        ui.put(0, 2, heading, ui.accent | curses.A_BOLD)
        ui.put(0, ui.cols-11, 'Esc close', ui.muted)
        ui.put(2, x, fit(visible(changes[index].path), size), ui.normal | curses.A_BOLD)
        start = max(0, index - height + 1)
        if tree:
            ui.put(2, 2, 'Applied changes', ui.info | curses.A_BOLD)
            for i, change in enumerate(changes[start:start+height], start):
                label = f' {i+1:2}  ' + fit(visible(change.path), 19)
                ui.put(4+i-start, 2, label + ' ' * (25-width(label)), ui.selected if i == index else ui.panel)
        for y, pair in enumerate(lines[top:top+height], 4):
            if split:
                ui.put(y, x+columns+1, '│', ui.muted)
            for i, text in enumerate(pair):
                style = {'+': ui.add, '-': ui.remove, '@': ui.info, '\\': ui.muted}.get(text[:1], ui.normal)
                ui.put(y, x+i*(columns+3), text, style, columns)
        keys = 'n/p edit   [/] hunk   u layout   ↑↓ scroll   PgUp/PgDn   q close'
        if ui.cols < 70:
            keys = 'n/p edit  [/] hunk  u layout  ↑↓  q close'
        ui.put(ui.rows-2, x, f'Read only · {top+1 if lines else 0}–{min(top+height,len(lines))}/{len(lines)}', ui.muted)
        ui.put(ui.rows-1, 2, keys, ui.muted)
        ui.win.move(2, x)
        ui.win.refresh()
        key, click, wheel = panel_input(ui)
        if key == 'q' or (click and click[1] == 0 and click[0] >= ui.cols-11):
            return
        if click and tree and 2 <= click[0] < 27 and 4 <= click[1] < 4 + min(height, len(changes)-start):
            index, top = start + click[1] - 4, 0
        elif key in ('n', 'p', curses.KEY_LEFT, curses.KEY_RIGHT):
            index = (index + (-1 if key in ('p', curses.KEY_LEFT) else 1)) % len(changes)
            top = 0
        elif key == 'u':
            layout, top = ('unified' if split else 'split'), 0
        elif key == ']':
            top = min(last, next((i for i in hunks if i > top), last))
        elif key == '[':
            top = next((i for i in reversed(hunks) if i < top), 0)
        else:
            top = scroll(key, top, height, last, wheel)
