# SPDX-License-Identifier: GPL-3.0-only
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from termuxlop import config, tools, docker, docker_list, monitor

P = dict(name="Test",host="example.org",user="alice",port=22,key="")

class SecurityTests(unittest.TestCase):
    def test_config_symlink(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root)
            target=root/"target"
            target.write_text("{}")
            link=root/"settings.json"
            link.symlink_to(target)
            with self.assertRaises((ValueError,OSError)):
                config.load(link)
            with self.assertRaises((ValueError,OSError)):
                config.save(config.DEFAULT,link)
            self.assertEqual(target.read_text(),"{}")

    def test_directory_symlink(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root)
            target=root/"outside"
            target.mkdir()
            link=root/"config"
            link.symlink_to(target, target_is_directory=True)
            with self.assertRaises((ValueError,OSError)):
                config.save(config.DEFAULT,link/"settings.json")
            self.assertFalse((target/"settings.json").exists())

    def test_permission_repair(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"config"/"settings.json"
            config.save(config.DEFAULT,path)
            path.chmod(0o644)
            path.parent.chmod(0o755)
            config.load(path)
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
            self.assertEqual(path.parent.stat().st_mode & 0o777,0o700)

    @unittest.skipUnless(hasattr(os, "link"), "os.link unavailable on this Python platform")
    def test_hardlink_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"settings.json"
            config.save(config.DEFAULT,path)
            os.link(path,Path(root)/"other")
            with self.assertRaises(ValueError):
                config.load(path)
            with self.assertRaises(ValueError):
                config.save(config.DEFAULT,path)

    def test_hardlink_metadata_rejected(self):
        # Exercise the actual read/write guards even on Android builds
        # where Python cannot create a hard link.
        import stat
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"settings.json"
            config.save(config.DEFAULT,path)
            before=path.read_bytes()
            real_fstat=os.fstat
            def linked(info):
                return SimpleNamespace(st_mode=info.st_mode, st_uid=info.st_uid,
                                       st_nlink=2, st_size=info.st_size)
            def fake_fstat(fd):
                info=real_fstat(fd)
                return linked(info) if stat.S_ISREG(info.st_mode) else info
            with patch("termuxlop.config.os.fstat",side_effect=fake_fstat):
                with self.assertRaisesRegex(ValueError,"regular, privately owned"):
                    config.load(path)
            info=linked(path.lstat())
            with patch.object(Path,"lstat",return_value=info):
                with self.assertRaisesRegex(ValueError,"unsafe configuration"):
                    config.save(config.DEFAULT,path)
            self.assertEqual(path.read_bytes(),before)

    def test_secrets(self):
        for command in ("curl --token "+"example-value",
                        "env API_KEY="+"example-value app",
                        "curl https://user:example-value@example.org",
                        "sshpass -p example-value ssh example.org",
                        "curl -H 'Authorization: Bearer "+"example-value'"):
            with self.subTest(command=command), self.assertRaises(ValueError):
                tools.reject_secret(command)
        tools.reject_secret("echo hello")

    def test_reject_save_secret(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"applications.json"
            with self.assertRaises(ValueError):
                tools.write_profiles("applications",[dict(name="Example",command="curl --password "+"example-value")],path)
            self.assertFalse(path.exists())

    def test_ssh_defaults(self):
        a=tools.ssh_args(P)
        for option in ("StrictHostKeyChecking=ask","ForwardAgent=no","ForwardX11=no",
                       "ClearAllForwardings=yes","PermitLocalCommand=no","ControlPath=none"):
            self.assertIn(option,a)
        b=monitor.args(P)
        self.assertLess(b.index("StrictHostKeyChecking=yes"),b.index("StrictHostKeyChecking=ask"))

    def test_full_mutation_id(self):
        with patch("termuxlop.docker.docker_list.safe_run") as call:
            with self.assertRaises(ValueError):
                docker.execute(P,"stop","web",confirmed=True)
            call.assert_not_called()

    def test_terminal_filter(self):
        out=io.BytesIO()
        safe=docker_list.SafeOutput(out)
        data="hello \x1b]52;c;evil\x07\r\nčau \u009b31m".encode()
        for b in data:
            safe.write(bytes([b]))
        safe.finish()
        self.assertEqual(out.getvalue().decode(),"hello ]52;c;evil\nčau 31m")
