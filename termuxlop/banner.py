# SPDX-License-Identifier: GPL-3.0-only
"""Responsive binary wordmark shared by plain and curses interfaces."""
import os
import shutil
import sys
from . import __version__
from .config import THEMES

# Five-column, seven-row letter masks; spaces are always transparent.
_GLYPHS = {
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
}


def _word(text, y):
    return " ".join("".join(str((i + x + y) % 2) if bit == "1" else " "
                             for x, bit in enumerate(_GLYPHS[letter][y]))
                    for i, letter in enumerate(text))


def _frame(stacked):
    # Slanted lettering and circuit-style corners; all art is ASCII.
    inner = 32 if stacked else 56
    top = "[01010100 01011000]"  # TX in ASCII binary
    bottom = "[01101100 01101111 01110000]"  # lop
    rows = [(("/" + top.center(inner + 2, "-") + "\\", "frame"),)]
    groups = (("TERMU", "main"), ("XLOP", "accent")) if stacked else (("TERMUXLOP", "both"),)
    for index, (word, role) in enumerate(groups):
        if index:
            rows.append((("| " + " " * inner + " |", "frame"),))
        for y in range(7):
            slant = (6 - y) // 2
            art = " " * slant + _word(word, y) + " " * (3 - slant)
            pad = inner - len(art)
            left, right = pad // 2, pad - pad // 2
            if role == "both":
                split = slant + 30
                parts = ((art[:split], "main"), (art[split:], "accent"))
            else:
                parts = ((art, role),)
            rows.append((("| " + " " * left, "frame"), *parts,
                         (" " * right + " |", "frame")))
    rows.append((("\\" + bottom.center(inner + 2, "-") + "/", "frame"),))
    return tuple(rows)


_WIDE = _frame(False)
_STACKED = _frame(True)
LOGO = tuple("".join(text for text, _ in row) for row in _WIDE)
LOGO_WIDTH = len(LOGO[0])


def logo_rows(width, max_rows=None):
    """Return uncolored (text, role) segments, or a compact wordmark."""
    width = max(1, width)
    for rows in (_WIDE, _STACKED):
        if len("".join(text for text, _ in rows[0])) <= width and (
                max_rows is None or len(rows) <= max_rows):
            return rows
    if max_rows is not None and max_rows < 1:
        return ()
    return ((('TERMU'[:width], 'main'), ('XLOP'[:max(0, width - 5)], 'accent')),)


def color(text, rgb):
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ or os.environ.get("TERM") == "dumb":
        return text
    return f"\033[38;2;{rgb}m{text}\033[0m"


def render(theme="ice-blue", width=None):
    width = max(1, width if width is not None else shutil.get_terminal_size((80, 24)).columns)
    blue, ice = THEMES[theme]
    result = []
    for row in logo_rows(width):
        padding = " " * ((width - sum(len(text) for text, _ in row)) // 2)
        result.append(padding + "".join(color(text, ice if role == "accent" else blue)
                                       for text, role in row if text))
    result += ["", f"TERMINAL TOOLKIT v{__version__}"[:width].center(width),
               color("Developed by XLOP.cz"[:width].center(width), ice),
               color("YOUR TERMINAL. YOUR RULES."[:width].center(width), blue)]
    return "\n".join(result)
