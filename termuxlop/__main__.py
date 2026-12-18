# SPDX-License-Identifier: GPL-3.0-only
import argparse
import os
import platform
import shutil
import sys
from . import __version__, onboarding, vault, hub, menus, docker, bios, control, data_ui, key_agent, key_menu, ai_menu
from .banner import render, color
from .config import DEFAULT, THEMES, config_path, load, save
from .i18n import t


def clear():
    if sys.stdout.isatty() and os.environ.get("TERM") != "dumb":
        print("\033[2J\033[H", end="")

def choose_language(current):
    while True:
        answer = input(t(current, "app.language_picker", current=current)).strip()
        if answer == "":
            return current
        if answer in ("1", "2"):
            return {"1": "en", "2": "cs"}[answer]
        print(t(current, "app.language_invalid"))

def profile(data):
    result = dict(data)
    result["language"] = choose_language(result["language"])
    while True:
        name = input(t(result["language"], "app.display_name_prompt", current=result["name"])).strip()
        if not name:
            break
        if len(name) <= 40 and name.isprintable():
            result["name"] = name
            break
        print(t(result["language"], 'app.badname'))
    save(result)
    return result

def choose_theme(data):
    names = list(THEMES)
    labels = {"ice-blue":"Retro · Ice Blue", "hi-tech":"Hi-Tech", "matrix":"Matrix",
              "minimal":"Minimal", "award-bios":"Award BIOS"}
    for i, name in enumerate(names, 1):
        mark = "◆" if name == data["theme"] else " "

        print(f"{mark} {i}  {color(labels[name], THEMES[name][0])}  {color('━━', THEMES[name][1])}")
    choice = input(t(data["language"], 'app.theme_enter_to_go_back')).strip()
    if choice in {str(i) for i in range(1, len(names)+1)}:
        result = dict(data, theme=names[int(choice)-1])
        save(result)
        return result
    if choice:
        print(t(data['language'], 'common.invalid_option'))
        input(t(data['language'], 'common.press_enter_return'))
    return data

def system_info(lang="en", theme="ice-blue"):
    disk=shutil.disk_usage(os.path.expanduser("~"))
    rows=[("OS / kernel",f"{platform.system()} {platform.release()}"),
          (t(lang, 'app.architecture'),platform.machine()),
          ("Python",platform.python_version()),
          (t(lang, 'app.cpu_threads'),os.cpu_count()),
          (t(lang, 'app.storage_free'),f"{disk.free/2**30:.1f} GiB / {disk.total/2**30:.1f} GiB")]
    try:
        with open("/proc/meminfo",encoding="utf-8") as handle:
            for line in handle:
                if line.startswith(("MemTotal:","MemAvailable:")):
                    key,value=line.split(":",1)
                    rows.append((key,value.strip()))
    except OSError:
        pass
    print(data_ui.pairs(t(lang, 'app.local_system'),rows,theme,lang))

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
            print(t(data["language"], "app.first_run_title"))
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
        lang, theme = data["language"], data["theme"]
        options = (
            ("01", t(lang, 'app.system')),
            ("02", t(lang, 'app.ssh_manager')),
            ("03", t(lang, 'app.network_tools')),
            ("04", t(lang, 'app.applications')),
            ("05", t(lang, 'app.profile')),
            ("06", t(lang, 'app.theme')),
            ("07", t(lang, 'app.check_remote_revision')),
            ("08", t(lang, 'app.about')),
            ("09", t(lang, 'app.docker_manager')),
            ("10", t(lang, 'app.server_monitor')),
            ("11", t(lang, 'app.ssh_key_manager')),
            ("12", t(lang, 'app.ai_model_manager')),
            ("13", "Server Hub"),
            ("16", t(lang, 'app.secure_vault')),
            ("14", t(lang, 'app.history_24h')),
            ("15", t(lang, 'app.android_notifications')),
            ("17", t(lang, 'app.getting_started')),
            ("00", t(lang, 'app.exit')),
        )
        used,choice=control.choose(data,cache,navigation,agent)
        clear()
        if not used:
            print(render(theme))
            print(t(lang, "app.welcome_name", name=data["name"]))
            menus.heading(t(lang, 'app.main_menu'), theme)
            for number,title in options:
                menus.option(number,title,theme)
            menus.option("/",t(lang, 'app.search'),theme)
            menus.finish(theme)
            choice=input(t(lang, "app.select_prompt")).strip()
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
            print(t(lang, 'app.vault_locked'))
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
            print(t(data['language'], 'app.saved'))
        elif choice in ("6", "06"):
            data = choose_theme(data)
            continue
        elif choice in ("7", "07"):
            menus.updates(lang,theme)
        elif choice in ("8", "08"):
            print(data_ui.pairs("TERMUXLOP", [(t(lang, 'app.version'),__version__),(t(lang, 'app.license'),"GPL-3.0-only"),
                ("GitHub","https://github.com/JanMairinger/TermuXlop"),(t(lang, 'app.config'),config_path()),
                (t(lang, 'app.roadmap'),t(lang, 'app.future'))],theme,lang))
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
            print(t(lang, 'common.invalid_option'))
        input(t(data['language'], 'common.press_enter_return'))

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyboardInterrupt, EOFError):
        print()
        raise SystemExit(0)
    except OSError as exc:
        print(f"TermuXlop: {exc}", file=sys.stderr)
        raise SystemExit(1)
