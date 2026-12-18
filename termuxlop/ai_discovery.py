# SPDX-License-Identifier: GPL-3.0-only
"""Live container discovery. No remote search term, no model inference."""
import concurrent.futures
import re
from . import ai_diagnostics, ai_router, data_ui, menus
from .i18n import t

ALIASES=(
    ("nginx proxy manager","npm","jc21 nginx proxy manager"),
)
def tokens(value):
    return re.findall(r"[a-z0-9]+",ai_router.fold(value))

def variants(term):
    t=tokens(term)
    if not t:
        return []
    result=[t]
    for group in ALIASES:
        options=[tokens(x) for x in group]
        if t in options:
            result.extend(x for x in options if x!=t)
    return result

def match(term,row):
    """Match contiguous whole tokens in name or image, not status or arbitrary text."""
    for field in row[:2]:
        words=tokens(field)
        for option in variants(term):
            if any(words[i:i+len(option)]==option for i in range(len(words)-len(option)+1)):
                return True
    return False

def inspect(profile,term):
    status,rows,total=ai_diagnostics.query(profile,"service_find")
    complete=status=="OK" and total==len(rows)
    matches=[r for r in rows if match(term,r)]
    return {"name":profile["name"],"status":status,"complete":complete,
            "matches":matches,"scanned":len(rows),"total":total}

def scan(profiles,term):
    if not variants(term):
        raise ValueError("Missing service name")
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(lambda p:inspect(p,term),profiles))

def display(profiles,term,lang,theme):
    results=scan(profiles,term)
    rows=[]
    checks=[]
    running=stopped=0
    for result in results:
        checks.append((result["name"],result["status"],result["scanned"],
                       t(lang, 'ai_commander.yes') if result["complete"] else t(lang, 'ai_commander.no')))
        for name,image,state,status in result["matches"]:
            rows.append((result["name"],name,image,state,status))
            if state=="running":
                running+=1
            else:
                stopped+=1
    print(data_ui.render("SERVICE DISCOVERY / "+term,
          ("Server","Container","Image","State","Status"),rows,theme))
    print(data_ui.render(t(lang, 'ai_discovery.scan_coverage'),
          ("Server","Status",t(lang, 'ai_discovery.scanned'),t(lang, 'ai_discovery.complete')),checks,theme))
    complete=bool(results) and all(x["complete"] for x in results)
    if not rows:
        print(t(lang, 'ai_discovery.no_matching_docker_container_in_checked_records'))
    if not complete:
        print(t(lang, 'ai_discovery.search_incomplete_other_matches_may_exist'))
    print(t(lang, 'ai_discovery.container_name_image_matches_only_running_does'))
    return {"service_search":{"running":running,"other":stopped,"complete":complete,
                             "hosts":len(results)}}
