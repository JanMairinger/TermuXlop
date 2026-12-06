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
emit network "$(awk -F: 'NR>2 {gsub(/[[:space:]]/,"",$1); if($1!="lo"){sub(/^[[:space:]]+/,"",$2); split($2,a,/[[:space:]]+/); if(NF==2){rx+=a[1];tx+=a[9];n++}}} END{if(n)printf "%.0f %.0f",rx,tx}' /proc/net/dev 2>/dev/null)"
emit cpu_temp "$( { for z in /sys/class/thermal/thermal_zone*; do
  [ -r "$z/type" ] && [ -r "$z/temp" ] || continue
  case "$(cat "$z/type" 2>/dev/null)" in
    x86_pkg_temp|cpu-thermal|cpu_thermal|cpu[0-9]-thermal) cat "$z/temp" 2>/dev/null ;;
  esac
done
for h in /sys/class/hwmon/hwmon*; do
  [ -r "$h/name" ] || continue
  case "$(cat "$h/name" 2>/dev/null)" in
    coretemp|k10temp|zenpower)
      for f in "$h"/temp*_input; do [ -r "$f" ] && cat "$f" 2>/dev/null; done ;;
  esac
done; } | awk '/^-?[0-9]+$/ && $1>=-40000 && $1<=150000 {if(!n || $1>max)max=$1;n++} END{if(n)printf "%d",max}' )"
emit done 1
'''
DOCKER_SCRIPT = r'''
if command -v docker >/dev/null 2>&1 && command -v timeout >/dev/null 2>&1; then
    if output=$(timeout 3 docker ps -a --format '{{.State}}|{{.Status}}' 2>/dev/null); then
        emit docker "$(printf '%s\n' "$output" | awk -F'|' 'NF>=2 {total++;if($1=="running")run++;else if($1=="exited" || $1=="dead")stop++;else other++;if($2 ~ /\(unhealthy\)/)bad++} END{printf "%d %d %d %d %d",total,run,stop,other,bad}')"
    fi
fi
'''
FIELDS = frozenset(("host","kernel","arch","os","cores","uptime","load","memory","swap","disk","cpu","network","cpu_temp","docker","done"))

def args(profile, interactive=False, docker=False):
    base = tools.ssh_args(profile)
    options = ["-T", "-o", "ConnectTimeout=6", "-o", "ConnectionAttempts=1",
               "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2",
               "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes"]
    if not interactive:
        options += ["-o","BatchMode=yes","-o","StrictHostKeyChecking=yes"]
    script=SCRIPT.replace("emit done 1",DOCKER_SCRIPT+"\nemit done 1") if docker else SCRIPT
    return base[:1]+options+base[1:]+[shlex.join(["sh","-c",script])]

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
    net=numbers(fields.get("network"),2)
    result["network_rx"],result["network_tx"]=net if net else (None,None)
    try:
        temp=int(fields.get("cpu_temp",""))
        result["cpu_temp_c"]=temp/1000 if -40000<=temp<=150000 else None
    except ValueError:
        result["cpu_temp_c"]=None
    d=numbers(fields.get("docker"),5)
    result["docker_counts"]=tuple(d) if d and d[0]==sum(d[1:4]) and d[4]<=d[0] else None
    return result

def identity(profile):
    p=tools.ssh_profile(profile)
    return (p["name"],p["host"],p["user"],p["port"],p["key"])

# Each captured stream is bounded independently; interactive stderr stays on the terminal.
OUTPUT_LIMIT = 64 * 1024
BATCH_TIMEOUT = 15

def capture_metrics(command, interactive=False):
    timeout = None if interactive else BATCH_TIMEOUT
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

def probe(profile, interactive=False, docker=False):
    checked=time.time()
    started=time.monotonic()
    try:
        if not shutil.which("ssh"):
            raise OSError("OpenSSH is not installed")
        proc=capture_metrics(args(profile,interactive,docker), interactive)
        if proc.returncode:
            err=proc.stderr or ""
            reason="AUTH" if ("Permission denied" in err or "Host key verification failed" in err) else "SSH ERROR"
            return {"state":reason,"checked":checked,"error":cells(err.strip())[:300] or f"SSH exit {proc.returncode}"}
        return dict(parse(proc.stdout),state="ONLINE",checked=time.time(),check_ms=round((time.monotonic()-started)*1000),docker_requested=docker)
    except subprocess.TimeoutExpired:
        return {"state":"TIMEOUT","checked":checked,"error":"SSH timeout"}
    except (OSError,ValueError) as exc:
        return {"state":"ERROR","checked":checked,"error":cells(str(exc))[:300]}

def refresh_all(profiles,docker=False):
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results=pool.map((lambda p:probe(p,docker=True)) if docker else probe,profiles)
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


def detail_rows(profile,data,lang="en"):
    """Labeled capacities and translated fields."""
    def t(en,cz):
        return cz if lang=="cs" else en
    rows=[(t("Address","Adresa"),profile["host"])]
    if not data:
        return rows+[(t("Status","Stav"),t("Not measured","Neměřeno"))]
    rows.extend([("SSH",data.get("state")), (t("Checked","Kontrola"),
        time.strftime("%Y-%m-%d %H:%M:%S",time.localtime(data["checked"])) if data.get("checked") is not None else "N/A")])
    if data.get("state")!="ONLINE":
        return rows+[(t("Diagnostic","Diagnostika"),data.get("error")),
                     (t("Note","Poznámka"),t("SSH failure does not prove host is offline.","Chyba SSH neznamená, že je server vypnutý."))]
    for key,en,cz in (("host","Hostname","Název hostitele"),("os","OS","Operační systém"),
                      ("kernel","Kernel","Jádro"),("arch","Architecture","Architektura"),
                      ("cores","Logical CPUs","Logické procesory")):
        rows.append((t(en,cz),data.get(key)))
    rows.extend([(t("Uptime","Doba běhu"),duration(data.get("uptime"))),("Load 1/5/15",data.get("load"))])
    for key,label in (("cpu","CPU"),("memory","RAM"),("swap","SWAP"),("disk","ROOT /")):
        v=data.get(key+"_pct")
        rows.append((label,"["+meter(v)+"] "+pct(v)))
        if key!="cpu":
            rows.append((label+" "+t("used / total","využito / celkem"),gib(data.get(key+"_used"))+" / "+gib(data.get(key+"_total"))))
    rows.append((t("Root available","Volno na /"),gib(data.get("disk_free"))))
    rows.append((t("CPU temperature","Teplota CPU"),str(data["cpu_temp_c"])+" °C" if data.get("cpu_temp_c") is not None else "N/A"))
    rows.append((t("SSH check duration","Délka SSH kontroly"),str(data["check_ms"])+" ms" if data.get("check_ms") is not None else "N/A"))
    for key,label in (("network_rx","RX"),("network_tx","TX")):
        rows.append((label+" total",str(data[key])+" B" if data.get(key) is not None else "N/A"))
    if data.get("docker_counts") is not None:
        rows.extend(zip(("Docker total","Docker running","Docker stopped","Docker other","Docker unhealthy"),data["docker_counts"]))
    return rows
