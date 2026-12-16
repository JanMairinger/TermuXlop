# SPDX-License-Identifier: GPL-3.0-only
"""Optional BIOS panels from cached measurements and local SSH key status."""
import time
from . import hub, bios, monitor, menus, dashboard_live
from .docker_ui import fit

METRICS = (("cpu_pct","CPU"),("memory_pct","RAM"),("disk_pct","DSK"))

def health(data):
    if data.get("state")!="ONLINE":
        return "UNKNOWN","gray","SSH "+data.get("state","NOT CHECKED")
    values=[(label,data.get(key)) for key,label in METRICS]
    high=[label+" "+monitor.pct(v) for label,v in values if v is not None and v>=80]
    if high:
        critical=any(v is not None and v>=90 for _,v in values)
        return ("CRITICAL","red",", ".join(high)) if critical else ("WARNING","amber",", ".join(high))
    if any(v is None for _,v in values):
        return "PARTIAL","amber","N/A"
    return "OK","green",""

def stamp(data):
    checked=data.get("checked")
    return time.strftime("%H:%M:%S",time.localtime(checked)) if checked is not None else "N/A"

def record(state,profiles,cache):
    events=state.setdefault("events",[])
    for profile in profiles:
        data=cache.get(monitor.identity(profile),{})
        if data.get("checked") is not None:
            events.append((stamp(data),profile["name"],data.get("state","UNKNOWN")))
            dashboard_live.record(state,monitor.identity(profile),data)
            hub.sample(state,profile,data,health(data))
    del events[:-40]

def key_snapshot(state,agent,profiles):
    # Outside curses; local only, no unlock or password prompt.
    if agent is None:
        state["keys"]={}
        state["agent_status"]="UNKNOWN"
        return
    available,rows=agent.status(profiles)
    state["agent_status"]=("PRIVATE" if agent.owned else "EXTERNAL") if available else "UNAVAILABLE"
    state["keys"]={monitor.identity(profiles[i-1]):status for i,_,status in rows if 1<=i<=len(profiles)}
    state["key_checked"]=time.strftime("%H:%M:%S")

def info_lines(data):
    if data.get("state")!="ONLINE":
        data={}
    def val(k):
        return data.get(k) if data.get(k) is not None else "N/A"
    return ["CPU: "+str(val("cores"))+" | "+str(val("arch")),
            "OS: "+str(val("os")),
            "RAM: "+monitor.gib(data.get("memory_total")),
            "DSK /: "+monitor.gib(data.get("disk_total")),
            "SWAP: "+monitor.pct(data.get("swap_pct"))+" | "+monitor.gib(data.get("swap_total")),
            "UP: "+monitor.duration(data.get("uptime")),
            "LOAD: "+str(val("load"))]

def draw(win,start,lang,profiles,cache,state,p,c):
    h,w=win.getmaxyx()
    width=w-2
    end=h-2
    y=start
    tr=menus.tr
    edge=p.get("main",0)
    def line(text,kind="normal"):
        nonlocal y
        bios.put(win,y,1,fit(text,width),p.get(kind,0))
        y+=1
    def heading(en,cs):
        nonlocal y
        bios.bar(win,y,fit(" "+tr(lang,en,cs),width),p,c)
        y+=1
    n=len(profiles)
    if not n:
        return
    if end-y>=n+1:
        heading("RESOURCE HEALTH","STAV PROSTŘEDKŮ")
        for profile in profiles:
            tag,kind,details=health(cache.get(monitor.identity(profile),{}))
            line(f"{profile['name']}: {tag}"+(" | "+details if details else ""),kind)
    cols=2 if width>=68 else 1
    card_width=(width-(cols-1))//cols
    groups=(n+cols-1)//cols
    block=9
    if end-y>=1+groups*block:
        heading("SERVER INFORMATION","INFORMACE O SERVERECH")
        for slot,profile in enumerate(profiles):
            x=1+(slot%cols)*(card_width+1)
            top=y+(slot//cols)*block
            inner=card_width-2
            data=cache.get(monitor.identity(profile),{})
            bios.put(win,top,x,"┌"+fit(" "+profile["name"]+" ",inner).rstrip().ljust(inner,"─")+"┐",edge|c.A_BOLD)
            for i,value in enumerate(info_lines(data),1):
                bios.put(win,top+i,x,"│"+fit(value,inner)+"│",edge)
            bios.put(win,top+8,x,"└"+"─"*inner+"┘",edge)
        y+=groups*block
    if end-y>=n+2:
        heading("CONNECTION STATUS","STAV SPOJENÍ")
        line("SSH AGENT: "+state.get("agent_status","UNKNOWN")+" | "+state.get("key_checked","N/A"),"main")
        for profile in profiles:
            ident=monitor.identity(profile)
            data=cache.get(ident,{})
            key=state.get("keys",{}).get(ident,"UNKNOWN")
            status=data.get("state","NOT CHECKED")
            line(f"{profile['name']} | SSH {status} | KEY {key} | {stamp(data)}",
                 "green" if status=="ONLINE" and key=="UNLOCKED" else "amber" if status!="ONLINE" else "normal")
    if end-y>=n+1:
        heading("CPU / RAM HISTORY (samples)","HISTORIE CPU / RAM (vzorky)")
        for profile in profiles:
            samples=state.get("history",{}).get(monitor.identity(profile),[])
            name=fit(profile["name"],min(15,max(6,width//4)))
            span=max(1,(width-len(name)-12)//2)
            line(name+" CPU "+dashboard_live.spark(samples,"cpu_pct",span)+" RAM "+dashboard_live.spark(samples,"memory_pct",span),"main")
    if end-y>=n+1:
        heading("DOCKER STATUS (D toggles)","DOCKER STAV (D přepíná)")
        for profile in profiles:
            data=cache.get(monitor.identity(profile),{})
            counts=data.get("docker_counts") if state.get("docker") else None
            if counts is None:
                status="N/A" if state.get("docker") else "OFF"
                line(profile["name"]+" | "+status,"gray")
            else:
                total,run,stop,other,bad=counts
                line(f"{profile['name']} | ALL {total} RUN {run} STOP {stop} OTHER {other} BAD {bad}",
                     "red" if bad else "green")
    if end-y>=n+1:
        heading("NETWORK / CPU SENSORS","SÍŤ / TEPLOTA CPU")
        for profile in profiles:
            ident=monitor.identity(profile)
            data=cache.get(ident,{})
            rx,tx=dashboard_live.rates(state.get("history",{}).get(ident,[]))
            temp=data.get("cpu_temp_c")
            temp_label=f"{temp:.1f} C" if temp is not None else "N/A"
            line(f"{profile['name']} | RX {dashboard_live.rate_label(rx)} TX {dashboard_live.rate_label(tx)} | CPU {temp_label}","main")
    if end-y>=3:
        heading("EVENT LOG / SESSION","UDÁLOSTI / RELACE")
        events=state.get("events",[])
        count=min(5,end-y-1)
        if not events:
            line(tr(lang,"No checks recorded yet","Zatím žádné kontroly"),"gray")
        else:
            for stamp_,name,status in events[-count:]:
                line(f"{stamp_} | {name} | SSH {status}","green" if status=="ONLINE" else "amber")
    if end-y>=3:
        for text in ("╔═══ X L O P ═══╗","║   01010100    ║","╚══ TERMUXLOP ══╝"):
            bios.put(win,y,max(1,(w-len(text))//2),text,edge)
            y+=1
