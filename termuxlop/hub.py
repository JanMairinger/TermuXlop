# SPDX-License-Identifier: GPL-3.0-only
"""Server organization, local navigation and session monitoring."""
import shutil
import subprocess
import time
from . import data_ui, menus, tools, monitor, dashboard_live
from .i18n import t


def palette(options, lang, theme):
    menus.heading(t(lang, 'hub.find_an_action'),theme)
    while True:
        query = input(t(lang, 'hub.search_enter_cancels')).strip().casefold()
        if not query:
            return None
        matches = [(n,t) for n,t in options if query in (n+" "+t).casefold()]
        for n,title in matches:
            menus.option(n,title,theme)
        if not matches:
            print(t(lang, 'hub.no_results'))
            continue
        answer = input(t(lang, 'hub.action_number')).strip()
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
                status = t(lang, 'hub.ready') if vault.socket() else t(lang, 'hub.locked')
            rows.append((i+1,status+("★ " if p.get("favorite") else "")+p["name"],
                         f'{p["user"]}@{p["host"]}:{p["port"]}',p.get("group","—"),
                         ", ".join(p.get("tags",[]))))
        print(data_ui.render("SERVER HUB",("#",t(lang, 'catalog.name'),"SSH",
              t(lang, 'hub.group'),t(lang, 'hub.tags')),rows,theme))
        if not rows:
            print(t(lang, 'hub.no_matches'))
        print(t(lang, 'hub.text_filter_favorites_all_0_back'))
        if vault:
            print(t(lang, 'hub.vault_number_connects_en_edits_l_locks'))
        value = input(t(lang, 'hub.number')).strip()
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
        action = input(t(lang, 'hub.profile_choices')).strip()
        if action=="1":
            if vault and vault.matches(p):
                vault.unlock()
            tools.run(tools.ssh_args(p))
            return
        if action=="2":
            p["favorite"] = not p.get("favorite")
        elif action=="3":
            group = menus.field(lang,'hub.group_clears',p.get("group",""))
            tags = menus.field(lang,'hub.tags_separated_by_commas_clears',", ".join(p.get("tags",[])))
            p["group"] = "" if group=="-" else group
            p["tags"] = [] if tags=="-" else list(dict.fromkeys(t.strip() for t in tags.split(",") if t.strip()))
        else:
            continue
        if tools.read_profiles("servers") != original:
            raise ValueError(t(lang, 'hub.profiles_changed_reopen_server_hub'))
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
        print(t(lang, 'hub.notifications_off'))
        return
    print(t(lang, 'hub.android_may_show_server_names_and_alerts'))
    if input(t(lang, 'hub.enable_for_this_session_y_n')).strip().lower() not in ("a","ano","y","yes"):
        return
    state["notifications"] = notify(t(lang, 'hub.notifications_enabled'))
    print(t(lang, 'hub.enabled') if state["notifications"] else
          t(lang, 'hub.check_termux_api_termux_api_and_permissions'))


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
                (t(lang, 'hub.ago'),t(lang, 'hub.errors'),"CPU","RAM","DSK","°C","RX","TX"),
                rows,theme,lang)
            return
    print(t(lang, 'hub.no_readings_yet_refresh_with_r'))
