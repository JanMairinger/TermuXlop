# SPDX-License-Identifier: GPL-3.0-only
"""Conservative Czech/English routing. No inference and no executable text."""
import re
import unicodedata

def fold(text):
    return "".join(c for c in unicodedata.normalize("NFKD",text.casefold())
                   if not unicodedata.combining(c))

def matches(text,pattern):
    return re.search(pattern,text) is not None

def all_targets(question):
    return matches(fold(question),r"\b((vsech\w*|vse|oba|obe|all|both)\s+(server\w*|host\w*|vps)|porovnej|compare)\b")

def followup(question):
    q=fold(question).strip()
    return matches(q,r"^(a |and |what about )(?:co )?(?:ram|cpu|pamet\w*|disk\w*|teplot\w*|uptime|docker|kontejner\w*|proces\w*|sit\w*|network|memory|temperature|containers?|processes?)[?.! ]*$")

def route(question):
    q=fold(question).strip()
    if matches(q,r"^(co je|co znamena|what is|what does|vysvetli|explain)\b"):
        return "chat"
    if matches(q,r"\b(restart\w*|reboot\w*|instaluj\w*|nainstaluj\w*|install\w*|deploy\w*|smaz\w*|odstran\w*|delete\w*|remove\w*|zastav\w*|vypni\w*|zapni\w*|spust\w*|stop|start|uprav\w*|zmen\w*|edit\w*|update\w*|aktualizuj\w*)\b"):
        return "none"
    read=matches(q,r"\b(zobraz\w*|ukaz\w*|zjisti\w*|zkontroluj\w*|kontrol\w*|porovnej\w*|kolik|jake|jaky|jak|show|check|compare|how many|list|status)\b")
    metric=matches(q,r"\b(vytizen\w*|zatiz\w*|cpu|ram|pamet\w*|disk\w*|uptime|teplot\w*|load|usage|memory|temperature)\b")
    server=matches(q,r"\b(server\w*|host\w*|vps)\b")
    all_=all_targets(q)
    read=read or followup(q)
    docker=matches(q,r"\b(docker\w*|kontejner\w*|container\w*)\b")
    if matches(q,r"\b(ne|bez|nezobraz\w*|neukaz\w*|nekontroluj\w*|not|don't|never)\b"):
        return "chat"
    if read and docker:
        if matches(q,r"\b(vytizen\w*|cpu|ram|pamet\w*|usage|stats|memory)\b"):
            return "docker_usage"
        if matches(q,r"\b(seznam|list|vycet|jake|ktere|which)\b") and not matches(q,r"\b(kolik|pocet|count|how many)\b"):
            return "docker_list"
        return "all_docker" if all_ else "docker_stats"
    if read and matches(q,r"\b(proces\w*|process\w*)\b"):
        return "process_list"
    if read and matches(q,r"\b(rozhran\w*|interface\w*|sitov\w*|network\w*)\b"):
        return "network_list"
    if read and matches(q,r"\b(disk\w*|mount\w*|filesystem\w*|oddil\w*)\b"):
        if matches(q,r"\b(seznam|list|vsech\w*|pripojen\w*|mount\w*|filesystem\w*|oddil\w*|kapacit\w*|voln\w*)\b"):
            return "disk_list"
    if read and matches(q,r"\b(mobil\w*|telefon\w*|phone|android|zarizen\w*|local system)\b") and not server:
        return "local_system"
    if matches(q,r"\b(seznam|list|vycet)\b") and server and not metric:
        return "list_servers"
    if read and (metric or (server and matches(q,r"\b(stav|status|jak je na tom)\b"))):
        return "all_servers" if all_ else "server_stats"
    return "chat"

def target_matches(question,profiles):
    q=fold(question)
    exact=[]
    aliases=[]
    for p in profiles:
        name=fold(p["name"])
        host=fold(p["host"])
        if any(matches(q,r"(?<![\w.-])"+re.escape(v)+r"(?![\w.-])") for v in (name,host)):
            exact.append(p)
            continue
        # A first label like HP in HP-server is allowed only if unique.
        alias=re.split(r"[-_. ]+",name)[0]
        if len(alias)>=2 and matches(q,r"\b"+re.escape(alias)+r"\b"):
            aliases.append(p)
    return exact+aliases
