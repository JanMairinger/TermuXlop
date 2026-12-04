# SPDX-License-Identifier: GPL-3.0-only
import os
import shutil
import sys
from . import __version__
from .config import THEMES

LOGO = (
    "▄▄▄▄▄▄▄ ▄▄▄▄▄▄ ▄▄▄▄▄  ▄    ▄ ▄    ▄ ▄    ▄ ▄       ▄▄▄▄  ▄▄▄▄▄",
    "   █    █      █   ▀█ ██  ██ █    █  █  █  █      ▄▀  ▀▄ █   ▀█",
    "   █    █▄▄▄▄▄ █▄▄▄▄▀ █ ██ █ █    █   ██   █      █    █ █▄▄▄█▀",
    "   █    █      █   ▀▄ █ ▀▀ █ █    █  ▄▀▀▄  █      █    █ █",
    "   █    █▄▄▄▄▄ █    ▀ █    █ ▀▄▄▄▄▀ ▄▀  ▀▄ █▄▄▄▄▄  █▄▄█  █",
)
LOGO_WIDTH = max(map(len, LOGO))
SPLIT = 36

def color(text, rgb):
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ or os.environ.get("TERM") == "dumb":
        return text
    return f"\033[38;2;{rgb}m{text}\033[0m"

def render(theme="ice-blue", width=None):
    width = max(1, width if width is not None else shutil.get_terminal_size((80, 24)).columns)
    blue, ice = THEMES[theme]
    result = [color("━" * width, blue), ""]
    if width >= LOGO_WIDTH:
        padding = " " * ((width - LOGO_WIDTH) // 2)
        for line in LOGO:
            line = line.ljust(LOGO_WIDTH)
            result.append(padding + color(line[:SPLIT], blue) + color(line[SPLIT:], ice))
    else:
        text = "TERMUXLOP"
        result.append(" " * max(0, (width-len(text))//2) + color(text[:5], blue) + color(text[5:], ice))
    result += ["", color("━" * width, blue),
               f"TERMINAL TOOLKIT v{__version__}".center(width),
               color("Developed by XLOP.cz".center(width), ice),
               "", color("YOUR TERMINAL. YOUR RULES.".center(width), blue)]
    return "\n".join(result)
