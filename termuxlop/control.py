# SPDX-License-Identifier: GPL-3.0-only
"""Unified navigation and in-memory server snapshots."""
import time
from . import bios, menus, tools, monitor, __version__, data_ui
from .docker_ui import fit, panel, clear
from .banner import logo_rows

def tabs(lang):
    tr=menus.tr
    return [
        (tr(lang,"Dashboard","Přehled"), []),
        (tr(lang,"Servers","Servery"), [("02",tr(lang,"SSH profiles / connect","SSH profily / připojení")),("10",tr(lang,"Server monitor","Monitoring serverů")),("11",tr(lang,"SSH key manager","Správce SSH klíčů"))]),
        ("Docker", [("09",tr(lang,"Docker manager","Správce Dockeru"))]),
        (tr(lang,"Tools","Nástroje"), [("01",tr(lang,"Local system","Místní systém")),("03",tr(lang,"Network tools","Síťové nástroje")),("04",tr(lang,"Applications","Moje aplikace"))]),
        (tr(lang,"Setup","Nastavení"), [("05",tr(lang,"Profile","Profil")),("06",tr(lang,"Theme","Motiv")),("07",tr(lang,"Check updates","Kontrola aktualizací")),("08",tr(lang,"About","O aplikaci")),("00",tr(lang,"Exit","Konec"))]),
    ]

def metric_row(profile,data,width):
    state=data.get("state","UNKNOWN") if data else "NOT CHECKED"
    cpu=monitor.pct(data.get("cpu_pct")) if data else "N/A"
    ram=monitor.pct(data.get("memory_pct")) if data else "N/A"
    disk=monitor.pct(data.get("disk_pct")) if data else "N/A"
    if width<45:
        return fit(f"{profile['name']} {state}",width)
    name_width=width-29
    return fit(profile["name"],name_width)+f" {state:<11} {cpu:>4} {ram:>4} {disk:>4}"

def screen(win,lang,theme,username,profiles,cache,state):
    c,p=bios.init(win,theme)
    groups=tabs(lang)
    tab=max(0,min(len(groups)-1,state.get("tab",0)))
    selected=0
    while True:
        h,w=win.getmaxyx()
        if h<14 or w<27:
            raise c.error("Terminal too small")
        win.erase()
        width=w-2
        bios.bar(win,0," TERMUXLOP CONTROL CENTER | v"+__version__,p,c)
        # Responsive navigation: keep selected tab visible at every width.
        title=groups[tab][0]
        nav=" ".join(("["+n+"]") if i==tab else n for i,(n,_) in enumerate(groups))
        bios.put(win,1,1,nav if len(nav)<=width else f"< {title} ({tab+1}/{len(groups)}) >",p.get("main",0)|c.A_BOLD)
        bios.put(win,2,1,username,p.get("normal",0))
        state["tab"]=tab
        if tab==0:
            rows = logo_rows(width, max_rows=max(0, h - 17))
            offset = 0
            if len(rows) > 1:
                bios.draw_logo(win, 3, rows, p, c)
                offset = len(rows) + 1
            online=sum(cache.get(monitor.identity(v),{}).get("state")=="ONLINE" for v in profiles)
            checked=sum(monitor.identity(v) in cache for v in profiles)
            bios.put(win,3+offset,1,f"HOSTS {len(profiles)} | SSH OK {online} | CHECKED {checked}",p.get("main",0)|c.A_BOLD)
            header=("SERVER" if width<45 else fit("SERVER",width-29)+" STATE        CPU  RAM DISK")
            bios.bar(win,4+offset,header,p,c)
            visible=max(1,h-12-offset)
            selected=max(0,min(selected,len(profiles)-1))
            first=(selected//visible)*visible
            for y,profile in enumerate(profiles[first:first+visible],5+offset):
                data=cache.get(monitor.identity(profile),{})
                kind="green" if data.get("state")=="ONLINE" else "amber" if data else "gray"
                attr=p.get(kind,0)
                if first+y-5-offset==selected:
                    attr|=c.A_REVERSE|c.A_BOLD
                bios.put(win,y,1,fit(metric_row(profile,data,width),width),attr)
            if profiles:
                profile=profiles[selected]
                data=cache.get(monitor.identity(profile),{})
                bios.put(win,h-7,1,profile["name"]+" | "+profile["host"],p.get("main",0)|c.A_BOLD)
                for offset,key,label in ((6,"cpu_pct","CPU"),(5,"memory_pct","RAM"),(4,"disk_pct","DISK /")):
                    v=data.get(key)
                    bios.put(win,h-offset,1,f"{label:<7} [{monitor.meter(v)}] {monitor.pct(v)}")
                bios.put(win,h-3,1,"Uptime: "+monitor.duration(data.get("uptime"))+
                         (" | "+time.strftime("%H:%M:%S",time.localtime(data["checked"])) if data.get("checked") else ""))
            else:
                bios.put(win,6+offset,1,menus.tr(lang,"Add your first SSH profile in Servers.","Přidej první SSH profil v Servery."))
            bios.bar(win,h-2," R Refresh all | Enter Probe / Detail",p,c)
        else:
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
            bios.bar(win,h-2," Enter Open | 0 Exit",p,c)
        bios.bar(win,h-1," ← → Tabs | ↑ ↓ Select | Esc Exit",p,c)
        win.refresh()
        key=win.getch()
        if key in (27,ord("q"),ord("0")):
            return ("action","00")
        if key in (c.KEY_LEFT,c.KEY_RIGHT,9):
            tab=(tab+(-1 if key==c.KEY_LEFT else 1))%len(groups)
            selected=0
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

def show_detail(profile,cache,lang,theme):
    key=monitor.identity(profile)
    clear()
    print(panel([" SERVER MONITOR"," "+profile["name"]," "+profile["host"]],theme))
    print(data_ui.pairs("SERVER DETAIL", data_ui.text_pairs(monitor.detail_lines(profile,cache.get(key))), theme, lang))
    question=menus.tr(lang,"Refresh with interactive SSH? [Y/n]: ","Obnovit přes interaktivní SSH? [A/n]: ")
    if input(question).strip().lower() in ("","y","yes","a","ano"):
        cache[key]=monitor.probe(profile,interactive=True)
        print(data_ui.pairs("SERVER DETAIL", data_ui.text_pairs(monitor.detail_lines(profile,cache[key])), theme, lang))
    menus.pause(lang)

def choose(data,cache,state):
    lang,theme=data["language"],data["theme"]
    profiles=get_profiles(lang)
    # Drop old snapshots if a connection profile was changed or removed.
    valid={monitor.identity(p) for p in profiles}
    for key in list(cache):
        if key not in valid:
            del cache[key]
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
            cache.update(monitor.refresh_all(profiles))
        elif action=="detail":
            show_detail(value,cache,lang,theme)

def plain_monitor(data,cache):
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
        print(data_ui.render("SERVER MONITOR",("#","Server","Stav" if lang=="cs" else "State","CPU","RAM","Disk"),rows,theme))
        value=input(menus.tr(lang,"R Refresh all | Number Detail | 0 Back: ","R Obnovit | Číslo Detail | 0 Zpět: ")).strip().lower()
        if value in ("0",""):
            return
        if value=="r":
            cache.update(monitor.refresh_all(profiles))
        elif value.isascii() and value.isdigit() and len(value)<=9 and 1<=int(value)<=len(profiles):
            show_detail(profiles[int(value)-1],cache,lang,theme)
