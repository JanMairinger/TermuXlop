# SPDX-License-Identifier: GPL-3.0-only
"""Compact BIOS-style Docker tables for small terminals."""
import os
import shutil
import sys
import unicodedata
from .banner import color
from .config import THEMES

WHITE = "235;235;235"
GREEN = "55;220;115"
GRAY = "150;150;150"
RED = "255;75;75"
AMBER = "255;185;50"

def tr(lang, en, cs):
    return cs if lang == "cs" else en

def cells(text):
    # Avoid wide, combining, or control characters breaking column alignment.
    return "".join(c if c.isprintable() and not unicodedata.combining(c)
                   and unicodedata.east_asian_width(c) not in ("W", "F")
                   else "?" for c in str(text))

def fit(text, width):
    text = cells(text)
    if len(text) > width:
        text = text[:max(0, width-1)] + "…" if width else ""
    return text.ljust(width)

def status(row):
    state = row["state"]
    text = row["status"].lower()
    if state == "running":
        if "(unhealthy)" in text:
            return "UNHEALTHY", RED
        if "(health: starting)" in text:
            return "STARTING", AMBER
        if "(healthy)" in text:
            return "HEALTHY", GREEN
        return "RUNNING", GREEN
    return {"exited": ("EXITED", GRAY), "dead": ("DEAD", RED),
            "paused": ("PAUSED", AMBER), "restarting": ("RESTART", AMBER),
            "created": ("CREATED", GRAY), "removing": ("REMOVING", AMBER)
            }.get(state, ("UNKNOWN", GRAY))

def counts(rows):
    return {
        "total": len(rows),
        "running": sum(r["state"] == "running" for r in rows),
        "exited": sum(r["state"] == "exited" for r in rows),
        "healthy": sum(status(r)[0] == "HEALTHY" for r in rows),
        "unhealthy": sum(status(r)[0] == "UNHEALTHY" for r in rows),
    }

def clear():
    if sys.stdout.isatty() and os.environ.get("TERM") != "dumb":
        print("\033[2J\033[H", end="", flush=True)

def panel(lines, theme, width=None):
    primary, accent = THEMES[theme]
    width = max(4, width if width is not None else shutil.get_terminal_size((66, 24)).columns - 1)
    inner = width - 2
    border = lambda t: color(t, primary)
    if theme == "hi-tech":
        return "\n".join([border("◢ "+fit(line,inner)) if i==0 else color("  "+fit(line,inner),WHITE)
                          for i,line in enumerate(lines)] + [color("─"*width,accent)])
    result = [border("╔" + "═"*inner + "╗")]
    for i, line in enumerate(lines):
        result.append(border("║") + color(fit(line, inner), accent if i == 0 else WHITE) + border("║"))
    result.append(border("╚" + "═"*inner + "╝"))
    return "\n".join(result)

def table(rows, lang, theme="ice-blue", page=0, size=10, width=65):
    primary, accent = THEMES[theme]
    width = max(4, width)
    size = max(1, size)
    pages = max(1, (len(rows)+size-1)//size)
    page = max(0, min(page, pages-1))
    first = page*size
    summary = counts(rows)
    out = [panel([" DOCKER / " + tr(lang, "CONTAINERS", "KONTEJNERY"),
                  f" ALL {summary['total']} | RUN {summary['running']} | EXIT {summary['exited']}",
                  f" HEALTHY {summary['healthy']} | UNHEALTHY {summary['unhealthy']}"], theme, width)]
    if not rows:
        out.append(tr(lang, "No containers", "Žádné kontejnery"))
        return "\n".join(out)
    # Reserve one terminal column to avoid triggering automatic wrapping.
    number = max(2, len(str(len(rows))))
    state = 9
    detail = 19 if width >= 60 + max(0, number-2) else 0
    name = width - number - state - 4 - (detail+1 if detail else 0)
    if name < 6:
        for i, r in enumerate(rows[first:first+size], first+1):
            tag, rgb = status(r)
            out.append(color(fit(f"{i:02} {tag}", width), rgb))
            out.append(fit(r["name"], width))
    else:
        widths = [number, state, name] + ([detail] if detail else [])
        def rule(left, cross, right, char):
            return color(left + cross.join(char*w for w in widths) + right, primary)
        def row(values, colors):
            return color("│", primary) + color("│", primary).join(
                color(fit(v, w), rgb) for v, w, rgb in zip(values, widths, colors)) + color("│", primary)
        out.append(rule("┌", "┬", "┐", "─"))
        headers = ["#", "STATE", tr(lang, "CONTAINER", "KONTEJNER")] + (["STATUS"] if detail else [])
        out.append(row(headers, [accent]*len(widths)))
        out.append(rule("├", "┼", "┤", "─"))
        for i, r in enumerate(rows[first:first+size], first+1):
            tag, rgb = status(r)
            out.append(row([f"{i:0{number}d}", tag, r["name"]] + ([r["status"]] if detail else []),
                           [accent, rgb, WHITE] + ([GRAY] if detail else [])))
        out.append(rule("└", "┴", "┘", "─"))
    out.append(color(fit(f" {first+1}-{min(first+size,len(rows))}/{len(rows)} | {tr(lang,'Page','Strana')} {page+1}/{pages}", width), accent))
    return "\n".join(out)

def browse(rows, lang, theme, select_action=False):
    """Page locally over one snapshot; return a row only when selecting for an action."""
    page = 0
    dimensions = shutil.get_terminal_size((66, 24))
    width = max(4, dimensions.columns-1)
    size = max(1, min(10, dimensions.lines-15))
    pages = max(1, (len(rows)+size-1)//size)
    while True:
        clear()
        print(table(rows, lang, theme, page, size, width))
        if not rows:
            input(tr(lang, "Enter to return: ", "Enter = zpět: "))
            return None
        print(tr(lang, "N Next | P Previous | 0 Back", "N Další | P Předchozí | 0 Zpět"))
        value = input(tr(lang, "Container number: ", "Číslo kontejneru: ")).strip().lower()
        if value in ("", "0", "00", "q"):
            return None
        if value == "n":
            page = min(page+1, pages-1)
            continue
        if value == "p":
            page = max(0, page-1)
            continue
        if not value.isascii() or not value.isdigit() or len(value) > 9 or not 1 <= int(value) <= len(rows):
            continue
        selected = rows[int(value)-1]
        if select_action:
            return selected
        clear()
        print(panel([" CONTAINER DETAILS / DETAIL",
                     " " + selected["name"],
                     " " + status(selected)[0]], theme, width))
        # Print complete fields even if they must wrap naturally on a narrow phone.
        print("Name:   " + selected["name"])
        print("Image:  " + selected["image"])
        print("Status: " + selected["status"])
        print("ID:     " + selected["id"])
        input(tr(lang, "Enter to return: ", "Enter = zpět: "))
