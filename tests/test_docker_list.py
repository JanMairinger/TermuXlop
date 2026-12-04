# SPDX-License-Identifier: GPL-3.0-only
import io
import json
import unittest
from unittest.mock import patch
from termuxlop import docker, docker_list
from termuxlop.ssh_session import SSHSession

PROFILE = dict(name="Test", host="example.org", user="alice", port=22, key="")
ROW = {"ID": "a"*64, "Names": "web", "State": "running", "Status": "Up 3 hours", "Image": "nginx"}

def encoded(row=ROW):
    return b"TXLP:" + json.dumps(row).encode() + b"\r\n"

class DockerListTests(unittest.TestCase):
    def test_prompts_and_rows(self):
        output = io.BytesIO()
        rows = docker_list.consume(io.BytesIO(b"[sudo] password: \r\n"+encoded()+b"Connection closed.\r\n"), output)
        self.assertEqual(rows[0]["id"], ROW["ID"])
        self.assertEqual(rows[0]["state"], "running")
        self.assertIn(b"password:", output.getvalue())
        self.assertNotIn(b"TXLP:", output.getvalue())

    def test_invalid_full_id(self):
        with self.assertRaises(ValueError):
            docker_list.consume(io.BytesIO(encoded(dict(ROW, ID="bad"))), io.BytesIO())

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            docker_list.consume(io.BytesIO(encoded()[:-1]), io.BytesIO())

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            docker_list.consume(io.BytesIO(encoded()+encoded()), io.BytesIO())

    def test_selection(self):
        row = docker_list.parse_row(json.dumps(ROW))
        self.assertEqual(docker_list.select([row], "01"), row)
        self.assertIsNone(docker_list.select([row], ""))
        for v in ("0", "2", "-1", "foo"):
            with self.assertRaises(ValueError):
                docker_list.select([row], v)

    def test_clean_terminal_text(self):
        self.assertEqual(docker_list.clean("web\x1b\n"), "web??")

    def test_structured_command(self):
        args = docker.command_args(PROFILE, "structured_ps", sudo=True)
        self.assertIn("--no-trunc", args[-1])
        self.assertIn("TXLP:", args[-1])

    def test_control_session(self):
        session = SSHSession(PROFILE)
        with patch("termuxlop.ssh_session.tools.run", return_value=0) as start, \
             patch("termuxlop.ssh_session.subprocess.run") as stop:
            try:
                self.assertTrue(session.start())
                self.assertIn("ControlPersist=300", start.call_args.args[0])
                args = docker.command_args(PROFILE, "ps", session=session)
                self.assertIn(session.socket, args)
            finally:
                session.close()
            self.assertIn("exit", stop.call_args.args[0])
            self.assertIsNone(session.socket)

    def test_failed_connection_fallback(self):
        session = SSHSession(PROFILE)
        with patch("termuxlop.ssh_session.tools.run", return_value=255), \
             patch("termuxlop.ssh_session.subprocess.run"):
            self.assertFalse(session.start())
            self.assertEqual(session.options(), [])
