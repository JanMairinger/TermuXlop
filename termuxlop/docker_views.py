# SPDX-License-Identifier: GPL-3.0-only
"""Structured read-only Docker screens, using fixed CLI commands and field allowlists."""
import json
from . import data_ui

# Docker CLI formatter keys, not display-column offsets.
VIEWS = {
    "stats": ("CPU / RAM / I/O", ("Name","CPU %","RAM","RAM %","Network I/O","Block I/O","PIDs"),
              ("Name","CPUPerc","MemUsage","MemPerc","NetIO","BlockIO","PIDs")),
    "container_stats": ("CPU / RAM / I/O", ("Name","CPU %","RAM","RAM %","Network I/O","Block I/O","PIDs"),
                        ("Name","CPUPerc","MemUsage","MemPerc","NetIO","BlockIO","PIDs")),
    "images": ("DOCKER IMAGES", ("Repository","Tag","ID","Created","Size"),
               ("Repository","Tag","ID","CreatedSince","Size")),
    "compose": ("COMPOSE PROJECTS", ("Name","Status","Config files"),
                ("Name","Status","ConfigFiles")),
    "disk": ("DOCKER DISK", ("Type","Total","Active","Size","Reclaimable"),
             ("Type","TotalCount","Active","Size","Reclaimable")),
    "networks": ("DOCKER NETWORKS", ("Name","ID","Driver","Scope"),
                 ("Name","ID","Driver","Scope")),
    "volumes": ("DOCKER VOLUMES", ("Name","Driver","Scope"),
                ("Name","Driver","Scope")),
}
CS = {
    "Name":"Název","Repository":"Repozitář","Created":"Vytvořeno","Size":"Velikost",
    "Status":"Stav","Config files":"Konfigurace","Type":"Typ","Total":"Celkem",
    "Active":"Aktivní","Reclaimable":"Uvolnitelné","Driver":"Ovladač","Scope":"Rozsah",
    "Network I/O":"Síť I/O","Block I/O":"Disk I/O","PIDs":"Procesy",
    "DOCKER IMAGES":"DOCKER / OBRAZY","COMPOSE PROJECTS":"DOCKER / COMPOSE",
    "DOCKER DISK":"DOCKER / DISKY","DOCKER NETWORKS":"DOCKER / SÍTĚ",
    "DOCKER VOLUMES":"DOCKER / SVAZKY","DOCKER VERSION":"DOCKER / VERZE",
    "DOCKER INFO":"DOCKER / SERVER","DOCKER INSPECT":"DOCKER / DETAIL",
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
    translate = lambda s: CS.get(s,s) if lang=="cs" else s
    if action in VIEWS:
        title, headers, keys = VIEWS[action]
        records = objects(lines, action=="compose")
        rows = [tuple(scalar(row.get(k)) for k in keys) for row in records]
        return translate(title), tuple(map(translate,headers)), rows
    headers = (data_ui.tr(lang,"Field","Položka"),data_ui.tr(lang,"Value","Hodnota"))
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
        return translate("DOCKER VERSION"),headers,rows
    if action not in ("info","inspect"):
        raise ValueError("Unsupported result view")
    # Existing Docker templates explicitly exclude environment variables.
    return translate("DOCKER "+action.upper()),headers,data_ui.text_pairs(lines)
