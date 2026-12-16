# SPDX-License-Identifier: GPL-3.0-only
"""Unified navigation and in-memory server snapshots."""
import time
from . import key_agent, bios, menus, tools, monitor, __version__, data_ui, dashboard_extra, dashboard_live
from .docker_ui import fit, panel, clear

def tabs(lang):
    tr=menus.tr
    return [
        (tr(lang,"Dashboard","Přehled"), []),
        (tr(lang,"Servers","Servery"), [("13","Server Hub"),("16",tr(lang,"Secure Vault","Trezor SSH")),("14",tr(lang,"24h history","Historie 24 h")),("15",tr(lang,"Notifications","Notifikace")),("02",tr(lang,"SSH profiles / connect","SSH profily / připojení")),("10",tr(lang,"Server monitor","Monitoring serverů")),("11",tr(lang,"SSH key manager","Správce SSH klíčů"))]),
        ("Docker", [("09",tr(lang,"Docker manager","Správce Dockeru"))]),
        ("AI", [("12",tr(lang,"AI model manager","Správce AI modelů"))]),
        (tr(lang,"Tools","Nástroje"), [("01",tr(lang,"Local system","Místní systém")),("03",tr(lang,"Network tools","Síťové nástroje")),("04",tr(lang,"Applications","Moje aplikace"))]),
        (tr(lang,"Setup","Nastavení"), [("05",tr(lang,"Profile","Profil")),("06",tr(lang,"Theme","Motiv")),("07",tr(lang,"Check updates","Kontrola aktualizací")),("08",tr(lang,"About","O aplikaci")),("17",tr(lang,"Getting started","Průvodce nastavením")),("00",tr(lang,"Exit","Konec"))]),
    ]

def metric_row(profile,data,width):
    state=data.get("state","UNKNOWN") if data else "NOT CHECKED"
    metrics=data if state=="ONLINE" else {}
    cpu=monitor.pct(metrics.get("cpu_pct"))
    ram=monitor.pct(metrics.get("memory_pct"))
    disk=monitor.pct(metrics.get("disk_pct"))
    if width<45:
        return fit(f"{profile['name']} {state}",width)
    name_width=width-29
    return fit(profile["name"],name_width)+f" {state:<11} {cpu:>4} {ram:>4} {disk:>4}"

def dashboard_layout(height, width, total, selected=0):
    """Choose one shared page for the server list and meter panels."""
    columns = 2 if width >= 68 else 1
    # Fixed rows: title, navigation, summary, table heading, meter heading,
    # and two footer bars. Each card is five lines high.
    budget = height - 7
    capacity = 1
    for n in range(1, min(max(total, 1), max(1, budget)) + 1):
        if n + 5*((n+columns-1)//columns) <= budget:
            capacity = n
        else:
            break
    selected = max(0, min(selected, total-1))
    first = (selected//capacity)*capacity
    end = min(total, first+capacity)
    return capacity, first, end, columns

def meter_color(value):
    if value is None:
        return "gray"
    if value >= 90:
        return "red"
    if value >= 80:
        return "amber"
    return "green"

def draw_meter_card(win, y, x, width, profile, data, selected, p, c):
    """Five lines, never wider than the assigned panel."""
    edge = p.get("main",0)
    strong = edge | c.A_BOLD
    mark = "> " if selected else "  "
    title = mark + profile["name"] + " | " + profile["host"]
    inner = width-2
    bios.put(win,y,x,"┌"+fit(" "+title+" ",inner).rstrip().ljust(inner,"─")+"┐",strong)
    bar_width = max(1, min(30, inner-13))
    online = data.get("state")=="ONLINE"
    for i,(key,label) in enumerate((("cpu_pct","CPU"),("memory_pct","RAM"),("disk_pct","DSK"))):
        value = data.get(key) if online else None
        bios.put(win,y+i+1,x,"│",edge)
        bios.put(win,y+i+1,x+1,f" {label} [",p.get("normal",0))
        bios.put(win,y+i+1,x+7,monitor.meter(value,bar_width),p.get(meter_color(value),0)|c.A_BOLD)
        bios.put(win,y+i+1,x+7+bar_width,"] "+f"{monitor.pct(value):>4}",p.get(meter_color(value),0))
        bios.put(win,y+i+1,x+width-1,"│",edge)
    bios.put(win,y+4,x,"└"+"─"*inner+"┘",edge)

def draw_dashboard(win, lang, profiles, cache, selected, p, c, state=None):
    h,w=win.getmaxyx()
    width=w-2
    tr=menus.tr
    visible,first,end,columns=dashboard_layout(h,width,len(profiles),selected)
    online=sum(cache.get(monitor.identity(v),{}).get("state")=="ONLINE" for v in profiles)
    checked=sum(monitor.identity(v) in cache for v in profiles)
    auto=(str(state.get("auto",0))+"s" if state.get("auto") else "OFF") if state is not None else "OFF"
    bios.put(win,2,1,fit(f"HOSTS {len(profiles)} | SSH OK {online} | {tr(lang,'CHECKED','OVĚŘENO')} {checked} | AUTO {auto}",width),p.get("main",0)|c.A_BOLD)
    header=("SERVER" if width<45 else fit("SERVER",width-29)+" STATE        CPU  RAM DISK")
    bios.bar(win,3,header,p,c)
    if not profiles:
        bios.put(win,5,1,tr(lang,"Add your first SSH profile in Servers.","Přidej první SSH profil v Servery."))
        return visible
    for i,profile in enumerate(profiles[first:end],first):
        data=cache.get(monitor.identity(profile),{})
        kind="green" if data.get("state")=="ONLINE" else "amber" if data else "gray"
        attr=p.get(kind,0)
        if i==selected:
            attr|=c.A_REVERSE|c.A_BOLD
        bios.put(win,4+i-first,1,fit(metric_row(profile,data,width),width),attr)
    meter_y=4+end-first
    page=first//visible+1
    pages=(len(profiles)+visible-1)//visible
    heading=tr(lang," RESOURCE SNAPSHOTS"," PŘEHLED VYTÍŽENÍ")
    bios.bar(win,meter_y,heading+f" | {page}/{pages}",p,c)
    gap=1
    card_width=(width-gap*(columns-1))//columns
    for slot,profile in enumerate(profiles[first:end]):
        x=1+(slot%columns)*(card_width+gap)
        y=meter_y+1+5*(slot//columns)
        draw_meter_card(win,y,x,card_width,profile,cache.get(monitor.identity(profile),{}),first+slot==selected,p,c)
    # A timestamp belongs to the actual selected snapshot, not to the render.
    data=cache.get(monitor.identity(profiles[selected]),{})
    footer_y=meter_y+1+5*((end-first+columns-1)//columns)
    if footer_y < h-2:
        checked_at=time.strftime("%H:%M:%S",time.localtime(data["checked"])) if data.get("checked") else "N/A"
        note=tr(lang,"Snapshot (R to refresh)","Snímek (R obnoví)")
        bios.put(win,footer_y,1,fit(f"{note} | {profiles[selected]['name']} | {checked_at}",width),p.get("main",0))
        if state is not None:
            dashboard_extra.draw(win,footer_y+2,lang,profiles[first:end],cache,state,p,c)
    return visible

def screen(win,lang,theme,username,profiles,cache,state):
    c,p=bios.init(win,theme)
    groups=tabs(lang)
    if theme == "hi-tech":
        from . import neon, ai_models, ai_menu
        groups[3] = ("AI", ai_menu.center_options(lang))
        state["engine"] = dict(ai_models.local_engines()).get("llama-server","NOT FOUND") != "NOT FOUND"
        if not state.get("intro_seen"):
            state["intro_seen"] = True
            neon.startup(win,p,c)
    tab=max(0,min(len(groups)-1,state.get("tab",0)))
    selected=state.get("dashboard_selected",0) if tab==0 else 0
    while True:
        h,w=win.getmaxyx()
        if h<14 or w<27:
            raise c.error("Terminal too small")
        win.erase()
        width=w-2
        if theme == "hi-tech":
            total = len(groups[tab][1]) if tab else len(profiles)
            selected = max(0, min(selected, total-1))
            state["tab"] = tab
            if not tab:
                state["dashboard_selected"] = selected
            visible = neon.draw(win, lang, username, groups, tab, profiles, cache, selected, state, p, c)
        else:
            bios.bar(win,0,menus.tr(lang," TERMUXLOP CONTROL CENTER | v"," TERMUXLOP PŘEHLED | v")+__version__,p,c)
            title=groups[tab][0]
            nav=" ".join(("["+n+"]") if i==tab else n for i,(n,_) in enumerate(groups))
            bios.put(win,1,1,nav if len(nav)<=width else f"< {title} ({tab+1}/{len(groups)}) >",p.get("main",0)|c.A_BOLD)
            state["tab"]=tab
            if tab==0:
                selected=max(0,min(selected,len(profiles)-1))
                state["dashboard_selected"]=selected
                visible=draw_dashboard(win,lang,profiles,cache,selected,p,c,state)
                bios.bar(win,h-2,menus.tr(lang," R Refresh | A Auto | D Docker | Enter Detail"," R Obnovit | A Auto | D Docker | Enter Detail"),p,c)
            else:
                bios.put(win,2,1,username,p.get("normal",0))
                options=groups[tab][1]
                visible=max(1,h-6)
                selected=max(0,min(selected,len(options)-1))
                first=(selected//visible)*visible
                bios.bar(win,3," "+title.upper(),p,c)
                for y,(number,label) in enumerate(options[first:first+visible],4):
                    attr=p.get("normal",0)
                    if first+y-4==selected:
                        attr|=c.A_REVERSE|c.A_BOLD
                    bios.put(win,y,1,fit(f" {number}  {label}",width),attr)
                bios.bar(win,h-2,menus.tr(lang," Enter Open | 0 Exit"," Enter Otevřít | 0 Konec"),p,c)
            bios.bar(win,h-1,menus.tr(lang," / Find | ← → Tabs | ↑ ↓ Select | Esc Exit"," / Hledat | ← → Karty | ↑ ↓ Výběr | Esc Konec"),p,c)
        win.refresh()
        auto=tab==0 and bool(profiles) and bool(state.get("auto",0))
        if auto and dashboard_live.due(state,time.monotonic()):
            return ("refresh",None)
        win.timeout(250 if auto else -1)
        key=win.getch()
        if key==-1:
            continue
        if key in (ord("l"),ord("L")):
            return ("action","lock")
        key_agent.vault_activity()
        if key == ord("/"):
            return ("action","/")
        if key in (27,ord("q"),ord("0")):
            return ("action","00")
        if theme == "hi-tech" and not tab and not profiles and key in map(ord, "sdtSDT"):
            tab = {"s":1, "d":2, "t":5}[chr(key).lower()]
            selected = 0
            continue
        if theme == "hi-tech" and tab == 3 and ord("1") <= key <= ord("7"):
            return ("action",groups[tab][1][key-ord("1")][0])
        if key in (c.KEY_LEFT,c.KEY_RIGHT,9):
            tab=(tab+(-1 if key==c.KEY_LEFT else 1))%len(groups)
            selected=state.get("dashboard_selected",0) if tab==0 else 0
            continue
        if theme == "hi-tech" and not tab and profiles:
            if key in (ord("g"),ord("G")):
                state["graphs"] = not state.get("graphs")
                continue
            if key == ord("!"):
                indices = [i for _,i,_ in neon.alerts(profiles,cache)]
                if indices:
                    selected = indices[(indices.index(selected)+1)%len(indices)] if selected in indices else indices[0]
                continue
        if key in (ord("a"),ord("A")) and tab==0:
            dashboard_live.cycle(state)
            continue
        if key in (ord("d"),ord("D")) and tab==0:
            state["docker"]=not state.get("docker",False)
            if state["docker"] and profiles:
                return ("refresh",None)
            continue
        if key in (ord("r"),ord("R")) and tab==0:
            return ("refresh",None)
        if key in (10,13,c.KEY_ENTER):
            if tab==0:
                if profiles:
                    return ("detail",profiles[selected])
                return ("action","02")
            return ("action",groups[tab][1][selected][0])
        selected=bios.move(selected,key,len(profiles) if tab==0 else len(groups[tab][1]),visible,c)

def get_profiles(lang):
    try:
        return tools.read_profiles("servers")
    except (ValueError,KeyError,TypeError,OSError) as exc:
        print(str(exc))
        menus.pause(lang)
        return []

def show_detail(profile,cache,lang,theme,state=None):
    key=monitor.identity(profile)
    clear()
    title=menus.tr(lang,"SERVER DETAIL","DETAIL SERVERU")+" | "+profile["name"]+" | "+profile["host"]
    print(data_ui.pairs(title, monitor.detail_rows(profile,cache.get(key),lang), theme, lang))
    question=menus.tr(lang,"Refresh with interactive SSH? [Y/n]: ","Obnovit přes interaktivní SSH? [A/n]: ")
    if input(question).strip().lower() in ("","y","yes","a","ano"):
        cache[key]=monitor.probe(profile,interactive=True,docker=bool(state and state.get("docker")))
        if state is not None:
            dashboard_extra.record(state,[profile],cache)
        clear()
        print(data_ui.pairs(title, monitor.detail_rows(profile,cache[key],lang), theme, lang))
    menus.pause(lang)

def choose(data,cache,state,agent=None):
    lang,theme=data["language"],data["theme"]
    profiles=get_profiles(lang)
    # Drop old snapshots if a connection profile was changed or removed.
    valid={monitor.identity(p) for p in profiles}
    for key in list(cache):
        if key not in valid:
            del cache[key]
    state["language"] = lang
    for field in ("history","day","notified"):
        histories=state.get(field,{})
        for key in list(histories):
            if key not in valid:
                del histories[key]
    dashboard_extra.key_snapshot(state,agent,profiles)
    dashboard_live.complete(state)
    while True:
        used,result=bios.run(screen,lang,theme,data["name"],profiles,cache,state)
        if not used:
            return False,None
        action,value=result
        if action=="action":
            return True,value
        if action=="refresh":
            clear()
            print(menus.tr(lang,"Checking SSH profiles (no password prompts)...","Kontroluji SSH profily (bez dotazů na heslo)..."),flush=True)
            cache.update(monitor.refresh_all(profiles,docker=state.get("docker",False)))
            dashboard_extra.record(state,profiles,cache)
            dashboard_extra.key_snapshot(state,agent,profiles)
            dashboard_live.complete(state)
        elif action=="detail":
            show_detail(value,cache,lang,theme,state)
            dashboard_extra.key_snapshot(state,agent,profiles)

def plain_monitor(data,cache,state=None):
    lang,theme=data["language"],data["theme"]
    profiles=get_profiles(lang)
    if not profiles:
        print(menus.tr(lang,"No SSH profiles.","Žádné SSH profily."))
        menus.pause(lang)
        return
    while True:
        clear()
        rows=[]
        for i,p in enumerate(profiles,1):
            d=cache.get(monitor.identity(p),{})
            rows.append((i,p["name"],d.get("state","NOT CHECKED"),monitor.pct(d.get("cpu_pct")),
                         monitor.pct(d.get("memory_pct")),monitor.pct(d.get("disk_pct"))))
        print(data_ui.render(menus.tr(lang,"SERVER MONITOR","MONITORING SERVERŮ"),("#","Server","Stav" if lang=="cs" else "State","CPU","RAM","Disk"),rows,theme))
        value=input(menus.tr(lang,"R Refresh all | Number Detail | 0 Back: ","R Obnovit | Číslo Detail | 0 Zpět: ")).strip().lower()
        if value in ("0",""):
            return
        if value=="r":
            cache.update(monitor.refresh_all(profiles))
            if state is not None:
                dashboard_extra.record(state,profiles,cache)
        elif value.isascii() and value.isdigit() and len(value)<=9 and 1<=int(value)<=len(profiles):
            show_detail(profiles[int(value)-1],cache,lang,theme,state)
