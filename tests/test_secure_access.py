# SPDX-License-Identifier: GPL-3.0-only
import base64
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

from termuxlop import secure_access as access, tools


def fake_container(cipher, kdf):
    def field(value):
        return len(value).to_bytes(4, "big") + value
    payload = b"openssh-key-v1\0" + field(cipher) + field(kdf)
    marker = b"OPENSSH " + b"PRIVATE KEY"
    return b"-----BEGIN " + marker + b"-----\n" + base64.b64encode(payload) + b"\n-----END " + marker + b"-----\n"


class SecureAccessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        home = patch.object(Path, "home", return_value=Path(self.temp.name))
        home.start()
        self.addCleanup(home.stop)

    def test_name_and_directory(self):
        root = access.prepare_root()
        self.assertEqual(root.stat().st_mode & 0o777, 0o700)
        for name in ("../escape", "-option", "/root", "a b", "a\nb", ""):
            with self.assertRaises(ValueError):
                access.key_path(name)

    def test_encrypted_header_and_permissions(self):
        path = access.prepare_root() / "test"
        path.write_bytes(fake_container(b"none", b"none"))
        path.chmod(0o600)
        self.assertFalse(access.encrypted(path))
        path.write_bytes(fake_container(b"aes256-ctr", b"bcrypt"))
        self.assertTrue(access.encrypted(path))
        path.chmod(0o644)
        with self.assertRaises(ValueError):
            access.encrypted(path)

    def test_symlink_and_existing_key(self):
        root = access.prepare_root()
        target = root / "target"
        target.write_text("unchanged")
        target.chmod(0o600)
        path = root / "test"
        path.symlink_to(target)
        with self.assertRaises(ValueError):
            access.encrypted(path)
        with self.assertRaises(ValueError):
            access.generate("test")
        self.assertEqual(target.read_text(), "unchanged")

    def test_generate_without_hardlink_support(self):
        def generate_staged(args, **kwargs):
            staged = Path(args[args.index("-f") + 1])
            staged.write_bytes(fake_container(b"aes256-ctr", b"bcrypt"))
            staged.chmod(0o600)
            access.public_path(staged).write_bytes(b"test public data\n")
            return Mock(returncode=0)

        with patch.object(access, "require_program"), \
             patch.object(access, "tty_env", return_value={}), \
             patch.object(access.os, "link", side_effect=AttributeError("unsupported"), create=True), \
             patch.object(access.subprocess, "run", side_effect=generate_staged):
            path = access.generate("test")
        self.assertTrue(access.encrypted(path))
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(access.public_path(path).stat().st_mode & 0o777, 0o600)
        self.assertEqual(access.names(), ["test"])

    def test_publication_refuses_existing_file_and_dangling_symlink(self):
        root = access.prepare_root()
        source = root / "source"
        source.write_bytes(b"new")
        source.chmod(0o600)
        destination = root / "destination"
        destination.write_bytes(b"original")
        with self.assertRaises(FileExistsError):
            access.publish_exclusive(source, destination)
        self.assertEqual(destination.read_bytes(), b"original")
        destination.unlink()
        destination.symlink_to(root / "absent")
        with self.assertRaises(FileExistsError):
            access.publish_exclusive(source, destination)
        self.assertTrue(destination.is_symlink())
        self.assertFalse((root / "absent").exists())

    def test_generation_rolls_back_only_new_public_file(self):
        def generate_staged(args, **kwargs):
            staged = Path(args[args.index("-f") + 1])
            staged.write_bytes(fake_container(b"aes256-ctr", b"bcrypt"))
            staged.chmod(0o600)
            access.public_path(staged).write_bytes(b"test public data\n")
            # Simulate another creator reserving the private path meanwhile.
            access.key_path("test").write_bytes(b"existing")
            return Mock(returncode=0)

        with patch.object(access, "require_program"), \
             patch.object(access, "tty_env", return_value={}), \
             patch.object(access.subprocess, "run", side_effect=generate_staged):
            with self.assertRaises(FileExistsError):
                access.generate("test")
        self.assertEqual(access.key_path("test").read_bytes(), b"existing")
        self.assertFalse(access.public_path(access.key_path("test")).exists())

    def test_managed_ssh_options(self):
        profile = dict(name="Test", host="example.test", port=22, user="user",
                       key=str(access.key_path("test")))
        with patch.object(access.AGENT, "active_socket", return_value="/private/a/s"):
            args = tools.ssh_args(profile)
        self.assertIn("IdentityAgent=/private/a/s", args)
        self.assertIn("IdentitiesOnly=yes", args)
        self.assertIn("ForwardAgent=no", args)
        self.assertIn("StrictHostKeyChecking=ask", args)
        with patch.object(access.AGENT, "active_socket", return_value=None):
            self.assertIn("IdentityAgent=none", tools.ssh_args(profile))
        self.assertFalse(any("IdentityAgent=" in a for a in tools.ssh_args(dict(profile, key="~/.ssh/other"))))

    def test_deploy_requires_unlocked_key(self):
        with patch.object(access, "keypair", return_value=access.key_path("test")), \
             patch.object(access.AGENT, "has_key", return_value=False), \
             patch.object(access.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                access.provision(dict(name="Test", host="example.test", port=22, user="user"), "test", deploy=True)
            run.assert_not_called()

    def test_deploy_only_public_key_then_verify(self):
        path = access.key_path("test")
        profile = dict(name="Test", host="example.test", port=2222, user="user")
        env = {"SSH_AUTH_SOCK": "/private/a/s"}
        with patch.object(access, "keypair", return_value=path), \
             patch.object(access.AGENT, "has_key", return_value=True), \
             patch.object(access.AGENT, "active_socket", return_value=env["SSH_AUTH_SOCK"]), \
             patch.object(access.AGENT, "env", return_value=env), \
             patch.object(access, "require_program"), patch.object(access, "tty_env"), \
             patch.object(access.subprocess, "run", return_value=Mock(returncode=0)) as run:
            result = access.provision(profile, "test", deploy=True)
        copy, verify = [call.args[0] for call in run.call_args_list]
        self.assertEqual(copy[0], "ssh-copy-id")
        self.assertEqual(copy[copy.index("-i") + 1], str(access.public_path(path)))
        self.assertNotIn(str(path), copy)
        self.assertIn("StrictHostKeyChecking=ask", copy)
        self.assertIn("ForwardAgent=no", copy)
        self.assertIn("BatchMode=yes", verify)
        self.assertIn("PreferredAuthentications=publickey", verify)
        self.assertEqual(result["key"], str(path))

    def test_lock_does_not_change_external_agent(self):
        agent = access.LocalAgent()
        with patch.dict(os.environ, {"SSH_AUTH_SOCK": "/external/socket"}):
            agent.stop()
            self.assertEqual(os.environ["SSH_AUTH_SOCK"], "/external/socket")


if __name__ == "__main__":
    unittest.main()
