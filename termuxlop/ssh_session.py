# SPDX-License-Identifier: GPL-3.0-only
"""Optional isolated OpenSSH control connection, scoped to one menu."""
import subprocess
import tempfile
from pathlib import Path
from . import tools

class SSHSession:
    def __init__(self, profile):
        self.profile = profile
        self.directory = None
        self.socket = None

    def options(self):
        if self.socket is None:
            return []
        return ["-S", self.socket, "-o", "ControlMaster=no", "-o", "ForwardAgent=no"]

    def start(self):
        self.directory = tempfile.TemporaryDirectory(prefix="tx-")
        self.socket = str(Path(self.directory.name) / "s")
        args = tools.ssh_args(self.profile)
        extra = ["-M", "-N", "-f", "-S", self.socket,
                 "-o", "ControlPersist=300", "-o", "ConnectTimeout=10",
                 "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2",
                 "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes"]
        try:
            if tools.run(args[:1] + extra + args[1:]) == 0:
                return True
        except (ValueError, OSError):
            pass
        self.close()
        return False

    def close(self):
        if self.socket is not None:
            args = tools.ssh_args(self.profile)
            try:
                subprocess.run(args[:1] + ["-S", self.socket, "-O", "exit"] + args[1:],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=5, check=False)
            except (OSError, subprocess.TimeoutExpired):
                pass
            finally:
                self.socket = None
                if self.directory is not None:
                    self.directory.cleanup()
                    self.directory = None
