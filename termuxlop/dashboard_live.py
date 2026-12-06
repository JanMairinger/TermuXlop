# SPDX-License-Identifier: GPL-3.0-only
"""In-memory monitoring history; no worker, persistence or additional permissions."""
import math
import time

INTERVALS=(0,5,15,30,60)
LIMIT=60

def cycle(state):
    interval=state.get("auto",0)
    state["auto"]=INTERVALS[(INTERVALS.index(interval)+1)%len(INTERVALS)]
    state["next_refresh"]=time.monotonic()+state["auto"]

def due(state,now):
    return bool(state.get("auto",0) and now>=state.get("next_refresh",now))

def complete(state):
    state["next_refresh"]=time.monotonic()+state.get("auto",0)

def record(state,ident,data):
    histories=state.setdefault("history",{})
    history=histories.setdefault(ident,[])
    if data.get("checked") is None:
        return
    online=data.get("state")=="ONLINE"
    sample={key:data.get(key) if online else None for key in
            ("cpu_pct","memory_pct","disk_pct","uptime","network_rx","network_tx")}
    sample["checked"]=data["checked"]
    if history and history[-1]["checked"]==sample["checked"]:
        return
    history.append(sample)
    del history[:-LIMIT]

def spark(samples,key,width):
    result=[]
    chars="▁▂▃▄▅▆▇█"
    for sample in samples[-max(1,width):]:
        value=sample.get(key)
        result.append("." if value is None or not math.isfinite(value) else chars[max(0,min(7,int(value*7/100)))])
    return "".join(result) or "N/A"

def rates(samples):
    if len(samples)<2:
        return None,None
    a,b=samples[-2:]
    if a.get("uptime") is None or b.get("uptime") is None or b["uptime"]<=a["uptime"]:
        return None,None
    delta=b["uptime"]-a["uptime"]
    def rate(k):
        x,y=a.get(k),b.get(k)
        return (y-x)/delta if x is not None and y is not None and y>=x else None
    return rate("network_rx"),rate("network_tx")

def rate_label(value):
    if value is None:
        return "N/A"
    return f"{value/1024:.1f} KiB/s" if value<1048576 else f"{value/1048576:.1f} MiB/s"
