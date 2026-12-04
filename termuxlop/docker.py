# SPDX-License-Identifier: GPL-3.0-only
"""Remote Docker CLI over an existing user-selected OpenSSH profile."""
import re
import shlex
from . import tools, menus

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

def command_args(profile, action, container=None, sudo=False):
    if action in READ_ACTIONS and container is None:
        parts = READ_ACTIONS[action]
    elif action in CONTAINER_ACTIONS:
        parts = CONTAINER_ACTIONS[action] + [container_name(container)]
    else:
        raise ValueError("Unsupported Docker action")
    remote = (["sudo", "--"] if sudo else []) + ["docker"] + parts
    args = tools.ssh_args(profile)
    # A TTY allows normal interactive SSH and sudo authentication.
    return args[:1] + ["-t", "-o", "ConnectTimeout=10", "-o",
                       "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2"] + args[1:] + [shlex.join(remote)]

def execute(profile, action, container=None, sudo=False, confirmed=False):
    if action in MUTATIONS and confirmed is not True:
        raise ValueError("Explicit confirmation required")
    return tools.run(command_args(profile, action, container, sudo))

def confirm(lang, profile, action, target):
    tr = menus.tr
    print(tr(lang, "WARNING: This changes a remote container and may interrupt services.",
             "POZOR: Tato akce mění vzdálený kontejner a může přerušit služby."))
    print(f"{profile['name']} ({profile['user']}@{profile['host']}:{profile['port']})")
    print(f"docker {action} {target}")
    token = "ANO" if lang == "cs" else "YES"
    return input(tr(lang, f"Type {token} to confirm: ", f"Potvrď napsáním {token}: ")).strip() == token

def menu(lang, theme):
    tr = menus.tr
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
        while True:
            menus.heading("Docker | " + profile["name"], theme)
            print(f"│ {profile['user']}@{profile['host']}:{profile['port']}")
            print("│ " + ("sudo docker" if sudo else "docker"))
            actions = (
                ("1", "ps", "All containers", "Všechny kontejnery"),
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
            if choice in ("0", "00", ""):
                return
            action = next((a for n, a, _, _ in actions if n == choice), None)
            if action is None:
                continue
            try:
                target = None
                if action in CONTAINER_ACTIONS:
                    # List first to reduce mistakes, then require an explicit name or ID.
                    if execute(profile, "ps", sudo=sudo) != 0:
                        print(tr(lang, "Cannot list containers. Check Docker permissions.", "Nelze vypsat kontejnery. Ověř oprávnění Dockeru."))
                        menus.pause(lang)
                        continue
                    target = input(tr(lang, "Container name / ID (Enter cancels): ", "Název / ID kontejneru (Enter zruší): ")).strip()
                    if not target:
                        continue
                    target = container_name(target)
                approved = action not in MUTATIONS or confirm(lang, profile, action, target)
                if not approved:
                    print(tr(lang, "Cancelled.", "Zrušeno."))
                    continue
                result = execute(profile, action, target, sudo=sudo, confirmed=approved)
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
