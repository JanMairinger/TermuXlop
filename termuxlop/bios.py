# SPDX-License-Identifier: GPL-3.0-only
"""Optional curses UI. Never run SSH while curses owns the terminal."""
import os
import sys
from .docker_ui import cells, fit, status, counts
from .banner import logo_rows

def available():
    return (sys.stdin.isatty() and sys.stdout.isatty()
            and os.environ.get("TERM") not in (None, "", "dumb")
            and os.environ.get("TERMUXLOP_PLAIN") != "1")

def run(screen, *args):
    if not available():
        return False, None
    try:
        import curses
    except ImportError:
        return False, None
    try:
        return True, curses.wrapper(screen, *args)
    except curses.error:
        return False, None

def palette(c, theme):
    pairs = {}
    if c.has_colors() and "NO_COLOR" not in os.environ:
        c.start_color()
        try:
            c.use_default_colors()
            background = -1
        except c.error:
            background = c.COLOR_BLACK
        if theme=="award-bios":
            background=c.COLOR_BLUE
        main = {"matrix":c.COLOR_GREEN,"minimal":c.COLOR_WHITE}.get(theme,c.COLOR_CYAN)
        specs = (
            ("main",main,background), ("normal",c.COLOR_WHITE,background),
            ("green",c.COLOR_GREEN,background), ("red",c.COLOR_RED,background),
            ("amber",c.COLOR_YELLOW,background), ("gray",c.COLOR_WHITE,background),
            ("header",c.COLOR_BLUE,c.COLOR_CYAN) if theme=="award-bios" else ("header",c.COLOR_WHITE,c.COLOR_BLUE))
        if theme == "hi-tech":
            from .neon import colors
            specs = colors(c)
        for i, (key, fg, bg) in enumerate(specs,1):
            if i < c.COLOR_PAIRS:
                try:
                    c.init_pair(i,fg,bg)
                    pairs[key]=c.color_pair(i)
                except c.error:
                    pass
    return pairs

def put(win,y,x,text,attr=0):
    h,w=win.getmaxyx()
    if not (0<=y<h and 0<=x<w-1):
        return
    try:
        win.addnstr(y,x,cells(text),w-x-1,attr)
    except Exception as exc:
        import curses
        if not isinstance(exc,curses.error):
            raise

def move(index,key,total,visible,c):
    if not total:
        return 0
    return max(0,min(total-1, {
        c.KEY_UP:index-1, c.KEY_DOWN:index+1,
        c.KEY_PPAGE:index-visible,c.KEY_NPAGE:index+visible,
        c.KEY_HOME:0,c.KEY_END:total-1,
        ord("k"):index-1,ord("j"):index+1,
        ord("p"):index-visible,ord("n"):index+visible,
    }.get(key,index)))

def init(win,theme):
    import curses as c
    try:
        c.curs_set(0)
    except c.error:
        pass
    win.keypad(True)
    pairs=palette(c,theme)
    if theme in ("award-bios","hi-tech") and "normal" in pairs:
        win.bkgd(" ",pairs["normal"])
    return c,pairs

def bar(win,y,text,p,c):
    _,w=win.getmaxyx()
    put(win,y,0,fit(text,w-1),p.get("header",c.A_REVERSE)|c.A_BOLD)

def draw_logo(win, start, rows, p, c):
    _, w = win.getmaxyx()
    for y, row in enumerate(rows, start):
        x = max(1, (w - sum(len(text) for text, _ in row)) // 2)
        for text, role in row:
            attr = p.get("main", 0)
            if role != "frame":
                attr |= c.A_BOLD
            if text:
                put(win, y, x, text, attr)
            x += len(text)


def choice_screen(win,title,options,theme,subtitle,lang="en"):
    c,p=init(win,theme)
    selected=0
    while True:
        win.erase()
        h,w=win.getmaxyx()
        if h<8 or w<20:
            raise c.error("Terminal too small")
        bar(win,0," TERMUXLOP / "+title,p,c)
        notes=subtitle.splitlines()
        max_notes=max(1,min(5,h-10))
        notes=notes[:max_notes]
        for y,note in enumerate(notes,1):
            put(win,y,1,note,p.get("main",0))
        start=2+len(notes)
        if theme != "hi-tech" and title in ("MAIN MENU","HLAVNÍ MENU"):
            rows = logo_rows(w - 2, max_rows=max(0, h - start - 8))
            if len(rows) > 1:
                draw_logo(win, start, rows, p, c)
                start += len(rows) + 1
        visible=max(1,h-start-2)
        first=(selected//visible)*visible
        for y,(number,label) in enumerate(options[first:first+visible],start):
            i=first+y-start
            attr=p.get("normal",0)
            if theme == "hi-tech":
                attr = p.get("focus",c.A_REVERSE) if i==selected else p.get("tile",0)
                label = ("▸ " if i==selected else "  ") + label
            elif i==selected:
                attr|=c.A_REVERSE|c.A_BOLD
            put(win,y,1,fit(f" {number:>2}  {label}",max(1,w-3)),attr)
        bar(win,h-1," ↑↓ Enter | 0 / Esc Zpět" if lang=="cs" else " ↑↓ Enter | 0 / Esc Back",p,c)
        win.refresh()
        key=win.getch()
        if key in (27,ord("q"),ord("0")):
            return "0"
        if key in (10,13,c.KEY_ENTER):
            return options[selected][0]
        if ord("1")<=key<=ord("9"):
            number=chr(key)
            for i,(n,_) in enumerate(options):
                if n.lstrip("0")==number:
                    selected=i
                    break
        else:
            selected=move(selected,key,len(options),visible,c)

def choose(title,options,theme,subtitle="",lang="en"):
    return run(choice_screen,title,options,theme,subtitle,lang)

def row_line(row,index,width):
    tag,_=status(row)
    prefix=f"{index+1:>3} {tag:<9} "
    if width>=78:
        name_width=width- len(prefix)-23
        return prefix+fit(row["name"],name_width)+" "+fit(row["status"],22)
    return fit(prefix+row["name"],width)

def containers_screen(win,rows,lang,theme,select_action):
    c,p=init(win,theme)
    index=0
    while True:
        win.erase()
        h,w=win.getmaxyx()
        if h<14 or w<24:
            raise c.error("Terminal too small for container browser")
        width=max(1,w-2)
        visible=max(1,h-11)
        first=(index//visible)*visible
        summary=counts(rows)
        bar(win,0," TERMUXLOP | DOCKER | CONTAINERS",p,c)
        put(win,1,1,f"ALL {summary['total']}  RUN {summary['running']}  EXIT {summary['exited']}",p.get("main",0)|c.A_BOLD)
        put(win,2,1,f"HEALTHY {summary['healthy']}  UNHEALTHY {summary['unhealthy']}",p.get("main",0))
        bar(win,3,"   # STATE     CONTAINER"+(" / STATUS" if width>=78 else ""),p,c)
        for y,row in enumerate(rows[first:first+visible],4):
            i=first+y-4
            tag,_=status(row)
            kind=("red" if tag in ("UNHEALTHY","DEAD") else
                  "green" if tag in ("HEALTHY","RUNNING") else
                  "amber" if tag in ("STARTING","PAUSED","RESTART","REMOVING") else "gray")
            attr=p.get(kind,0)
            if i==index:
                attr|=c.A_REVERSE|c.A_BOLD
            put(win,y,1,fit(row_line(row,i,width),width),attr)
        if rows:
            row=rows[index]
            put(win,h-7,1,f"{index+1}/{len(rows)} | {row['name']}",p.get("main",0)|c.A_BOLD)
            put(win,h-6,1,"Image: "+row["image"])
            put(win,h-5,1,"Status: "+row["status"])
            put(win,h-4,1,"Ports: "+(row.get("ports") or "-"))
            put(win,h-3,1,"Networks: "+(row.get("networks") or "-"))
        enter=("Výběr" if select_action else "Detail / Akce") if lang=="cs" else ("Select" if select_action else "Detail / Actions")
        bar(win,h-2," Enter: "+enter+" | PgUp/PgDn",p,c)
        bar(win,h-1," ↑↓ / j k | 0 / Esc Zpět | R Obnovit" if lang=="cs" else " ↑↓ / j k | 0 / Esc Back | R Refresh",p,c)
        win.refresh()
        key=win.getch()
        if key in (27,ord("q"),ord("0")):
            return None
        if key in (ord("r"),ord("R")):
            return "refresh"
        if rows and key in (10,13,c.KEY_ENTER):
            return rows[index]
        index=move(index,key,len(rows),visible,c)

def containers(rows,lang,theme,select_action=False):
    return run(containers_screen,rows,lang,theme,select_action)
