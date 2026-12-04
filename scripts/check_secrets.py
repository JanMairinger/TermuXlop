# SPDX-License-Identifier: GPL-3.0-only
"""Heuristic repository check; never print matched secret values."""
import re
import subprocess
from pathlib import Path

PATTERNS = [
    re.compile(rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"),
    re.compile(rb"(?:gh[pousr]_|github_pat_|sk-proj-|xox[baprs]-)[A-Za-z0-9_-]{20,}"),
    re.compile(rb"AKIA[A-Z0-9]{16}"),
    re.compile(rb"(?i)(?:password|passwd|api[_-]?key|client[_-]?secret|access[_-]?token)\s*[:=]\s*['\"][^'\"\r\n]{12,}['\"]"),
]
PRIVATE = {"settings.json","servers.json","applications.json","ai.json","credentials.json","secrets.json",
           "id_rsa","id_ed25519","id_ecdsa","id_dsa","authorized_keys","known_hosts","known_hosts.old"}

def main():
    paths=subprocess.check_output(["git","ls-files","-z"]).split(b"\0")
    failed=False
    for name in filter(None,paths):
        path=Path(name.decode("utf-8"))
        if (path.name in PRIVATE or path.name==".env" or path.name.startswith(".env.")
                or path.suffix in (".pem",".key",".p12",".pfx",".env") or ".ssh" in path.parts):
            print("Private file prohibited:",path)
            failed=True
            continue
        if not path.exists():
            continue
        if path.is_symlink() or not path.is_file():
            print("Unexpected tracked file type:",path)
            failed=True
            continue
        if any(pattern.search(path.read_bytes()) for pattern in PATTERNS):
            print("Potential secret in:",path)
            failed=True
    if not failed:
        print("Heuristic secret check passed.")
    return int(failed)

if __name__=="__main__":
    raise SystemExit(main())
