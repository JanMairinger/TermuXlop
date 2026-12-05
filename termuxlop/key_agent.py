# SPDX-License-Identifier: GPL-3.0-only
"""Session-scoped SSH agent. Never read or store passphrases."""
import os
import re
import stat
import subprocess
import tempfile
import time
from pathlib import Path

LIFETIMES = (5, 15, 30, 60)
FINGERPRINT = re.compile(r"^SHA256:[A-Za-z0-9+/]+={0,2}$")

def capture(args, env=None):
    try:
        p = subprocess.run(args, env=env, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           text=True, errors="replace", timeout=4, check=False)
        return p.returncode, p.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 2, ""

def fingerprints(output):
    result = set()
    for line in output.splitlines():
        fields = line.split()
        if len(fields) >= 2 and FINGERPRINT.fullmatch(fields[1]):
            result.add(fields[1])
    return result

def key_path(profile):
    value = profile.get("key")
    if not value:
        return None
    return Path(value).expanduser().absolute()

def fingerprint(path):
    if path is None:
        return None
    for candidate in (Path(str(path)+".pub"), path):
        code, output = capture(["ssh-keygen","-l","-E","sha256","-f",str(candidate)])
        values = fingerprints(output)
        if code == 0 and len(values)==1:
            return next(iter(values))
    return None

def private_key(path):
    if path is None:
        raise ValueError("No explicit identity file")
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Identity must be a regular, privately owned file with mode 0600 or stricter")
    return path

class Agent:
    def __init__(self):
        self.minutes = 15
        self.process = None
        self.directory = None
        self.socket = None
        self.original = None

    @property
    def owned(self):
        return self.process is not None

    def identities(self, env=None):
        code, out = capture(["ssh-add","-l","-E","sha256"],env)
        return (code in (0,1), fingerprints(out))

    def __enter__(self):
        # A missing agent is not fatal: interactive SSH still works.
        if not self.identities()[0]:
            try:
                self.start()
            except (OSError, ValueError):
                pass
        return self

    def __exit__(self, *exc):
        self.close()

    def start(self):
        if self.owned and self.identities()[0]:
            return
        if self.owned:
            self.close()
        self.original = {k:os.environ.get(k) for k in ("SSH_AUTH_SOCK","SSH_AGENT_PID")}
        try:
            self.directory = tempfile.TemporaryDirectory(prefix="txa-")
            self.socket = str(Path(self.directory.name)/"s")
            self.process = subprocess.Popen(
                ["ssh-agent","-D","-a",self.socket,"-t","900"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL)
            env=dict(os.environ,SSH_AUTH_SOCK=self.socket,SSH_AGENT_PID=str(self.process.pid))
            deadline=time.monotonic()+3
            while time.monotonic()<deadline:
                if self.process.poll() is not None:
                    break
                if Path(self.socket).exists() and self.identities(env)[0]:
                    os.environ.update(SSH_AUTH_SOCK=self.socket,SSH_AGENT_PID=str(self.process.pid))
                    return
                time.sleep(0.05)
            raise OSError("Private SSH agent unavailable")
        except BaseException:
            self.close()
            raise

    def close(self):
        # Never kill an agent inherited from the shell; only our Popen child.
        process,self.process=self.process,None
        try:
            if process is not None:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=2)
                else:
                    process.wait()
        finally:
            if self.original is not None:
                for key,value in self.original.items():
                    if value is None:
                        os.environ.pop(key,None)
                    else:
                        os.environ[key]=value
                self.original=None
            if self.directory is not None:
                self.directory.cleanup()
                self.directory=None
            self.socket=None

    def set_lifetime(self, minutes):
        if isinstance(minutes,bool) or minutes not in LIFETIMES:
            raise ValueError("Invalid key lifetime")
        self.minutes=minutes

    def status(self, profiles):
        available, loaded=self.identities()
        rows=[]
        for i,p in enumerate(profiles,1):
            path=key_path(p)
            fp=fingerprint(path) if available and path else None
            if not path:
                state="NO KEY"
            elif not available:
                state="NO AGENT"
            elif fp is None:
                state="UNKNOWN"
            elif fp in loaded:
                state="UNLOCKED"
            else:
                state="LOCKED"
            rows.append((i,p["name"],state))
        return available, rows

    def _ensure_owned(self):
        if not self.owned or not self.identities()[0]:
            self.start()

    def unlock(self, profiles):
        paths=[]
        for profile in profiles:
            path=key_path(profile)
            if path is not None and path not in paths:
                paths.append(path)
        if not paths:
            raise ValueError("No configured identity files")
        # Validate before switching away from any inherited agent.
        paths=[private_key(p) for p in paths]
        available,loaded=self.identities()
        if available and all(fingerprint(p) in loaded for p in paths):
            return True
        self._ensure_owned()
        _,loaded=self.identities()
        ok=True
        for path in paths:
            fp=fingerprint(path)
            if fp is not None and fp in loaded:
                continue
            # OpenSSH owns the hidden interactive prompt. No pipe or password argv.
            result=subprocess.run(["ssh-add","-t",str(self.minutes*60),str(path)],check=False)
            ok = result.returncode==0 and ok
            _,loaded=self.identities()
        return ok

    def lock(self, profile=None):
        if not self.owned:
            raise ValueError("External agent is read-only in TermuXlop")
        if not self.identities()[0]:
            raise ValueError("Private agent is unavailable")
        if profile is None:
            args=["ssh-add","-D"]
        else:
            path=key_path(profile)
            if path is None:
                raise ValueError("No configured identity file")
            args=["ssh-add","-d",str(path)]
        return subprocess.run(args,check=False).returncode==0
