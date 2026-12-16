# SPDX-License-Identifier: GPL-3.0-only
"""Explicit loopback-only browser forwarding for published Docker TCP ports."""
import re
import shutil
import subprocess
from . import tools
from .menus import tr
from .ssh_session import SSHSession


def bindings(ports):
    result = []
    for field in ports.split(","):
        match = re.fullmatch(r"(?:127\.0\.0\.1|0\.0\.0\.0):([0-9]{1,5})->([0-9]{1,5})/tcp",field.strip())
        if match:
            pair = tuple(map(int,match.groups()))
            if all(0 < n <= 65535 for n in pair) and pair not in result:
                result.append(pair)
    return result


def forward(session, action, local, remote):
    if action not in ("forward","cancel") or not session.socket:
        raise ValueError("Invalid SSH session")
    mapping = f"127.0.0.1:{tools.port(local)}:127.0.0.1:{tools.port(remote)}"
    args = ["ssh","-F","/dev/null","-S",session.socket,"-O",action,"-L",mapping,
            "--",tools.host(session.profile["host"])]
    try:
        return subprocess.run(args,timeout=10,check=False).returncode == 0
    except (subprocess.TimeoutExpired,OSError,KeyboardInterrupt) as exc:
        # A lost reply can mean the master already opened a listener.
        session.close()
        if isinstance(exc, KeyboardInterrupt):
            raise
        return False


def browser(url):
    opener = shutil.which("termux-open-url")
    if opener:
        try:
            subprocess.run([opener,url],timeout=10,check=False)
        except (OSError,subprocess.TimeoutExpired):
            pass


def menu(profile,row,lang,session):
    ports = bindings(row.get("ports",""))
    if row.get("state")!="running" or not ports:
        print(tr(lang,"Requires a running container with a published IPv4 TCP port.",
                 "Je potřeba běžící kontejner s publikovaným IPv4 TCP portem."))
        return
    for i,(host,inside) in enumerate(ports,1):
        print(f"{i}. 127.0.0.1:{host} → {row['name']}:{inside}")
    index = 0
    if len(ports)>1:
        answer = input(tr(lang,"Web port number (Enter cancels): ","Číslo webového portu (Enter zruší): ")).strip()
        if answer not in {str(n+1) for n in range(len(ports))}:
            return
        index = int(answer)-1
    remote,inside = ports[index]
    default = remote if remote>=1024 else remote+8000
    local = tools.port(input(tr(lang,"Local port","Port v telefonu")+f" [{default}]: ").strip() or default)
    scheme = "https" if inside in (443,8443) else "http"
    url = f"{scheme}://127.0.0.1:{local}"
    print(f"{url} → SSH {profile['user']}@{profile['host']}:{profile['port']} → 127.0.0.1:{remote}")
    choice = input(tr(lang,"1 Browser · 2 Tunnel only · Enter cancel: ",
                "1 Prohlížeč · 2 Jen tunel · Enter zruší: ")).strip()
    if choice not in ("1","2"):
        return
    own = session is None or not session.socket
    if own:
        session = SSHSession(profile)
    try:
        if own and not session.start():
            print(tr(lang,"SSH unavailable","SSH není dostupné"))
            return
        if not forward(session,"forward",local,remote):
            print(tr(lang,"Cannot open tunnel. Try another local port or reconnect SSH.",
                     "Tunel nelze otevřít. Zkus jiný místní port nebo obnov SSH."))
            return
        try:
            print(url,flush=True)
            if choice=="1":
                browser(url)
            input(tr(lang,"Keep this screen open. Enter closes the tunnel.",
                     "Nech tuto obrazovku otevřenou. Enter zavře tunel."))
        finally:
            if not own and not forward(session,"cancel",local,remote):
                session.close()
                print(tr(lang,"SSH session closed","SSH spojení ukončeno"))
    finally:
        if own:
            session.close()
