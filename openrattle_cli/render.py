"""Small, non-executing text renderer. Only model prose goes through Markdown."""
import curses
import re
import unicodedata


def cells(ch):
    if unicodedata.combining(ch):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ('W', 'F') else 1


def width(text):
    return len(text) if text.isascii() else sum(map(cells, text))


def wrap(text, columns):
    """Preserve blank lines, leading spaces and every character of a reviewed diff."""
    for line in text.split('\n'):
        start = used = 0
        for i, ch in enumerate(line):
            size = cells(ch)
            if used + size > columns:
                yield line[start:i]
                start, used = i, 0
            used += size
        yield line[start:]


def fit(text, columns):
    if columns <= 0:
        return ''
    if width(text) <= columns:
        return text
    return next(wrap(text, columns - 1)) + '…'


INLINE = re.compile(r'(`[^`\n]+`|\*\*[^*\n]+\*\*)')
CODE = re.compile(r'''(\#.*|//.*|"[^"\n]*"|'[^'\n]*'|\b(?:as|async|await|class|const|def|else|export|false|fn|'''
                  r'''for|from|function|if|import|in|let|match|mut|new|pub|return|self|true|use|var|while|\d+)\b)''')


def markdown(text, style):
    """Yield rows of (text, curses attribute) pairs. Links and escape codes are never activated."""
    fence = False
    for i, line in enumerate(text.split('\n')):
        row = [('Model · ', style.info | curses.A_BOLD)] if not i else []
        if line.lstrip().startswith('```'):
            fence = not fence
            label = line.lstrip()[3:].strip() or 'code'
            row.append((f'╭─ {label}' if fence else '╰─', style.muted))
        elif fence:
            row.append(('│  ', style.muted))
            for n, token in enumerate(CODE.split(line)):
                color = style.normal
                if n % 2:
                    if token.startswith(('#', '//')):
                        color = style.muted
                    elif token.startswith(('"', "'")):
                        color = style.add
                    else:
                        color = style.info if token.isnumeric() else style.accent
                if token:
                    row.append((token, color))
        else:
            heading = re.match(r'^#{1,6}\s+', line)
            if heading:
                line = line[heading.end():]
            line = re.sub(r'^(\s*)[-*] ', r'\1• ', line)
            for n, token in enumerate(INLINE.split(line)):
                color = style.normal | curses.A_BOLD if heading else style.normal
                if n % 2:
                    if token.startswith('`'):
                        token, color = token[1:-1], style.accent
                    else:
                        token, color = token[2:-2], style.normal | curses.A_BOLD
                if token:
                    row.append((token, color))
        yield row


def flow(row, columns):
    """Lay out styled fragments using terminal cells, breaking prose at spaces when possible."""
    line, used = [], 0
    for text, color in row:
        for token in re.findall(r'\S+|\s+', text):
            size = width(token)
            if used and used + size > columns and size <= columns:
                yield line
                line, used = [], 0
            if size > columns:
                if line:
                    yield line
                parts = list(wrap(token, columns))
                for part in parts[:-1]:
                    yield [(part, color)]
                token, line, used = parts[-1], [], 0
                size = width(token)
            if line and line[-1][1] == color:
                line[-1] = (line[-1][0] + token, color)
            else:
                line.append((token, color))
            used += size
    yield line
