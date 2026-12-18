# SPDX-License-Identifier: GPL-3.0-only
"""Remote Docker CLI over an existing user-selected OpenSSH profile."""
import re
import shlex
from . import tools, menus, docker_web, docker_list, docker_ui, bios, data_ui, docker_views
from .ssh_session import SSHSession
from .i18n import affirmative_answers, confirmation_token, t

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
    timeout = (None if action == "live" else docker_list.MUTATION_TIMEOUT
               if action in MUTATIONS else docker_list.READ_TIMEOUT)
    return docker_list.safe_run(command_args(profile, action, container, sudo, session),
                                timeout=timeout)

def report_stopped(lang, error, mutation=False):
    if isinstance(error, docker_list.CommandTimeout):
        message = 'docker.deadline_exceeded'
    elif isinstance(error, docker_list.CommandCancelled):
        message = 'docker.command_cancelled'
    else:
        message = 'docker.output_limit_exceeded'
    print("\n" + t(lang, message))
    if mutation:
        print(t(lang, 'docker.remote_outcome_unknown'))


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
    print(t(lang, 'docker.warning_this_changes_a_remote_container_and'))
    print(f"{profile['name']} ({profile['user']}@{profile['host']}:{profile['port']})")
    if name is not None:
        print(f"Container: {name}")
    print(f"docker {action} {target}")
    token = confirmation_token(lang)
    return input(t(lang, 'docker.type_token_to_confirm', token=token)).strip() == token

def detail(profile, row, lang, theme, sudo, session):
    actions = (
        ("1","inspect",'docker.detailed_inspection'),
        ("2","container_stats",'docker.cpu_ram_i_o_pids'),
        ("3","logs",'docker.last_100_log_lines'),
        ("4","start",'docker.start'),
        ("5","stop",'docker.stop'),
        ("6","restart",'docker.restart'),
        ("7","web",'docker.browser_ssh_tunnel'),
        ("8","live",'docker.live_logs'),
    )
    while True:
        docker_ui.clear()
        print(docker_ui.panel([t(lang, 'docker.container_detail'), " "+row["name"],
                               " "+row["status"], t(lang, 'docker.image')+row["image"]],theme))
        print(data_ui.pairs("DETAIL", [(key, row.get(key) or "-")
              for key in ("id","created","ports","networks","mounts")], theme, lang))
        options=[(n,t(lang, message_id)) for n,_,message_id in actions]+[("0",t(lang, 'common.back'))]
        used,choice=bios.choose(t(lang, 'docker.container_actions'),options,theme,
                                "\n".join((row["name"],t(lang, 'docker.status')+row["status"],t(lang, 'docker.image_2')+row["image"],
                                           t(lang, 'docker.ports')+(row.get("ports") or "-"),
                                           t(lang, 'docker.networks')+(row.get("networks") or "-"))),lang=lang)
        if not used:
            for n,title in options:
                menus.option(n,title,theme)
            choice=input("> ").strip()
        if choice in ("0","00","",None):
            return
        action=next((a for n,a,_ in actions if n==choice),None)
        if action is None:
            continue
        approved=action not in MUTATIONS or confirm(lang,profile,action,row["id"],row["name"])
        if not approved:
            continue
        if action in ("logs","live"):
            print(t(lang, 'docker.logs_may_contain_secrets_do_not_share'))
        try:
            if action=="web":
                docker_web.menu(profile,row,lang,session)
                menus.pause(lang)
                continue
            if action=="live":
                print(t(lang, 'docker.ctrl_c_stops_following'),flush=True)
            code=show_result(profile,action,lang,theme,row["id"],sudo=sudo,confirmed=approved,session=session)
        except docker_list.CommandStopped as exc:
            if action == "live" and isinstance(exc, docker_list.CommandCancelled):
                continue
            report_stopped(lang, exc, action in MUTATIONS)
            menus.pause(lang)
            if action in MUTATIONS:
                return
            continue
        except KeyboardInterrupt:
            if action in ("live","web"):
                continue
            raise
        except (ValueError,OSError) as exc:
            print(t(lang, 'common.error_prefix')+str(exc))
            menus.pause(lang)
            continue
        print(t(lang, 'docker.exit_code')+f"{code}")
        menus.pause(lang)
        # Re-fetch the container list after a state change, even on failure.
        if action in MUTATIONS:
            return

def menu(lang, theme):
    session = None
    try:
        profiles = tools.read_profiles("servers")
        if not profiles:
            print(t(lang, 'docker.add_an_ssh_server_first'))
            menus.pause(lang)
            return
        menus.heading(t(lang, 'docker.docker_select_server'), theme)
        selected = menus.index_for(profiles, lang)
        if selected is None:
            return
        profile = profiles[selected]
        mode = input(t(lang, 'docker.use_sudo_on_server_y_n')).strip().lower()
        sudo = mode in affirmative_answers(lang)
        reuse = input(t(lang, 'docker.reuse_ssh_connection_during_this_menu_y')).strip().lower()
        if reuse in ("", "y", "yes", "a", "ano"):
            session = SSHSession(profile)
            if not session.start():
                print(t(lang, 'docker.ssh_reuse_unavailable_using_separate_connections'))
                session = None
        while True:
            docker_ui.clear()
            print(docker_ui.panel([t(lang, 'docker.termuxlop_docker_manager'),
                  " Server: " + profile["name"],
                  f" {profile['user']}@{profile['host']}:{profile['port']}",
                  t(lang, 'docker.mode') + ("sudo docker" if sudo else "docker") +
                  (t(lang, 'docker.ssh_reuse_on') if session is not None else t(lang, 'docker.ssh_reuse_off'))], theme))
            menus.heading(t(lang, 'docker.operations'), theme)
            actions = (
                ("1", "ps", 'docker.all_containers_numbered'),
                ("2", "stats", 'docker.cpu_ram_usage'),
                ("3", "logs", 'docker.last_100_log_lines'),
                ("4", "start", 'docker.start_container'),
                ("5", "stop", 'docker.stop_container'),
                ("6", "restart", 'docker.restart_container'),
                ("7", "images", 'docker.images'),
                ("8", "compose", 'docker.compose_projects'),
                ("9", "disk", 'docker.docker_disk_usage'),
                ("10", "version", 'docker.docker_version_connection'),
                ("11", "info", 'docker.docker_host_information'),
                ("12", "networks", 'docker.docker_networks'),
                ("13", "volumes", 'docker.docker_volumes'),
                ("14", "catalog", 'docker.image_catalog_deploy'),
            )
            for number, action, message_id in actions:
                menus.option(number, t(lang, message_id), theme)
            menus.option("0", t(lang, 'common.back'), theme)
            menus.finish(theme)
            used, choice = bios.choose(t(lang, 'docker.docker_manager'), [(n,t(lang, message_id)) for n,_,message_id in actions]+[("0",t(lang, 'common.back'))], theme, profile["name"]+" | "+("sudo docker" if sudo else "docker"),lang=lang)
            if not used:
                choice = input("> ").strip()
            if choice.isascii() and choice.isdigit() and len(choice) <= 3:
                choice = str(int(choice))
            if choice in ("0", "00", ""):
                return
            action = next((a for n, a, _ in actions if n == choice), None)
            if action is None:
                continue
            mutation_started = False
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
                    print(t(lang, 'docker.cancelled'))
                    continue
                if action == "logs":
                    print(t(lang, 'docker.logs_may_contain_secrets_do_not_share'))
                mutation_started = action in MUTATIONS
                result = show_result(profile, action, lang, theme, target, sudo=sudo, confirmed=approved, session=session)
                print(t(lang, 'docker.exit_code')+f"{result}")
                if result:
                    print(t(lang, 'docker.check_the_ssh_docker_error_above'))
            except docker_list.CommandStopped as exc:
                report_stopped(lang, exc, mutation_started)
            except (ValueError, OSError) as exc:
                print(t(lang, 'common.error_prefix') + str(exc))
            except KeyboardInterrupt:
                print("\n" + t(lang, 'docker.interrupted_check_container_state_before_retrying'))
            menus.pause(lang)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(t(lang, 'common.error_prefix') + str(exc))
        menus.pause(lang)
    finally:
        if session is not None:
            session.close()
