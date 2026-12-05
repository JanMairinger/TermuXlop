# SPDX-License-Identifier: GPL-3.0-only
"""Session-owned local llama-server; no remote inference or shell commands."""
import http.client
import json
import os
import re
import secrets
import socket
import stat
import subprocess
import tempfile
import time
from pathlib import Path
from . import ai_models, config

LIMIT=1024*1024
ALIAS="termuxlop-local"

def preferred(rows):
    valid=[r for r in rows if r[3]=="GGUF"]
    return sorted(valid,key=lambda r:("gemma-3-1b-it" not in r[0].lower(),r[0].lower()))

def validate_model(path):
    p=Path(path).expanduser().absolute()
    if p.suffix.lower()!=".gguf":
        raise ValueError("Select a GGUF file")
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode) or handle.read(4)!=b"GGUF":
            raise ValueError("Invalid GGUF file")
    return p

def preference_path():
    return config.config_path().parent/"ai_local_model.json"

def remember_model(path,store=None):
    model=validate_model(path)
    config.private_write(store or preference_path(),{"model":str(model)})

def quick_model(root=None,store=None):
    try:
        saved=config.private_read(store or preference_path())
    except FileNotFoundError:
        rows,_=ai_models.scan_gguf(root or Path.home())
        gemmas=[r for r in preferred(rows) if "gemma-3-1b-it" in r[0].lower()]
        if len(gemmas)!=1:
            raise ValueError("Select a model manually first (no unique Gemma 3 1B IT)")
        return validate_model(gemmas[0][1])
    if not isinstance(saved,dict) or not isinstance(saved.get("model"),str):
        raise ValueError("Invalid saved AI preference")
    return validate_model(saved["model"])

def free_port():
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1",0))
        return s.getsockname()[1]

def command(engine,model,port,keyfile,threads,context):
    if type(threads) is not int or not 1<=threads<=min(8,os.cpu_count() or 1):
        raise ValueError("Invalid CPU thread count")
    if type(context) is not int or context not in (1024,2048,4096):
        raise ValueError("Use context 1024, 2048 or 4096")
    if type(port) is not int or not 1024<=port<=65535:
        raise ValueError("Invalid local port")
    return [str(engine),"-m",str(model),"--host","127.0.0.1","--port",str(port),
            "--api-key-file",str(keyfile),"--alias",ALIAS,"-t",str(threads),
            "-c",str(context),"-ngl","0","--parallel","1"]



def reasoning_args(engine):
    """Detect supported CLI flags; older builds still run normally."""
    try:
        result=subprocess.run([str(engine),"--help"],stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace",timeout=5,check=False)
        help_text=result.stdout or ""
    except (OSError,subprocess.TimeoutExpired):
        return []
    if re.search(r"(?<![\w-])--reasoning\s",help_text):
        return ["--reasoning","off"]
    if "--reasoning-budget" in help_text:
        return ["--reasoning-budget","0"]
    return []

class Runtime:
    def __init__(self):
        self.process=None
        self.temp=None
        self.token=None
        self.port=None
        self.model=None
        self.last_error=None
        self.reasoning_flags=[]

    def __enter__(self):
        return self

    def __exit__(self,*exc):
        self.stop()

    @property
    def running(self):
        return self.process is not None and self.process.poll() is None

    def request(self,path,payload=None,timeout=90,auth=True):
        if not self.running:
            raise ValueError("Local AI engine is not running")
        if path not in ("/health","/v1/models","/v1/chat/completions"):
            raise ValueError("Unsupported local API path")
        conn=http.client.HTTPConnection("127.0.0.1",self.port,timeout=timeout)
        headers={"Content-Type":"application/json"}
        if auth:
            headers["Authorization"]="Bearer "+self.token
        try:
            conn.request("GET" if payload is None else "POST",path,
                         body=None if payload is None else json.dumps(payload).encode(),
                         headers=headers)
            response=conn.getresponse()
            if response.status!=200:
                raise ValueError("Local API HTTP "+str(response.status))
            raw=response.read(LIMIT+1)
            if len(raw)>LIMIT:
                raise ValueError("Local AI response exceeds limit")
            if not self.running:
                raise ValueError("Local AI engine exited")
            doc=json.loads(raw)
            if not isinstance(doc,dict):
                raise ValueError("Invalid local AI response")
            return doc
        finally:
            conn.close()

    def start(self,path,threads=4,context=2048):
        if self.running:
            raise ValueError("Stop the current local model first")
        self.stop()
        model=validate_model(path)
        engine=dict(ai_models.local_engines()).get("llama-server")
        if not engine or engine=="NOT FOUND":
            raise ValueError("llama-server not found")
        self.last_error=None
        try:
            self.temp=tempfile.TemporaryDirectory(prefix="tx-ai-")
            folder=Path(self.temp.name)
            keyfile=folder/"key"
            self.token=secrets.token_urlsafe(32)
            fd=os.open(keyfile,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"w") as handle:
                handle.write(self.token+"\n")
            self.port=free_port()
            self.reasoning_flags=reasoning_args(engine)
            args=command(engine,model,self.port,keyfile,threads,context)+self.reasoning_flags
            # Ignore inherited llama.cpp flags, especially bind/API/tool options.
            env={k:v for k,v in os.environ.items() if not k.startswith("LLAMA_")}
            # No user or model text goes to shell; logs are not persisted.
            self.process=subprocess.Popen(args,stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env)
            deadline=time.monotonic()+120
            while self.running and time.monotonic()<deadline:
                try:
                    doc=self.request("/v1/models",timeout=1)
                    if (any(isinstance(row,dict) and row.get("id")==ALIAS for row in doc.get("data",[]))
                            and self.request("/health",timeout=1).get("status")=="ok"):
                        # Model listing is public in llama.cpp. Verify the protected
                        # inference endpoint with an empty unauthenticated request.
                        try:
                            self.request("/v1/chat/completions",{},timeout=1,auth=False)
                        except ValueError as exc:
                            if str(exc) not in ("Local API HTTP 401","Local API HTTP 403"):
                                raise
                        else:
                            raise RuntimeError("Local AI API did not enforce authentication")
                        self.model=model
                        return
                except (OSError,ValueError,http.client.HTTPException):
                    pass
                time.sleep(0.35)
            raise ValueError("llama-server failed to become ready; check version, RAM and GGUF")
        except BaseException:
            self.stop()
            raise

    def stop(self):
        proc,self.process=self.process,None
        try:
            if proc is not None:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=3)
                else:
                    proc.wait()
        finally:
            if self.temp is not None:
                self.temp.cleanup()
                self.temp=None
            self.token=self.port=self.model=None
            self.reasoning_flags=[]

    def rss(self):
        if not self.running:
            return None
        try:
            with open(f"/proc/{self.process.pid}/status",encoding="ascii",errors="replace") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        return int(line.split()[1])*1024
        except (OSError,ValueError,IndexError):
            pass
        return None

    def complete(self,prompt,schema=None,max_tokens=256):
        if not isinstance(prompt,str) or not 1<=len(prompt)<=3000:
            raise ValueError("Prompt must contain 1–3000 characters")
        payload={"model":ALIAS,"messages":[{"role":"user","content":prompt}],
                 "temperature":0.0 if schema else 0.4,"max_tokens":max_tokens,"stream":False,
                 "chat_template_kwargs":{"enable_thinking":False}}
        if schema:
            payload["response_format"]={"type":"json_object","schema":schema}
        start=time.monotonic()
        doc=self.request("/v1/chat/completions",payload)
        try:
            choice=doc["choices"][0]
            text=choice["message"]["content"]
            if not isinstance(text,str) or not text.strip():
                raise ValueError("Empty model response")
            if schema and choice.get("finish_reason")=="length":
                raise ValueError("Incomplete action response")
        except (KeyError,IndexError,TypeError):
            raise ValueError("Invalid chat response") from None
        elapsed=max(0.001,time.monotonic()-start)
        tokens=doc.get("usage",{}).get("completion_tokens")
        timings=doc.get("timings",{})
        speed=timings.get("predicted_per_second") if isinstance(timings,dict) else None
        if type(speed) not in (int,float) or not 0<speed<100000:
            speed=None
        # Fallback includes prompt evaluation; label it separately in the UI.
        return text,speed,(tokens/elapsed if type(tokens) is int and tokens>=0 else None)


    def stream(self,prompt,on_text,max_tokens=128):
        """Authenticated, loopback-only SSE chat. Only content deltas are emitted."""
        if not self.running:
            raise ValueError("Local AI engine is not running")
        if not isinstance(prompt,str) or not 1<=len(prompt)<=3000:
            raise ValueError("Prompt must contain 1–3000 characters")
        if type(max_tokens) is not int or not 1<=max_tokens<=512:
            raise ValueError("Invalid token limit")
        payload={"model":ALIAS,"messages":[{"role":"user","content":prompt}],
                 "temperature":0.4,"max_tokens":max_tokens,"stream":True,
                 "chat_template_kwargs":{"enable_thinking":False}}
        conn=http.client.HTTPConnection("127.0.0.1",self.port,timeout=90)
        start=time.monotonic()
        try:
            conn.request("POST","/v1/chat/completions",body=json.dumps(payload).encode(),
                         headers={"Authorization":"Bearer "+self.token,
                                  "Content-Type":"application/json","Accept":"text/event-stream"})
            response=conn.getresponse()
            if response.status!=200:
                raise ValueError("Local AI HTTP "+str(response.status))
            if "text/event-stream" not in response.getheader("Content-Type","").lower():
                raise ValueError("Local API does not provide SSE streaming")
            text,speed,tokens=read_stream(response,on_text,deadline=start+120)
            if not self.running:
                raise ValueError("Local AI engine exited")
            elapsed=max(0.001,time.monotonic()-start)
            return text,speed,tokens/elapsed if tokens is not None else None
        finally:
            conn.close()

def read_stream(response,on_text,deadline):
    """Bounded SSE parser; ignore reasoning, tool-call and role fields."""
    total=0
    pieces=[]
    pending=[]
    speed=tokens=None
    finished=False
    while time.monotonic()<deadline:
        raw=response.readline(min(65536,LIMIT-total+1))
        if not raw:
            break
        total+=len(raw)
        if total>LIMIT or len(raw)>=65536 or not raw.endswith(b"\n"):
            raise ValueError("Invalid or oversized AI stream")
        line=raw.rstrip(b"\r\n")
        if line.startswith(b"data:"):
            pending.append(line[5:].lstrip(b" "))
            continue
        if line or not pending:
            continue
        data=b"\n".join(pending)
        pending=[]
        if data==b"[DONE]":
            finished=True
            break
        doc=json.loads(data)
        if not isinstance(doc,dict) or "error" in doc:
            raise ValueError("Invalid AI stream event")
        usage=doc.get("usage")
        if isinstance(usage,dict):
            n=usage.get("completion_tokens")
            if type(n) is int and n>=0:
                tokens=n
        timing=doc.get("timings")
        if isinstance(timing,dict):
            v=timing.get("predicted_per_second")
            if type(v) in (float,int) and 0<v<100000:
                speed=v
        choices=doc.get("choices",[])
        if not isinstance(choices,list) or len(choices)>1:
            raise ValueError("Invalid AI stream choices")
        if not choices:
            continue
        choice=choices[0]
        if not isinstance(choice,dict):
            raise ValueError("Invalid AI stream choice")
        delta=choice.get("delta",{})
        if not isinstance(delta,dict):
            raise ValueError("Invalid AI stream delta")
        text=delta.get("content")
        if isinstance(text,str) and text:
            pieces.append(text)
            on_text(text)
        if choice.get("finish_reason") in ("stop","length"):
            finished=True
    if not finished or pending or not "".join(pieces).strip():
        raise ValueError("Incomplete or empty AI stream")
    return "".join(pieces),speed,tokens
