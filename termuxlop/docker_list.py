# SPDX-License-Identifier: GPL-3.0-only
"""Capture structured Docker rows while forwarding interactive SSH/sudo prompts."""
import codecs
import json
import os
import re
import selectors
import signal
import subprocess
import sys
import termios
import time
from contextlib import contextmanager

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

# Includes connection and authentication, not just remote execution. The
# catalog needs a longer cap because it can pull an image before starting it.
READ_TIMEOUT = 60
MUTATION_TIMEOUT = 120
DEPLOY_TIMEOUT = 300
OUTPUT_LIMIT = 8 * 1024 * 1024
TERM_GRACE = 0.25
KILL_GRACE = 1.0


class CommandStopped(Exception):
    """Finite command stopped before a trustworthy remote outcome."""


class CommandTimeout(CommandStopped):
    pass


class CommandCancelled(CommandStopped):
    pass


class CommandOutputLimit(CommandStopped):
    pass


def _remaining(deadline):
    if deadline is None:
        return None
    left = deadline - time.monotonic()
    if left <= 0:
        raise CommandTimeout
    return left


@contextmanager
def _io_deadline(deadline):
    if deadline is None:
        yield
        return
    # Finite Docker I/O runs on the main CLI thread. Guard not only pipe reads
    # but also blocking writes to a stopped terminal or a full redirected pipe.
    def expired(_signum, _frame):
        raise CommandTimeout

    handler = signal.signal(signal.SIGALRM, expired)
    started = time.monotonic()
    previous = None
    try:
        previous = signal.setitimer(signal.ITIMER_REAL, _remaining(deadline))
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, handler)
        if previous is not None and previous[0]:
            signal.setitimer(signal.ITIMER_REAL, max(.000001, previous[0] - (time.monotonic() - started)),
                             previous[1])


class _Reader:
    """Deadline covers both waiting for stdout and waiting after stdout closes."""
    def __init__(self, fd, selector, deadline, limit):
        self.fd = fd
        self.selector = selector
        self.deadline = deadline
        self.limit = limit

    def read1(self, size):
        if not self.selector.select(_remaining(self.deadline)):
            raise CommandTimeout
        data = os.read(self.fd, size)
        if self.limit is not None:
            self.limit -= len(data)
            if self.limit < 0:
                raise CommandOutputLimit
        return data


def _signal_group(pid, signum):
    try:
        os.killpg(pid, signum)
    except ProcessLookupError:
        pass


def _stop(proc):
    # Don't reap the group leader before signaling the group: ProxyJump may
    # retain the pipe or outlive ssh itself. Keep its process ID reserved.
    _signal_group(proc.pid, signal.SIGTERM)
    try:
        time.sleep(TERM_GRACE)
    finally:
        _signal_group(proc.pid, signal.SIGKILL)
        try:
            proc.wait(timeout=KILL_GRACE)
        except subprocess.TimeoutExpired as exc:
            raise OSError("Local SSH process did not exit after SIGKILL") from exc


@contextmanager
def _terminal():
    fd = None
    state = None
    owner = os.getpgrp()
    try:
        fd = os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY)
        if os.tcgetpgrp(fd) == owner:
            state = termios.tcgetattr(fd)
    except (OSError, termios.error):
        pass
    if state is None:
        if fd is not None:
            os.close(fd)
        yield None
        return
    # A child in a new foreground process group can still read /dev/tty for
    # OpenSSH auth. Ignore SIGTTOU in the parent only during job-control calls.
    try:
        yield fd
    finally:
        handler = signal.signal(signal.SIGTTOU, signal.SIG_IGN)
        try:
            os.tcsetpgrp(fd, owner)
            termios.tcsetattr(fd, termios.TCSANOW, state)
        finally:
            signal.signal(signal.SIGTTOU, handler)
            os.close(fd)


def _foreground(fd, pid):
    handler = signal.signal(signal.SIGTTOU, signal.SIG_IGN)
    try:
        os.tcsetpgrp(fd, pid)
    finally:
        signal.signal(signal.SIGTTOU, handler)
    # ssh may have tried to read from the TTY before the handoff.
    _signal_group(pid, signal.SIGCONT)


def _run(args, timeout, parser=None):
    deadline = None if timeout is None else time.monotonic() + timeout
    with _terminal() as tty:
        # Python 3.10 has no Popen(process_group=...), so use only setpgrp in
        # the child for the single-threaded CLI. Without TTY, setsid suffices.
        # Leave stdin/stderr attached for passwords, host keys and sudo.
        proc = subprocess.Popen(args, stdout=subprocess.PIPE,
                                preexec_fn=os.setpgrp if tty is not None else None,
                                start_new_session=tty is None)
        try:
            if tty is not None:
                _foreground(tty, proc.pid)
            with _io_deadline(deadline):
                output = SafeOutput(sys.stdout.buffer)
                fd = proc.stdout.fileno()
                with selectors.DefaultSelector() as selector:
                    selector.register(fd, selectors.EVENT_READ)
                    reader = _Reader(fd, selector, deadline, OUTPUT_LIMIT if timeout is not None else None)
                    if parser is None:
                        while chunk := reader.read1(4096):
                            output.write(chunk)
                            output.flush()
                        rows = None
                    else:
                        rows = consume(reader, output, parser)
                output.finish()
            code = proc.wait(timeout=_remaining(deadline))
        except subprocess.TimeoutExpired:
            _stop(proc)
            raise CommandTimeout from None
        except KeyboardInterrupt:
            _stop(proc)
            raise CommandCancelled from None
        except BaseException:
            _stop(proc)
            raise
        finally:
            proc.stdout.close()
    if code in (-signal.SIGINT, 128 + signal.SIGINT):
        raise CommandCancelled
    return code, rows


def safe_run(args, *, timeout=READ_TIMEOUT):
    return _run(args, timeout)[0]


def capture(args, parser=parse_row, *, timeout=READ_TIMEOUT):
    code, rows = _run(args, timeout, parser)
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
