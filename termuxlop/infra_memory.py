# SPDX-License-Identifier: GPL-3.0-only
"""Separate observed infrastructure and versioned documentation. No execution from data."""
import base64
import concurrent.futures
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from . import ai_diagnostics, config, tools

MAX_BYTES=128*1024
MAX_HOSTS=50
MAX_RECORDS=2000
STATES={"running","exited","created","paused","restarting","removing","dead","unknown"}
MANIFEST="infrastructure.json"

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def path(kind):
    if kind not in ("observed","documented","export"):
        raise ValueError("Invalid memory store")
    return config.config_path().parent/("infra_"+kind+".json" if kind!="export" else MANIFEST)

def label(value,pattern,maxlen):
    if not isinstance(value,str) or len(value)>maxlen or not re.fullmatch(pattern,value):
        raise ValueError("Invalid infrastructure field")
    tools.reject_secret(value)
    return value

def host(value):
    return label(value,r"[A-Za-z0-9][A-Za-z0-9_. -]*",80)

def container(row):
    if not isinstance(row,dict) or set(row)!={"name","image","state"}:
        raise ValueError("Invalid container record")
    name=label(row["name"],r"[A-Za-z0-9][A-Za-z0-9_.-]*",255)
    image=label(row["image"],r"[A-Za-z0-9<][A-Za-z0-9_.:/@<>-]*",400)
    if row["state"] not in STATES:
        raise ValueError("Invalid container state")
    return {"name":name,"image":image,"state":row["state"]}

def validate_manifest(doc):
    if not isinstance(doc,dict) or set(doc)!={"schema","servers"} or type(doc["schema"]) is not int or doc["schema"]!=1:
        raise ValueError("Expected infrastructure.json schema 1")
    if not isinstance(doc["servers"],list) or len(doc["servers"])>MAX_HOSTS:
        raise ValueError("Invalid server list")
    result=[]
    names=set()
    count=0
    for s in doc["servers"]:
        if not isinstance(s,dict) or set(s)!={"name","containers"} or not isinstance(s["containers"],list):
            raise ValueError("Invalid server record")
        name=host(s["name"])
        if name.casefold() in names:
            raise ValueError("Duplicate server label")
        names.add(name.casefold())
        count+=len(s["containers"])
        if count>MAX_RECORDS:
            raise ValueError("Too many containers")
        rows=[container(r) for r in s["containers"]]
        if len({r["name"] for r in rows})!=len(rows):
            raise ValueError("Duplicate container name")
        result.append({"name":name,"containers":rows})
    result={"schema":1,"servers":result}
    if len(json.dumps(result,ensure_ascii=True).encode())>MAX_BYTES:
        raise ValueError("Inventory exceeds size limit")
    return result

def observe_one(profile):
    status,rows,total=ai_diagnostics.query(profile,"service_find")
    records=[]
    if status=="OK":
        try:
            records=[container({"name":r[0],"image":r[1],"state":r[2] if r[2] in STATES else "unknown"}) for r in rows]
        except ValueError:
            status="INVALID RECORD"
            records=[]
    return {"name":host(profile["name"]),"status":status,
            "complete":status=="OK" and total==len(records),
            "checked":now(),"containers":records}

def refresh(profiles,store=None):
    if not profiles or len(profiles)>MAX_HOSTS:
        raise ValueError("Configure 1–50 SSH profiles first")
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        rows=list(pool.map(observe_one,profiles))
    manifest=validate_manifest({"schema":1,"servers":[{"name":r["name"],"containers":r["containers"]} for r in rows]})
    snapshot={"source":"SSH","checked":now(),"servers":rows}
    config.private_write(store or path("observed"),snapshot)
    return snapshot

def repo_ref(repo,ref):
    repo=label(repo,r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}",140)
    ref=label(ref,r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}",100)
    if ".." in repo or ".." in ref or repo.endswith(("/.","/.git")):
        raise ValueError("Invalid repository or ref")
    return repo,ref

def gh_args(endpoint,jq):
    # Existing gh login only; fixed GitHub host, GET, and fixed JSON selectors.
    return ["gh","api","--hostname","github.com","--method","GET",endpoint,"--jq",jq]

def get_gh(endpoint,jq):
    status,raw=ai_diagnostics.capture(gh_args(endpoint,jq))
    if status!="OK":
        raise ValueError("GitHub read failed; check gh auth status and repository access")
    return raw.strip()

def sync(repo,ref="main",store=None):
    repo,ref=repo_ref(repo,ref)
    sha=get_gh("repos/"+repo+"/commits/"+ref,".sha")
    if not re.fullmatch(r"[a-f0-9]{40}",sha):
        raise ValueError("Invalid GitHub commit")
    encoded=get_gh("repos/"+repo+"/contents/"+MANIFEST+"?ref="+sha,".content")
    raw=base64.b64decode("".join(encoded.split()),validate=True)
    if len(raw)>MAX_BYTES:
        raise ValueError("Manifest exceeds size limit")
    doc=validate_manifest(json.loads(raw))
    result={"source":"GitHub documentation","repo":repo,"commit":sha,"imported":now(),"manifest":doc}
    config.private_write(store or path("documented"),result)
    return result

def read(kind):
    try:
        return config.private_read(path(kind))
    except FileNotFoundError:
        return None

def export_observed(snapshot,store=None):
    if not snapshot or not snapshot["servers"] or not all(s["complete"] for s in snapshot["servers"]):
        raise ValueError("A complete SSH scan is required before export")
    doc=validate_manifest({"schema":1,"servers":[{"name":s["name"],"containers":s["containers"]} for s in snapshot["servers"]]})
    target=store or path("export")
    config.private_write(target,doc)
    return target

def compare(observed,documented):
    """Compare by server label and exact container name; never report failed scan as missing."""
    expected={s["name"].casefold():s for s in documented["manifest"]["servers"]}
    seen={s["name"].casefold():s for s in observed["servers"]}
    rows=[]
    for key in sorted(expected.keys()|seen.keys()):
        a=seen.get(key)
        b=expected.get(key)
        name=(a or b)["name"]
        if a is None or not a["complete"]:
            rows.append((name,"-","UNVERIFIED","SSH scan missing or incomplete"))
            continue
        if b is None:
            rows.append((name,"-","UNDOCUMENTED SERVER","No matching GitHub server label"))
            continue
        live={r["name"]:r for r in a["containers"]}
        docs={r["name"]:r for r in b["containers"]}
        for n in sorted(live.keys()|docs.keys()):
            if n not in live:
                rows.append((name,n,"NOT OBSERVED","Missing in last complete SSH scan"))
            elif n not in docs:
                rows.append((name,n,"UNDOCUMENTED","Not in GitHub record"))
            elif live[n]["image"]!=docs[n]["image"] or live[n]["state"]!=docs[n]["state"]:
                rows.append((name,n,"DIFFERS","Image or recorded state differs"))
    return rows
