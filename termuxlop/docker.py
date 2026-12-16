# SPDX-License-Identifier: GPL-3.0-only
"""Remote Docker CLI over an existing user-selected OpenSSH profile."""
import re
import shlex
from . import tools, menus, docker_web, docker_list, docker_ui, bios, data_ui, docker_views
from .ssh_session import SSHSession

CONTAINER_ACTIONS = {
    "live": ["logs", "--follow", "--tail", "100"],
    "logs": ["logs", "--tail", "100"],
    "inspect": ["inspect", "--type", "container", "--format", (
        "Name: {{.Name}}\nID: {{.Id}}\nImage: {{.Config.Image}}\n"
        "Created: {{.Created}}\nState: {{.State.Status}}\n"
        "Started: {{.State.StartedAt}}\nFinished: {{.State.FinishedAt}}\n"
        "PID: {{.State.Pid}}\nExit code: {{.State.ExitCode}}\n"
        "OOM killed: {{.State.OOMKilled}}\nRestarts: {{.RestartCount}}\n"
        "Health: {{if .State.Health}}{{.State.Health.Status}}{{else}}not configured{{end}}\n"
        "Restart policy: {{.HostConfig.RestartPolicy.Name}}\n"
        "Memory limit bytes: {{.HostConfig.Memory}}\n"
        "Nano CPUs: {{.HostConfig.NanoCpus}}\n"
        "Ports: {{json .NetworkSettings.Ports}}\n"
        "Networks: {{range $k,$v := .NetworkSettings.Networks}}{{$k}} {{end}}\n"
        "Mounts: {{range .Mounts}}{{.Type}}:{{.Destination}} (rw={{.RW}}) {{end}}"
    )],
    "container_stats": ["stats", "--no-stream", "--format",
                        "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.NetIO}}\t{{.BlockIO}}\t{{.PIDs}}"],
    "start": ["start"],
    "stop": ["stop"],
    "restart": ["restart"],
}
MUTATIONS = frozenset(("start", "stop", "restart"))
READ_ACTIONS = {
    "ps": ["ps", "-a", "--format", "table {{.Names}}\t{{.Status}}\t{{.Image}}"],
    "stats": ["stats", "--no-stream", "--format", "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.NetIO}}\t{{.BlockIO}}\t{{.PIDs}}"],
    "images": ["image", "ls"],
    "compose": ["compose", "ls", "--all"],
    "version": ["version"],
    "disk": ["system", "df"],
    "info": ["info", "--format", "Docker: {{.ServerVersion}}\nOS: {{.OperatingSystem}}\nKernel: {{.KernelVersion}}\nArchitecture: {{.Architecture}}\nCPUs: {{.NCPU}}\nRAM bytes: {{.MemTotal}}\nStorage driver: {{.Driver}}\nContainers: {{.Containers}}\nImages: {{.Images}}"],
    "networks": ["network", "ls"],
    "volumes": ["volume", "ls"],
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
    return remote_args(profile, parts, sudo, session)


def remote_args(profile, parts, sudo, session):
    remote = (["sudo", "--"] if sudo else []) + ["docker"] + parts
    args = tools.ssh_args(profile)
    # A TTY allows normal interactive SSH and sudo authentication.
    options = session.options() if session is not None else []
    return args[:1] + options + ["-t", "-o", "ConnectTimeout=10", "-o",
                       "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2"] + args[1:] + [shlex.join(remote)]

def execute(profile, action, container=None, sudo=False, confirmed=False, session=None):
    if action in MUTATIONS and confirmed is not True:
        raise ValueError("Explicit confirmation required")
    if action in MUTATIONS and not re.fullmatch(r"[a-f0-9]{64}", container or ""):
        raise ValueError("A full container ID is required for changes")
    return docker_list.safe_run(command_args(profile, action, container, sudo, session))

def show_result(profile, action, lang, theme, container=None, sudo=False, confirmed=False, session=None):
    if action not in docker_views.ACTIONS:
        return execute(profile, action, container, sudo, confirmed, session)
    args = command_args(profile, action, container, sudo, session)
    original = shlex.split(args[-1])
    prefix = 3 if sudo else 1
    remote = original[:prefix] + docker_views.parts(action, original[prefix:])
    if action in docker_views.VIEWS and action != "compose":
        args[-1] = shlex.join(remote)
    else:
        args[-1] = shlex.join(["sh", "-c", docker_views.WRAP, "termuxlop"] + remote)
    lines = docker_list.capture(args, parser=docker_views.parse_line)
    title, headers, rows = docker_views.view(action, lines, lang)
    data_ui.browse(title, headers, rows, theme, lang)
    return 0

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

def detail(profile, row, lang, theme, sudo, session):
    tr = menus.tr
    actions = (
        ("1","inspect","Detailed inspection","Podrobný detail"),
        ("2","container_stats","CPU / RAM / I/O / PIDs","CPU / RAM / I/O / procesy"),
        ("3","logs","Last 100 log lines","Posledních 100 řádků logu"),
        ("4","start","Start","Spustit"),
        ("5","stop","Stop","Zastavit"),
        ("6","restart","Restart","Restartovat"),
        ("7","web","Browser / SSH tunnel","Prohlížeč / SSH tunel"),
        ("8","live","Live logs","Živé logy"),
    )
    while True:
        docker_ui.clear()
        print(docker_ui.panel([tr(lang," CONTAINER / DETAIL"," DETAIL KONTEJNERU"), " "+row["name"],
                               " "+row["status"], tr(lang," Image: "," Obraz: ")+row["image"]],theme))
        print(data_ui.pairs("DETAIL", [(key, row.get(key) or "-")
              for key in ("id","created","ports","networks","mounts")], theme, lang))
        options=[(n,tr(lang,en,cs)) for n,_,en,cs in actions]+[("0",tr(lang,"Back","Zpět"))]
        used,choice=bios.choose(tr(lang,"CONTAINER ACTIONS","AKCE KONTEJNERU"),options,theme,
                                "\n".join((row["name"],tr(lang,"Status: ","Stav: ")+row["status"],tr(lang,"Image: ","Obraz: ")+row["image"],
                                           tr(lang,"Ports: ","Porty: ")+(row.get("ports") or "-"),
                                           tr(lang,"Networks: ","Sítě: ")+(row.get("networks") or "-"))),lang=lang)
        if not used:
            for n,title in options:
                menus.option(n,title,theme)
            choice=input("> ").strip()
        if choice in ("0","00","",None):
            return
        action=next((a for n,a,_,_ in actions if n==choice),None)
        if action is None:
            continue
        approved=action not in MUTATIONS or confirm(lang,profile,action,row["id"],row["name"])
        if not approved:
            continue
        if action in ("logs","live"):
            print(tr(lang, "Logs may contain secrets. Do not share them.", "Logy mohou obsahovat tajné údaje. Nesdílej je."))
        try:
            if action=="web":
                docker_web.menu(profile,row,lang,session)
                menus.pause(lang)
                continue
            if action=="live":
                print(tr(lang,"Ctrl+C stops following","Ctrl+C ukončí sledování"),flush=True)
            code=show_result(profile,action,lang,theme,row["id"],sudo=sudo,confirmed=approved,session=session)
        except KeyboardInterrupt:
            if action in ("live","web"):
                continue
            raise
        except (ValueError,OSError) as exc:
            print(tr(lang,"Error: ","Chyba: ")+str(exc))
            menus.pause(lang)
            continue
        print(tr(lang,"Exit code: ","Návratový kód: ")+f"{code}")
        menus.pause(lang)
        # Re-fetch the container list after a state change, even on failure.
        if action in MUTATIONS:
            return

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
            docker_ui.clear()
            print(docker_ui.panel([tr(lang," TERMUXLOP / DOCKER MANAGER"," TERMUXLOP / SPRÁVCE DOCKERU"),
                  " Server: " + profile["name"],
                  f" {profile['user']}@{profile['host']}:{profile['port']}",
                  tr(lang," Mode: "," Režim: ") + ("sudo docker" if sudo else "docker") +
                  (tr(lang," | SSH reuse ON"," | Sdílení SSH zapnuto") if session is not None else tr(lang," | SSH reuse OFF"," | Sdílení SSH vypnuto"))], theme))
            menus.heading(tr(lang, "OPERATIONS", "OPERACE"), theme)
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
                ("11", "info", "Docker host information", "Informace o Docker serveru"),
                ("12", "networks", "Docker networks", "Docker sítě"),
                ("13", "volumes", "Docker volumes", "Docker svazky"),
                ("14", "catalog", "Image catalog / deploy", "Katalog obrazů / nasadit"),
            )
            for number, action, en, cs in actions:
                menus.option(number, tr(lang, en, cs), theme)
            menus.option("0", tr(lang, "Back", "Zpět"), theme)
            menus.finish(theme)
            used, choice = bios.choose(tr(lang,"DOCKER MANAGER","SPRÁVCE DOCKERU"), [(n,tr(lang,en,cs)) for n,_,en,cs in actions]+[("0",tr(lang,"Back","Zpět"))], theme, profile["name"]+" | "+("sudo docker" if sudo else "docker"),lang=lang)
            if not used:
                choice = input("> ").strip()
            if choice.isascii() and choice.isdigit() and len(choice) <= 3:
                choice = str(int(choice))
            if choice in ("0", "00", ""):
                return
            action = next((a for n, a, _, _ in actions if n == choice), None)
            if action is None:
                continue
            try:
                if action == "catalog":
                    from . import catalog
                    if catalog.menu(profile,lang,theme,sudo,session):
                        menus.pause(lang)
                    continue
                target = None
                name = None
                if action == "ps" or action in CONTAINER_ACTIONS:
                    while True:
                        rows = docker_list.capture(command_args(profile, "structured_ps", sudo=sudo, session=session))
                        used, selected = bios.containers(rows, lang, theme, select_action=(action != "ps"))
                        if not used:
                            selected = docker_ui.browse(rows, lang, theme, select_action=True)
                        if selected != "refresh":
                            break
                    if action == "ps":
                        if isinstance(selected, dict):
                            detail(profile, selected, lang, theme, sudo, session)
                        continue
                    if selected is None:
                        continue
                    target = selected["id"]
                    name = selected["name"]
                approved = action not in MUTATIONS or confirm(lang, profile, action, target, name)
                if not approved:
                    print(tr(lang, "Cancelled.", "Zrušeno."))
                    continue
                if action == "logs":
                    print(tr(lang, "Logs may contain secrets. Do not share them.", "Logy mohou obsahovat tajné údaje. Nesdílej je."))
                result = show_result(profile, action, lang, theme, target, sudo=sudo, confirmed=approved, session=session)
                print(tr(lang,"Exit code: ","Návratový kód: ")+f"{result}")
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
