# SPDX-License-Identifier: GPL-3.0-only
"""Responsive binary wordmark shared by plain and curses interfaces."""
import os
import shutil
import sys
from . import __version__
from .config import THEMES

# Upright, five-row letters with double-width strokes where space allows.
_GLYPHS = {
    "T": ("11111", "00100", "00100", "00100", "00100"),
    "E": ("11111", "10000", "11110", "10000", "11111"),
    "R": ("11110", "10001", "11110", "10100", "10011"),
    "M": ("10001", "11011", "10101", "10001", "10001"),
    "U": ("10001", "10001", "10001", "10001", "01110"),
    "X": ("10001", "01010", "00100", "01010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "11111"),
    "O": ("01110", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "11110", "10000", "10000"),
}


def _word(text, y, scale):
    return "  ".join("".join(
        ("01" if y % 2 == 0 else "10") if scale == 2 and bit == "1"
        else str((i + x + y) % 2) if bit == "1"
        else " " * scale
        for x, bit in enumerate(_GLYPHS[letter][y]))
        for i, letter in enumerate(text))


def _frame(stacked, scale):
    def word_width(n):
        return n * 5 * scale + (n - 1) * 2

    inner = word_width(5 if stacked else 9)
    top = "[01010100 01011000]"
    bottom = "[01101100 01101111 01110000]"
    rows = [(("/" + top.center(inner + 2, "-") + "\\", "frame"),)]
    groups = (("TERMU", "main"), ("XLOP", "accent")) if stacked else (("TERMUXLOP", "both"),)
    for index, (word, role) in enumerate(groups):
        if index:
            rows.append((("| " + " " * inner + " |", "frame"),))
        for y in range(5):
            art = _word(word, y, scale)
            pad = inner - len(art)
            left, right = pad // 2, pad - pad // 2
            if role == "both":
                split = word_width(5) + 2
                parts = ((art[:split], "main"), (art[split:], "accent"))
            else:
                parts = ((art, role),)
            rows.append((("| " + " " * left, "frame"), *parts,
                         (" " * right + " |", "frame")))
    rows.append((("\\" + bottom.center(inner + 2, "-") + "/", "frame"),))
    return tuple(rows)


_WIDE = _frame(False, 2)
_STACKED = _frame(True, 2)
_COMPACT = _frame(True, 1)
LOGO = tuple("".join(text for text, _ in row) for row in _WIDE)
LOGO_WIDTH = len(LOGO[0])


def logo_rows(width, max_rows=None):
    """Return uncolored (text, role) segments, or a compact wordmark."""
    width = max(1, width)
    for rows in (_WIDE, _STACKED, _COMPACT):
        if len("".join(text for text, _ in rows[0])) <= width and (
                max_rows is None or len(rows) <= max_rows):
            return rows
    if max_rows is not None and max_rows < 1:
        return ()
    return ((('TERMU'[:width], 'main'), ('XLOP'[:max(0, width - 5)], 'accent')),)


def _emblem():
    """Rasterize two diagonal ribbons into 2×4-dot terminal cells."""
    dots = ((1,8),(2,16),(4,32),(64,128))
    rows = []
    for y in range(0,16,4):
        row = []
        for x in range(0,22,2):
            mask = 0
            role = "accent"
            for dy, pair in enumerate(dots):
                for dx, bit in enumerate(pair):
                    u, v = x+dx, y+dy
                    if 15 <= u+v <= 21:
                        mask |= bit
                        role = "main"
                    elif 0 <= u-v <= 5 and abs(u+v-18) >= 7:
                        mask |= bit
            row.append((chr(0x2800+mask) if mask else " ",role))
        rows.append(tuple(row))
    return tuple(rows)


_EMBLEM = _emblem()


def wordmark(width, height=9):
    """Keep the product name intact even on small mobile screens."""
    name = (("TermuXlop"[:max(0,width)], "normal"),)
    if height < 5 or width < 11:
        return (name,)
    return (*_EMBLEM, name)


def color(text, rgb, bold=False):
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ or os.environ.get("TERM") == "dumb":
        return text
    return f"\033[{'1;' if bold else ''}38;2;{rgb}m{text}\033[0m"


def render(theme="ice-blue", width=None):
    width = max(1, width if width is not None else shutil.get_terminal_size((80, 24)).columns)
    blue, ice = THEMES[theme]
    if theme == "hi-tech":
        lines = []
        inks = {"main":blue, "accent":ice, "normal":"226;240;255"}
        rows = wordmark(width)
        for row in rows:
            padding = " "*((width-sum(len(text) for text,_ in row))//2)
            lines.append(padding+"".join(color(text,inks[role],role=="normal") for text,role in row))
        lines.append(color(("v"+__version__)[:width].center(width),ice))
        return "\n".join(lines)
    ink = {"ice-blue": "92;210;255", "matrix": "85;255;135"}.get(theme, blue)
    result = []
    for row in logo_rows(width):
        padding = " " * ((width - sum(len(text) for text, _ in row)) // 2)
        result.append(padding + "".join(color(text, ice if role == "accent" else ink if role == "main" else blue,
                                            bold=role != "frame")
                                       for text, role in row if text))
    result += ["", f"TERMINAL TOOLKIT v{__version__}"[:width].center(width),
               color("Developed by XLOP.cz"[:width].center(width), ice),
               color("YOUR TERMINAL. YOUR RULES."[:width].center(width), blue)]
    return "\n".join(result)
