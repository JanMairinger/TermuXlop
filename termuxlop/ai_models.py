# SPDX-License-Identifier: GPL-3.0-only
"""Read-only GGUF inventory and model API discovery. No inference."""
import ipaddress
import json
import os
import re
import selectors
import shlex
import shutil
import stat
import subprocess
import time
from collections import deque
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from . import tools, config

LIMIT=1024*1024
MAX_MODELS=1000
KINDS=("ollama","openai")
SKIP=frozenset((".git",".ssh",".gnupg",".config",".npm",".cargo",".rustup",
                "node_modules","__pycache__",".venv","venv","storage"))
NETS=tuple(ipaddress.ip_network(n) for n in
           ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16","127.0.0.0/8","::1/128","fc00::/7"))

def scan_gguf(root,budget=40000,depth=10):
    root=Path(root).expanduser().resolve(strict=True)
    if not root.is_dir() or root==Path(root.anchor):
        raise ValueError("Choose a model directory, not the filesystem root")
    pending=deque([(root,0)])
    found=[]
    visited=0
    partial=False
    while pending and visited<budget and len(found)<MAX_MODELS:
        directory,level=pending.popleft()
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    visited+=1
                    if visited>budget or len(found)>=MAX_MODELS:
                        partial=True
                        break
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            if entry.name not in SKIP:
                                if level<depth:
                                    pending.append((Path(entry.path),level+1))
                                else:
                                    partial=True
                        elif entry.name.lower().endswith(".gguf") and entry.is_file(follow_symlinks=False):
                            fd=os.open(entry.path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
                            with os.fdopen(fd,"rb") as handle:
                                info=os.fstat(handle.fileno())
                                if stat.S_ISREG(info.st_mode):
                                    found.append((entry.name,str(Path(entry.path)),info.st_size,
                                                  "GGUF" if handle.read(4)==b"GGUF" else "INVALID HEADER"))
                    except OSError:
                        partial=True
        except OSError:
            partial=True
    return sorted(found,key=lambda r:r[1].casefold()),partial or bool(pending)

def local_engines():
    rows=[]
    for name in ("llama-server","llama-cli","ollama"):
        location=shutil.which(name)
        if not location and name.startswith("llama-"):
            for p in (Path.home()/"llama.cpp"/"build"/"bin"/name,
                      Path.home()/"llama.cpp"/"build"/name,Path.home()/"bin"/name):
                if p.is_file() and os.access(p,os.X_OK):
                    location=str(p)
                    break
        rows.append((name,location or "NOT FOUND"))
    return rows

def endpoint(data):
    name=tools.label(data["name"])
    kind=data["kind"]
    if kind not in KINDS:
        raise ValueError("Unsupported API type")
    raw=data["url"]
    if not isinstance(raw,str) or len(raw)>500 or not raw.isascii() or any(c.isspace() or ord(c)<33 for c in raw):
        raise ValueError("Invalid API base URL")
    u=urlsplit(raw)
    if u.scheme not in ("http","https") or not u.hostname or u.username is not None or u.password is not None or u.query or u.fragment:
        raise ValueError("Use HTTP(S) base URL without credentials, query or fragment")
    host=tools.host(u.hostname)
    port=u.port
    if port is not None:
        tools.port(port)
    if u.scheme=="http":
        try:
            addr=ipaddress.ip_address(host)
            allowed=any(addr in n for n in NETS)
        except ValueError:
            allowed=host=="localhost"
        if not allowed:
            raise ValueError("HTTP only for localhost or private IPs; public APIs require HTTPS")
    path=u.path.rstrip("/")
    if not re.fullmatch(r"(?:/[A-Za-z0-9._~-]+)*",path) or any(s in (".","..") for s in path.split("/")):
        raise ValueError("Invalid API base path")
    tools.reject_secret(raw)
    if kind=="openai" and path.endswith("/v1"):
        path=path[:-3]
    if kind=="ollama" and path.endswith("/api"):
        path=path[:-4]
    netloc=("["+host+"]" if ":" in host else host)+(":"+str(port) if port is not None else "")
    return {"name":name,"kind":kind,"url":urlunsplit((u.scheme,netloc,path,"",""))}

def endpoint_path(kind):
    if kind=="ollama":
        return "/api/tags"
    if kind=="openai":
        return "/v1/models"
    raise ValueError("Unsupported API type")

def store_path():
    return config.config_path().parent/"ai_endpoints.json"

def read_endpoints(path=None):
    try:
        data=config.private_read(path or store_path())
    except FileNotFoundError:
        return []
    if not isinstance(data,list) or len(data)>50:
        raise ValueError("Invalid endpoint list")
    return [endpoint(row) for row in data]

def write_endpoints(rows,path=None):
    if len(rows)>50:
        raise ValueError("Maximum 50 endpoints")
    config.private_write(path or store_path(),[endpoint(row) for row in rows])

def curl_args(url):
    return ["curl","-q","--silent","--show-error","--fail","--noproxy","*",
            "--proto","=http,https","--connect-timeout","3","--max-time","6",
            "--max-filesize",str(LIMIT),"--url",url]

def ssh_args(profile,kind,port):
    port=tools.port(port)
    url=f"http://127.0.0.1:{port}"+endpoint_path(kind)
    base=tools.ssh_args(profile)
    options=["-T","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes",
             "-o","ConnectTimeout=5","-o","ConnectionAttempts=1"]
    return base[:1]+options+base[1:]+[shlex.join(curl_args(url))]

def parse_models(payload,kind):
    if len(payload)>LIMIT:
        raise ValueError("API response too large")
    endpoint_path(kind)
    doc=json.loads(payload)
    field="models" if kind=="ollama" else "data"
    if not isinstance(doc,dict) or not isinstance(doc.get(field),list):
        raise ValueError("Unexpected model API response")
    models=doc[field]
    if len(models)>MAX_MODELS:
        raise ValueError("Too many model records")
    result=[]
    for m in models:
        if not isinstance(m,dict):
            raise ValueError("Invalid model entry")
        name=(m.get("name") or m.get("model")) if kind=="ollama" else m.get("id")
        if not isinstance(name,str) or not name.strip() or len(name)>1024:
            raise ValueError("Invalid model identifier")
        size=m.get("size")
        if isinstance(size,bool) or not isinstance(size,int) or not 0<=size<=2**60:
            size=None
        details=m.get("details") if isinstance(m.get("details"),dict) else {}
        quant=details.get("quantization_level")
        result.append((name,size,quant[:60] if isinstance(quant,str) else None))
    return result

def request(args,kind):
    """Bounded stdout and deadline even for a hostile remote response."""
    try:
        with subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL) as process:
            deadline=time.monotonic()+14
            data=bytearray()
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout,selectors.EVENT_READ)
                    while True:
                        remaining=deadline-time.monotonic()
                        if remaining<=0 or not selector.select(remaining):
                            return "TIMEOUT",[]
                        chunk=os.read(process.stdout.fileno(),min(65536,LIMIT+1-len(data)))
                        if not chunk:
                            break
                        data.extend(chunk)
                        if len(data)>LIMIT:
                            return "INVALID RESPONSE",[]
                code=process.wait(timeout=max(0.1,deadline-time.monotonic()))
                if code:
                    return ("SSH ERROR" if code==255 else "API ERROR"),[]
                return "OK",parse_models(bytes(data),kind)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
    except subprocess.TimeoutExpired:
        return "TIMEOUT",[]
    except (ValueError,TypeError,UnicodeError,RecursionError):
        return "INVALID RESPONSE",[]
    except OSError:
        return "UNAVAILABLE",[]

def direct_models(profile):
    p=endpoint(profile)
    return request(curl_args(p["url"]+endpoint_path(p["kind"])),p["kind"])

def remote_models(profile,kind,port):
    return request(ssh_args(profile,kind,port),kind)

def size_label(value):
    return "N/A" if value is None else f"{value/2**30:.2f} GiB"
