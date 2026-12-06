# SPDX-License-Identifier: GPL-3.0-only
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from termuxlop import key_agent

class AgentTests(unittest.TestCase):
    def test_fingerprints_not_comments(self):
        self.assertEqual(key_agent.fingerprints("256 SHA256:abc comment SHA256:evil (ED25519)\nnot valid"),{"SHA256:abc"})

    def test_external_untouched(self):
        agent=key_agent.Agent()
        with patch.object(agent,"identities",return_value=(True,{"SHA256:abc"})), \
             patch("termuxlop.key_agent.subprocess.Popen") as popen, \
             patch("termuxlop.key_agent.subprocess.run") as run:
            with agent:
                with self.assertRaises(ValueError):
                    agent.lock()
            popen.assert_not_called()
            run.assert_not_called()

    def test_lifetime(self):
        agent=key_agent.Agent()
        self.assertEqual(agent.minutes,15)
        agent.set_lifetime(5)
        self.assertEqual(agent.minutes,5)
        for value in (0,999,True):
            with self.assertRaises(ValueError):
                agent.set_lifetime(value)

    def test_permissions(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"key"
            path.write_text("test")
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                key_agent.private_key(path)
            path.chmod(0o600)
            self.assertEqual(key_agent.private_key(path),path)

    def test_state_matches_fingerprint(self):
        agent=key_agent.Agent()
        profiles=[{"name":"one","key":"a"},{"name":"two","key":"b"},{"name":"three","key":""}]
        with patch.object(agent,"identities",return_value=(True,{"SHA256:abc"})), \
             patch("termuxlop.key_agent.fingerprint",side_effect=["SHA256:abc","SHA256:def"]):
            self.assertEqual([x[2] for x in agent.status(profiles)[1]],["UNLOCKED","LOCKED","NO KEY"])

    @unittest.skipUnless(all(shutil.which(x) for x in ("ssh-agent","ssh-add","ssh-keygen")), "OpenSSH not installed")
    def test_private_agent_integration(self):
        original={k:os.environ.get(k) for k in ("SSH_AUTH_SOCK","SSH_AGENT_PID")}
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"testkey"
            subprocess.run(["ssh-keygen","-q","-t","ed25519","-N","","-f",str(path)],check=True)
            profile={"name":"Test","key":str(path)}
            agent=key_agent.Agent()
            try:
                agent.start()
                self.assertTrue(agent.owned)
                self.assertEqual(agent.status([profile])[1][0][2],"LOCKED")
                agent.set_lifetime(5)
                self.assertTrue(agent.unlock([profile]))
                self.assertEqual(agent.status([profile])[1][0][2],"UNLOCKED")
                self.assertTrue(agent.lock(profile))
                self.assertEqual(agent.status([profile])[1][0][2],"LOCKED")
                self.assertTrue(agent.unlock([profile]))
                self.assertTrue(agent.lock())
                self.assertEqual(agent.status([profile])[1][0][2],"LOCKED")
            finally:
                agent.close()
            self.assertEqual({k:os.environ.get(k) for k in original},original)

    def test_explicit_socket_only_for_selected_or_managed_keys(self):
        from termuxlop import monitor, secure_access, tools

        profile = dict(name="Test", host="example.test", port=22, user="user", key="/tmp/key")
        managed = dict(profile, key=str(secure_access.key_path("test")))
        agent = key_agent.Agent()
        original = dict(os.environ)
        with agent, patch.object(agent, "active_socket", return_value="/private/a/s"):
            self.assertNotIn("IdentityAgent=/private/a/s", tools.ssh_args(profile))
            agent.private_paths.add(Path(profile["key"]))
            self.assertIn("IdentityAgent=/private/a/s", tools.ssh_args(profile))
            self.assertIn("IdentityAgent=/private/a/s", monitor.args(profile))
            self.assertIn("IdentityAgent=/private/a/s", tools.ssh_args(managed))
            env = agent.env()
            self.assertEqual(env["SSH_AUTH_SOCK"], "/private/a/s")
            self.assertNotIn("SSH_AGENT_PID", env)
            self.assertEqual(dict(os.environ), original)
        self.assertNotIn("IdentityAgent=/private/a/s", tools.ssh_args(profile))
        self.assertIn("IdentityAgent=none", tools.ssh_args(managed))

    def test_hardlinked_private_key_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            key = Path(directory) / "key"
            key.touch(mode=0o600)
            os.link(key, Path(directory) / "link")
            with self.assertRaises(ValueError):
                key_agent.private_key(key)

    @unittest.skipUnless(shutil.which("ssh-keygen"), "ssh-keygen not installed")
    def test_fingerprint_ignores_mismatched_neighbor(self):
        with tempfile.TemporaryDirectory() as directory:
            key = Path(directory) / "one"
            other = Path(directory) / "two"
            for path in (key, other):
                subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "fixture only",
                                "-f", str(path)], check=True)
            one = key_agent.fingerprint(key)
            two = key_agent.fingerprint(other)
            self.assertTrue(one and two)
            self.assertNotEqual(one, two)
            Path(str(other) + ".pub").replace(Path(str(key) + ".pub"))
            self.assertEqual(key_agent.fingerprint(key), one)

    def test_existing_external_key_does_not_follow_private_selection(self):
        external = Path("/tmp/external")
        local = Path("/tmp/local")
        agent = key_agent.Agent()
        agent.private_paths.add(local)
        profiles = [{"name": "External", "key": str(external)}, {"name": "Local", "key": str(local)}]
        with patch.object(agent, "active_socket", return_value="/private/s"), \
             patch.object(agent, "identities", side_effect=[(True, {"SHA256:ext"}), (True, {"SHA256:loc"})]), \
             patch.object(key_agent, "fingerprint", side_effect=["SHA256:ext", "SHA256:loc"]):
            self.assertEqual([x[2] for x in agent.status(profiles)[1]], ["UNLOCKED", "UNLOCKED"])
