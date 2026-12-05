# SPDX-License-Identifier: GPL-3.0-only
"""Read-only Linux metrics over user-owned SSH profiles; no server agent."""
import concurrent.futures
import math
import os
import selectors
import shlex
import shutil
import subprocess
import time
from . import tools
from .docker_ui import cells

# Fixed script: no user text is substituted into the remote shell.
SCRIPT = r'''
export LC_ALL=C
emit() { printf 'TXMON:%s=%s\n' "$1" "$2"; }
emit host "$(hostname 2>/dev/null)"
emit kernel "$(uname -r 2>/dev/null)"
emit arch "$(uname -m 2>/dev/null)"
emit os "$(sed -n 's/^PRETTY_NAME=//p' /etc/os-release 2>/dev/null | head -n 1 | tr -d '"')"
emit cores "$(getconf _NPROCESSORS_ONLN 2>/dev/null)"
emit uptime "$(awk '{print int($1)}' /proc/uptime 2>/dev/null)"
emit load "$(awk '{print $1" "$2" "$3}' /proc/loadavg 2>/dev/null)"
emit memory "$(awk '/^MemTotal:/{t=$2} /^MemAvailable:/{a=$2} END{if(t>0 && a!="") printf "%d %d",t,a}' /proc/meminfo 2>/dev/null)"
emit swap "$(awk '/^SwapTotal:/{t=$2} /^SwapFree:/{a=$2} END{if(t!="" && a!="") printf "%d %d",t,a}' /proc/meminfo 2>/dev/null)"
emit disk "$(df -Pk / 2>/dev/null | awk 'NR==2 {print $2" "$3" "$4}')"
cpu() { awk '/^cpu /{printf "%.0f %.0f",$2+$3+$4+$5+$6+$7+$8+$9,$5+$6; exit}' /proc/stat 2>/dev/null; }
first=$(cpu)
sleep 1
second=$(cpu)
emit cpu "$first $second"
emit done 1
'''
FIELDS = frozenset(("host","kernel","arch","os","cores","uptime","load","memory","swap","disk","cpu","done"))

def args(profile, interactive=False):
    base = tools.ssh_args(profile)
    options = ["-T", "-o", "ConnectTimeout=6", "-o", "ConnectionAttempts=1",
               "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2",
               "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes"]
    if not interactive:
        options += ["-o","BatchMode=yes","-o","StrictHostKeyChecking=yes"]
    return base[:1]+options+base[1:]+[shlex.join(["sh","-c",SCRIPT])]

def numbers(raw, length):
    try:
        values = [int(x) for x in raw.split()]
        if len(values) != length or any(x<0 for x in values):
            return None
        return values
    except (ValueError,TypeError,AttributeError):
        return None

def percent(used,total):
    if total<=0 or not 0<=used<=total:
        return None
    return round(100*used/total,1)

def parse(output):
    fields = {}
    for line in output.splitlines():
        if line.startswith("TXMON:") and "=" in line:
            key,value=line[6:].split("=",1)
            if key in FIELDS:
                fields[key]=cells(value)[:300]
    if fields.get("done")!="1":
        raise ValueError("Incomplete monitoring response")
    result={k:fields.get(k) or None for k in ("host","kernel","arch","os","load")}
    for key in ("cores","uptime"):
        v=numbers(fields.get(key),1)
        result[key]=v[0] if v else None
    for key in ("memory","swap"):
        v=numbers(fields.get(key),2)
        result[key+"_total"]=v[0] if v else None
        result[key+"_used"]=v[0]-v[1] if v and v[1]<=v[0] else None
        result[key+"_pct"]=percent(v[0]-v[1],v[0]) if v else None
    v=numbers(fields.get("disk"),3)
    result["disk_total"]=v[0] if v else None
    result["disk_used"]=v[1] if v else None
    result["disk_free"]=v[2] if v else None
    # Match df convention: used / (used + available), excluding reserved blocks.
    result["disk_pct"]=percent(v[1],v[1]+v[2]) if v else None
    v=numbers(fields.get("cpu"),4)
    result["cpu_pct"]=percent((v[2]-v[0])-(v[3]-v[1]),v[2]-v[0]) if v and v[3]>=v[1] else None
    return result

def identity(profile):
    p=tools.ssh_profile(profile)
    return (p["name"],p["host"],p["user"],p["port"],p["key"])

# Each captured stream is bounded independently; interactive stderr stays on the terminal.
OUTPUT_LIMIT = 64 * 1024

def capture_metrics(command, interactive=False):
    timeout = None if interactive else 15
    deadline = None if timeout is None else time.monotonic() + timeout
    with subprocess.Popen(command, stdin=None if interactive else subprocess.DEVNULL,
                          stdout=subprocess.PIPE,
                          stderr=None if interactive else subprocess.PIPE) as proc:
        buffers = {"stdout": bytearray(), "stderr": bytearray()}
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ, "stdout")
                if proc.stderr is not None:
                    selector.register(proc.stderr, selectors.EVENT_READ, "stderr")
                while selector.get_map():
                    remaining = None if deadline is None else deadline - time.monotonic()
                    if remaining is not None and remaining <= 0:
                        raise subprocess.TimeoutExpired(command, timeout)
                    events = selector.select(remaining)
                    if not events:
                        raise subprocess.TimeoutExpired(command, timeout)
                    for key, _ in events:
                        chunk = os.read(key.fd, 4096)
                        if not chunk:
                            selector.unregister(key.fileobj)
                            continue
                        buf = buffers[key.data]
                        if len(buf) + len(chunk) > OUTPUT_LIMIT:
                            raise ValueError("SSH monitoring output exceeds limit")
                        buf.extend(chunk)
            remaining = None if deadline is None else max(0, deadline - time.monotonic())
            code = proc.wait(timeout=remaining)
        except BaseException:
            proc.kill()
            proc.wait()
            raise
        return subprocess.CompletedProcess(command, code,
            buffers["stdout"].decode("utf-8", "replace"),
            buffers["stderr"].decode("utf-8", "replace"))

def probe(profile, interactive=False):
    checked=time.time()
    try:
        if not shutil.which("ssh"):
            raise OSError("OpenSSH is not installed")
        proc=capture_metrics(args(profile,interactive), interactive)
        if proc.returncode:
            err=proc.stderr or ""
            reason="AUTH" if ("Permission denied" in err or "Host key verification failed" in err) else "SSH ERROR"
            return {"state":reason,"checked":checked,"error":cells(err.strip())[:300] or f"SSH exit {proc.returncode}"}
        return dict(parse(proc.stdout),state="ONLINE",checked=time.time())
    except subprocess.TimeoutExpired:
        return {"state":"TIMEOUT","checked":checked,"error":"SSH timeout"}
    except (OSError,ValueError) as exc:
        return {"state":"ERROR","checked":checked,"error":cells(str(exc))[:300]}

def refresh_all(profiles):
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results=pool.map(probe,profiles)
        return {identity(p):r for p,r in zip(profiles,results)}

def pct(value):
    return "N/A" if value is None else f"{value:.0f}%"

def gib(value):
    return "N/A" if value is None else f"{value/1048576:.2f} GiB"

def duration(seconds):
    if seconds is None:
        return "N/A"
    days,seconds=divmod(seconds,86400)
    hours,seconds=divmod(seconds,3600)
    return f"{days}d {hours}h {seconds//60}m"

def meter(value, width=12):
    if value is None:
        return "-"*width
    filled=max(0,min(width,round(value*width/100)))
    return "█"*filled+"░"*(width-filled)

def detail_lines(profile,data):
    if not data:
        return ["Not measured / Neměřeno"]
    lines=[f"SSH: {data['state']}", "Checked: "+time.strftime("%Y-%m-%d %H:%M:%S",time.localtime(data["checked"]))]
    if data["state"]!="ONLINE":
        return lines+[data.get("error",""),"SSH failure does not prove host is offline."]
    for key in ("host","os","kernel","arch","cores"):
        lines.append(f"{key}: {data.get(key) if data.get(key) is not None else 'N/A'}")
    lines += ["Uptime: "+duration(data.get("uptime")), "Load 1/5/15: "+(data.get("load") or "N/A")]
    for key,title in (("cpu","CPU"),("memory","RAM"),("swap","SWAP"),("disk","ROOT /")):
        v=data.get(key+"_pct")
        lines.append(f"{title}: [{meter(v)}] {pct(v)}")
        if key!="cpu":
            lines.append("  "+gib(data.get(key+"_used"))+" / "+gib(data.get(key+"_total")))
    lines.append("Root available: "+gib(data.get("disk_free")))
    return lines
