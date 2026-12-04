# SPDX-License-Identifier: GPL-3.0-only
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from termuxlop import tools

class ToolTests(unittest.TestCase):
    def profile(self):
        return dict(name="Example", host="example.org", user="alice", port=22, key="")

    def test_ssh_arguments(self):
        args = tools.ssh_args(self.profile())
        self.assertEqual(args[0], "ssh")
        self.assertEqual(args[-6:], ["-p", "22", "-l", "alice", "--", "example.org"])
        self.assertIn("StrictHostKeyChecking=ask", args)
        self.assertIn("ForwardAgent=no", args)

    def test_ssh_reject_option_injection(self):
        for value in ("-oProxyCommand=bad", "foo bar", "foo;bar", "a..b"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                tools.ssh_profile(dict(self.profile(), host=value))

    def test_ipv6(self):
        self.assertEqual(tools.host("2001:db8::1"), "2001:db8::1")

    def test_ports(self):
        for value in (0, 65536, True, "-1", "abc", 1.2):
            with self.subTest(value=value), self.assertRaises(ValueError):
                tools.port(value)
        self.assertEqual(tools.port("2222"), 2222)

    def test_private_store(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "servers.json"
            self.assertEqual(tools.read_profiles("servers", path), [])
            tools.write_profiles("servers", [self.profile()], path)
            self.assertEqual(tools.read_profiles("servers", path), [self.profile()])
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_app_validation(self):
        self.assertEqual(tools.app_profile({"name":"Test","command":"echo 'hello world'"})["name"], "Test")
        for value in ("", "'bad", "-x", "echo \n bad"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                tools.app_profile({"name":"Test","command":value})

    def test_run_no_shell(self):
        with patch("shutil.which", return_value="/bin/echo"), patch("subprocess.run") as call:
            call.return_value.returncode = 0
            self.assertEqual(tools.run(["echo", ";"], 4), 0)
            call.assert_called_once_with(["echo", ";"], timeout=4, check=False)

if __name__ == "__main__":
    unittest.main()
