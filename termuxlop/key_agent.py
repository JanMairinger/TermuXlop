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

def _private_info(info):
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_nlink != 1 or info.st_mode & 0o077
            or info.st_size > 65536):
        raise ValueError("Identity must be a regular, privately owned file with mode 0600 or stricter")


def private_key(path):
    if path is None:
        raise ValueError("No explicit identity file")
    _private_info(path.lstat())
    return path


def fingerprint(path):
    if path is None:
        return None
    # OpenSSH may prefer an adjacent .pub to a private file passed by name.
    # An inherited fd has no adjacent .pub, and reads only the validated file.
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as key:
            _private_info(os.fstat(key.fileno()))
            proc = subprocess.run(
                ["ssh-keygen", "-l", "-E", "sha256", "-f", "/proc/self/fd/0"],
                stdin=key, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, errors="replace", timeout=4, check=False)
        found = fingerprints(proc.stdout)
        if proc.returncode == 0 and len(found) == 1:
            return next(iter(found))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return None


_ACTIVE = None


def vault_activity():
    if _ACTIVE and _ACTIVE.vault:
        _ACTIVE.vault.touch()


def identity_file(path, agent=None):
    """For vault connections only the private agent may sign."""
    current = agent if agent is not None else _ACTIVE
    if isinstance(current, Agent) and current.vault and path == current.vault.path:
        from .secure_access import public_path
        return public_path(path)
    return path


def ssh_options(path, agent=None):
    """Select the private socket for this SSH command, not the process environment."""
    from .secure_access import is_managed

    managed = is_managed(path)
    agent = agent if agent is not None else _ACTIVE
    if not managed and (agent is None or path not in agent.private_paths):
        return []
    vault = agent.vault if isinstance(agent,Agent) else None
    if vault and path == vault.path:
        socket = vault.socket()
        return ["-F","/dev/null","-o","IdentitiesOnly=yes","-o","AddKeysToAgent=no",
                "-o","IdentityAgent="+(socket or "none"),"-o","PasswordAuthentication=no",
                "-o","KbdInteractiveAuthentication=no","-o","NumberOfPasswordPrompts=0"]
    socket = agent.active_socket() if agent is not None else None
    options = ["-o", "IdentitiesOnly=yes", "-o", "AddKeysToAgent=no",
               "-o", "IdentityAgent=" + (socket or "none")]
    return ["-F", "/dev/null", *options] if managed else options


class Agent:
    def __init__(self):
        self.vault = None
        self.minutes = 15
        self.process = None
        self.directory = None
        self.socket = None
        self.private_paths = set()

    @property
    def owned(self):
        return self.process is not None

    def identities(self, env=None):
        code, out = capture(["ssh-add","-l","-E","sha256"],env)
        return (code in (0,1), fingerprints(out))

    def active_socket(self):
        if self.process is not None and self.process.poll() is None and self.socket:
            try:
                info = Path(self.socket).lstat()
                if stat.S_ISSOCK(info.st_mode) and info.st_uid == os.getuid():
                    return self.socket
            except OSError:
                pass
        return None

    def env(self):
        socket = self.active_socket()
        if not socket:
            raise ValueError("Private SSH agent is unavailable")
        env = dict(os.environ, SSH_AUTH_SOCK=socket, SSH_ASKPASS_REQUIRE="never")
        env.pop("SSH_AGENT_PID", None)
        return env

    def __enter__(self):
        global _ACTIVE
        if _ACTIVE is not None:
            raise RuntimeError("An SSH key manager is already active")
        _ACTIVE = self
        return self

    def __exit__(self, *exc):
        global _ACTIVE
        try:
            if self.vault:
                self.vault.lock()
        finally:
            self.close()
            _ACTIVE = None

    def start(self):
        if self.active_socket() and self.identities(self.env())[0]:
            return
        self.close()
        try:
            self.directory = tempfile.TemporaryDirectory(prefix="txa-")
            self.socket = str(Path(self.directory.name) / "s")
            if not re.fullmatch(r"/[A-Za-z0-9_./-]+", self.socket) or len(os.fsencode(self.socket)) > 100:
                raise ValueError("Unsupported private SSH agent socket path")
            self.process = subprocess.Popen(
                ["ssh-agent", "-D", "-a", self.socket, "-t", "900"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL)
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                if self.process.poll() is not None:
                    break
                if self.active_socket() and self.identities(self.env())[0]:
                    return
                time.sleep(0.05)
            raise OSError("Private SSH agent unavailable")
        except BaseException:
            self.close()
            raise

    def close(self):
        # Never kill an agent inherited from the shell; only our Popen child.
        process, self.process = self.process, None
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
            if self.directory is not None:
                self.directory.cleanup()
                self.directory = None
            self.socket = None

    def set_lifetime(self, minutes):
        if isinstance(minutes,bool) or minutes not in LIFETIMES:
            raise ValueError("Invalid key lifetime")
        self.minutes=minutes

    def status(self, profiles):
        from .secure_access import is_managed

        external = self.identities()
        local = self.identities(self.env()) if self.active_socket() else (False, set())
        rows = []
        for i, profile in enumerate(profiles, 1):
            path = key_path(profile)
            available, loaded = local if path and (is_managed(path) or path in self.private_paths) else external
            fp = fingerprint(path) if available and path else None
            if self.vault and path == self.vault.path:
                state = "UNLOCKED" if self.vault.socket() else "LOCKED"
            elif not path:
                state = "NO KEY"
            elif not available:
                state = "NO AGENT"
            elif fp is None:
                state = "UNKNOWN"
            elif fp in loaded:
                state = "UNLOCKED"
            else:
                state = "LOCKED"
            rows.append((i, profile["name"], state))
        return bool(local[0] or external[0] or (self.vault and self.vault.socket())), rows

    def unlock(self, profiles):
        from .secure_access import is_managed, keypair

        paths = list(dict.fromkeys(path for p in profiles if (path := key_path(p)) is not None))
        if not paths:
            raise ValueError("No configured identity files")
        # Validate all inputs before changing agent state.
        paths = [keypair(p.name) if is_managed(p) else private_key(p) for p in paths]
        _, external = self.identities()
        ok = True
        for path in paths:
            if self.vault and path == self.vault.path:
                self.vault.unlock()
                continue
            fp = fingerprint(path)
            if not is_managed(path) and path not in self.private_paths and fp and fp in external:
                continue
            self.start()
            env = self.env()
            _, loaded = self.identities(env)
            if not fp or fp not in loaded:
                # OpenSSH owns the hidden prompt. No pipe or password argv.
                if subprocess.run(["ssh-add", "-k", "-t", str(self.minutes * 60), str(path)],
                                  env=env, check=False).returncode:
                    ok = False
                    continue
            self.private_paths.add(path)
        return ok

    def lock(self, profile=None):
        if self.vault and (profile is None or self.vault.matches(profile)):
            self.vault.lock()
            if profile is not None or not self.owned:
                return True
        if not self.owned:
            raise ValueError("External agent is read-only in TermuXlop")
        env = self.env()
        if profile is None:
            return subprocess.run(["ssh-add", "-D"], env=env, check=False).returncode == 0
        path = private_key(key_path(profile))
        # Select the actual loaded public identity by fingerprint. Do not let
        # ssh-add choose an adjacent, possibly unrelated .pub from disk.
        fp = fingerprint(path)
        if fp is None:
            raise ValueError("Cannot identify private key")
        code, output = capture(["ssh-add", "-L"], env)
        if code:
            return False
        for line in output.splitlines():
            if public_fingerprint(line) == fp:
                with tempfile.TemporaryDirectory(prefix="txpub-") as directory:
                    public = Path(directory) / "key.pub"
                    public.write_text(" ".join(line.split()[:2]) + "\n", encoding="ascii")
                    return subprocess.run(["ssh-add", "-d", str(public)],
                                          env=env, check=False).returncode == 0
        return False


def public_fingerprint(line):
    """Fingerprint one OpenSSH public key, ignoring its label."""
    import base64
    import hashlib

    fields = line.split()
    if len(fields) < 2:
        return None
    try:
        data = base64.b64decode(fields[1], validate=True)
        size = int.from_bytes(data[:4], "big")
        if not 1 <= size <= 128 or data[4:4+size].decode("ascii") != fields[0]:
            return None
    except (ValueError, UnicodeError):
        return None
    digest = base64.b64encode(hashlib.sha256(data).digest()).decode("ascii").rstrip("=")
    return "SHA256:" + digest
