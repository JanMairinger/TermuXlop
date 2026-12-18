# SPDX-License-Identifier: GPL-3.0-only
"""Isolated subprocess/PTY tests; no Docker host or credentials."""
import errno
import io
import os
import pty
import select
import signal
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from termuxlop import catalog, docker, docker_list


def command(code, *args):
    return [sys.executable, "-c", code, *map(str, args)]


def process_stopped(pid, timeout=1):
    """Wait for scheduling of SIGKILL even when PID 1 leaves a zombie."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            if Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] in ("Z", "X"):
                return True
        except FileNotFoundError:
            return True
        time.sleep(.01)
    return False


class DockerDeadlinesTests(unittest.TestCase):
    def setUp(self):
        self.buffer = io.BytesIO()
        out = patch.object(docker_list.sys, "stdout", SimpleNamespace(buffer=self.buffer))
        out.start()
        self.addCleanup(out.stop)

    def test_deadline_even_when_child_closes_stdout_and_stays_alive(self):
        begun = time.monotonic()
        with self.assertRaises(docker_list.CommandTimeout):
            docker_list.safe_run(command("import os,time; os.close(1); time.sleep(20)"), timeout=.25)
        self.assertLess(time.monotonic() - begun, 3)

    def test_kills_and_reaps_hung_ssh_with_hung_proxy_descendant(self):
        with tempfile.TemporaryDirectory() as work:
            pids = Path(work) / "pids"
            source = """import os, signal, sys, time
from pathlib import Path
signal.signal(signal.SIGTERM, signal.SIG_IGN)
child = os.fork()
if child:
    Path(sys.argv[1]).write_text(f'{os.getpid()} {child}')
time.sleep(30)
"""
            with self.assertRaises(docker_list.CommandTimeout):
                docker_list.capture(command(source, pids), timeout=.6)
            leader, child = map(int, pids.read_text().split())
            with self.assertRaises(ProcessLookupError):
                os.kill(leader, 0)
            self.assertTrue(process_stopped(child))

    def test_proxy_holding_stdout_after_failed_ssh_cannot_block_result(self):
        with tempfile.TemporaryDirectory() as work:
            pids = Path(work) / "pids"
            source = """import os, signal, sys, time
from pathlib import Path
signal.signal(signal.SIGTERM, signal.SIG_IGN)
child = os.fork()
if child:
    Path(sys.argv[1]).write_text(f'{os.getpid()} {child}')
    raise SystemExit(7)
time.sleep(30)
"""
            with self.assertRaises(docker_list.CommandTimeout):
                docker_list.safe_run(command(source, pids), timeout=.6)
            leader, child = map(int, pids.read_text().split())
            with self.assertRaises(ProcessLookupError):
                os.kill(leader, 0)
            self.assertTrue(process_stopped(child))

    def test_local_output_consumer_cannot_block_finite_deadline(self):
        read_fd, write_fd = os.pipe()
        try:
            with os.fdopen(write_fd, "wb", buffering=0) as blocked:
                with patch.object(docker_list.sys, "stdout", SimpleNamespace(buffer=blocked)):
                    with self.assertRaises(docker_list.CommandTimeout):
                        docker_list.safe_run(command("import os; os.write(1, b'X'*1000000)"), timeout=.4)
        finally:
            os.close(read_fd)

    def test_output_limits_streams_and_structured_results(self):
        source = "import os; os.write(1, b'X'*10000)"
        with patch.object(docker_list, "OUTPUT_LIMIT", 100):
            for run in (docker_list.safe_run, docker_list.capture):
                with self.subTest(run=run), self.assertRaises(docker_list.CommandOutputLimit):
                    run(command(source), timeout=1)
        self.assertLessEqual(len(self.buffer.getvalue()), 100)

    def test_cancellation_distinguished_from_remote_failure(self):
        for line in ("raise SystemExit(130)", "import os,signal; signal.signal(signal.SIGINT, signal.SIG_DFL); os.kill(os.getpid(),signal.SIGINT)"):
            with self.subTest(line=line), self.assertRaises(docker_list.CommandCancelled):
                docker_list.safe_run(command(line), timeout=1)
        self.assertEqual(docker_list.safe_run(command("raise SystemExit(5)"), timeout=1), 5)
        with self.assertRaisesRegex(ValueError, "exit code: 5"):
            docker_list.capture(command("raise SystemExit(5)"), timeout=1)

    def test_parent_interrupt_cleans_up(self):
        with patch.object(docker_list._Reader, "read1", side_effect=KeyboardInterrupt), \
             patch.object(docker_list, "_stop", wraps=docker_list._stop) as stop:
            with self.assertRaises(docker_list.CommandCancelled):
                docker_list.safe_run(command("import time; time.sleep(30)"), timeout=1)
        stop.assert_called_once()
        self.assertIn(stop.call_args.args[0].returncode, (-signal.SIGTERM, -signal.SIGKILL))

    def test_only_live_is_unbounded_and_retains_follow(self):
        profile = dict(name="Lab", user="test", host="example.org", port=22, key="")
        for action, timeout in (("live", None), ("logs", docker_list.READ_TIMEOUT),
                                ("restart", docker_list.MUTATION_TIMEOUT)):
            with self.subTest(action=action), patch.object(docker_list, "safe_run", return_value=0) as run:
                docker.execute(profile, action, "a"*64, confirmed=True)
                self.assertEqual(run.call_args.kwargs["timeout"], timeout)
                self.assertEqual("--follow" in run.call_args.args[0][-1], action == "live")
        with patch.object(docker_list, "OUTPUT_LIMIT", 1):
            self.assertEqual(docker_list.safe_run(command("import time; time.sleep(.15); print('more')"),
                                                  timeout=None), 0)
            self.assertEqual(self.buffer.getvalue(), b"more\n")


class DockerMutationDeadlineTests(unittest.TestCase):
    profile = dict(name="Lab", user="test", host="example.org", port=22, key="")

    def test_confirmed_menu_timeout_warns_and_never_retries(self):
        row = dict(id="a"*64, name="demo")
        with patch.object(docker.tools, "read_profiles", return_value=[self.profile]), \
             patch.object(docker.bios, "choose", return_value=(False, None)), \
             patch.object(docker.bios, "containers", return_value=(True, row)), \
             patch.object(docker.menus, "pause"), \
             patch.object(docker_list, "capture", return_value=[row]), \
             patch.object(docker_list, "safe_run", side_effect=docker_list.CommandTimeout) as run, \
             patch("builtins.input", side_effect=["1", "n", "n", "6", "ANO", "0"]), \
             patch("builtins.print") as output:
            docker.menu("cs", "hi-tech")
        run.assert_called_once()
        self.assertIn("docker restart", run.call_args.args[0][-1])
        self.assertEqual(run.call_args.kwargs["timeout"], docker_list.MUTATION_TIMEOUT)
        output.assert_any_call(docker.t("cs", "docker.remote_outcome_unknown"))

    def test_list_timeout_before_confirmation_does_not_claim_mutation(self):
        with patch.object(docker.tools, "read_profiles", return_value=[self.profile]), \
             patch.object(docker.bios, "choose", return_value=(False, None)), \
             patch.object(docker.menus, "pause"), \
             patch.object(docker_list, "capture", side_effect=docker_list.CommandTimeout), \
             patch.object(docker_list, "safe_run") as run, \
             patch("builtins.input", side_effect=["1", "n", "n", "6", "0"]), \
             patch("builtins.print") as output:
            docker.menu("cs", "hi-tech")
        run.assert_not_called()
        self.assertNotIn((docker.t("cs", "docker.remote_outcome_unknown"),),
                         [item.args for item in output.call_args_list])

    def test_catalog_timeout_never_retries_or_claims_success(self):
        with patch.object(catalog.bios, "choose", return_value=(True, "1")), \
             patch.object(catalog.menus, "field", side_effect=["demo", "8080"]), \
             patch("builtins.input", side_effect=["n", "YES"]), \
             patch("builtins.print") as output, \
             patch.object(docker_list, "safe_run", side_effect=docker_list.CommandTimeout) as run, \
             patch.object(docker_list, "capture") as capture:
            self.assertTrue(catalog.menu(self.profile, "en", "hi-tech", False, None))
        run.assert_called_once()
        self.assertEqual(run.call_args.kwargs["timeout"], docker_list.DEPLOY_TIMEOUT)
        capture.assert_not_called()
        output.assert_any_call(docker.t("en", "docker.remote_outcome_unknown"))


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux/Termux terminal process groups")
class DockerTerminalTests(unittest.TestCase):
    def test_terminal_authentication_and_mode_restore_on_timeout(self):
        self.check_terminal(cancel=False)

    def test_terminal_ctrl_c_cancels_foreground_child_and_restores_mode(self):
        self.check_terminal(cancel=True)

    def check_terminal(self, cancel):
        # Fake ssh/sudo asks through the controlling terminal and switches it
        # to no-echo. A timed-out process cannot restore its own terminal mode.
        fake_ssh = """import os,termios,time
tty = os.open('/dev/tty', os.O_RDWR)
mode = termios.tcgetattr(tty)
mode[3] &= ~termios.ECHO
termios.tcsetattr(tty, termios.TCSANOW, mode)
print('[sudo] password:', end=' ', flush=True)
if os.read(tty, 64).strip() != b'fake-password':
    raise SystemExit(7)
print('AUTH_OK', flush=True)
time.sleep(30)
"""
        program = """import os,sys,termios
from termuxlop import docker_list
before = termios.tcgetattr(0)
try:
    docker_list.safe_run([sys.executable, '-c', sys.argv[1]], timeout=1.5)
except (docker_list.CommandTimeout, docker_list.CommandCancelled) as exc:
    if (sys.argv[2] == '1') != isinstance(exc, docker_list.CommandCancelled):
        raise SystemExit(8)
    if before == termios.tcgetattr(0) and os.tcgetpgrp(0) == os.getpgrp():
        print('TERMINAL_RESTORED', flush=True)
        raise SystemExit(0)
raise SystemExit(9)
"""
        pid, master = pty.fork()
        if pid == 0:
            try:
                os.execv(sys.executable, command(program, fake_ssh, int(cancel)))
            except BaseException:
                os._exit(99)
        chunks = bytearray()
        sent = False
        cancelled = False
        reaped = False
        try:
            end = time.monotonic() + 6
            while time.monotonic() < end and select.select([master], [], [], max(0, end-time.monotonic()))[0]:
                try:
                    block = os.read(master, 4096)
                except OSError as exc:
                    if exc.errno == errno.EIO:
                        break
                    raise
                if not block:
                    break
                chunks.extend(block)
                if not sent and b"[sudo] password:" in chunks:
                    os.write(master, b"fake-password\n")
                    sent = True
                if cancel and not cancelled and b"AUTH_OK" in chunks:
                    os.write(master, b"\x03")
                    cancelled = True
            end = time.monotonic() + 1
            while time.monotonic() < end:
                result, status = os.waitpid(pid, os.WNOHANG)
                if result == pid:
                    reaped = True
                    break
                time.sleep(.01)
            self.assertTrue(reaped, bytes(chunks))
            self.assertEqual(status, 0, bytes(chunks))
            self.assertIn(b"AUTH_OK", chunks)
            self.assertIn(b"TERMINAL_RESTORED", chunks)
            self.assertNotIn(b"fake-password", chunks)
        finally:
            os.close(master)
            if not reaped:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                os.waitpid(pid, 0)
