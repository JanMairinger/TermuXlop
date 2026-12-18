# SPDX-License-Identifier: GPL-3.0-only
import shlex
from . import tools, data_ui, network_views
from .banner import color
from .config import THEMES
from .i18n import affirmative_answers, t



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

def field(lang, message_id, previous=""):
    prompt = t(lang, message_id)
    value = input(f"{prompt} [{previous}]: " if previous else f"{prompt}: ").strip()
    return value or previous

def pause(lang):
    input(t(lang, 'common.press_enter_return'))

def edit_entry(kind, lang, old=None):
    old = old or {}
    name = field(lang, 'catalog.name', old.get("name", ""))
    if kind == "servers":
        target = field(lang, 'menus.host_ip', old.get("host", ""))
        user = field(lang, 'menus.ssh_username', old.get("user", ""))
        port = field(lang, 'menus.port', str(old.get("port", 22)))
        key = field(lang, 'menus.private_key_path_optional_clears', old.get("key", ""))
        return tools.ssh_profile(dict(old, name=name, host=target, user=user, port=port, key="" if key == "-" else key))
    from getpass import getpass
    command = getpass(t(lang, 'menus.command_hidden_input_no_secrets_enter_keeps')).strip() or old.get("command", "")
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
            print(t(lang, 'hub.no_matches'))
        value = input(t(lang, 'menus.number_search_for_all_enter_to_cancel')).strip()
        if not value:
            return None
        if value.startswith("/"):
            query = value[1:].strip().casefold()
            continue
        if not value.isascii() or not value.isdigit() or int(value) not in visible:
            raise ValueError(t(lang, 'menus.invalid_number'))
        return int(value) - 1

def profiles(kind, lang, theme):
    title = t(lang, 'app.ssh_manager') if kind == "servers" else t(lang, 'menus.applications')
    while True:
        try:
            entries = tools.read_profiles(kind)
            headers=("#",t(lang, 'catalog.name'))
            rows=[(i,entry["name"]) for i,entry in enumerate(entries,1)]
            if kind=="servers":
                headers+=("Host / IP","SSH", "Port")
                rows=[(i,entry["name"],entry["host"],entry["user"],entry["port"]) for i,entry in enumerate(entries,1)]
            print(data_ui.render(f"{title} ({len(entries)})",headers,rows,theme))
            heading(t(lang, 'menus.actions'),theme)
            if not entries:
                print("│ " + t(lang, 'menus.no_profiles_yet'))
            for n, message_id in (("1", 'menus.connect_run'),
                              ("2", 'menus.add'), ("3", 'menus.edit'),
                              ("4", 'menus.delete'), ("0", 'common.back')):
                option(n, t(lang, message_id), theme)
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
                if input(t(lang, 'common.delete_profile_confirm')).lower() in affirmative_answers(lang):
                    entries.pop(i)
                    tools.write_profiles(kind, entries)
            elif choice == "1":
                entry = entries[i]
                args = tools.ssh_args(entry) if kind == "servers" else shlex.split(entry["command"])
                if kind == "applications":
                    tools.reject_secret(entry["command"])
                    print(t(lang, 'menus.running_saved_application') + entry["name"])
                else:
                    print(t(lang, 'menus.connecting') + entry["name"])
                if kind == "applications" and input(t(lang, 'menus.run_this_command_y_n')).lower() not in affirmative_answers(lang):
                    continue
                print(t(lang, 'docker.exit_code')+f"{tools.run(args)}")
                pause(lang)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            print(t(lang, 'common.error_prefix') + str(exc))
            pause(lang)
            return

def network(lang, theme):
    while True:
        heading(t(lang, 'app.network_tools'), theme)
        for n, message_id in (("1", 'menus.ping_4_packets'),
                          ("2", 'menus.dns_lookup'),
                          ("3", 'menus.tcp_port_check'),
                          ("4", 'menus.local_ip_interfaces'),
                          ("0", 'common.back')):
            option(n, t(lang, message_id), theme)
        finish(theme)
        choice = input("> ").strip()
        if choice in ("0", "00", ""):
            return
        try:
            target=number=None
            if choice == "4":
                code,lines = tools.local_network(runner=tools.capture_read)
            elif choice in ("1", "2", "3"):
                target = field(lang, 'menus.host_ip')
                if choice == "1":
                    code,lines = tools.ping(target,runner=tools.capture_read)
                elif choice == "2":
                    code,lines = tools.resolve(target,runner=tools.capture_read)
                else:
                    number = field(lang, 'menus.tcp_port')
                    code,lines = tools.tcp_check(target,number,runner=tools.capture_read)
            else:
                continue
            rows=network_views.network_rows(choice,target,number,code,lines,lang)
            data_ui.browse(t(lang, 'menus.network_result'),
                           (t(lang, 'table.field'),t(lang, 'table.value')),rows,theme,lang)
        except (ValueError, OSError) as exc:
            print(t(lang, 'common.error_prefix') + str(exc))
        pause(lang)

def updates(lang, theme="ice-blue"):
    from pathlib import Path
    from . import __version__
    rows=[(t(lang, 'menus.installed_version'),__version__)]
    revision = Path(__file__).resolve().parent.parent / "REVISION"
    try:
        installed=revision.read_text(encoding="ascii").strip()
    except OSError:
        installed=None
    rows.append((t(lang, 'menus.installed_commit'),installed))
    try:
        code,lines=tools.update_info(runner=tools.capture_read)
        remote=next((line.split()[0] for line in lines if line.endswith("refs/heads/main") and line.split()),None)
        rows.append((t(lang, 'menus.remote_main_commit'),remote))
        rows.append((t(lang, 'menus.result'),"OK" if code==0 and remote else "ERROR"))
        if installed and remote and code==0:
            rows.append((t(lang, 'menus.comparison'),t(lang, 'menus.current_revision') if installed==remote else t(lang, 'menus.different_revision')))
        if code:
            rows.extend((t(lang, 'menus.diagnostic'),line) for line in lines)
    except (ValueError, OSError) as exc:
        rows.append((t(lang, 'menus.error'),str(exc)))
    print(data_ui.pairs(t(lang, 'menus.update_check'),rows,theme,lang))
    print(t(lang, 'menus.compare_commits_update_manually_from_your_checkout'))
