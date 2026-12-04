# SPDX-License-Identifier: GPL-3.0-only
"""Capture structured Docker rows while forwarding interactive SSH/sudo prompts."""
import json
import re
import subprocess
import sys
from .banner import color

MARKER = b"TXLP:"
FORMAT = "TXLP:{{json .}}"

def clean(value):
    return "".join(c if c.isprintable() else "?" for c in str(value))

def parse_row(raw):
    obj = json.loads(raw)
    if not isinstance(obj, dict):
        raise ValueError("Invalid Docker row")
    ident = obj.get("ID", "")
    if not isinstance(ident, str) or not re.fullmatch(r"[a-f0-9]{64}", ident):
        raise ValueError("Docker returned an invalid full container ID")
    return dict(id=ident, name=clean(obj.get("Names", "")),
                state=clean(obj.get("State", "")).lower(),
                status=clean(obj.get("Status", "")), image=clean(obj.get("Image", "")))

def consume(stream, output):
    """Recognize marked rows at line starts; relay all other bytes immediately."""
    rows = []
    pending = bytearray()
    mode = "prefix"
    error = None
    while True:
        chunk = stream.read1(4096) if hasattr(stream, "read1") else stream.read(4096)
        if not chunk:
            break
        for b in chunk:
            if mode == "plain":
                output.write(bytes((b,)))
                if b == 10:
                    mode = "prefix"
            elif mode == "prefix":
                pending.append(b)
                if bytes(pending) == MARKER:
                    pending.clear()
                    mode = "row"
                elif not MARKER.startswith(pending):
                    output.write(pending)
                    pending.clear()
                    mode = "prefix" if b == 10 else "plain"
            elif mode == "row":
                if b == 10:
                    try:
                        rows.append(parse_row(bytes(pending).rstrip(b"\r")))
                    except (ValueError, TypeError) as exc:
                        error = exc
                    pending.clear()
                    mode = "prefix"
                elif len(pending) < 131072:
                    pending.append(b)
                else:
                    error = ValueError("Docker row too long")
                    pending.clear()
                    mode = "discard"
            elif mode == "discard" and b == 10:
                mode = "prefix"
        output.flush()
    if mode == "prefix" and pending:
        output.write(pending)
    elif mode in ("row", "discard"):
        error = ValueError("Incomplete Docker output")
    output.flush()
    if error is not None:
        raise ValueError("Could not parse Docker container list") from error
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate Docker container IDs")
    return rows

def capture(args):
    # stdin and stderr stay attached to the terminal for SSH authentication.
    # Remote PTY output is read from stdout, with prompts forwarded immediately.
    with subprocess.Popen(args, stdout=subprocess.PIPE) as proc:
        try:
            rows = consume(proc.stdout, sys.stdout.buffer)
            code = proc.wait()
        except BaseException:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            raise
    if code != 0:
        raise ValueError(f"SSH/Docker exit code: {code}")
    return rows

def display(rows, lang):
    running = sum(row["state"] == "running" for row in rows)
    other = len(rows) - running
    if lang == "cs":
        print(f"\nCelkem: {len(rows)} | Běží: {running} | Ostatní: {other}")
    else:
        print(f"\nTotal: {len(rows)} | Running: {running} | Other: {other}")
    for i, row in enumerate(rows, 1):
        rgb = {"running": "55;220;115", "exited": "150;150;150",
               "dead": "255;75;75", "paused": "255;185;50",
               "restarting": "255;185;50"}.get(row["state"], "150;150;150")
        print(f"{i:02} {color('●', rgb)} {row['name']}")
        print(f"     {row['status']}")
    if not rows:
        print("Žádné kontejnery" if lang == "cs" else "No containers")

def select(rows, value):
    if not value:
        return None
    if not value.isascii() or not value.isdigit() or not 1 <= int(value) <= len(rows):
        raise ValueError("Invalid container number")
    return rows[int(value)-1]
