# SPDX-License-Identifier: GPL-3.0-only
import argparse
import os
import platform
import shutil
import sys
from . import __version__, menus, docker, bios, control, data_ui, key_agent, key_menu, ai_menu
from .banner import render, color
from .config import DEFAULT, THEMES, config_path, load, save

TEXT = {
    "en": {
        "welcome": "Welcome", "system": "System information",
        "profile": "Edit profile", "theme": "Change theme",
        "about": "About", "exit": "Exit", "select": "Select option",
        "back": "Press Enter to return", "invalid": "Invalid option",
        "name": "Display name", "saved": "Settings saved",
        "setup": "Initial setup", "language": "Language",
        "future": "AI preview available. Native VPN and plugins are planned.",
        "badname": "Use 1–40 printable characters.",
    },
    "cs": {
        "welcome": "Vítej", "system": "Informace o systému",
        "profile": "Upravit profil", "theme": "Změnit motiv",
        "about": "O aplikaci", "exit": "Konec", "select": "Vyber možnost",
        "back": "Stiskni Enter pro návrat", "invalid": "Neplatná volba",
        "name": "Zobrazované jméno", "saved": "Nastavení uloženo",
        "setup": "První nastavení", "language": "Jazyk",
        "future": "AI je dostupná jako náhled. VPN a pluginy jsou v plánu.",
        "badname": "Použij 1–40 tisknutelných znaků.",
    },
}

def clear():
    if sys.stdout.isatty() and os.environ.get("TERM") != "dumb":
        print("\033[2J\033[H", end="")

def choose_language(current):
    while True:
        answer = input(f"Language / Jazyk: 1) English  2) Čeština [{current}]: ").strip()
        if answer == "":
            return current
        if answer in ("1", "2"):
            return {"1": "en", "2": "cs"}[answer]
        print("Invalid option / Neplatná volba")

def profile(data):
    result = dict(data)
    result["language"] = choose_language(result["language"])
    words = TEXT[result["language"]]
    while True:
        name = input(f'{words["name"]} [{result["name"]}]: ').strip()
        if not name:
            break
        if len(name) <= 40 and name.isprintable():
            result["name"] = name
            break
        print(words["badname"])
    save(result)
    return result

def choose_theme(data):
    names = list(THEMES)
    for i, name in enumerate(names, 1):
        print(f"{i}) {color(name, THEMES[name][0])}")
    choice = input("Theme / Motiv [Enter = back]: ").strip()
    if choice in {str(i) for i in range(1, len(names)+1)}:
        result = dict(data, theme=names[int(choice)-1])
        save(result)
        return result
    if choice:
        print(TEXT[data["language"]]["invalid"])
        input(TEXT[data["language"]]["back"])
    return data

def system_info(lang="en", theme="ice-blue"):
    tr=menus.tr
    disk=shutil.disk_usage(os.path.expanduser("~"))
    rows=[("OS / kernel",f"{platform.system()} {platform.release()}"),
          (tr(lang,"Architecture","Architektura"),platform.machine()),
          ("Python",platform.python_version()),
          (tr(lang,"CPU threads","CPU vlákna"),os.cpu_count()),
          (tr(lang,"Storage free","Volné úložiště"),f"{disk.free/2**30:.1f} GiB / {disk.total/2**30:.1f} GiB")]
    try:
        with open("/proc/meminfo",encoding="utf-8") as handle:
            for line in handle:
                if line.startswith(("MemTotal:","MemAvailable:")):
                    key,value=line.split(":",1)
                    rows.append((key,value.strip()))
    except OSError:
        pass
    print(data_ui.pairs(tr(lang,"LOCAL SYSTEM","MÍSTNÍ SYSTÉM"),rows,theme,lang))

def main():
    parser = argparse.ArgumentParser(description="TermuXlop terminal toolkit")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--banner", action="store_true", help="Display banner only")
    args = parser.parse_args()
    try:
        data = load()
    except FileNotFoundError:
        data = dict(DEFAULT)
        if not args.banner:
            if not sys.stdin.isatty():
                print("Initial setup requires an interactive terminal.", file=sys.stderr)
                return 2
            print(render(data["theme"]))
            print("Initial setup / První nastavení")
            data = profile(data)
    except (ValueError, OSError) as exc:
        print(f"Cannot read configuration {config_path()}: {exc}", file=sys.stderr)
        return 2
    if args.banner:
        print(render(data["theme"]))
        return 0
    if not sys.stdin.isatty():
        print("Interactive terminal required.", file=sys.stderr)
        return 2
    with key_agent.Agent() as agent:
        return interactive(data, agent)

def interactive(data, agent):
    cache = {}
    navigation = {}
    while True:
        words = TEXT[data["language"]]
        primary, accent = THEMES[data["theme"]]
        clear()
        print(render(data["theme"]))
        print(f'\n{words["welcome"]}, {data["name"]}')
        lang, theme = data["language"], data["theme"]
        menus.heading(menus.tr(lang, "MAIN MENU", "HLAVNÍ MENU"), theme)
        options = (
            ("01", words["system"]),
            ("02", menus.tr(lang, "SSH manager", "Správce SSH")),
            ("03", menus.tr(lang, "Network tools", "Síťové nástroje")),
            ("04", menus.tr(lang, "Applications", "Moje aplikace")),
            ("05", words["profile"]),
            ("06", words["theme"]),
            ("07", menus.tr(lang, "Check remote revision", "Kontrola aktualizací")),
            ("08", words["about"]),
            ("09", menus.tr(lang, "Docker manager", "Správce Dockeru")),
            ("10", menus.tr(lang, "Server monitor", "Monitoring serverů")),
            ("11", menus.tr(lang, "SSH key manager", "Správce SSH klíčů")),
            ("12", menus.tr(lang, "AI model manager", "Správce AI modelů")),
            ("00", words["exit"]),
        )
        for number,title in options:
            menus.option(number,title,theme)
        menus.finish(theme)
        used,choice=control.choose(data,cache,navigation,agent)
        if not used:
            choice=input(f'\n{words["select"]}: ').strip()
        if choice in ("0", "00"):
            return 0
        if choice in ("1", "01"):
            system_info(lang,theme)
        elif choice in ("2", "02"):
            menus.profiles("servers", lang, theme)
            continue
        elif choice in ("3", "03"):
            menus.network(lang, theme)
            continue
        elif choice in ("4", "04"):
            menus.profiles("applications", lang, theme)
            continue
        elif choice in ("5", "05"):
            data = profile(data)
            print(TEXT[data["language"]]["saved"])
        elif choice in ("6", "06"):
            data = choose_theme(data)
            continue
        elif choice in ("7", "07"):
            menus.updates(lang,theme)
        elif choice in ("8", "08"):
            print(data_ui.pairs("TERMUXLOP", [("Version",__version__),("License","GPL-3.0-only"),
                ("GitHub","https://github.com/JanMairinger/TermuXlop"),("Config",config_path()),
                ("Roadmap",words["future"])],theme,lang))
        elif choice in ("9", "09"):
            docker.menu(lang, theme)
            continue
        elif choice == "10":
            control.plain_monitor(data,cache,navigation)
            continue
        elif choice == "11":
            key_menu.menu(agent,lang,theme)
            continue
        elif choice == "12":
            ai_menu.menu(lang,theme,cache,navigation)
            continue
        else:
            print(words["invalid"])
        input(TEXT[data["language"]]["back"])

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyboardInterrupt, EOFError):
        print()
        raise SystemExit(0)
    except OSError as exc:
        print(f"TermuXlop: {exc}", file=sys.stderr)
        raise SystemExit(1)
