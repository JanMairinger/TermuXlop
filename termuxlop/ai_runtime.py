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
from . import ai_models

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
