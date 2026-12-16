# SPDX-License-Identifier: GPL-3.0-only
import shlex
from . import tools, data_ui, network_views
from .banner import color
from .config import THEMES

def tr(lang, en, cs):
    return cs if lang == "cs" else en

def heading(title, theme):
    primary, accent = THEMES[theme]
    if theme == "hi-tech":
        print("\n" + color("◢◢ ", accent) + color(title, primary, True))
        return
    print("\n" + color("╭── " + title, primary))

def option(number, title, theme):
    if theme == "hi-tech":
        print(color(f"  {number:>2}  ", THEMES[theme][1], True) + title)
        return
    print("│ " + color(number, THEMES[theme][0]) + "  " + title)

def finish(theme):
    print(color(" ━━━━━━" if theme == "hi-tech" else "╰──", THEMES[theme][0]))

def field(lang, en, cs, previous=""):
    prompt = tr(lang, en, cs)
    value = input(f"{prompt} [{previous}]: " if previous else f"{prompt}: ").strip()
    return value or previous

def pause(lang):
    input(tr(lang, "Press Enter to return", "Stiskni Enter pro návrat"))

def edit_entry(kind, lang, old=None):
    old = old or {}
    name = field(lang, "Name", "Název", old.get("name", ""))
    if kind == "servers":
        target = field(lang, "Host / IP", "Host / IP", old.get("host", ""))
        user = field(lang, "SSH username", "SSH uživatel", old.get("user", ""))
        port = field(lang, "Port", "Port", str(old.get("port", 22)))
        key = field(lang, "Private key path (optional, '-' clears)", "Cesta ke klíči (volitelná, '-' vymaže)", old.get("key", ""))
        return tools.ssh_profile(dict(old, name=name, host=target, user=user, port=port, key="" if key == "-" else key))
    from getpass import getpass
    command = getpass(tr(lang, "Command (hidden input; no secrets; Enter keeps old): ",
                         "Příkaz (skrytý vstup; bez tajných údajů; Enter ponechá původní): ")).strip() or old.get("command", "")
    tools.reject_secret(command)
    return tools.app_profile(dict(name=name, command=command))

def index_for(entries, lang):
    query = ""
    while True:
        visible = set()
        for i, entry in enumerate(entries, 1):
            if query and not any(query in str(v).casefold() for v in
                    (entry["name"],entry.get("host",""),entry.get("user",""),
                     entry.get("group",""),*entry.get("tags",[]))):
                continue
            visible.add(i)
            print(f"{i:02}  {entry['name']}")
        if not visible:
            print(tr(lang, "No matches", "Žádné výsledky"))
        value = input(tr(lang, "Number, /search, / for all, Enter to cancel: ",
                         "Číslo, /hledat, / pro vše, Enter zruší: ")).strip()
        if not value:
            return None
        if value.startswith("/"):
            query = value[1:].strip().casefold()
            continue
        if not value.isascii() or not value.isdigit() or int(value) not in visible:
            raise ValueError(tr(lang, "Invalid number", "Neplatné číslo"))
        return int(value) - 1

def profiles(kind, lang, theme):
    title = tr(lang, "SSH manager", "Správce SSH") if kind == "servers" else tr(lang, "Applications", "Aplikace")
    while True:
        try:
            entries = tools.read_profiles(kind)
            headers=("#",tr(lang,"Name","Název"))
            rows=[(i,entry["name"]) for i,entry in enumerate(entries,1)]
            if kind=="servers":
                headers+=("Host / IP","SSH", "Port")
                rows=[(i,entry["name"],entry["host"],entry["user"],entry["port"]) for i,entry in enumerate(entries,1)]
            print(data_ui.render(f"{title} ({len(entries)})",headers,rows,theme))
            heading(tr(lang,"Actions","Akce"),theme)
            if not entries:
                print("│ " + tr(lang, "No profiles yet", "Zatím žádné profily"))
            for n, en, cs in (("1", "Connect / Run", "Připojit / Spustit"),
                              ("2", "Add", "Přidat"), ("3", "Edit", "Upravit"),
                              ("4", "Delete", "Odstranit"), ("0", "Back", "Zpět")):
                option(n, tr(lang, en, cs), theme)
            finish(theme)
            choice = input("> ").strip()
            if choice in ("0", "00", ""):
                return
            if choice == "2":
                entries.append(edit_entry(kind, lang))
                tools.write_profiles(kind, entries)
                continue
            if choice not in ("1", "3", "4"):
                continue
            if not entries:
                continue
            i = index_for(entries, lang)
            if i is None:
                continue
            if choice == "3":
                entries[i] = edit_entry(kind, lang, entries[i])
                tools.write_profiles(kind, entries)
            elif choice == "4":
                if input(tr(lang, "Delete profile? [y/N]: ", "Odstranit profil? [a/N]: ")).lower() in (("a", "ano") if lang == "cs" else ("y", "yes")):
                    entries.pop(i)
                    tools.write_profiles(kind, entries)
            elif choice == "1":
                entry = entries[i]
                args = tools.ssh_args(entry) if kind == "servers" else shlex.split(entry["command"])
                if kind == "applications":
                    tools.reject_secret(entry["command"])
                    print(tr(lang, "Running saved application: ", "Spouštím uloženou aplikaci: ") + entry["name"])
                else:
                    print(tr(lang, "Connecting: ", "Připojuji: ") + entry["name"])
                if kind == "applications" and input(tr(lang, "Run this command? [y/N]: ", "Spustit příkaz? [a/N]: ")).lower() not in (("a", "ano") if lang == "cs" else ("y", "yes")):
                    continue
                print(tr(lang,"Exit code: ","Návratový kód: ")+f"{tools.run(args)}")
                pause(lang)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            print(tr(lang, "Error: ", "Chyba: ") + str(exc))
            pause(lang)
            return

def network(lang, theme):
    while True:
        heading(tr(lang, "Network tools", "Síťové nástroje"), theme)
        for n, en, cs in (("1", "Ping (4 packets)", "Ping (4 pakety)"),
                          ("2", "DNS lookup", "DNS překlad"),
                          ("3", "TCP port check", "Kontrola TCP portu"),
                          ("4", "Local IP interfaces", "Místní IP rozhraní"),
                          ("0", "Back", "Zpět")):
            option(n, tr(lang, en, cs), theme)
        finish(theme)
        choice = input("> ").strip()
        if choice in ("0", "00", ""):
            return
        try:
            target=number=None
            if choice == "4":
                code,lines = tools.local_network(runner=tools.capture_read)
            elif choice in ("1", "2", "3"):
                target = field(lang, "Host / IP", "Host / IP")
                if choice == "1":
                    code,lines = tools.ping(target,runner=tools.capture_read)
                elif choice == "2":
                    code,lines = tools.resolve(target,runner=tools.capture_read)
                else:
                    number = field(lang, "TCP port", "TCP port")
                    code,lines = tools.tcp_check(target,number,runner=tools.capture_read)
            else:
                continue
            rows=network_views.network_rows(choice,target,number,code,lines,lang)
            data_ui.browse(tr(lang,"NETWORK RESULT","SÍŤOVÝ VÝSLEDEK"),
                           (tr(lang,"Field","Položka"),tr(lang,"Value","Hodnota")),rows,theme,lang)
        except (ValueError, OSError) as exc:
            print(tr(lang, "Error: ", "Chyba: ") + str(exc))
        pause(lang)

def updates(lang, theme="ice-blue"):
    from pathlib import Path
    from . import __version__
    rows=[(tr(lang,"Installed version","Instalovaná verze"),__version__)]
    revision = Path(__file__).resolve().parent.parent / "REVISION"
    try:
        installed=revision.read_text(encoding="ascii").strip()
    except OSError:
        installed=None
    rows.append((tr(lang,"Installed commit","Instalovaný commit"),installed))
    try:
        code,lines=tools.update_info(runner=tools.capture_read)
        remote=next((line.split()[0] for line in lines if line.endswith("refs/heads/main") and line.split()),None)
        rows.append((tr(lang,"Remote main commit","Vzdálený commit main"),remote))
        rows.append((tr(lang,"Result","Výsledek"),"OK" if code==0 and remote else "ERROR"))
        if installed and remote and code==0:
            rows.append((tr(lang,"Comparison","Porovnání"),tr(lang,"Current revision","Shodná revize") if installed==remote else tr(lang,"Different revision","Odlišná revize")))
        if code:
            rows.extend((tr(lang,"Diagnostic","Diagnostika"),line) for line in lines)
    except (ValueError, OSError) as exc:
        rows.append((tr(lang,"Error","Chyba"),str(exc)))
    print(data_ui.pairs(tr(lang,"UPDATE CHECK","KONTROLA AKTUALIZACÍ"),rows,theme,lang))
    print(tr(lang,"Compare commits; update manually from your checkout.",
             "Porovnej commity; aktualizaci spusť ručně ze svého klonu."))
