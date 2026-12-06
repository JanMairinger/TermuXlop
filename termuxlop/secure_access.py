# SPDX-License-Identifier: GPL-3.0-only
"""Local encrypted SSH keys and an isolated, time-limited OpenSSH agent."""
import base64
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

from .config import private_directory

_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}\Z")


def key_root():
    return Path.home() / ".ssh" / "termuxlop"


def prepare_root():
    root = key_root()
    root.parent.mkdir(mode=0o700, exist_ok=True)
    info = root.parent.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise ValueError("Unsafe SSH directory")
    private_directory(root, create=True)
    return root


def key_path(name):
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        raise ValueError("Use 1–40 ASCII letters, digits, hyphens or underscores")
    return key_root() / name


def public_path(path):
    return path.with_name(path.name + ".pub")


def check_file(path, private=False):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_nlink != 1 or info.st_size > 65536
            or info.st_mode & (0o077 if private else 0o022)):
        raise ValueError("Unsafe SSH key file")
    return path


def encrypted(path):
    # Inspect only the OpenSSH container header, not decrypted key material.
    check_file(path, private=True)
    lines = path.read_bytes().splitlines()
    marker = b"OPENSSH " + b"PRIVATE KEY"
    if (len(lines) < 3 or lines[0] != b"-----BEGIN " + marker + b"-----"
            or lines[-1] != b"-----END " + marker + b"-----"):
        return False
    try:
        raw = base64.b64decode(b"".join(lines[1:-1]), validate=True)
        magic = b"openssh-key-v1\0"
        if not raw.startswith(magic):
            return False
        rest = raw[len(magic):]
        size = int.from_bytes(rest[:4], "big")
        if not 1 <= size <= 128 or len(rest) < 8 + size:
            return False
        cipher = rest[4:4+size]
        rest = rest[4+size:]
        size = int.from_bytes(rest[:4], "big")
        return (cipher != b"none" and 1 <= size <= 128
                and len(rest) >= 4+size and rest[4:4+size] == b"bcrypt")
    except (ValueError, TypeError):
        return False


def require_program(program):
    if not shutil.which(program):
        raise ValueError("OpenSSH executable not found: " + program)


def tty_env():
    if not sys.stdin.isatty():
        raise ValueError("Interactive terminal required")
    return dict(os.environ, SSH_ASKPASS_REQUIRE="never")


def publish_exclusive(source, destination):
    """Copy a staged key to a new 0600 file, never replacing a destination."""
    data = check_file(source).read_bytes()
    # O_EXCL with O_CREAT also rejects dangling symlinks.
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        destination.unlink()
        raise


def generate(name):
    path = key_path(name)
    root = prepare_root()
    if os.path.lexists(path) or os.path.lexists(public_path(path)):
        raise ValueError("Key already exists; refusing to overwrite")
    require_program("ssh-keygen")
    env = tty_env()
    # Generate in a private staging directory. Empty passphrases are rejected.
    with tempfile.TemporaryDirectory(prefix="new-", dir=root) as directory:
        staged = Path(directory) / "key"
        code = subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-a", "64",
                               "-C", "termuxlop-" + name, "-f", str(staged)],
                              env=env, check=False).returncode
        if code != 0:
            raise ValueError("Key generation cancelled or failed")
        if not encrypted(staged):
            raise ValueError("A non-empty key passphrase is required; no key saved")
        check_file(public_path(staged))
        # Exclusive creation works even on Android Python without os.link.
        # Publish the public file first, then the encrypted private file.
        # A failed second publication must not remove any pre-existing file.
        publish_exclusive(public_path(staged), public_path(path))
        try:
            publish_exclusive(staged, path)
        except BaseException:
            public_path(path).unlink()
            raise
    return path


def keypair(name):
    from .key_agent import fingerprint, public_fingerprint

    prepare_root()
    path = key_path(name)
    if not encrypted(path):
        raise ValueError("Managed key must be encrypted")
    public = check_file(public_path(path)).read_text(encoding="utf-8")
    lines = public.splitlines()
    actual = fingerprint(path)
    if len(lines) != 1 or not actual or public_fingerprint(lines[0]) != actual:
        raise ValueError("Public key does not match the encrypted private key")
    return path


def names():
    root = prepare_root()
    return sorted(p.name for p in root.iterdir()
                  if _NAME.fullmatch(p.name) and not p.is_dir()
                  and public_path(p).is_file())


def is_managed(path):
    return path.parent == key_root() and _NAME.fullmatch(path.name) is not None


def provision(agent, profile, name, deploy=False):
    """Optionally install the selected public key, then verify before saving."""
    from . import tools
    from .key_agent import fingerprint

    path = keypair(name)
    profile = tools.ssh_profile(dict(profile, key=str(path)))
    identity = fingerprint(path)
    if not identity or identity not in agent.identities(agent.env())[1]:
        raise ValueError("Unlock this key before deploying or assigning")
    if deploy:
        require_program("ssh-copy-id")
        env = tty_env()
        command = ["ssh-copy-id", "-i", str(public_path(path)), "-F", "/dev/null",
                   "-o", "StrictHostKeyChecking=ask", "-o", "ForwardAgent=no",
                   "-o", "ForwardX11=no", "-o", "ClearAllForwardings=yes",
                   "-o", "PermitLocalCommand=no", "-o", "ControlMaster=no",
                   "-o", "ControlPath=none", "-o", "ConnectTimeout=10",
                   "-p", str(profile["port"]), profile["user"] + "@" + profile["host"]]
        if subprocess.run(command, env=env, check=False).returncode:
            raise ValueError("Public key installation failed; profile unchanged")
    require_program("ssh")
    args = tools.ssh_args(profile, agent=agent)
    options = ["-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
               "-o", "PreferredAuthentications=publickey", "-o", "ConnectTimeout=10"]
    try:
        code = subprocess.run(args[:1] + options + args[1:] + ["true"],
                              stdin=subprocess.DEVNULL, timeout=20, check=False).returncode
    except (OSError, subprocess.TimeoutExpired) as exc:
        code = 1
        failure = exc
    else:
        failure = None
    if code:
        suffix = "; the public key may already be on the server" if deploy else ""
        raise ValueError("Key-only login verification failed; profile unchanged" + suffix) from failure
    return profile
