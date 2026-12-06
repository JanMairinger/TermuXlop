# SPDX-License-Identifier: GPL-3.0-only
"""Fixed read-only SSH diagnostics, bounded output, never model-provided commands."""
import os
import selectors
import shlex
import subprocess
import time
from . import tools, data_ui

LIMIT=256*1024
MAX_ROWS=200
# Each command has a fixed argv. Process list excludes command-line arguments.
COMMANDS={
    "disk_list":("df","-Pk","-x","tmpfs","-x","devtmpfs","-x","overlay"),
    "process_list":("ps","-eo","pid,comm,pcpu,pmem","--sort=-pcpu"),
    "network_list":("cat","/proc/net/dev"),
    "docker_list":("docker","ps","-a","--format","{{.Names}}\t{{.State}}\t{{.Status}}"),
    "service_find":("docker","ps","-a","--format","{{.Names}}\t{{.Image}}\t{{.State}}\t{{.Status}}"),
    "docker_usage":("docker","stats","--no-stream","--format","{{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}"),
}
HEADERS={
    "disk_list":("Mount","Size KiB","Used KiB","Free KiB","Use %"),
    "process_list":("PID","Process","CPU %","RAM %"),
    "network_list":("Interface","RX bytes","TX bytes"),
    "docker_list":("Container","State","Status"),
    "service_find":("Container","Image","State","Status"),
    "docker_usage":("Container","CPU %","RAM","RAM %"),
}

def args(profile,action):
    if action not in COMMANDS:
        raise ValueError("Unsupported diagnostic")
    base=tools.ssh_args(profile)
    options=["-T","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes",
             "-o","ConnectTimeout=5","-o","ConnectionAttempts=1"]
    return base[:1]+options+base[1:]+[shlex.join(["env","LC_ALL=C",*COMMANDS[action]])]

def capture(argv,timeout=15):
    """Do not buffer unlimited output, inherit stdin, or reveal remote stderr."""
    try:
        with subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL) as proc:
            deadline=time.monotonic()+timeout
            raw=bytearray()
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(proc.stdout,selectors.EVENT_READ)
                    while True:
                        remaining=deadline-time.monotonic()
                        if remaining<=0 or not selector.select(remaining):
                            return "TIMEOUT",""
                        chunk=os.read(proc.stdout.fileno(),min(32768,LIMIT+1-len(raw)))
                        if not chunk:
                            break
                        raw.extend(chunk)
                        if len(raw)>LIMIT:
                            return "OUTPUT LIMIT",""
                code=proc.wait(timeout=max(0.1,deadline-time.monotonic()))
                return ("OK",raw.decode("utf-8","replace")) if not code else ("SSH / COMMAND ERROR","")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
    except subprocess.TimeoutExpired:
        return "TIMEOUT",""
    except OSError:
        return "UNAVAILABLE",""

def parse(action,raw):
    if action not in HEADERS or len(raw)>LIMIT:
        raise ValueError("Invalid diagnostic response")
    lines=raw.splitlines()
    rows=[]
    if action=="disk_list":
        if not lines or "Filesystem" not in lines[0]:
            raise ValueError("Invalid df header")
        for line in lines[1:]:
            p=line.split(None,5)
            if len(p)!=6 or not all(v.isdigit() for v in p[1:4]) or not p[4].endswith("%"):
                raise ValueError("Invalid df row")
            rows.append((p[5],p[1],p[2],p[3],p[4]))
    elif action=="process_list":
        if not lines or "PID" not in lines[0]:
            raise ValueError("Invalid ps header")
        for line in lines[1:]:
            p=line.strip().split(None,1)
            if len(p)!=2:
                raise ValueError("Invalid process row")
            tail=p[1].rsplit(None,2)
            if len(tail)!=3 or not p[0].isdigit():
                raise ValueError("Invalid process row")
            rows.append((p[0],*tail))
    elif action=="network_list":
        if len(lines)<2 or "Receive" not in lines[0] or "Transmit" not in lines[0]:
            raise ValueError("Invalid interface header")
        for line in lines[2:]:
            name,sep,values=line.partition(":")
            p=values.split()
            if not sep or len(p)!=16 or not all(v.isdigit() for v in p):
                raise ValueError("Invalid network row")
            rows.append((name.strip(),p[0],p[8]))
    else:
        for line in lines:
            if not line:
                continue
            p=line.split("\t")
            if len(p)!=len(HEADERS[action]):
                raise ValueError("Invalid Docker row")
            rows.append(tuple(p))
    count=len(rows)
    limit=20 if action=="process_list" else MAX_ROWS
    return rows[:limit],count

def query(profile,action):
    status,raw=capture(args(profile,action))
    if status!="OK":
        return status,[],None
    try:
        rows,total=parse(action,raw)
        return "OK",rows,total
    except ValueError:
        return "INVALID RESPONSE",[],None

def display(profile,action,lang,theme):
    status,rows,total=query(profile,action)
    title=profile["name"]+" / "+action.upper()
    print(data_ui.pairs(title,[("Status",status),("Rows",total)],theme,lang))
    if status=="OK":
        if len(rows)<total:
            print(f"Showing {len(rows)} / {total}")
        print(data_ui.render(title,HEADERS[action],rows,theme))
    return status,len(rows),total
