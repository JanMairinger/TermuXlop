# SPDX-License-Identifier: GPL-3.0-only
"""The model can propose one read-only action; Python decides and executes."""
import json
import os
import platform
import shutil
from . import monitor, tools, data_ui, menus, dashboard_extra

ACTIONS={
    "none":("No supported operation","Žádná podporovaná operace"),
    "local_system":("Local system information","Informace o mobilu / místním systému"),
    "list_servers":("List SSH profiles","Seznam serverů"),
    "server_stats":("Read server CPU/RAM/disk/uptime","Vytížení CPU/RAM/disku a uptime serveru"),
    "docker_stats":("Read Docker container counts","Počty Docker kontejnerů"),
    "all_servers":("Read resource usage of all servers","Vytížení všech serverů"),
}
SCHEMA={"type":"object","properties":{"action":{"type":"string","enum":list(ACTIONS)}},
        "required":["action"],"additionalProperties":False}

def parse_action(text):
    if not isinstance(text,str) or len(text)>512:
        raise ValueError("Invalid action output")
    def unique(pairs):
        obj={}
        for k,v in pairs:
            if k in obj:
                raise ValueError("Duplicate action field")
            obj[k]=v
        return obj
    try:
        doc=json.loads(text,object_pairs_hook=unique)
    except (ValueError,RecursionError):
        raise ValueError("AI returned invalid action; nothing executed") from None
    if not isinstance(doc,dict) or set(doc)!={"action"} or not isinstance(doc["action"],str) or doc["action"] not in ACTIONS:
        raise ValueError("Unsupported action; nothing executed")
    return doc["action"]

def propose(runtime,question):
    if not isinstance(question,str) or not 1<=len(question)<=1000:
        raise ValueError("Request must contain 1–1000 characters")
    # Gemma's single user message template avoids unsupported system roles.
    prompt=(
        'Select ONE read-only tool for the user request. Return only JSON {"action":"..."}.\n'
        'local_system: phone/this device CPU RAM storage info.\n'
        'list_servers: list configured servers.\n'
        'server_stats: one remote server CPU RAM disk uptime temperature.\n'
        'docker_stats: count running/stopped/unhealthy containers on one server.\n'
        'all_servers: compare CPU RAM disk on all servers.\n'
        'none: any write, restart, install, delete, config edit, arbitrary command, or unsupported task.\n'
        'Never choose a tool for a write request. Target is selected by the human, not you.\n'
        'Request (Czech or English): '+question)
    text,_,_=runtime.complete(prompt,SCHEMA,max_tokens=64)
    return parse_action(text)

def local_rows():
    disk=shutil.disk_usage(os.path.expanduser("~"))
    rows=[("OS",platform.system()+" "+platform.release()),("CPU threads",os.cpu_count()),
          ("Architecture",platform.machine()),("Storage free",f"{disk.free/2**30:.2f} GiB")]
    try:
        with open("/proc/meminfo",encoding="ascii") as f:
            for line in f:
                if line.startswith(("MemTotal:","MemAvailable:")):
                    key,value=line.split(":",1)
                    rows.append((key,value.strip()))
    except OSError:
        pass
    return rows

def select_profiles(action,profiles,lang):
    if action=="all_servers":
        return profiles
    i=menus.index_for(profiles,lang)
    return [] if i is None else [profiles[i]]

def execute(action,profiles,lang,theme,cache,state,confirm,select=select_profiles):
    """No arbitrary model arguments, no command dispatch, no model feedback loop."""
    if action not in ACTIONS:
        raise ValueError("Unsupported action")
    if action=="none":
        print(menus.tr(lang,"Not supported in read-only mode.","Tento požadavek není v režimu čtení podporován."))
        return
    selected=[]
    if action in ("server_stats","docker_stats","all_servers"):
        selected=select(action,profiles,lang) if profiles else []
        if not selected:
            return
        allowed={monitor.identity(p) for p in profiles}
        if any(monitor.identity(p) not in allowed for p in selected):
            raise ValueError("Unknown SSH target")
    print(data_ui.pairs("AI ACTION",[
        ("Tool",ACTIONS[action][lang=="cs"]),
        ("Target",", ".join(p["name"] for p in selected) or "LOCAL"),
        ("Mode","READ ONLY")],theme,lang))
    if not confirm():
        return
    if action=="local_system":
        print(data_ui.pairs("LOCAL SYSTEM",local_rows(),theme,lang))
        return
    if action=="list_servers":
        print(data_ui.render("SERVERS",("Name","Host","Port"),
            [(p["name"],p["host"],p["port"]) for p in profiles],theme))
        return
    result=monitor.refresh_all(selected,docker=action=="docker_stats")
    cache.update(result)
    dashboard_extra.record(state,selected,result)
    if action=="all_servers":
        rows=[]
        for p in selected:
            d=result.get(monitor.identity(p),{})
            rows.append((p["name"],d.get("state","UNKNOWN"),
                monitor.pct(d.get("cpu_pct")),monitor.pct(d.get("memory_pct")),monitor.pct(d.get("disk_pct"))))
        print(data_ui.render("SERVER OVERVIEW",("Server","SSH","CPU","RAM","DSK"),rows,theme))
    elif action=="docker_stats":
        p=selected[0]
        d=result.get(monitor.identity(p),{})
        counts=d.get("docker_counts")
        rows=[("SSH",d.get("state","UNKNOWN"))]
        if counts is None:
            rows.append(("Docker","N/A"))
        else:
            rows.extend(zip(("All","Running","Stopped","Other","Unhealthy"),counts))
        print(data_ui.pairs("DOCKER | "+p["name"],rows,theme,lang))
    else:
        p=selected[0]
        print(data_ui.pairs("SERVER | "+p["name"],
            monitor.detail_rows(p,result.get(monitor.identity(p)),lang),theme,lang))

def run(runtime,lang,theme,cache,state):
    tr=menus.tr
    print(tr(lang,"Read-only agent. Each operation requires confirmation. /chat TEXT = local chat, 0 = back.",
                  "Agent pouze pro čtení. Každá operace vyžaduje potvrzení. /chat TEXT = lokální chat, 0 = zpět."))
    while runtime.running:
        question=input("AI > ").strip()
        if question in ("","0","/exit"):
            return
        try:
            if question.startswith("/chat "):
                text,speed,rate=runtime.complete(question[6:])
                print(data_ui.pairs("LOCAL CHAT",[("AI",text)],theme,lang))
                if speed is not None:
                    print(f"Generation: {speed:.1f} tok/s")
                elif rate is not None:
                    print(f"End-to-end: {rate:.1f} tok/s")
                continue
            print(tr(lang,"Selecting a tool...","Vybírám nástroj..."),flush=True)
            action=propose(runtime,question)
            profiles=tools.read_profiles("servers") if action in ("list_servers","server_stats","docker_stats","all_servers") else []
            def confirm():
                return input(tr(lang,"Execute read-only action? [y/N]: ","Provést pouze čtení? [a/N]: ")).strip().lower() in (("a","ano") if lang=="cs" else ("y","yes"))
            execute(action,profiles,lang,theme,cache,state,confirm)
        except (ValueError,OSError,KeyError,TypeError) as exc:
            print(tr(lang,"AI error: ","Chyba AI: ")+data_ui.value_text(exc))
