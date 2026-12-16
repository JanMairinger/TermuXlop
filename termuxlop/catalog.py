# SPDX-License-Identifier: GPL-3.0-only
"""Curated deployment templates. No free-form image, flags or host paths."""
import re
import secrets
from typing import NamedTuple
from . import bios, data_ui, docker_list, menus, tools
from .menus import tr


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
    title = tr(lang,"Docker catalog","Katalog Dockeru")
    keys = list(IMAGES)
    options = [(str(i),item.title) for i,item in enumerate(IMAGES.values(),1)]
    options.append(("0",tr(lang,"Back","Zpět")))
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
    name = menus.field(lang,"Container name","Název kontejneru","tx-"+key)
    port = tools.port(menus.field(lang,"Server port","Port serveru",str(spec.default)))
    restart = input(tr(lang,"Restart unless stopped? [y/N] ",
                       "Automatický restart až do ručního zastavení? [a/N] ")).strip().lower()
    parts = plan(key,name,port,restart in (("a","ano") if lang=="cs" else ("y","yes")))
    args = docker.remote_args(profile,parts,sudo,session)
    target = f'{profile["name"]} ({profile["user"]}@{profile["host"]}:{profile["port"]})'
    url = f"http://127.0.0.1:{port}"
    rows = [("SSH",target),("Docker Hub",spec.image),(tr(lang,"Name","Název"),name),
            ("HTTP",url),("Restart",parts[parts.index("--restart")+1])]
    rows.extend((tr(lang,"Volume","Svazek"),value) for value in parts if value.startswith("type=volume,"))
    print(data_ui.pairs(tr(lang,"Deploy preview","Náhled nasazení"),rows,theme,lang))
    print(args[-1])
    print(tr(lang,"Downloads the current tag and starts a new container. URL is local to the server.",
             "Stáhne aktuální obraz pod tímto tagem a spustí nový kontejner. URL platí na serveru."))
    if spec.volumes:
        print(tr(lang,"New volumes persist after container removal.",
                 "Nové svazky zůstanou i po odstranění kontejneru."))
    token = tr(lang,"YES","ANO")
    if input(tr(lang,"Type YES to deploy: ","Pro nasazení napiš ANO: ")).strip()!=token:
        return False
    if docker_list.safe_run(args):
        print(tr(lang,"Deployment failed or interrupted. Check containers and volumes before retrying.",
                 "Nasazení selhalo nebo bylo přerušeno. Před opakováním ověř kontejnery a svazky."))
        return True
    print(tr(lang,"Docker accepted the request. Checking status…",
             "Docker přijal požadavek. Ověřuji stav…"))
    containers = docker_list.capture(docker.command_args(profile,"structured_ps",sudo=sudo,session=session))
    row = next((r for r in containers if r["name"]==name),None)
    if row and row["state"]=="running":
        print(name, "·", row["status"], "·", url)
        if row.get("ports") and input(tr(lang,"Open via SSH? [y/N] ",
                "Otevřít přes SSH? [a/N] ")).strip().lower() in ("a","ano","y","yes"):
            from . import docker_web
            docker_web.menu(profile,row,lang,session)
    else:
        print(tr(lang,"Running state not confirmed. Check logs.",
                 "Běh nepotvrzen. Zkontroluj logy."),row["status"] if row else "")
    return True
