# SPDX-License-Identifier: GPL-3.0-only
import os
import tempfile
import unittest
from unittest.mock import patch
from termuxlop import vault, tools, key_agent, hub, config


class VaultTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, HOME=tmp.name, XDG_CONFIG_HOME=tmp.name+"/cfg")
        env.start()
        self.addCleanup(env.stop)
        self.v = vault.Vault()
        self.addCleanup(self.v.lock)
        self.p = dict(name="Test",user="user",host="example.org",port=22,key=str(self.v.path))

    def test_remember_settings_only(self):
        self.v.configure(0)
        self.assertEqual(config.private_read(vault.settings()),{"idle":0})
        self.assertEqual(vault.settings().stat().st_mode & 0o777,0o600)
        other = vault.Vault()
        self.assertEqual(other.minutes,0)
        self.assertIsNone(other.socket())
        for value in (True,-1,35,"30"):
            with self.assertRaises(ValueError):
                self.v.configure(value)

    def test_locked_connections_use_only_public_identity(self):
        with key_agent.Agent() as a:
            a.vault = self.v
            args = tools.ssh_args(self.p)
            self.assertIn("IdentityAgent=none",args)
            self.assertIn(str(self.v.path)+".pub",args)
            self.assertNotIn(str(self.v.path),args)
            self.assertIn("PasswordAuthentication=no",args)
            self.assertEqual(a.status([self.p])[1][0][2],"LOCKED")

    def test_idle_deadline(self):
        with patch.object(self.v.agent,"active_socket",return_value="socket"), \
             patch.object(self.v,"_schedule"), patch("time.monotonic",return_value=100):
            self.v.expires = 2000
            self.v.touch()
            self.assertEqual(self.v.deadline,1000)
            self.v.socket()
            self.assertEqual(self.v.deadline,1000)
        with patch("time.monotonic",return_value=1001),patch.object(self.v.agent,"close") as close:
            self.assertIsNone(self.v.socket())
            close.assert_called_once()

    @patch("builtins.print")
    def test_server_hub_unlock_before_connect(self,_):
        tools.write_profiles("servers",[self.p])
        with patch("builtins.input",return_value="1"),patch.object(self.v,"unlock") as unlock, \
             patch.object(tools,"run") as run:
            hub.servers("cs","hi-tech",self.v)
            unlock.assert_called_once()
            run.assert_called_once()

    @patch("builtins.print")
    def test_wizard_needs_confirmation_and_verification(self,_):
        original = dict(self.p,key="",favorite=True)
        tools.write_profiles("servers",[original])
        with patch.object(self.v,"unlock"),patch.object(self.v,"socket",return_value="socket"), \
             patch("termuxlop.vault.secure_access.generate"),patch("termuxlop.vault.secure_access.provision") as provision:
            with patch("builtins.input",side_effect=["1","1",""]):
                vault.wizard(self.v,"cs","hi-tech")
            provision.assert_not_called()
            provision.side_effect = ValueError("Verification failed")
            with patch("builtins.input",side_effect=["1","1","ANO"]),self.assertRaises(ValueError):
                vault.wizard(self.v,"cs","hi-tech")
            self.assertEqual(tools.read_profiles("servers"),[original])
            provision.side_effect = None
            provision.return_value = dict(self.p,favorite=True)
            with patch("builtins.input",side_effect=["1","2","ANO"]):
                vault.wizard(self.v,"cs","hi-tech")
            saved = tools.read_profiles("servers")[0]
            self.assertTrue(saved["favorite"])
            self.assertTrue(vault.Vault().matches(saved))
