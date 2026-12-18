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
            installed = home / ".local/share/termuxlop"
            for locale in ("en", "cs"):
                rel = Path("termuxlop/locales") / (locale + ".json")
                self.assertEqual((installed / rel).read_bytes(), (SOURCE / rel).read_bytes())
            code = ("import sys; sys.path.insert(0, sys.argv[1]); "
                    "from termuxlop.i18n import t; print(t('cs', 'app.welcome_name', name='Jan'))")
            self.assertEqual(subprocess.check_output(
                ["python", "-I", "-B", "-c", code, str(installed)],
                cwd=prefix, env=env, text=True).strip(), "Vítej, Jan")
            data = [home / ".ssh/termuxlop/sample", home / ".config/termuxlop/sample",
                    home / ".config/termuxlop/vault.json"]
            for path in data:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"untouched")
            subprocess.run(install, env=env, cwd=root, check=True, capture_output=True)
            self.assertEqual(subprocess.check_output([launcher, "--version"], env=env, cwd=root), initial)
            subprocess.run(["bash", str(SOURCE / "uninstall.sh")],
                           env=env, cwd=root, check=True, capture_output=True)
            self.assertFalse(launcher.exists())
            self.assertFalse(list((installed / "termuxlop/locales").glob("*.json")))
            self.assertFalse(list((home / ".local/share/termuxlop/termuxlop").glob("*.py")))
            for path in data:
                self.assertEqual(path.read_bytes(), b"untouched")

    def test_bad_catalog_does_not_replace_existing_install(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home, prefix, source = (root / name for name in ("home", "prefix", "source"))
            (prefix / "bin").mkdir(parents=True)
            (prefix / "bin/sh").symlink_to(shutil.which("sh"))
            home.mkdir()
            env = dict(os.environ, HOME=str(home), PREFIX=str(prefix))
            subprocess.run(["bash", str(SOURCE / "install.sh")], env=env,
                           cwd=root, check=True, capture_output=True)
            app = home / ".local/share/termuxlop"
            before = {p.relative_to(app): p.read_bytes() for p in app.rglob("*") if p.is_file()}
            shutil.copytree(SOURCE / "termuxlop", source / "termuxlop",
                            ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copy2(SOURCE / "install.sh", source)
            (source / "termuxlop/locales/cs.json").write_text("{ broken ", encoding="utf-8")
            failed = subprocess.run(["bash", str(source / "install.sh")], env=env,
                                    cwd=root, capture_output=True, text=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("Invalid locale catalog cs", failed.stderr)
            after = {p.relative_to(app): p.read_bytes() for p in app.rglob("*") if p.is_file()}
            self.assertEqual(after, before)
