# SPDX-License-Identifier: GPL-3.0-only
"""Structured read-only Docker screens, using fixed CLI commands and field allowlists."""
import json
from . import data_ui
from .i18n import t

# Display IDs are independent of Docker CLI formatter keys.
_STATS_VIEW = (
    "docker.stats_title",
    ("catalog.name","docker.cpu_percent","docker.ram","docker.ram_percent",
     "docker.network_i_o","docker.block_i_o","docker.pids"),
    ("Name","CPUPerc","MemUsage","MemPerc","NetIO","BlockIO","PIDs"),
)
VIEWS = {
    "stats": _STATS_VIEW,
    "container_stats": _STATS_VIEW,
    "images": ('docker.docker_images', ('docker.repository', 'docker.tag', 'docker.id', 'docker.created','ai.menu.size'),
               ("Repository","Tag","ID","CreatedSince","Size")),
    "compose": ('docker.compose_projects_2', ('catalog.name','docker.status_2','docker.config_files'),
                ("Name","Status","ConfigFiles")),
    "disk": ('docker.docker_disk', ('docker.type','docker.total','docker.active','ai.menu.size','docker.reclaimable'),
             ("Type","TotalCount","Active","Size","Reclaimable")),
    "networks": ('docker.docker_networks_2', ('catalog.name', 'docker.id', 'docker.driver','docker.scope'),
                 ("Name","ID","Driver","Scope")),
    "volumes": ('docker.docker_volumes_2', ('catalog.name','docker.driver','docker.scope'),
                ("Name","Driver","Scope")),
}

# The remote shell script is constant. "$@" contains only the existing allowlisted
# Docker argv. Capture stdout separately; stderr/sudo prompts stay on the PTY.
# A nonzero Docker exit is propagated. No remote file or configuration is written.
WRAP = 'output=$("$@") || exit $?; if [ -n "$output" ]; then printf "%s\\n" "$output" | while IFS= read -r line; do printf "TXLP:%s\\n" "$line"; done; fi'
ACTIONS = frozenset(VIEWS) | {"info","version","inspect"}

def parts(action, original):
    if action not in ACTIONS:
        raise ValueError("Unsupported result view")
    cmd = list(original)
    if action == "compose":
        cmd += ["--format","json"]
    elif action == "version":
        cmd += ["--format","{{json .}}"]
    elif action in VIEWS:
        if action in ("stats","container_stats"):
            i = cmd.index("--format")
            cmd[i+1] = "TXLP:{{json .}}"
        else:
            cmd += ["--format","TXLP:{{json .}}"]
    return cmd

def parse_line(raw):
    return raw.decode("utf-8",errors="replace")

def scalar(value):
    if isinstance(value,(str,int,float,bool)) or value is None:
        return value
    if isinstance(value,list) and all(isinstance(v,str) for v in value):
        return ", ".join(value)
    return "N/A"

def objects(lines, array=False):
    if not lines:
        return []
    if array:
        result = json.loads("\n".join(lines))
    else:
        result = [json.loads(line) for line in lines]
    if not isinstance(result,list) or any(not isinstance(x,dict) for x in result):
        raise ValueError("Invalid Docker result")
    return result

def view(action, lines, lang):
    if action in VIEWS:
        title, headers, keys = VIEWS[action]
        records = objects(lines, action=="compose")
        rows = [tuple(scalar(row.get(k)) for k in keys) for row in records]
        return t(lang, title), tuple(t(lang, header) for header in headers), rows
    headers = (t(lang, 'table.field'),t(lang, 'table.value'))
    if action == "version":
        obj = objects(lines)
        if len(obj)!=1:
            raise ValueError("Invalid Docker version response")
        rows = []
        for part in ("Client","Server"):
            section = obj[0].get(part)
            if isinstance(section,dict):
                for key in ("Version","ApiVersion","MinAPIVersion","GitCommit","GoVersion","Os","Arch","BuildTime"):
                    if key in section:
                        rows.append((part+" / "+key, scalar(section[key])))
            else:
                rows.append((part,"N/A"))
        return t(lang, 'docker.docker_version'),headers,rows
    if action not in ("info","inspect"):
        raise ValueError("Unsupported result view")
    # Existing Docker templates explicitly exclude environment variables.
    return t(lang, 'docker.docker_info' if action == "info" else 'docker.docker_inspect'),headers,data_ui.text_pairs(lines)
