# SPDX-License-Identifier: GPL-3.0-only
"""Server organization, local navigation and session monitoring."""
import shutil
import subprocess
import time
from . import data_ui, menus, tools, monitor, dashboard_live
from .menus import tr


def palette(options, lang, theme):
    menus.heading(tr(lang,"Find an action","Najít akci"),theme)
    while True:
        query = input(tr(lang,"Search (Enter cancels): ","Hledat (Enter zruší): ")).strip().casefold()
        if not query:
            return None
        matches = [(n,t) for n,t in options if query in (n+" "+t).casefold()]
        for n,title in matches:
            menus.option(n,title,theme)
        if not matches:
            print(tr(lang,"No results","Žádné výsledky"))
            continue
        answer = input(tr(lang,"Action number: ","Číslo akce: ")).strip()
        if not answer:
            return None
        for n,_ in matches:
            if answer.zfill(2)==n:
                return n


def filtered(entries, query):
    def matches(p):
        words = [p["name"],p["host"],p["user"],p.get("group",""),*p.get("tags",[])]
        text = " ".join(words).casefold()
        return all(p.get("favorite") if part=="*" else part in text
                   for part in query.casefold().split())
    return sorted((i for i,p in enumerate(entries) if matches(p)),
                  key=lambda i: not entries[i].get("favorite",False))


def servers(lang,theme,vault=None):
    query = ""
    while True:
        entries = tools.read_profiles("servers")
        if not entries:
            menus.profiles("servers",lang,theme)
            return
        visible = filtered(entries,query)
        rows = []
        for i in visible:
            p = entries[i]
            status = ""
            if vault and vault.matches(p):
                status = tr(lang,"READY · ","ODEMČENO · ") if vault.socket() else tr(lang,"LOCKED · ","ZAMČENO · ")
            rows.append((i+1,status+("★ " if p.get("favorite") else "")+p["name"],
                         f'{p["user"]}@{p["host"]}:{p["port"]}',p.get("group","—"),
                         ", ".join(p.get("tags",[]))))
        print(data_ui.render("SERVER HUB",("#",tr(lang,"Name","Název"),"SSH",
              tr(lang,"Group","Skupina"),tr(lang,"Tags","Štítky")),rows,theme))
        if not rows:
            print(tr(lang,"No matches","Žádné výsledky"))
        print(tr(lang,"/text filter · /* favorites · / all · 0 back",
                 "/text filtr · /* oblíbené · / vše · 0 zpět"))
        if vault:
            print(tr(lang,"Vault: number connects · eN edits · L locks",
                     "Trezor: číslo připojí · eN upraví · L zamkne"))
        value = input(tr(lang,"Number: ","Číslo: ")).strip()
        if vault and value.lower()=="l":
            vault.lock()
            continue
        if value in ("","0"):
            return
        if value.startswith("/"):
            query = value[1:]
            continue
        edit = vault and value.lower().startswith("e")
        if edit:
            value = value[1:]
        if not value.isascii() or not value.isdigit() or len(value)>9:
            continue
        i = int(value)-1
        if i not in visible:
            continue
        p = entries[i]
        print(p["name"], f'{p["user"]}@{p["host"]}:{p["port"]}')
        if vault and vault.matches(p) and not edit:
            vault.unlock()
            tools.run(tools.ssh_args(p))
            return
        original = list(entries)
        p = entries[i] = dict(p)
        action = input(tr(lang,"1 Connect · 2 Toggle ★ · 3 Group / tags · Enter back: ",
                         "1 Připojit · 2 Přepnout ★ · 3 Skupina / štítky · Enter zpět: ")).strip()
        if action=="1":
            if vault and vault.matches(p):
                vault.unlock()
            tools.run(tools.ssh_args(p))
            return
        if action=="2":
            p["favorite"] = not p.get("favorite")
        elif action=="3":
            group = menus.field(lang,"Group (- clears)","Skupina (- smaže)",p.get("group",""))
            tags = menus.field(lang,"Tags separated by commas (- clears)",
                               "Štítky oddělené čárkou (- smaže)",", ".join(p.get("tags",[])))
            p["group"] = "" if group=="-" else group
            p["tags"] = [] if tags=="-" else list(dict.fromkeys(t.strip() for t in tags.split(",") if t.strip()))
        else:
            continue
        if tools.read_profiles("servers") != original:
            raise ValueError(tr(lang,"Profiles changed. Reopen Server Hub.","Profily se změnily. Otevři Server Hub znovu."))
        tools.write_profiles("servers",entries)


def notify(message):
    executable = shutil.which("termux-notification")
    if not executable:
        return False
    try:
        return subprocess.run([executable,"--title","TermuXlop","--content",message],
                              timeout=3,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
    except (OSError,subprocess.TimeoutExpired):
        return False


def toggle(state,lang):
    state["notified"] = {}
    if state.get("notifications"):
        state["notifications"] = False
        print(tr(lang,"Notifications off","Notifikace vypnuté"))
        return
    print(tr(lang,"Android may show server names and alerts on the lock screen.",
             "Android může zobrazit názvy serverů a výstrahy na zamčené obrazovce."))
    if input(tr(lang,"Enable for this session? [y/N] ","Zapnout pro tuto relaci? [a/N] ")).strip().lower() not in ("a","ano","y","yes"):
        return
    state["notifications"] = notify(tr(lang,"Notifications enabled","Notifikace zapnuté"))
    print(tr(lang,"Enabled","Zapnuto") if state["notifications"] else
          tr(lang,"Check Termux:API, termux-api and permissions.",
             "Zkontroluj Termux:API, balíček termux-api a oprávnění."))


def sample(state,profile,data,health):
    key = monitor.identity(profile)
    history = state.setdefault("day",{}).setdefault(key,{})
    minute = int(data["checked"]//60)
    if minute not in history:
        for old in list(history):
            if old <= minute-1440:
                del history[old]
    bucket = history.setdefault(minute, {"errors":0})
    bucket["checked"] = data["checked"]
    bucket["errors"] += int(data.get("state")!="ONLINE")
    rx, tx = dashboard_live.rates(state.get("history",{}).get(key,[]))
    for metric, value in (("rx",rx),("tx",tx),("cpu_pct",data.get("cpu_pct")),
                          ("memory_pct",data.get("memory_pct")),("disk_pct",data.get("disk_pct")),
                          ("cpu_temp_c",data.get("cpu_temp_c"))):
        if value is not None:
            bucket[metric] = max(bucket.get(metric,value),value)
    if not state.get("notifications"):
        return
    tag,_,details = health
    if tag=="PARTIAL":
        return
    sent = state.setdefault("notified",{})
    status = (tag,data.get("state"),tuple(label for label in ("CPU","RAM","DSK") if label in details))
    previous = sent.get(key)
    if previous==status:
        return
    sent[key] = status
    if tag=="OK" and previous is None:
        return
    if not notify(f'{profile["name"]} · {tag} {details}'):
        state["notifications"] = False
        print("TermuXlop: Termux:API unavailable / nedostupné")
        menus.pause(state.get("language","en"))


def hourly(history,now):
    buckets = [[] for _ in range(24)]
    for s in sorted(history.values(),key=lambda s:s["checked"]):
        age = now-s["checked"]
        if 0<=age<86400:
            buckets[int(age//3600)].append(s)
    for hour,items in enumerate(buckets):
        if not items:
            continue
        def peak(key,unit):
            vals = [s[key] for s in items if s.get(key) is not None]
            return f"{max(vals):.1f}{unit}" if vals else "—"
        def speed(key):
            return dashboard_live.rate_label(max((s[key] for s in items if key in s),default=None))
        yield (f"{hour}–{hour+1} h",sum(s["errors"] for s in items),
               *(peak(k,"%") for k in ("cpu_pct","memory_pct","disk_pct")),
               peak("cpu_temp_c","°C"),speed("rx"),speed("tx"))


def history_view(state,lang,theme):
    profiles = tools.read_profiles("servers")
    if profiles:
        i = menus.index_for(profiles,lang)
        if i is None:
            return
        p = profiles[i]
        rows = list(hourly(state.get("day",{}).get(monitor.identity(p),{}),time.time()))
        if rows:
            data_ui.browse("24 h · MAX · "+p["name"],
                (tr(lang,"Ago","Před"),tr(lang,"Errors","Chyby"),"CPU","RAM","DSK","°C","RX","TX"),
                rows,theme,lang)
            return
    print(tr(lang,"No readings yet. Refresh with R.","Zatím žádná měření. Obnov klávesou R."))
