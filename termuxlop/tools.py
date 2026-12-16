# SPDX-License-Identifier: GPL-3.0-only
"""User-owned profiles and explicit, bounded network operations."""
import ipaddress
import os
import re
import shlex
import shutil
import socket
import subprocess
from pathlib import Path
from .config import config_path, private_read, private_write

def label(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 60 or not value.isprintable():
        raise ValueError("Invalid name")
    return value.strip()

def host(value):
    if not isinstance(value, str) or not value or len(value) > 253:
        raise ValueError("Invalid host")
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        pass
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.?", value):
        raise ValueError("Use an IP address or ASCII hostname")
    if any(not part or len(part) > 63 or part.startswith("-") or part.endswith("-")
           for part in value.rstrip(".").split(".")):
        raise ValueError("Invalid hostname")
    return value

def port(value):
    if isinstance(value, bool) or not isinstance(value, (str, int)) or not str(value).isascii() or not str(value).isdigit():
        raise ValueError("Invalid port")
    value = int(value)
    if not 1 <= value <= 65535:
        raise ValueError("Port must be 1–65535")
    return value

def ssh_profile(data):
    user = data["user"]
    if not isinstance(user, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}", user):
        raise ValueError("Invalid SSH username")
    key = data.get("key", "")
    if not isinstance(key, str) or len(key) > 1024 or (key and not key.isprintable()):
        raise ValueError("Invalid key path")
    profile = {"name": label(data["name"]), "host": host(data["host"]),
            "user": user, "port": port(data["port"]), "key": key}

    if not isinstance(data.get("favorite",False),bool):
        raise ValueError("Invalid favorite")
    if data.get("favorite"):
        profile["favorite"] = True
    if data.get("group"):
        profile["group"] = label(data["group"])
    tags = data.get("tags",[])
    if not isinstance(tags,list) or len(tags)>16:
        raise ValueError("Invalid tags (max 16)")
    if tags:
        profile["tags"] = [label(tag) for tag in tags]
    return profile

def ssh_args(data, *, agent=None):
    data = ssh_profile(data)
    args = ["ssh", "-o", "StrictHostKeyChecking=ask", "-o", "ForwardAgent=no",
            "-o", "ForwardX11=no", "-o", "ClearAllForwardings=yes",
            "-o", "PermitLocalCommand=no", "-o", "ControlMaster=no",
            "-o", "ControlPath=none", "-p", str(data["port"]), "-l", data["user"]]
    if data["key"]:
        from .key_agent import key_path, ssh_options, identity_file

        path = key_path(data)
        args += ssh_options(path, agent=agent) + ["-i", str(identity_file(path,agent))]
    return args + ["--", data["host"]]

# Best-effort guard; never report matched values.
SECRET_ARG = re.compile(r"(?i)(?:^|[\s;])(?:--?(?:password|passwd|passphrase|token|api[-_]?key|secret|client[-_]?secret|access[-_]?key|authorization)(?:[=\s]|$)|[A-Z0-9_]*(?:PASSWORD|PASSWD|PASSPHRASE|TOKEN|API_KEY|SECRET|ACCESS_KEY)[A-Z0-9_]*=)")
SECRET_URL = re.compile(r"(?i)[a-z][a-z0-9+.-]*://[^/\s@]+:[^/\s@]+@")
TOKEN_PREFIX = re.compile(r"(?:gh[pousr]_|github_pat_|sk-proj-|xox[baprs]-|AKIA)[A-Za-z0-9_-]{12,}")
def reject_secret(command):
    args = shlex.split(command)
    if (SECRET_ARG.search(command) or SECRET_ARG.search(" ".join(args))
            or SECRET_URL.search(command) or TOKEN_PREFIX.search(command)
            or re.search(r"(?i)\b(?:bearer|basic)\s+[A-Za-z0-9+/_.=-]{8,}", command)
            or any(Path(arg).name in ("sshpass","sshpass.exe") for arg in args)):
        raise ValueError("Possible secret in saved command; use interactive authentication instead")

def app_profile(data):
    command = data["command"]
    if not isinstance(command, str) or not command.isprintable() or len(command) > 4096:
        raise ValueError("Invalid command")
    args = shlex.split(command)
    if not args or not args[0] or args[0].startswith("-"):
        raise ValueError("Enter an executable and optional arguments")
    return {"name": label(data["name"]), "command": command}

VALIDATORS = {"servers": ssh_profile, "applications": app_profile}

def store_path(kind):
    if kind not in VALIDATORS:
        raise ValueError("Unknown profile type")
    return config_path().parent / (kind + ".json")

def read_profiles(kind, path=None):
    path = path or store_path(kind)
    try:
        data = private_read(path)
    except FileNotFoundError:
        return []
    if not isinstance(data, list):
        raise ValueError("Invalid profile list")
    return [VALIDATORS[kind](entry) for entry in data]

def write_profiles(kind, entries, path=None):
    path = path or store_path(kind)
    entries = [VALIDATORS[kind](entry) for entry in entries]
    if kind == "applications":
        for entry in entries:
            reject_secret(entry["command"])
    private_write(path, entries)

def run(args, timeout=None):
    if not shutil.which(args[0]):
        raise ValueError("Executable not found: " + args[0])
    try:
        return subprocess.run(args, timeout=timeout, check=False).returncode
    except subprocess.TimeoutExpired:
        raise ValueError("Operation timed out") from None

def capture_read(args, timeout=None):
    """Only for explicit local read-only network and revision queries."""
    if not shutil.which(args[0]):
        raise ValueError("Executable not found: " + args[0])
    try:
        proc = subprocess.run(args, timeout=timeout, check=False, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, errors="replace")
    except subprocess.TimeoutExpired:
        raise ValueError("Operation timed out") from None
    return proc.returncode, proc.stdout.splitlines()

def ping(target, runner=None):
    return (runner or run)(["ping", "-c", "4", host(target)], timeout=15)

def resolve(target, runner=None):
    target = host(target)
    # Use a subprocess so Android/system resolver delays are bounded.
    import sys
    script = "import socket,sys; print('\\n'.join(sorted({x[4][0] for x in socket.getaddrinfo(sys.argv[1],None)})))"
    return (runner or run)([sys.executable, "-c", script, target], timeout=15)

def tcp_check(target, number, runner=None):
    target, number = host(target), port(number)
    import sys
    script = "import socket,sys; s=socket.create_connection((sys.argv[1],int(sys.argv[2])),timeout=4); s.close()"
    return (runner or run)([sys.executable, "-c", script, target, str(number)], timeout=12)

def local_network(runner=None):
    return (runner or run)(["ip", "address", "show"], timeout=8)

def update_info(runner=None):
    # Read-only query, explicitly requested by the user.
    return (runner or run)(["git", "ls-remote", "https://github.com/JanMairinger/TermuXlop.git",
                "refs/heads/main"], timeout=15)
