# SPDX-License-Identifier: GPL-3.0-only
"""Shared, width-aware result tables. Data is never interpreted as terminal markup."""
import shutil
import textwrap
from .banner import color
from .config import THEMES
from .docker_ui import cells, clear, fit, panel, GREEN, RED, AMBER, WHITE

def tr(lang, en, cs):
    return cs if lang == "cs" else en

def value_text(value):
    return "N/A" if value is None else cells(value)

def chunks(value, width):
    return textwrap.wrap(value_text(value), max(1, width), replace_whitespace=False,
                         drop_whitespace=False, break_long_words=True,
                         break_on_hyphens=False) or [""]

def render(title, headers, rows, theme, width=None):
    """Wrap rather than truncate values; stack labeled fields on narrow screens."""
    width = max(4, width if width is not None else shutil.get_terminal_size((66, 24)).columns - 1)
    primary, accent = THEMES[theme]
    headers = tuple(headers)
    rows = [tuple(row) for row in rows]
    if not headers or any(len(row) != len(headers) for row in rows):
        raise ValueError("Invalid table dimensions")
    out = [panel([title], theme, width)]
    if not rows:
        out.append(fit("—", width))
        return "\n".join(out)
    def paint(value):
        s = value.strip().upper()
        if s in ("ONLINE", "RUNNING", "HEALTHY", "OK", "SUCCESS"):
            return GREEN
        if s in ("ERROR", "UNHEALTHY", "FAILED"):
            return RED
        if s in ("AUTH", "TIMEOUT", "SSH ERROR", "NOT CHECKED", "STARTING"):
            return AMBER
        return WHITE
    n = len(headers)
    available = width - n - 1
    minimum = [min(12,max(3,len(value_text(h)))) for h in headers]
    if available < sum(minimum):
        # Compact cards preserve fields which would otherwise be clipped.
        for idx, row in enumerate(rows):
            if idx:
                out.append(color("─"*width, primary))
            for header, value in zip(headers, row):
                for part in chunks(header, width):
                    out.append(color(part, accent))
                for part in chunks(value, width):
                    out.append(color(part, paint(value_text(value))))
        return "\n".join(out)
    # Share space fairly, then give spare width to columns with longer values.
    desired = [max(minimum[i], min(80, max(len(value_text(v)) for v in
                   [headers[i]]+[r[i] for r in rows]))) for i in range(n)]
    widths = list(minimum)
    for _ in range(available-sum(minimum)):
        i = max(range(n), key=lambda k: (desired[k]-widths[k], -widths[k]))
        widths[i] += 1
    def rule(left, cross, right):
        return color(left+cross.join("─"*w for w in widths)+right, primary)
    def emit(row, heading=False):
        parts = [chunks(v,w) for v,w in zip(row,widths)]
        for line in range(max(map(len,parts))):
            out.append(color("│",primary)+color("│",primary).join(
                color((p[line] if line<len(p) else "").ljust(w), accent if heading
                      else paint(value_text(v))) for p,w,v in zip(parts,widths,row))+color("│",primary))
    out.append(rule("┌","┬","┐"))
    emit(headers, True)
    out.append(rule("├","┼","┤"))
    for i, row in enumerate(rows):
        if i:
            out.append(rule("├","┼","┤"))
        emit(row)
    out.append(rule("└","┴","┘"))
    return "\n".join(out)

def pairs(title, rows, theme, lang):
    return render(title, (tr(lang,"Field","Položka"),tr(lang,"Value","Hodnota")), rows, theme)

def browse(title, headers, rows, theme, lang):
    """Local paging: no extra network requests; terminal scroll keeps long values."""
    rows = list(rows)
    size = max(1,min(8,(shutil.get_terminal_size((66,24)).lines-8)//3))
    pages = max(1,(len(rows)+size-1)//size)
    page = 0
    while True:
        clear()
        print(render(title, headers, rows[page*size:(page+1)*size], theme))
        if not rows:
            print(tr(lang,"No records","Žádné záznamy"))
        if pages == 1:
            return
        print(f"{page+1}/{pages} | {tr(lang,'N Next | P Previous | 0 Back','N Další | P Předchozí | 0 Zpět')}")
        key = input("> ").strip().lower()
        if key in ("","0","q"):
            return
        if key == "n":
            page = min(page+1,pages-1)
        elif key == "p":
            page = max(0,page-1)

def text_pairs(lines):
    """Split at the first colon only; preserve unstructured diagnostic lines."""
    result = []
    for line in lines:
        if ":" in line:
            key, value = line.split(":",1)
            result.append((key.strip(),value.strip()))
        elif line.strip():
            result.append(("—",line.strip()))
    return result
