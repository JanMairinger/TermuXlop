# SPDX-License-Identifier: GPL-3.0-only
"""Hi-Tech control center. Draw only from the current local snapshot."""
import os
from .banner import wordmark
from . import __version__, bios, monitor, dashboard_extra, dashboard_live
from .docker_ui import fit
from .menus import tr

# Indexed xterm colors, with an eight-color fallback.
def colors(c):
    if c.COLORS >= 256:
        base, tile, cyan, violet, white, muted = 233, 235, 50, 141, 255, 110
        green, red, amber = 48, 203, 221
    else:
        base, tile, cyan = c.COLOR_BLACK, c.COLOR_BLUE, c.COLOR_CYAN
        violet, white, muted = c.COLOR_MAGENTA, c.COLOR_WHITE, c.COLOR_WHITE
        green, red, amber = c.COLOR_GREEN, c.COLOR_RED, c.COLOR_YELLOW
    return (("main",cyan,base), ("normal",white,base), ("green",green,base),
            ("red",red,base), ("amber",amber,base), ("gray",muted,base),
            ("header",base,cyan), ("accent",violet,base), ("tile",white,tile),
            ("focus",base,violet))

def draw_mark(win, top, rows, p, c):
    width = win.getmaxyx()[1]
    for y, row in enumerate(rows, top):
        x = (width-sum(len(text) for text,_ in row))//2
        for text, role in row:
            bios.put(win,y,x,text,p.get(role,0) | (c.A_BOLD if role=="normal" else 0))
            x += len(text)


def startup(win, p, c):
    """Allow the first key to skip the animation and still navigate."""
    if os.getenv("TERMUXLOP_ANIMATION") == "0":
        return
    win.timeout(45)
    try:
        for frame in range(1, 13):
            h, w = win.getmaxyx()
            rows = wordmark(w-2,h-5)
            top = (h-len(rows)-2)//2
            win.erase()
            draw_mark(win,top,rows,p,c)
            y = top+len(rows)+1
            bios.put(win,y,(w-13)//2,"─"*13,p.get("gray",0))
            bios.put(win,y,(w-13)//2+frame-1,"━━",p.get("main",0))
            win.refresh()
            key = win.getch()
            if key != -1:
                c.ungetch(key)
                break
    finally:
        win.timeout(-1)


def alerts(profiles, cache):
    """Prioritize critical readings, connection failures, then warnings."""
    result = []
    for i, profile in enumerate(profiles):
        data = cache.get(monitor.identity(profile), {})
        if not data or data.get("state") in (None,"NOT CHECKED"):
            continue
        tag, _, details = dashboard_extra.health(data)
        if tag in ("CRITICAL","WARNING","UNKNOWN"):
            priority = {"CRITICAL":0,"UNKNOWN":1,"WARNING":2}[tag]
            result.append((priority,i,details))
    return sorted(result)


def draw(win, lang, username, groups, tab, profiles, cache, selected, state, p, c):
    h, w = win.getmaxyx()
    width = w - 2
    cs = lang == "cs"

    def put(y, x, text, role="normal", bold=False):
        attr = p.get(role, c.A_REVERSE if role in ("focus","header") else 0)
        bios.put(win, y, x, text, attr | (c.A_BOLD if bold else 0))

    def strip(y, left, right, role="gray"):
        put(y, 1, fit(left, width-len(right)-1) + " " + right, role)

    put(0,1,"Termu","normal",True)
    put(0,6,"X","main",True)
    put(0,7,"lop","normal",True)
    put(0,width-len(__version__),"v"+__version__,"gray")
    names = [name for name, _ in groups]
    if sum(map(len, names)) + 3*len(names) > width:
        put(1, 1, fit(f" ‹ {names[tab]} ›   {tab+1}/{len(names)}", width), "header", True)
    else:
        x = 1
        for i, name in enumerate(names):
            put(1, x, f" {name} ", "header" if tab == i else "tile", i == tab)
            x += len(name)+3
    put(h-1, 1, fit((" / Hledat" if cs else " / Search")+"  ←→  ↑↓  Esc", width), "tile")
    if tab or not profiles:
        title, options = groups[tab]
        if tab == 1:
            options = [(n,t+(" ✓" if state.get("notifications") else " –") if n=="15" else t)
                       for n,t in options]
        if tab == 3 and "engine" in state:
            title = tr(lang, "AI CENTER", "AI CENTRUM")
        if not tab:
            title = tr(lang, "Start here", "Začni tady")
            options = [("02", tr(lang, "SSH manager", "Správce SSH"))]
        offset = 0
        rows = wordmark(width,h-max(16,2*len(options)+8))
        if len(rows)>1:
            draw_mark(win,3,rows,p,c)
            offset = len(rows)+1
        strip(3+offset, title, "@"+fit(username, min(18,width//3)).rstrip(), "accent")
        step = 2 if h >= 2*len(options)+7 else 1
        for i, (num, label) in enumerate(options):
            active = i == selected
            y = 5+offset+i*step
            if num.startswith("C"):
                num = f"{i+1:02}"
            put(y, 1, fit((" › " if active else "   ")+num+"  "+label, width),
                "header" if active else "normal", active)
        if not tab:
            put(7+offset, 1, fit(tr(lang,"No servers yet","Zatím žádné servery"),width), "gray")
            if h >= 18:
                put(8+offset, 1, fit(tr(lang, "Enter opens SSH manager", "Enter otevře správce SSH"),width), "gray")
                put(9+offset, 1, "─"*width, "gray")
                for i, (key, label) in enumerate([("S",names[1]),("D","Docker"),("T",names[-1])]):
                    put(10+offset+i, 1, f" {key}   {label}", "main")
        if tab == 3 and "engine" in state and h-3 > 5+offset+(len(options)-1)*step:
            note = "llama-server " + ("✓" if state["engine"] else tr(lang,"missing","chybí"))
            put(h-3, 1, note, "green" if state["engine"] else "amber")
        put(h-2, 1, tr(lang, " Enter  Open", " Enter  Otevřít"), "main")
        return len(options)

    cols = 2 if width >= 70 else 1
    capacity = cols * ((h-6)//7)
    first = selected//capacity*capacity
    online = sum(cache.get(monitor.identity(v),{}).get("state")=="ONLINE" for v in profiles)
    auto = str(state["auto"])+"s" if state.get("auto") else "–"
    strip(2, f"SSH {online}/{len(profiles)}  AUTO {auto}", f"{selected+1}/{len(profiles)}", "accent")
    issues = alerts(profiles,cache)
    if issues:
        level, index, details = next((item for item in issues if item[1]==selected), issues[0])
        name = fit(profiles[index]["name"],min(14,width//3)).rstrip()
        put(3,1,fit(f"!{len(issues)} {name}  {details}",width),"red" if level<2 else "amber", True)
    else:
        put(3,1,fit(tr(lang,"G Graphs","G Grafy")+"   ! "+tr(lang,"Alerts","Výstrahy"),width),"gray")
    card = (width-cols+1)//cols
    for slot, profile in enumerate(profiles[first:first+capacity]):
        y, x = 4+slot//cols*7, 1+slot%cols*(card+1)
        data = cache.get(monitor.identity(profile), {})
        active = first+slot == selected
        status = data.get("state", tr(lang,"UNCHECKED","NEOVĚŘENO"))
        ok = status == "ONLINE"
        put(y, x, fit((" › " if active else "   ")+profile["name"],card),
            "header" if active else "tile", True)
        stamp = dashboard_extra.stamp(data)
        put(y+1, x, fit(" ● "+status,card-9), "green" if ok else "amber" if data else "gray")
        put(y+1, x+card-8, stamp, "gray")
        history = state.get("history",{}).get(monitor.identity(profile),[])
        for i, (key,label) in enumerate((("cpu_pct","CPU"),("memory_pct","RAM"),("disk_pct","DSK"))):
            value = data.get(key) if ok else None
            role = "gray" if value is None else "red" if value >= 90 else "amber" if value >= 80 else ("main","accent","green")[i]
            put(y+2+i, x, " "+label, "gray")
            if state.get("graphs"):
                graph = dashboard_live.spark(history,key,card-11).rjust(card-11)
            else:
                graph = monitor.meter(value,card-11)
            put(y+2+i, x+5, graph, role)
            put(y+2+i, x+card-5, monitor.pct(value).rjust(5), role, True)
        trend = dashboard_live.spark(history,"cpu_pct",min(16,card//3)) if len(history)>1 and not state.get("graphs") else ""
        put(y+5, x, fit(" └ "+profile["host"],card-len(trend)), "gray")
        if trend:
            put(y+5, x+card-len(trend), trend, "main")
    end = first+capacity
    bottom = 4+7*((min(len(profiles),end)-first+cols-1)//cols)
    if bottom < h-2:
        dashboard_extra.draw(win,bottom,lang,profiles[first:end],cache,state,p,c)
    hint = tr(lang,"R Refresh  A Auto  D Docker  Enter Detail","R Obnovit  A Auto  D Docker  Enter Detail")
    hint += "  G  !"
    put(h-2, 1, hint if len(hint)<=width else "R ↻  A  D  G  !  Enter ↗", "main")
    return capacity
