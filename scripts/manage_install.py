# SPDX-License-Identifier: GPL-3.0-only
"""Install a complete program generation; the launcher is the commit point."""
import fcntl
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

MODULES = """
__init__.py __main__.py ai_commander.py ai_diagnostics.py ai_discovery.py ai_local_menu.py ai_menu.py
ai_models.py ai_router.py ai_runtime.py banner.py catalog.py hub.py i18n.py
onboarding.py vault.py neon.py bios.py config.py control.py dashboard_extra.py
dashboard_live.py data_ui.py docker.py docker_list.py docker_ui.py docker_views.py docker_web.py
infra_memory.py infra_menu.py key_agent.py key_menu.py menus.py monitor.py network_views.py
secure_access.py ssh_session.py tools.py
""".split()
FILES = tuple(Path("termuxlop") / name for name in MODULES) + tuple(
    Path("termuxlop/locales") / (locale + ".json") for locale in ("en", "cs")
)
GENERATION = re.compile(r"build-[0-9a-f]{64}")
MARKER = "# TermuXlop managed launcher"
APP = ".local/share/termuxlop"
VERSIONS = "program-generations-v1"


def directory(path):
    if path.is_symlink() or not path.is_dir():
        raise ValueError(f"Expected a real directory: {path}")


def regular(path):
    # lstat rejects symlinks, directories, devices and FIFOs.
    return stat.S_ISREG(path.lstat().st_mode)


def exists(path):
    return os.path.lexists(path)


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_file(path, data, mode=0o644):
    with path.open("xb") as file:
        os.fchmod(file.fileno(), mode)
        file.write(data)
        file.flush()
        os.fsync(file.fileno())


def launcher_bytes(prefix, generation=None):
    target = APP if generation is None else f"{APP}/{VERSIONS}/{generation}"
    command = "exec python -m termuxlop" if generation is None else "exec python -B -m termuxlop"
    return (f'#!{prefix}/bin/sh\n{MARKER}\ncd "$HOME/{target}" || exit 1\n'
            f'{command} "$@"\n').encode()


def check_launcher(launcher, prefix):
    if not exists(launcher):
        return
    if regular(launcher) and launcher.stat().st_size <= 1024:
        raw = launcher.read_bytes()
        if raw == launcher_bytes(prefix):
            return
        names = re.findall(rb"build-[0-9a-f]{64}", raw)
        if len(names) == 1 and raw == launcher_bytes(prefix, names[0].decode("ascii")):
            return
    raise ValueError(f"Refusing to replace or remove an unrelated launcher: {launcher}")


def revision(src):
    # Don't accidentally stamp an archive copied somewhere inside another repo.
    if not exists(src / ".git") or not shutil.which("git"):
        return b""
    git = ["git", "-C", str(src)]
    run = subprocess.run(git + ["rev-parse", "HEAD"], stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, check=False)
    if run.returncode != 0 or not re.fullmatch(rb"[0-9a-f]{40,64}\n", run.stdout):
        return b""
    # A locally edited checkout is installable but isn't a verified Git revision.
    if subprocess.run(git + ["diff", "--quiet", "HEAD", "--", "termuxlop"],
                      stderr=subprocess.DEVNULL, check=False).returncode:
        return b""
    return run.stdout


def validate(stage):
    for relative in FILES:
        if relative.suffix == ".py":
            compile((stage / relative).read_bytes(), str(relative), "exec", dont_inherit=True)
    subprocess.run([sys.executable, "-I", "-B", "-c",
                    "import sys; sys.path.insert(0, sys.argv[1]); "
                    "from termuxlop.i18n import validate; "
                    "validate('en', complete=True); validate('cs', complete=True)", str(stage)],
                   check=True)


def discard_stage(stage):
    if exists(stage):
        directory(stage)
        shutil.rmtree(stage)


def stage_generation(src, versions):
    stage = versions / "staging"
    discard_stage(stage)
    stage.mkdir(mode=0o700)
    try:
        (stage / "termuxlop/locales").mkdir(parents=True)
        rev = revision(src)
        digest = hashlib.sha256()
        for relative in (*FILES, Path("REVISION")):
            if relative == Path("REVISION"):
                data = rev
            else:
                source = src / relative
                if not exists(source) or not regular(source):
                    raise ValueError(f"Missing or non-regular program file: {relative}")
                data = source.read_bytes()
            digest.update(relative.as_posix().encode() + b"\0" +
                          len(data).to_bytes(8, "big") + data)
            write_file(stage / relative, data)
        validate(stage)
        name = f"build-{digest.hexdigest()}"
        built = versions / name
        if exists(built):
            directory(built)
            for relative in (*FILES, Path("REVISION")):
                if not regular(built / relative) or (built / relative).read_bytes() != (
                    stage / relative
                ).read_bytes():
                    raise ValueError(f"Existing program generation is damaged: {name}")
        else:
            for path in (stage / "termuxlop/locales", stage / "termuxlop", stage):
                sync_dir(path)
            os.rename(stage, built)
        sync_dir(versions)
        return name
    finally:
        discard_stage(stage)


def activate(launcher, prefix, generation):
    fd, filename = tempfile.mkstemp(prefix=".termuxlop-activate-", dir=launcher.parent)
    temporary = Path(filename)
    try:
        with os.fdopen(fd, "wb") as file:
            os.fchmod(file.fileno(), 0o755)
            file.write(launcher_bytes(prefix, generation))
            file.flush()
            os.fsync(file.fileno())
        check_launcher(launcher, prefix)
        os.replace(temporary, launcher)
        sync_dir(launcher.parent)
    finally:
        temporary.unlink(missing_ok=True)


def uninstall(app, versions, launcher):
    # Unlink the entry point before removing program files. A re-run finishes cleanup.
    launcher.unlink(missing_ok=True)
    if launcher.parent.is_dir():
        sync_dir(launcher.parent)
    if exists(versions):
        discard_stage(versions / "staging")
        for path in versions.iterdir():
            if GENERATION.fullmatch(path.name) and not path.is_symlink() and path.is_dir():
                shutil.rmtree(path)
        sync_dir(versions)
    # Legacy installs copied these files into the app root. Never remove unknown files.
    legacy = app / "termuxlop"
    if legacy.is_dir() and not legacy.is_symlink():
        locales = legacy / "locales"
        for relative in FILES:
            path = app / relative
            if path.parent == locales and (not locales.is_dir() or locales.is_symlink()):
                continue
            if path.is_file() or path.is_symlink():
                path.unlink()
        for path in (locales, legacy):
            if path.is_dir() and not path.is_symlink() and not any(path.iterdir()):
                path.rmdir()
    rev = app / "REVISION"
    if rev.is_file() or rev.is_symlink():
        rev.unlink()


def manage(operation, src, home, prefix):
    app = home / APP
    launcher = prefix / "bin/termuxlop"
    # No app or launcher is a successful no-op. Do not initialize a new install.
    if operation == "uninstall" and not exists(app) and not exists(launcher):
        return
    if operation == "install":
        launcher.parent.mkdir(parents=True, exist_ok=True)
    app.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory(app)
    lock = os.open(app / ".program-install.lock",
                   os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(lock, "wb") as held:
        if not stat.S_ISREG(os.fstat(held.fileno()).st_mode):
            raise ValueError("Invalid installer lock file")
        try:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Another TermuXlop install or uninstall is running; retry later.") from None
        check_launcher(launcher, prefix)
        versions = app / VERSIONS
        binding = versions / "PREFIX"
        if exists(versions):
            directory(versions)
        if exists(binding):
            if not regular(binding) or binding.read_bytes() != os.fsencode(prefix) + b"\n":
                raise ValueError("This HOME is bound to another TermuXlop PREFIX.")
        elif operation == "install" or exists(launcher):
            versions.mkdir(mode=0o700, exist_ok=True)
            if set(versions.iterdir()) - {versions / "PREFIX.tmp"}:
                raise ValueError(f"Unexpected files in unbound program directory: {versions}")
            pending = versions / "PREFIX.tmp"
            pending.unlink(missing_ok=True)
            write_file(pending, os.fsencode(prefix) + b"\n", mode=0o600)
            os.replace(pending, binding)
            sync_dir(versions)
            sync_dir(app)
        elif exists(versions):
            pending = versions / "PREFIX.tmp"
            if set(versions.iterdir()) - {pending}:
                raise ValueError(f"Unexpected files in unbound program directory: {versions}")
            pending.unlink(missing_ok=True)
            return
        else:
            return
        if operation == "install":
            activate(launcher, prefix, stage_generation(src, versions))
        else:
            uninstall(app, versions, launcher)
            if exists(binding):
                binding.unlink()
                sync_dir(versions)


if __name__ == "__main__":
    try:
        home, prefix = (Path(os.environ[key]) for key in ("HOME", "PREFIX"))
        if (not home.is_absolute() or not prefix.is_absolute()
                or re.search(r"\s", str(prefix)) or len(os.fsencode(prefix / "bin/sh")) > 120):
            raise ValueError("Expected an absolute HOME and a valid Termux PREFIX.")
        manage(sys.argv[1], Path(__file__).resolve().parents[1], home.resolve(), prefix)
    except (OSError, ValueError, SyntaxError, subprocess.CalledProcessError) as error:
        sys.exit(f"TermuXlop: {error}")
