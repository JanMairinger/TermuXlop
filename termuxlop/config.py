# SPDX-License-Identifier: GPL-3.0-only
import json
import os
import tempfile
import stat
from pathlib import Path

DEFAULT = {"name": "User", "language": "en", "theme": "hi-tech"}
THEMES = {
    "ice-blue": ("0;191;255", "131;239;255"),
    "matrix": ("0;200;90", "150;255;170"),
    "minimal": ("235;235;235", "235;235;235"),
    "award-bios": ("90;220;255", "255;230;80"),
    "hi-tech": ("46;232;242", "183;150;255"),
}

def config_path():
    root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return root / "termuxlop" / "settings.json"

def validate(data):
    if not isinstance(data, dict):
        raise ValueError("Invalid configuration object")
    name = data.get("name")
    if not isinstance(name, str) or not name.strip() or len(name) > 40 or not name.isprintable():
        raise ValueError("Invalid display name")
    if data.get("language") not in ("en", "cs") or data.get("theme") not in THEMES:
        raise ValueError("Invalid language or theme")
    return {key: data[key] for key in DEFAULT}

def private_directory(path, create=False):
    if create:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if os.fstat(fd).st_uid != os.getuid():
            raise ValueError("Unexpected configuration directory owner")
        os.fchmod(fd, 0o700)
    finally:
        os.close(fd)

def private_read(path):
    private_directory(path.parent)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "r", encoding="utf-8") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
            raise ValueError("Configuration must be a regular, privately owned file")
        if info.st_size > 1048576:
            raise ValueError("Configuration exceeds 1 MiB")
        os.fchmod(handle.fileno(), 0o600)
        return json.load(handle)

def private_write(path, data):
    private_directory(path.parent, create=True)
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
            raise ValueError("Refusing to replace unsafe configuration file")
    except FileNotFoundError:
        pass
    fd, tmp = tempfile.mkstemp(prefix=".termuxlop-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            os.fchmod(handle.fileno(), 0o600)
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            if os.fstat(handle.fileno()).st_size > 1048576:
                raise ValueError("Configuration exceeds 1 MiB")
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def load(path=None):
    return validate(private_read(path or config_path()))

def save(data, path=None):
    private_write(path or config_path(), validate(data))
