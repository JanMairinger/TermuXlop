# SPDX-License-Identifier: GPL-3.0-only
"""Local encrypted SSH keys and an isolated, time-limited OpenSSH agent."""
import atexit
import base64
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time

from .config import private_directory

LIFETIME = 8 * 60 * 60
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}\Z")


def key_root():
    return Path.home() / ".ssh" / "termuxlop"


def prepare_root():
    root = key_root()
    private_directory(root.parent, create=True)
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
    prepare_root()
    path = key_path(name)
    if not encrypted(path):
        raise ValueError("Managed key must be encrypted")
    check_file(public_path(path))
    return path


def names():
    root = prepare_root()
    return sorted(p.name for p in root.iterdir()
                  if _NAME.fullmatch(p.name) and not p.is_dir()
                  and public_path(p).is_file())


class LocalAgent:
    """Never reuses, modifies or kills the user's external agent."""
    def __init__(self):
        self.process = None
        self.directory = None
        self.socket = None

    def active_socket(self):
        if self.process is not None and self.process.poll() is None and self.socket:
            try:
                info = self.socket.lstat()
                if stat.S_ISSOCK(info.st_mode) and info.st_uid == os.getuid():
                    return str(self.socket)
            except OSError:
                pass
        return None

    def start(self):
        if self.active_socket():
            return
        self.stop()
        require_program("ssh-agent")
        root = prepare_root()
        self.directory = tempfile.TemporaryDirectory(prefix="a-", dir=root)
        self.socket = Path(self.directory.name) / "s"
        try:
            # OpenSSH's IdentityAgent accepts a pathname as a config argument.
            if not re.fullmatch(r"[A-Za-z0-9_./-]+", str(self.socket)) or len(os.fsencode(self.socket)) > 100:
                raise ValueError("Unsupported local SSH agent socket path")
            self.process = subprocess.Popen(
                ["ssh-agent", "-D", "-a", str(self.socket), "-t", str(LIFETIME)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL)
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                if self.active_socket():
                    return
                if self.process.poll() is not None:
                    break
                time.sleep(0.05)
            raise ValueError("Unable to start private SSH agent")
        except BaseException:
            self.stop()
            raise

    def env(self):
        socket = self.active_socket()
        if not socket:
            raise ValueError("Unlock the managed key first")
        env = dict(os.environ, SSH_AUTH_SOCK=socket, SSH_ASKPASS_REQUIRE="never")
        env.pop("SSH_AGENT_PID", None)
        return env

    def unlock(self, name):
        path = keypair(name)
        tty_env()
        require_program("ssh-add")
        self.start()
        result = subprocess.run(["ssh-add", "-t", str(LIFETIME), str(path)],
                                env=self.env(), check=False)
        if result.returncode:
            raise ValueError("Key was not unlocked")
        return path

    def has_key(self, path):
        if not self.active_socket():
            return False
        require_program("ssh-add")
        return subprocess.run(["ssh-add", "-T", str(public_path(path))],
                              env=self.env(), stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=5, check=False).returncode == 0

    def status(self):
        if not self.active_socket():
            print("Agent: locked")
            return
        subprocess.run(["ssh-add", "-l"], env=self.env(), check=False, timeout=5)

    def stop(self):
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=2)
        self.process = None
        self.socket = None
        if self.directory is not None:
            self.directory.cleanup()
            self.directory = None


AGENT = LocalAgent()
atexit.register(AGENT.stop)


def managed_options(path):
    # Existing user-defined key paths and agents remain unchanged.
    path = Path(path).expanduser().absolute()
    if path.parent != key_root() or not _NAME.fullmatch(path.name):
        return []
    return ["-F", "/dev/null", "-o", "IdentitiesOnly=yes",
            "-o", "AddKeysToAgent=no", "-o",
            "IdentityAgent=" + (AGENT.active_socket() or "none")]


def provision(profile, name, deploy=False):
    """Called only after explicit user confirmation. Return verified profile."""
    from . import tools
    path = keypair(name)
    profile = tools.ssh_profile(dict(profile, key=str(path)))
    if not AGENT.has_key(path):
        raise ValueError("Unlock this key before deploying or assigning")
    if deploy:
        require_program("ssh-copy-id")
        env = AGENT.env()
        tty_env()
        # ssh-copy-id installs only the selected public key using OpenSSH.
        command = ["ssh-copy-id", "-i", str(public_path(path)), "-F", "/dev/null",
                   "-o", "StrictHostKeyChecking=ask", "-o", "ForwardAgent=no",
                   "-o", "ForwardX11=no", "-o", "ClearAllForwardings=yes",
                   "-o", "PermitLocalCommand=no", "-o", "ControlMaster=no",
                   "-o", "ControlPath=none", "-o", "ConnectTimeout=10",
                   "-p", str(profile["port"]), profile["user"] + "@" + profile["host"]]
        if subprocess.run(command, env=env, check=False).returncode:
            raise ValueError("Public key installation failed; profile unchanged")
    require_program("ssh")
    args = tools.ssh_args(profile)
    options = ["-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
               "-o", "PreferredAuthentications=publickey", "-o", "ConnectTimeout=10"]
    code = subprocess.run(args[:1] + options + args[1:] + ["true"],
                          stdin=subprocess.DEVNULL, timeout=20, check=False).returncode
    if code:
        raise ValueError("Key-only login verification failed; profile unchanged")
    return profile


def menu(lang, theme):
    from . import menus, tools
    tr = menus.tr
    while True:
        menus.heading("SECURE ACCESS", theme)
        for number, en, cs in (
                ("1", "Generate encrypted key", "Vytvořit šifrovaný klíč"),
                ("2", "Unlock key (up to 8 hours)", "Odemknout klíč (až 8 hodin)"),
                ("3", "Install public key on server", "Nainstalovat veřejný klíč na server"),
                ("4", "Assign already installed key", "Přiřadit již nainstalovaný klíč"),
                ("5", "List keys / agent status", "Seznam klíčů / stav agenta"),
                ("6", "Lock all managed keys", "Uzamknout všechny spravované klíče"),
                ("0", "Back", "Zpět")):
            menus.option(number, tr(lang, en, cs), theme)
        menus.finish(theme)
        choice = input("> ").strip()
        if choice in ("0", ""):
            return
        try:
            if choice == "1":
                name = input(tr(lang, "New key name: ", "Název nového klíče: ")).strip()
                if not name:
                    continue
                print(tr(lang, "Choose a strong, non-empty passphrase.",
                         "Zvol silnou neprázdnou přístupovou frázi."))
                generate(name)
                print(tr(lang, "Encrypted key saved locally.", "Šifrovaný klíč uložen lokálně."))
            elif choice in ("2", "3", "4"):
                selected = names()
                if not selected:
                    print(tr(lang, "No managed keys.", "Žádné spravované klíče."))
                    menus.pause(lang)
                    continue
                index = menus.index_for([{"name": n} for n in selected], lang)
                if index is None:
                    continue
                name = selected[index]
                if choice == "2":
                    AGENT.unlock(name)
                    print(tr(lang, "Unlocked for up to 8 hours or until exit/lock.",
                             "Odemčeno až na 8 hodin nebo do ukončení/uzamčení."))
                else:
                    entries = tools.read_profiles("servers")
                    i = menus.index_for(entries, lang)
                    if i is None:
                        continue
                    profile = entries[i]
                    print(f"{profile['user']}@{profile['host']}:{profile['port']} | {name}")
                    print(tr(lang, "Only the public key is installed. Verify the server fingerprint.",
                             "Instaluje se pouze veřejný klíč. Ověř otisk serveru.") if choice == "3"
                          else tr(lang, "Verify key-only login and update profile.",
                                  "Ověřit přihlášení klíčem a upravit profil."))
                    if input(tr(lang, "Type YES to continue: ", "Pro pokračování napiš ANO: ")).strip() != tr(lang, "YES", "ANO"):
                        continue
                    updated = provision(profile, name, deploy=choice == "3")
                    # Do not silently overwrite changes made by another session.
                    if tools.read_profiles("servers") != entries:
                        raise ValueError("Profiles changed; retry assignment")
                    entries[i] = updated
                    tools.write_profiles("servers", entries)
                    print(tr(lang, "Key-only login verified; profile saved.",
                             "Přihlášení klíčem ověřeno; profil uložen."))
            elif choice == "5":
                for name in names():
                    path = keypair(name)
                    print(name + (" [unlocked]" if AGENT.has_key(path) else " [locked]"))
                AGENT.status()
            elif choice == "6":
                AGENT.stop()
                print(tr(lang, "Managed agent stopped; existing SSH sessions are not closed.",
                         "Spravovaný agent zastaven; existující SSH spojení zůstávají otevřená."))
            else:
                continue
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            print(tr(lang, "Error: ", "Chyba: ") + str(exc))
        menus.pause(lang)
