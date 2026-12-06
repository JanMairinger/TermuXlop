# SPDX-License-Identifier: GPL-3.0-only
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1]


@unittest.skipUnless(all(shutil.which(x) for x in ("bash", "sh", "install", "python")),
                     "POSIX installer tools not available")
class InstallerTests(unittest.TestCase):
    def test_install_upgrade_and_uninstall_keep_local_data(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home, prefix = root / "home", root / "prefix"
            target = prefix / "bin"
            target.mkdir(parents=True)
            (target / "sh").symlink_to(shutil.which("sh"))
            home.mkdir()
            env = dict(os.environ, HOME=str(home), PREFIX=str(prefix),
                       XDG_CONFIG_HOME=str(home / ".config"))
            launcher = target / "termuxlop"
            install = ["bash", str(SOURCE / "install.sh")]
            subprocess.run(install, env=env, cwd=root, check=True, capture_output=True)
            initial = subprocess.check_output([launcher, "--version"], env=env, cwd=root)
            data = [home / ".ssh/termuxlop/sample", home / ".config/termuxlop/sample"]
            for path in data:
                path.parent.mkdir(parents=True)
                path.write_bytes(b"untouched")
            subprocess.run(install, env=env, cwd=root, check=True, capture_output=True)
            self.assertEqual(subprocess.check_output([launcher, "--version"], env=env, cwd=root), initial)
            subprocess.run(["bash", str(SOURCE / "uninstall.sh")],
                           env=env, cwd=root, check=True, capture_output=True)
            self.assertFalse(launcher.exists())
            self.assertFalse(list((home / ".local/share/termuxlop/termuxlop").glob("*.py")))
            for path in data:
                self.assertEqual(path.read_bytes(), b"untouched")
