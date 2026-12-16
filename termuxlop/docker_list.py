# SPDX-License-Identifier: GPL-3.0-only
"""Capture structured Docker rows while forwarding interactive SSH/sudo prompts."""
import codecs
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
                status=clean(obj.get("Status", "")), image=clean(obj.get("Image", "")),
                ports=clean(obj.get("Ports", "")), networks=clean(obj.get("Networks", "")),
                created=clean(obj.get("CreatedAt", "")), mounts=clean(obj.get("Mounts", "")))

def consume(stream, output, parser=parse_row):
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
                        if len(rows) >= 10000:
                            raise ValueError("Too many result rows")
                        rows.append(parser(bytes(pending).rstrip(b"\r")))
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
    if parser is parse_row and len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate Docker container IDs")
    return rows

class SafeOutput:
    """Strip terminal control characters from remote output, keep UTF-8."""
    def __init__(self, output):
        self.output = output
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.state = ""

    def write(self, data):
        # Consume complete escape sequences even across split SSH reads.
        visible = []
        for ch in self.decoder.decode(data):
            if ch in "\r\n":
                self.state = ""
            elif ch == "\x1b":
                self.state = "esc"
                continue
            elif ch == "\x9b" or (self.state=="esc" and ch=="["):
                self.state = "csi"
                continue
            elif ch == "\x9d" or (self.state=="esc" and ch=="]"):
                self.state = "osc"
                continue
            elif self.state=="osc":
                if ch in "\x07\x9c":
                    self.state = ""
                continue
            elif self.state=="csi":
                if "@" <= ch <= "~":
                    self.state = ""
                continue
            elif self.state=="esc":
                self.state = ""
                continue
            if ch.isprintable() or ch in "\n\t":
                visible.append(ch)
        self.output.write("".join(visible).encode("utf-8"))

    def flush(self):
        self.output.flush()

    def finish(self):
        text = self.decoder.decode(b"", final=True)
        self.output.write("".join(c for c in text if c.isprintable()).encode("utf-8"))
        self.flush()

def safe_run(args):
    out = SafeOutput(sys.stdout.buffer)
    with subprocess.Popen(args, stdout=subprocess.PIPE) as proc:
        try:
            while True:
                chunk = proc.stdout.read1(4096)
                if not chunk:
                    break
                out.write(chunk)
                out.flush()
            out.finish()
            return proc.wait()
        except BaseException:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            raise

def capture(args, parser=parse_row):
    # stdin and stderr stay attached to the terminal for SSH authentication.
    # Remote PTY output is read from stdout, with prompts forwarded immediately.
    with subprocess.Popen(args, stdout=subprocess.PIPE) as proc:
        try:
            output = SafeOutput(sys.stdout.buffer)
            rows = consume(proc.stdout, output, parser)
            output.finish()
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
    from .docker_ui import table
    import shutil
    print(table(rows, lang, width=max(4, shutil.get_terminal_size((66, 24)).columns-1),
                size=max(1, len(rows))))

def select(rows, value):
    if not value:
        return None
    if not value.isascii() or not value.isdigit() or not 1 <= int(value) <= len(rows):
        raise ValueError("Invalid container number")
    return rows[int(value)-1]
