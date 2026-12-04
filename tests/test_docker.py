# SPDX-License-Identifier: GPL-3.0-only
import shlex
import unittest
from unittest.mock import patch
from termuxlop import docker

PROFILE = dict(name="Test", host="example.org", user="alice", port=2222, key="")

class DockerTests(unittest.TestCase):
    def test_existing_ssh_profile(self):
        args = docker.command_args(PROFILE, "ps")
        self.assertEqual(args[0], "ssh")
        self.assertIn("2222", args)
        self.assertEqual(args[-2], "example.org")
        self.assertEqual(shlex.split(args[-1])[:3], ["docker", "ps", "-a"])

    def test_sudo_and_logs(self):
        args = docker.command_args(PROFILE, "logs", "web-1", sudo=True)
        self.assertEqual(shlex.split(args[-1]), ["sudo", "--", "docker", "logs", "--tail", "100", "web-1"])

    def test_invalid_container(self):
        for value in ("--help", "x;whoami", "x $(id)", "", "x\n"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                docker.command_args(PROFILE, "start", value)

    def test_no_arbitrary_actions(self):
        for action in ("rm", "prune", "exec", "run"):
            with self.subTest(action=action), self.assertRaises(ValueError):
                docker.command_args(PROFILE, action)

    def test_mutations_require_confirmation(self):
        with patch("termuxlop.docker.docker_list.safe_run") as run:
            for action in docker.MUTATIONS:
                with self.assertRaises(ValueError):
                    docker.execute(PROFILE, action, "web")
            run.assert_not_called()

    def test_confirmed_restart(self):
        with patch("termuxlop.docker.docker_list.safe_run", return_value=0) as run:
            self.assertEqual(docker.execute(PROFILE, "restart", "a"*64, confirmed=True), 0)
            self.assertEqual(shlex.split(run.call_args.args[0][-1]), ["docker", "restart", "a"*64])

    def test_read_only(self):
        with patch("termuxlop.docker.docker_list.safe_run", return_value=0) as run:
            for action in docker.READ_ACTIONS:
                self.assertEqual(docker.execute(PROFILE, action), 0)
            self.assertEqual(run.call_count, len(docker.READ_ACTIONS))

    def test_confirmation_token(self):
        with patch("builtins.input", return_value=""):
            self.assertFalse(docker.confirm("cs", PROFILE, "stop", "web"))
        with patch("builtins.input", return_value="ANO"):
            self.assertTrue(docker.confirm("cs", PROFILE, "stop", "web"))

if __name__ == "__main__":
    unittest.main()
