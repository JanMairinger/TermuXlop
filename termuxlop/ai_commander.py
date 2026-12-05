# SPDX-License-Identifier: GPL-3.0-only
"""The model can propose one read-only action; Python decides and executes."""
import json
import http.client
import os
import platform
import shutil
from . import monitor, tools, data_ui, menus, dashboard_extra, ai_router

ACTIONS={
    "none":("No supported operation","Žádná podporovaná operace"),
    "chat":("Conversation only","Pouze konverzace"),
    "local_system":("Local system information","Informace o mobilu / místním systému"),
    "list_servers":("List SSH profiles","Seznam serverů"),
    "server_stats":("Read server CPU/RAM/disk/uptime","Vytížení CPU/RAM/disku a uptime serveru"),
    "docker_stats":("Read Docker container counts","Počty Docker kontejnerů"),
    "all_servers":("Read resource usage of all servers","Vytížení všech serverů"),
    "all_docker":("Read Docker counts on all servers","Počty Docker kontejnerů všech serverů"),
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
        'chat: greetings, casual conversation, explanations, questions without reading actual device/server data.\n'
        'none: any write, restart, install, delete, config edit, arbitrary command, or unsupported action.\n'
        'Examples: Ahoj -> chat; Co je Docker? -> chat; Kolik běží kontejnerů? -> docker_stats.\n'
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
    if action in ("all_servers","all_docker"):
        return profiles
    i=menus.index_for(profiles,lang)
    return [] if i is None else [profiles[i]]

def execute(action,profiles,lang,theme,cache,state,confirm,select=select_profiles):
    """No arbitrary model arguments, no command dispatch, no model feedback loop."""
    if action not in ACTIONS:
        raise ValueError("Unsupported action")
    if action in ("none","chat"):
        print(menus.tr(lang,"No tool executed.","Žádný nástroj nebyl spuštěn."))
        return None
    selected=[]
    if action in ("server_stats","docker_stats","all_servers","all_docker"):
        selected=select(action,profiles,lang) if profiles else []
        if not selected:
            print(menus.tr(lang,"No target selected.","Nebyl vybrán žádný server."))
            return None
        allowed={monitor.identity(p) for p in profiles}
        if any(monitor.identity(p) not in allowed for p in selected):
            raise ValueError("Unknown SSH target")
    print(data_ui.pairs("AI ACTION",[
        ("Tool",ACTIONS[action][lang=="cs"]),
        ("Target",", ".join(p["name"] for p in selected) or "LOCAL"),
        ("Mode","READ ONLY")],theme,lang))
    if not confirm():
        print(menus.tr(lang,"Action cancelled.","Akce zrušena."))
        return None
    if action=="local_system":
        rows=local_rows()
        print(data_ui.pairs("LOCAL SYSTEM",rows,theme,lang))
        return {"local_system":dict(rows)}
    if action=="list_servers":
        print(data_ui.render("SERVERS",("Name","Host","Port"),
            [(p["name"],p["host"],p["port"]) for p in profiles],theme))
        return {"configured_servers":len(profiles)}
    result=monitor.refresh_all(selected,docker=action in ("docker_stats","all_docker"))
    cache.update(result)
    dashboard_extra.record(state,selected,result)
    if action=="all_servers":
        rows=[]
        for p in selected:
            d=result.get(monitor.identity(p),{})
            rows.append((p["name"],d.get("state","UNKNOWN"),
                monitor.pct(d.get("cpu_pct")),monitor.pct(d.get("memory_pct")),monitor.pct(d.get("disk_pct"))))
        print(data_ui.render("SERVER OVERVIEW",("Server","SSH","CPU","RAM","DSK"),rows,theme))
    elif action in ("docker_stats","all_docker"):
        for p in selected:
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
    # Only numeric measurements and a constrained status enter the summary.
    # No paths, raw errors, remote logs, commands, credentials or profile names.
    facts=[]
    for i,p in enumerate(selected[:12],1):
        d=result.get(monitor.identity(p),{})
        status=d.get("state")
        item={"server_number":i,"ssh":status if status in
              ("ONLINE","AUTH","SSH ERROR","TIMEOUT","ERROR") else "UNKNOWN"}
        if status=="ONLINE":
            for key in ("cpu_pct","memory_pct","disk_pct","uptime","cpu_temp_c"):
                value=d.get(key)
                if type(value) in (int,float):
                    item[key]=value
            if action in ("docker_stats","all_docker") and d.get("docker_counts") is not None:
                item["docker"]=dict(zip(("total","running","stopped","other","unhealthy"),d["docker_counts"]))
        facts.append(item)
    return {"servers":facts,"omitted":max(0,len(selected)-len(facts))}

def summarize(facts,lang):
    tr=menus.tr
    if "configured_servers" in facts:
        return tr(lang,"Configured servers: ","Nastavených serverů: ")+str(facts["configured_servers"])
    if "local_system" in facts:
        return tr(lang,"Local measurements are in the table.","Naměřené informace o zařízení jsou v tabulce.")
    lines=[]
    for row in facts.get("servers",[]):
        text=tr(lang,"Server ","Server ")+str(row["server_number"])+": SSH "+row["ssh"]
        if row["ssh"]=="ONLINE":
            if "docker" in row:
                d=row["docker"]
                text+=" | "+tr(lang,"Docker running: ","Docker běží: ")+str(d["running"])
                text+=" | "+tr(lang,"stopped: ","zastavené: ")+str(d["stopped"])
                text+=" | "+tr(lang,"unhealthy: ","nezdravé: ")+str(d["unhealthy"])
            else:
                text+=" | CPU "+monitor.pct(row.get("cpu_pct"))
                text+=" | RAM "+monitor.pct(row.get("memory_pct"))
                text+=" | DSK "+monitor.pct(row.get("disk_pct"))
        lines.append(text)
    if facts.get("omitted",0):
        lines.append(tr(lang,"More results in the table.","Další výsledky jsou v tabulce."))
    return "\n".join(lines)

def reply(runtime,question,lang,theme,history):
    language="Czech" if lang=="cs" else "English"
    previous="\n".join("User: "+q[:150]+"\nAssistant: "+a[:200] for q,a in history[-1:])
    prompt=("You are TermuXlop's local AI assistant. Answer directly and briefly in "+language+
            ". Do not reason aloud or claim live data or actions. Only TermuXlop can run read-only tools after user approval. "+
            previous+"\nUser: "+question)
    text,speed,rate=runtime.complete(prompt[:1800],max_tokens=128)
    print(data_ui.pairs("AI / GEMMA" if runtime.model is not None and
          "gemma" in runtime.model.name.lower() else "AI / LOCAL",[("AI",text)],theme,lang))
    history.append((question[:150],text[:200]))
    del history[:-1]
    if speed is not None:
        print(f"Generation: {speed:.1f} tok/s")
    elif rate is not None:
        print(f"End-to-end: {rate:.1f} tok/s")

def run(runtime,lang,theme,cache,state):
    tr=menus.tr
    history=[]
    last_targets=[]
    print(tr(lang,"AI Commander | Direct mode | /chat TEXT forces chat. /exit returns. Tools require confirmation.",
                  "AI Commander | Přímý režim | /chat TEXT vynutí chat. /exit zpět. Nástroje vyžadují potvrzení."))
    print(tr(lang,"Hello! I can chat or read server statistics.","Ahoj! Můžeme si povídat nebo zkontrolovat servery."))
    while runtime.running:
        question=input("AI > ").strip()
        if question in ("0","/exit"):
            return
        if not question:
            continue
        try:
            if len(question)>1000:
                raise ValueError("Request must contain 1–1000 characters")
            if question.startswith("/chat "):
                reply(runtime,question[6:],lang,theme,history)
                continue
            action=ai_router.route(question)
            if action=="chat":
                reply(runtime,question,lang,theme,history)
                continue
            if action=="none":
                print(tr(lang,"This version only supports read-only tools. Nothing executed.",
                              "Tato verze podporuje pouze čtení. Nic nebylo provedeno."))
                continue
            profiles=tools.read_profiles("servers") if action in ("list_servers","server_stats","docker_stats","all_servers","all_docker") else []
            picked=[]
            def select(action,profiles,lang):
                if action in ("all_servers","all_docker"):
                    chosen=list(profiles)
                else:
                    found=ai_router.target_matches(question,profiles)
                    if len(found)==1:
                        chosen=found
                    else:
                        # Reuse an unambiguous last target only for explicit follow-ups.
                        prior=[p for p in profiles if monitor.identity(p) in last_targets]
                        follow=ai_router.matches(ai_router.fold(question),r"^(a |and |what about )")
                        chosen=prior if not found and follow and len(prior)==1 else select_profiles(action,profiles,lang)
                picked.extend(chosen)
                return chosen
            def confirm():
                return input(tr(lang,"Execute read-only action? [y/N]: ","Provést pouze čtení? [a/N]: ")).strip().lower() in (("a","ano") if lang=="cs" else ("y","yes"))
            facts=execute(action,profiles,lang,theme,cache,state,confirm,select=select)
            if facts is not None:
                if picked:
                    last_targets=[monitor.identity(p) for p in picked]
                print(data_ui.pairs(tr(lang,"MEASURED SUMMARY","NAMĚŘENÝ SOUHRN"),
                                    [("TermuXlop",summarize(facts,lang))],theme,lang))
        except (ValueError,OSError,KeyError,TypeError,http.client.HTTPException) as exc:
            print(tr(lang,"AI error: ","Chyba AI: ")+data_ui.value_text(exc))
