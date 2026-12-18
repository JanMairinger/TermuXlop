# SPDX-License-Identifier: GPL-3.0-only
"""Curated deployment templates. No free-form image, flags or host paths."""
import re
import secrets
from typing import NamedTuple
from . import bios, data_ui, docker_list, menus, tools
from .i18n import affirmative_answers, confirmation_token, t


class Image(NamedTuple):
    title: str
    image: str
    port: int
    default: int
    volumes: tuple = ()


IMAGES = {
    "nginx": Image("Nginx", "docker.io/library/nginx:stable-alpine", 80, 8080),
    "httpd": Image("Apache HTTP Server", "docker.io/library/httpd:2.4-alpine", 80, 8081),
    "caddy": Image("Caddy", "docker.io/library/caddy:2-alpine", 80, 8082, ("/data","/config")),
    "kuma": Image("Uptime Kuma", "docker.io/louislam/uptime-kuma:2", 3001, 3001, ("/app/data",)),
    "whoami": Image("Traefik Whoami", "docker.io/traefik/whoami:v1.11.0", 80, 8083),
}


def plan(key, name, port, restart):
    if key not in IMAGES or type(restart) is not bool:
        raise ValueError("Invalid template")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{1,62}",name):
        raise ValueError("Invalid Docker name (2–63 ASCII characters)")
    spec = IMAGES[key]
    mapping = f"127.0.0.1:{tools.port(port)}:{spec.port}"
    args = ["run","--detach","--pull=always","--name",name,
            "--restart", "unless-stopped" if restart else "no",
            "--security-opt","no-new-privileges","--publish",mapping]
    for path in spec.volumes:
        volume = f"tx-{name}-{secrets.token_hex(8)}"
        args.extend(["--mount",f"type=volume,source={volume},target={path}"])
    return args+[spec.image]


def menu(profile,lang,theme,sudo,session):
    from . import docker
    title = t(lang, 'catalog.docker_catalog')
    keys = list(IMAGES)
    options = [(str(i),item.title) for i,item in enumerate(IMAGES.values(),1)]
    options.append(("0",t(lang, 'common.back')))
    used,choice = bios.choose(title,options,theme,profile["name"]+" · Docker Hub",lang=lang)
    if not used:
        menus.heading(title,theme)
        for n,label in options:
            menus.option(n,label,theme)
        choice = input("> ").strip()
    if choice not in dict(options) or choice=="0":
        return False
    key = keys[int(choice)-1]
    spec = IMAGES[key]
    print(spec.title, "·", spec.image)
    name = menus.field(lang,'catalog.container_name',"tx-"+key)
    port = tools.port(menus.field(lang,'catalog.server_port',str(spec.default)))
    restart = input(t(lang, 'catalog.restart_unless_stopped_y_n')).strip().lower()
    parts = plan(key,name,port,restart in affirmative_answers(lang))
    args = docker.remote_args(profile,parts,sudo,session)
    target = f'{profile["name"]} ({profile["user"]}@{profile["host"]}:{profile["port"]})'
    url = f"http://127.0.0.1:{port}"
    rows = [("SSH",target),("Docker Hub",spec.image),(t(lang, 'catalog.name'),name),
            ("HTTP",url),("Restart",parts[parts.index("--restart")+1])]
    rows.extend((t(lang, 'catalog.volume'),value) for value in parts if value.startswith("type=volume,"))
    print(data_ui.pairs(t(lang, 'catalog.deploy_preview'),rows,theme,lang))
    print(args[-1])
    print(t(lang, 'catalog.downloads_the_current_tag_and_starts_a'))
    if spec.volumes:
        print(t(lang, 'catalog.new_volumes_persist_after_container_removal'))
    token = confirmation_token(lang)
    if input(t(lang, 'catalog.type_token_to_deploy', token=token)).strip()!=token:
        return False
    try:
        code = docker_list.safe_run(args, timeout=docker_list.DEPLOY_TIMEOUT)
    except docker_list.CommandStopped as exc:
        docker.report_stopped(lang, exc, mutation=True)
        return True
    if code:
        print(t(lang, 'catalog.deployment_failed_or_interrupted_check_containers_and'))
        return True
    print(t(lang, 'catalog.docker_accepted_the_request_checking_status'))
    containers = docker_list.capture(docker.command_args(profile,"structured_ps",sudo=sudo,session=session))
    row = next((r for r in containers if r["name"]==name),None)
    if row and row["state"]=="running":
        print(name, "·", row["status"], "·", url)
        if row.get("ports") and input(t(lang, 'catalog.open_via_ssh_y_n')).strip().lower() in ("a","ano","y","yes"):
            from . import docker_web
            docker_web.menu(profile,row,lang,session)
    else:
        print(t(lang, 'catalog.running_state_not_confirmed_check_logs'),row["status"] if row else "")
    return True
