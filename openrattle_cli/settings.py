"""Terminal-only preferences. Adapted from OpenCode dialog-config.tsx; see notices/opencode/LICENSE."""
import fcntl
import json
import os
import secrets
import stat
from pathlib import Path
from typing import NamedTuple

from benchmark.replay import require, unique_fields

# OpenCode packages/tui/src/theme/assets at f6527bae. In order: background,
# backgroundPanel, text, textMuted, primary, secondary, success, error.
PALETTES = {
    'opencode': ('0a0a0a 141414 eeeeee 808080 fab283 5c9cf5 7fd88f e06c75',
                 'ffffff fafafa 1a1a1a 8a8a8a 3b7dd8 7b5bb6 3d9a57 d1383d'),
    'catppuccin': ('1e1e2e 181825 cdd6f4 9399b2 89b4fa cba6f7 a6e3a1 f38ba8',
                   'eff1f5 e6e9ef 4c4f69 7c7f93 1e66f5 8839ef 40a02b d20f39'),
    'gruvbox': ('282828 3c3836 ebdbb2 928374 83a598 d3869b b8bb26 fb4934',
                'fbf1c7 ebdbb2 3c3836 7c6f64 076678 8f3f71 79740e 9d0006'),
    'nord': ('2e3440 3b4252 eceff4 8b95a7 88c0d0 81a1c1 a3be8c bf616a',
             'eceff4 e5e9f0 2e3440 3b4252 5e81ac 81a1c1 a3be8c bf616a'),
    'solarized': ('002b36 073642 839496 586e75 268bd2 6c71c4 859900 dc322f',
                  'fdf6e3 eee8d5 657b83 93a1a1 268bd2 6c71c4 859900 dc322f'),
    'tokyonight': ('1a1b26 1e2030 c8d3f5 828bb8 82aaff c099ff c3e88d ff757f',
                   'e1e2e7 d5d6db 3760bf 8990a3 2e7de9 9854f1 587539 f52a65'),
}
THEMES = ('openrattle', *PALETTES, 'terminal')


def palette(name, mode):
    if name == 'terminal':
        return -1, -1, -1, -1, 3, 6, 2, 1
    if name == 'openrattle':
        return (233, 235, 230, 247, 209, 110, 114, 203) if mode == 'dark' else (255, 253, 234, 241, 166, 25, 28, 124)
    # Map sRGB to the closest xterm cube or gray. Avoid configurable ANSI slots.
    levels = (0, 95, 135, 175, 215, 255)
    colors = [(r, g, b) for r in levels for g in levels for b in levels] + [(v, v, v) for v in range(8, 239, 10)]
    result = []
    for color in PALETTES[name][mode == 'light'].split():
        rgb = bytes.fromhex(color)
        result.append(16 + min(range(len(colors)), key=lambda i: sum((a-b)**2 for a, b in zip(colors[i], rgb))))
    if result[0] == result[1]:
        result[1] = 236 if mode == 'dark' else 254
    return tuple(result)


class Setting(NamedTuple):
    key: str
    title: str
    category: str
    description: str
    default: object
    values: tuple = (False, True)


SETTINGS = (
    Setting('theme', 'Theme', 'Appearance', 'Color theme used across the interface', 'openrattle', THEMES),
    Setting('mode', 'Color mode', 'Appearance', 'Dark or light variant of a built-in theme', 'dark', ('dark', 'light')),
    Setting('animations', 'Animations', 'Appearance', 'Animate the model activity indicator', True),
    Setting('sidebar', 'Sidebar', 'Session', 'Show the sidebar when there is room', 'auto', ('hide', 'auto')),
    Setting('scrollbar', 'Scrollbar', 'Session', 'Show a position indicator next to the chat', True),
    Setting('markdown', 'Markdown', 'Session', 'Render chat Markdown or show its source', 'rendered', ('source', 'rendered')),
    Setting('details', 'Tool details', 'Session', 'Expand read, search and list excerpts', False),
    Setting('tabs', 'Session tabs', 'Session', 'Auto shows the tab bar for two or more chats', 'auto', ('auto', 'on', 'off')),
    Setting('diff', 'Diff layout', 'Diffs', 'View saved edits side by side or in one column', 'auto', ('auto', 'split', 'unified')),
    Setting('tree', 'File list', 'Diffs', 'Show an edit list on wide screens in /diff', True),
    Setting('mouse', 'Mouse', 'Input', 'Capture the wheel and clicks in menus and tabs', True),
    Setting('speed', 'Scroll speed', 'Input', 'Lines per wheel step', 3, tuple(range(1, 11))),
    Setting('hints', 'Shortcut hints', 'Input', 'Show shortcuts below the prompt', True),
    Setting('bell', 'Review bell', 'Alerts', 'Ring the terminal bell on approval requests', False),
)
BY_KEY = {s.key: s for s in SETTINGS}
DEFAULTS = {s.key: s.default for s in SETTINGS}


def read_options(directory):
    info = os.fstat(directory)
    require(info.st_uid == os.getuid() and not info.st_mode & 0o077, 'private directory required')
    try:
        fd = os.open('cli.json', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    except FileNotFoundError:
        return {}
    with os.fdopen(fd, 'rb') as f:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1
                and not info.st_mode & 0o077, 'private file required')
        raw = f.read(8193)
    require(len(raw) <= 8192, 'settings too large')
    data = json.loads(raw, object_pairs_hook=unique_fields)
    require(isinstance(data, dict) and all(k in BY_KEY and type(v) is type(DEFAULTS[k]) and v in BY_KEY[k].values
                                           for k, v in data.items()), 'invalid terminal settings')
    return data


class Preferences:
    """Only the explicit UI options above can be written. Tours have no backing file."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW

    def __init__(self, root=None):
        self.directory = None
        self.warning = ''
        self.values = dict(DEFAULTS)
        if root is not None:
            try:
                base = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
                require(base.is_absolute(), 'absolute directory required')
                path = base.resolve() / 'openrattle'
                require(not path.is_relative_to(root) and not root.is_relative_to(path), 'settings inside project')
                self.directory = path
                fd = os.open(path, self.flags)
                try:
                    self.values.update(read_options(fd))
                finally:
                    os.close(fd)
            except FileNotFoundError:
                pass
            except (OSError, ValueError, RuntimeError):
                self.warning = 'Settings not saved · check cli.json and permissions'
        theme = os.environ.get('OPENRATTLE_THEME')
        if theme in THEMES:
            self.values['theme'] = theme
        elif theme in ('paper', 'charcoal'):
            self.values.update(theme='openrattle', mode='light' if theme == 'paper' else 'dark')

    def set(self, key, value):
        require(key in BY_KEY and type(value) is type(DEFAULTS[key]) and value in BY_KEY[key].values, 'invalid setting')
        self.values[key] = value
        if self.directory is None or self.warning:
            return
        try:
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            directory = os.open(self.directory, self.flags)
            try:
                fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
                options = read_options(directory)
                if DEFAULTS[key] == value:
                    options.pop(key, None)
                else:
                    options[key] = value
                name = '.cli-' + secrets.token_hex(12)
                fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
                try:
                    with os.fdopen(fd, 'w', encoding='ascii') as f:
                        json.dump(options, f, indent=2, sort_keys=True)
                        f.write('\n')
                        f.flush()
                        os.fsync(f.fileno())
                    os.replace(name, 'cli.json', src_dir_fd=directory, dst_dir_fd=directory)
                    os.fsync(directory)
                except BaseException:
                    try:
                        os.unlink(name, dir_fd=directory)
                    except FileNotFoundError:
                        pass
                    raise
            finally:
                os.close(directory)
        except (OSError, ValueError, RuntimeError):
            self.warning = 'Settings not saved · check cli.json and permissions'
