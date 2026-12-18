# SPDX-License-Identifier: GPL-3.0-only
import fcntl
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1]
APP = ".local/share/termuxlop"
VERSIONS = "program-generations-v1"


@unittest.skipUnless(all(shutil.which(x) for x in ("bash", "sh", "python")),
                     "POSIX installer tools not available")
class InstallerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home, self.prefix = (self.root / name for name in ("home", "prefix"))
        self.launcher = self.prefix / "bin/termuxlop"
        self.launcher.parent.mkdir(parents=True)
        self.launcher.with_name("sh").symlink_to(shutil.which("sh"))
        self.home.mkdir()
        self.env = dict(os.environ, HOME=str(self.home), PREFIX=str(self.prefix),
                        XDG_CONFIG_HOME=str(self.home / ".config"))
        self.app = self.home / APP
        self.data = [self.home / ".ssh/termuxlop/sample", self.home / ".config/termuxlop/sample",
                     self.home / ".config/termuxlop/vault.json", self.app / "unrelated.dat"]
        for path in self.data:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"untouched")

    def run_script(self, action="install", src=SOURCE, check=True, env=None):
        return subprocess.run(["bash", str(src / (action + ".sh"))], cwd=self.root,
                              env=env or self.env, check=check, capture_output=True, text=True,
                              timeout=15)

    def cli(self):
        return subprocess.check_output([self.launcher, "--version"], env=self.env,
                                       cwd=self.root, text=True, timeout=10).strip()

    def active(self):
        name = re.search(r"build-[0-9a-f]{64}", self.launcher.read_text()).group()
        return self.app / VERSIONS / name

    def assert_data(self):
        for path in self.data:
            self.assertEqual(path.read_bytes(), b"untouched")

    def copy_source(self, version="9.8.7"):
        src = Path(tempfile.mkdtemp(dir=self.root))
        shutil.copytree(SOURCE / "termuxlop", src / "termuxlop",
                        ignore=shutil.ignore_patterns("__pycache__"))
        (src / "scripts").mkdir()
        shutil.copy2(SOURCE / "scripts/manage_install.py", src / "scripts")
        shutil.copy2(SOURCE / "install.sh", src)
        (src / "termuxlop/__init__.py").write_text(f'__version__ = "{version}"\n')
        return src

    def legacy(self, with_locales):
        # Program tree and exact launcher bytes used by 0.12.0 and draft #9.
        shutil.copytree(SOURCE / "termuxlop", self.app / "termuxlop",
                        ignore=shutil.ignore_patterns("__pycache__"))
        if not with_locales:
            shutil.rmtree(self.app / "termuxlop/locales")
            (self.app / "termuxlop/i18n.py").unlink()
            # Old releases have a self-contained startup path, not draft #9's i18n imports.
            (self.app / "termuxlop/__main__.py").write_text('print("legacy 0.12.0")\n')
        self.launcher.write_text(f"#!{self.prefix}/bin/sh\n# TermuXlop managed launcher\n"
                                 'cd "$HOME/.local/share/termuxlop" || exit 1\n'
                                 'exec python -m termuxlop "$@"\n')
        self.launcher.chmod(0o755)
        (self.app / "REVISION").write_text("legacy revision\n")

    def crash_activation(self, source, phase):
        # Fault injection in a disposable process; no test switch in the production installer.
        script = """
import os, signal, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1] + '/scripts')
import manage_install as m
real = os.replace
def replace(src, dest):
    if Path(dest).name == 'termuxlop':
        if sys.argv[2] == 'after':
            real(src, dest)
        os.kill(os.getpid(), signal.SIGKILL)
    return real(src, dest)
m.os.replace = replace
m.manage('install', Path(sys.argv[1]), Path(os.environ['HOME']), Path(os.environ['PREFIX']))
"""
        result = subprocess.run(["python", "-I", "-B", "-c", script, str(source), phase],
                                env=self.env, cwd=self.root, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, -signal.SIGKILL, result.stderr)

    def test_clean_install_complete_generation_and_translations(self):
        self.run_script()
        installed = self.active()
        self.assertIn("0.12.0", self.cli())
        expected = {p.relative_to(SOURCE / "termuxlop") for p in (SOURCE / "termuxlop").rglob("*")
                    if p.suffix in (".py", ".json")}
        actual = {p.relative_to(installed / "termuxlop") for p in (installed / "termuxlop").rglob("*")
                  if p.suffix in (".py", ".json")}
        self.assertEqual(actual, expected)
        for locale in ("en", "cs"):
            path = Path("termuxlop/locales") / (locale + ".json")
            self.assertEqual((installed / path).read_bytes(), (SOURCE / path).read_bytes())
        code = ("import sys; sys.path.insert(0, sys.argv[1]); "
                "from termuxlop.i18n import t; print(t('cs', 'app.welcome_name', name='Jan'))")
        self.assertEqual(subprocess.check_output(
            ["python", "-I", "-B", "-c", code, str(installed)],
            cwd=self.root, env=self.env, text=True).strip(), "Vítej, Jan")
        self.run_script()
        self.assertEqual(self.active(), installed)
        self.assert_data()

    def test_upgrade_legacy_012_and_09_then_uninstall(self):
        for has_locales in (False, True):
            with self.subTest(has_locales=has_locales):
                self.legacy(has_locales)
                previous = self.launcher.read_bytes()
                self.run_script()
                self.assertNotEqual(self.launcher.read_bytes(), previous)
                self.assertIn("0.12.0", self.cli())
                self.assertEqual((self.app / "REVISION").read_text(), "legacy revision\n")
                self.assertTrue((self.app / "termuxlop/__main__.py").exists())
                self.run_script("uninstall")
                self.run_script("uninstall")
                self.assertFalse(self.launcher.exists())
                self.assertFalse(list((self.app / VERSIONS).glob("build-*")))
                self.assertFalse((self.app / "termuxlop/__main__.py").exists())
                self.assert_data()

    def test_failure_before_and_after_atomic_activation_retry_and_rollback(self):
        self.run_script()
        old = self.active()
        src = self.copy_source()
        self.crash_activation(src, "before")
        self.assertEqual(self.active(), old)
        self.assertIn("0.12.0", self.cli())
        self.crash_activation(src, "after")
        self.assertNotEqual(self.active(), old)
        self.assertIn("9.8.7", self.cli())
        self.run_script(src=src)
        self.assertIn("9.8.7", self.cli())
        self.assertTrue((old / "termuxlop/locales/cs.json").is_file())
        self.run_script()
        self.assertEqual(self.active(), old)
        self.assertIn("0.12.0", self.cli())
        self.assert_data()

    def test_invalid_catalog_or_missing_source_does_not_replace_active_build(self):
        self.run_script()
        old = self.active()
        src = self.copy_source()
        (src / "termuxlop/locales/cs.json").write_text("{ broken ", encoding="utf-8")
        failed = self.run_script(src=src, check=False)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("Invalid locale catalog cs", failed.stderr)
        self.assertEqual(self.active(), old)
        self.assertFalse((self.app / VERSIONS / "staging").exists())
        (src / "termuxlop/docker.py").unlink()
        failed = self.run_script(src=src, check=False)
        self.assertIn("Missing or non-regular program file", failed.stderr)
        self.assertEqual(self.active(), old)
        self.assert_data()

    def test_interrupted_staging_is_discarded_and_concurrent_operations_refused(self):
        self.run_script()
        installed = self.active()
        lock = self.app / ".program-install.lock"
        with lock.open("rb") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            for action in ("install", "uninstall"):
                failed = self.run_script(action, check=False)
                self.assertIn("Another TermuXlop install or uninstall", failed.stderr)
                self.assertNotEqual(failed.returncode, 0)
        staging = self.app / VERSIONS / "staging"
        staging.mkdir()
        (staging / "partial.py").write_text("partial")
        src = self.copy_source()
        self.run_script(src=src)
        self.assertFalse(staging.exists())
        self.assertNotEqual(self.active(), installed)
        self.assertIn("9.8.7", self.cli())
        self.assert_data()

    @unittest.skipUnless(shutil.which("git"), "Git not available")
    def test_revision_only_records_a_clean_git_source(self):
        src = self.copy_source()
        subprocess.run(["git", "init", "-q"], cwd=src, check=True)
        subprocess.run(["git", "add", "."], cwd=src, check=True)
        subprocess.run(["git", "-c", "user.name=Installer Test", "-c",
                        "user.email=installer@example.test", "commit", "-qm", "Fixture"],
                       cwd=src, check=True)
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=src)
        self.run_script(src=src)
        self.assertEqual((self.active() / "REVISION").read_bytes(), revision)
        (src / "termuxlop/__init__.py").write_text('__version__ = "9.8.8"\n')
        self.run_script(src=src)
        self.assertEqual((self.active() / "REVISION").read_bytes(), b"")
        self.assertIn("9.8.8", self.cli())

    def test_unrelated_launcher_not_overwritten_or_removed(self):
        contents = b"#!/bin/sh\n# TermuXlop managed launcher\necho my unrelated program\n"
        self.launcher.write_bytes(contents)
        for action in ("install", "uninstall"):
            failed = self.run_script(action, check=False)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("unrelated launcher", failed.stderr)
            self.assertEqual(self.launcher.read_bytes(), contents)
        self.launcher.unlink()
        self.launcher.symlink_to(self.data[-1])
        self.assertNotEqual(self.run_script(check=False).returncode, 0)
        self.assertTrue(self.launcher.is_symlink())
        self.assert_data()

    def test_different_prefix_cannot_remove_active_generation(self):
        self.run_script()
        other = self.root / "other"
        failed = self.run_script("uninstall", check=False, env=dict(self.env, PREFIX=str(other)))
        self.assertIn("bound to another", failed.stderr)
        self.assertIn("0.12.0", self.cli())
        self.assert_data()
