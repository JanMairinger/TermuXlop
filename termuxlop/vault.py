# SPDX-License-Identifier: GPL-3.0-only
"""One opt-in encrypted OpenSSH identity, isolated from other agents."""
import os
import subprocess
import threading
import time
from . import config, key_agent, menus, secure_access, tools
from .menus import tr

NAME = "termuxlop-vault"
TIMEOUTS = (0, 5, 15, 30, 60)


def settings():
    return config.config_path().with_name("vault.json")


class Vault:
    def __init__(self):
        self.agent = key_agent.Agent()
        self.path = secure_access.key_path(NAME)
        self.guard = threading.RLock()
        self.timer = None
        self.deadline = 0
        self.expires = 0
        self.minutes = 15
        try:
            value = config.private_read(settings())["idle"]
            if type(value) is not int or value not in TIMEOUTS:
                raise ValueError("Invalid vault timeout")
            self.minutes = value
        except FileNotFoundError:
            pass
        except (OSError,TypeError,KeyError,ValueError) as exc:
            print(f"Invalid vault.json ({exc}). Using 15 min.")

    def configure(self, minutes):
        if type(minutes) is not int or minutes not in TIMEOUTS:
            raise ValueError("Invalid vault timeout")
        config.private_write(settings(), {"idle":minutes})
        with self.guard:
            self.minutes = minutes
            if self.timer:
                self.timer.cancel()
                self.timer = None
            self.touch()

    def lock(self):
        with self.guard:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            self.deadline = 0
            self.agent.close()

    def _expire(self):
        with self.guard:
            if self.timer is not threading.current_thread():
                return
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                self.lock()
            else:
                self._schedule(remaining)

    def _schedule(self, seconds):
        self.timer = threading.Timer(seconds,self._expire)
        self.timer.daemon = True
        self.timer.start()

    def socket(self):
        with self.guard:
            if self.deadline and time.monotonic() >= self.deadline:
                self.lock()
            return self.agent.active_socket()

    def touch(self):
        with self.guard:
            if not self.socket():
                return
            self.deadline = min(time.monotonic()+60*self.minutes,self.expires) if self.minutes else self.expires
            if self.timer is None:
                self._schedule(max(0,self.deadline-time.monotonic()))

    def unlock(self):
        with self.guard:
            if self.socket():
                self.touch()
                return
            path = secure_access.keypair(NAME)
            self.lock()
            self.agent.start()
            try:
                env = self.agent.env()
                result = subprocess.run(["ssh-add","-k","-t","86400",str(path)],env=env,check=False)
                if result.returncode or key_agent.fingerprint(path) not in self.agent.identities(env)[1]:
                    raise ValueError("Vault unlock failed")
                self.expires = time.monotonic()+86399
                self.touch()
            except BaseException:
                self.lock()
                raise

    def matches(self, profile):
        return key_agent.key_path(profile) == self.path


def wizard(vault, lang, theme):
    profiles = tools.read_profiles("servers")
    if not profiles:
        menus.profiles("servers",lang,theme)
        profiles = tools.read_profiles("servers")
        if not profiles:
            return
    index = menus.index_for(profiles,lang)
    if index is None:
        return
    profile = profiles[index]
    print(f'{profile["name"]}   {profile["user"]}@{profile["host"]}:{profile["port"]}')
    print(tr(lang,"This shared key grants access to every enrolled account.",
             "Jeden společný klíč umožní přístup ke všem přiřazeným účtům."))
    if profile.get("key") and not vault.matches(profile):
        print(tr(lang,"This replaces the profile's key selection only.",
                 "Změní se přiřazení klíče v profilu. Původní soubor zůstane."))
    if not os.path.lexists(vault.path):
        print(tr(lang,"Choose a strong master passphrase in OpenSSH.",
                 "V OpenSSH zvol silnou hlavní přístupovou frázi."))
        secure_access.generate(NAME)
    vault.unlock()
    print(tr(lang,"Verify the server fingerprint. Only the public key is sent.",
             "Ověř otisk serveru. Odesílá se jen veřejný klíč."))
    action = input(tr(lang,"1 Install and verify · 2 Verify existing · Enter back: ",
                      "1 Nainstalovat a ověřit · 2 Pouze ověřit · Enter zpět: ")).strip()
    if action not in ("1","2"):
        return
    if input(tr(lang,"Type YES to continue: ","Pro pokračování napiš ANO: ")).strip()!=tr(lang,"YES","ANO"):
        return
    if not vault.socket():
        raise ValueError("Vault locked")
    updated = secure_access.provision(vault.agent,profile,NAME,deploy=action=="1")
    if tools.read_profiles("servers") != profiles:
        raise ValueError("Profiles changed. Verify again.")
    profiles[index] = updated
    tools.write_profiles("servers",profiles)
    print(tr(lang,"Verified and saved","Ověřeno a uloženo"))


def menu(vault,lang,theme):
    while True:
        menus.heading(tr(lang,"Secure Vault","Trezor SSH"),theme)
        status = tr(lang,"Unlocked","Odemčeno") if vault.socket() else tr(lang,"Locked","Zamčeno")
        print(status, "·", f"{vault.minutes} min" if vault.minutes else tr(lang,"Session","Relace"))
        for number,en,cs in (("1","Add server to vault","Přidat server do trezoru"),
                             ("2","Unlock","Odemknout"),("3","Lock","Zamknout"),
                             ("4","Idle timeout","Zamykání při nečinnosti"),("0","Back","Zpět")):
            menus.option(number,tr(lang,en,cs),theme)
        choice = input("> ").strip()
        if choice in ("","0"):
            return
        vault.touch()
        if choice=="1":
            wizard(vault,lang,theme)
        elif choice=="2":
            vault.unlock()
        elif choice=="3":
            vault.lock()
        elif choice=="4":
            value = input(tr(lang,"Minutes (0 = session, max 24 h): ","Minuty (0 = relace, max 24 h): ")+
                          "0 / 5 / 15 / 30 / 60 > ").strip()
            if value in map(str,TIMEOUTS):
                vault.configure(int(value))
