# SPDX-License-Identifier: GPL-3.0-only
import json
import os
import tempfile
from pathlib import Path

DEFAULT = {"name": "User", "language": "en", "theme": "ice-blue"}
THEMES = {
    "ice-blue": ("0;191;255", "131;239;255"),
    "matrix": ("0;200;90", "150;255;170"),
    "minimal": ("235;235;235", "235;235;235"),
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

def load(path=None):
    path = path or config_path()
    with path.open(encoding="utf-8") as handle:
        return validate(json.load(handle))

def save(data, path=None):
    data = validate(data)
    path = path or config_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".settings-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
