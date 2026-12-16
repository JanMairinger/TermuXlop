# SPDX-License-Identifier: GPL-3.0-only
import argparse
import os
import platform
import shutil
import sys
from . import __version__, onboarding, vault, hub, menus, docker, bios, control, data_ui, key_agent, key_menu, ai_menu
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
    labels = {"ice-blue":"Retro · Ice Blue", "hi-tech":"Hi-Tech", "matrix":"Matrix",
              "minimal":"Minimal", "award-bios":"Award BIOS"}
    for i, name in enumerate(names, 1):
        mark = "◆" if name == data["theme"] else " "

        print(f"{mark} {i}  {color(labels[name], THEMES[name][0])}  {color('━━', THEMES[name][1])}")
    choice = input(menus.tr(data["language"],"Theme (Enter to go back): ","Motiv (Enter pro návrat): ")).strip()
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
    first_run = False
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
            first_run = True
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
        agent.vault = vault.Vault()
        if first_run:
            data = onboarding.run(data,agent,choose_theme)
        return interactive(data, agent)

def interactive(data, agent):
    cache = {}
    navigation = {}
    while True:
        words = TEXT[data["language"]]
        lang, theme = data["language"], data["theme"]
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
            ("13", "Server Hub"),
            ("16", menus.tr(lang,"Secure Vault","Trezor SSH")),
            ("14", menus.tr(lang,"24h history","Historie 24 h")),
            ("15", menus.tr(lang,"Android notifications","Notifikace Android")),
            ("17", menus.tr(lang,"Getting started","Průvodce nastavením")),
            ("00", words["exit"]),
        )
        used,choice=control.choose(data,cache,navigation,agent)
        clear()
        if not used:
            print(render(theme))
            print(f'\n{words["welcome"]}, {data["name"]}')
            menus.heading(menus.tr(lang, "MAIN MENU", "HLAVNÍ MENU"), theme)
            for number,title in options:
                menus.option(number,title,theme)
            menus.option("/",menus.tr(lang,"Search","Hledat"),theme)
            menus.finish(theme)
            choice=input(f'\n{words["select"]}: ').strip()
            agent.vault.touch()
        if choice == "/":
            choice = hub.palette(options,lang,theme)
            if not choice:
                continue
        if choice=="17":
            data = onboarding.run(data,agent,choose_theme)
            continue
        if choice.lower() in ("lock","l"):
            agent.vault.lock()
            print(menus.tr(lang,"Vault locked","Trezor zamčen"))
            menus.pause(lang)
            continue
        if choice in ("13","14","15","16"):
            try:
                if choice=="13":
                    hub.servers(lang,theme,agent.vault)
                    continue
                if choice=="16":
                    vault.menu(agent.vault,lang,theme)
                    continue
                if choice=="14":
                    hub.history_view(navigation,lang,theme)
                else:
                    hub.toggle(navigation,lang)
            except (OSError,ValueError,TypeError,KeyError) as exc:
                print(data_ui.value_text(exc))
            menus.pause(lang)
            continue
        if choice in ("0", "00"):
            return 0
        if theme == "hi-tech" and used and choice.startswith("C"):
            ai_menu.launch(choice[1:],lang,theme,cache,navigation)
            continue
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
            print(data_ui.pairs("TERMUXLOP", [(menus.tr(lang,"Version","Verze"),__version__),(menus.tr(lang,"License","Licence"),"GPL-3.0-only"),
                ("GitHub","https://github.com/JanMairinger/TermuXlop"),(menus.tr(lang,"Config","Nastavení"),config_path()),
                (menus.tr(lang,"Roadmap","Plány"),words["future"])],theme,lang))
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
