# SPDX-License-Identifier: GPL-3.0-only
"""Remote Docker CLI over an existing user-selected OpenSSH profile."""
import re
import shlex
from . import tools, menus, docker_list
from .ssh_session import SSHSession

CONTAINER_ACTIONS = {
    "logs": ["logs", "--tail", "100"],
    "start": ["start"],
    "stop": ["stop"],
    "restart": ["restart"],
}
MUTATIONS = frozenset(("start", "stop", "restart"))
READ_ACTIONS = {
    "ps": ["ps", "-a", "--format", "table {{.Names}}\t{{.Status}}\t{{.Image}}"],
    "stats": ["stats", "--no-stream", "--format", "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}"],
    "images": ["image", "ls"],
    "compose": ["compose", "ls", "--all"],
    "version": ["version"],
    "disk": ["system", "df"],
}

def container_name(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,254}", value):
        raise ValueError("Invalid container name or ID")
    return value

def command_args(profile, action, container=None, sudo=False, session=None):
    if action == "structured_ps" and container is None:
        parts = ["ps", "-a", "--no-trunc", "--format", docker_list.FORMAT]
    elif action in READ_ACTIONS and container is None:
        parts = READ_ACTIONS[action]
    elif action in CONTAINER_ACTIONS:
        parts = CONTAINER_ACTIONS[action] + [container_name(container)]
    else:
        raise ValueError("Unsupported Docker action")
    remote = (["sudo", "--"] if sudo else []) + ["docker"] + parts
    args = tools.ssh_args(profile)
    # A TTY allows normal interactive SSH and sudo authentication.
    options = session.options() if session is not None else []
    return args[:1] + options + ["-t", "-o", "ConnectTimeout=10", "-o",
                       "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2"] + args[1:] + [shlex.join(remote)]

def execute(profile, action, container=None, sudo=False, confirmed=False, session=None):
    if action in MUTATIONS and confirmed is not True:
        raise ValueError("Explicit confirmation required")
    return tools.run(command_args(profile, action, container, sudo, session))

def confirm(lang, profile, action, target, name=None):
    tr = menus.tr
    print(tr(lang, "WARNING: This changes a remote container and may interrupt services.",
             "POZOR: Tato akce mění vzdálený kontejner a může přerušit služby."))
    print(f"{profile['name']} ({profile['user']}@{profile['host']}:{profile['port']})")
    if name is not None:
        print(f"Container: {name}")
    print(f"docker {action} {target}")
    token = "ANO" if lang == "cs" else "YES"
    return input(tr(lang, f"Type {token} to confirm: ", f"Potvrď napsáním {token}: ")).strip() == token

def menu(lang, theme):
    tr = menus.tr
    session = None
    try:
        profiles = tools.read_profiles("servers")
        if not profiles:
            print(tr(lang, "Add an SSH server first.", "Nejdřív přidej SSH server."))
            menus.pause(lang)
            return
        menus.heading(tr(lang, "Docker - select server", "Docker - vyber server"), theme)
        selected = menus.index_for(profiles, lang)
        if selected is None:
            return
        profile = profiles[selected]
        mode = input(tr(lang, "Use sudo on server? [y/N]: ", "Použít sudo na serveru? [a/N]: ")).strip().lower()
        sudo = mode in (("a", "ano") if lang == "cs" else ("y", "yes"))
        reuse = input(tr(lang, "Reuse SSH connection during this menu? [Y/n]: ",
                         "Opakovaně použít SSH spojení v tomto menu? [A/n]: ")).strip().lower()
        if reuse in ("", "y", "yes", "a", "ano"):
            session = SSHSession(profile)
            if not session.start():
                print(tr(lang, "SSH reuse unavailable; using separate connections.",
                         "Sdílení SSH nedostupné; používám samostatná spojení."))
                session = None
        while True:
            menus.heading("Docker | " + profile["name"], theme)
            print(f"│ {profile['user']}@{profile['host']}:{profile['port']}")
            print("│ " + ("sudo docker" if sudo else "docker"))
            if session is not None:
                print("│ " + tr(lang, "SSH reuse enabled", "Opakované SSH povoleno"))
            actions = (
                ("1", "ps", "All containers (numbered)", "Všechny kontejnery (číslované)"),
                ("2", "stats", "CPU / RAM usage", "Vytížení CPU / RAM"),
                ("3", "logs", "Last 100 log lines", "Posledních 100 řádků logu"),
                ("4", "start", "Start container", "Spustit kontejner"),
                ("5", "stop", "Stop container", "Zastavit kontejner"),
                ("6", "restart", "Restart container", "Restartovat kontejner"),
                ("7", "images", "Images", "Obrazy"),
                ("8", "compose", "Compose projects", "Compose projekty"),
                ("9", "disk", "Docker disk usage", "Využití disků Dockeru"),
                ("10", "version", "Docker version / connection", "Verze Dockeru / spojení"),
            )
            for number, action, en, cs in actions:
                menus.option(number, tr(lang, en, cs), theme)
            menus.option("0", tr(lang, "Back", "Zpět"), theme)
            menus.finish(theme)
            choice = input("> ").strip()
            if choice.isascii() and choice.isdigit() and len(choice) <= 3:
                choice = str(int(choice))
            if choice in ("0", "00", ""):
                return
            action = next((a for n, a, _, _ in actions if n == choice), None)
            if action is None:
                continue
            try:
                target = None
                name = None
                if action == "ps" or action in CONTAINER_ACTIONS:
                    rows = docker_list.capture(command_args(profile, "structured_ps", sudo=sudo, session=session))
                    docker_list.display(rows, lang)
                    if action == "ps" or not rows:
                        menus.pause(lang)
                        continue
                    selected = docker_list.select(rows, input(tr(lang, "Container number (Enter cancels): ",
                                                                "Číslo kontejneru (Enter zruší): ")).strip())
                    if selected is None:
                        continue
                    target = selected["id"]
                    name = selected["name"]
                approved = action not in MUTATIONS or confirm(lang, profile, action, target, name)
                if not approved:
                    print(tr(lang, "Cancelled.", "Zrušeno."))
                    continue
                result = execute(profile, action, target, sudo=sudo, confirmed=approved, session=session)
                print(f"Exit code: {result}")
                if result:
                    print(tr(lang, "Check the SSH/Docker error above.", "Zkontroluj chybu SSH/Dockeru výše."))
            except (ValueError, OSError) as exc:
                print(tr(lang, "Error: ", "Chyba: ") + str(exc))
            except KeyboardInterrupt:
                print("\n" + tr(lang, "Interrupted; check container state before retrying.", "Přerušeno; před opakováním ověř stav kontejneru."))
            menus.pause(lang)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(tr(lang, "Error: ", "Chyba: ") + str(exc))
        menus.pause(lang)
    finally:
        if session is not None:
            session.close()
