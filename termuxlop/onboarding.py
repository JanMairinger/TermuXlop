# SPDX-License-Identifier: GPL-3.0-only
"""Optional first-run checklist. Only explicit actions contact a server."""
import shutil
import subprocess
from . import data_ui, menus, tools, vault, monitor
from .menus import tr


def dependencies(lang):
    commands = ("ssh", "ssh-keygen", "ssh-agent", "ssh-add", "ssh-copy-id")
    missing = [command for command in commands if not shutil.which(command)]
    if missing:
        print(tr(lang,"Missing SSH tools: ","Chybějící nástroje SSH: ")+", ".join(missing))
        print("pkg install openssh")
    else:
        print("✓ OpenSSH")
    optional = [pkg for cmd,pkg in (("git","git"),("ip","iproute2"),
                ("termux-notification","termux-api")) if not shutil.which(cmd)]
    if optional:
        print(tr(lang,"Optional packages: ","Volitelné balíčky: ")+", ".join(optional))


def demo(lang,theme):
    tick = 0
    while True:
        data_ui.clear()
        menus.heading(tr(lang,"DEMO · Simulated data","DEMO · Ukázková data"),theme)
        values = [("Web",24+tick*9%50,42,36),("DB",41+tick*7%40,78,92)]
        for name,cpu,ram,disk in values:
            print(name+"  ·  "+("OK" if disk<90 else tr(lang,"Disk almost full","Téměř plný disk")))
            for label,value in (("CPU",cpu),("RAM",ram),("DSK",disk)):
                print(f"  {label}  {monitor.meter(value,12)}  {value}%")
        print(tr(lang,"Offline demo. No servers are saved.",
                 "Ukázka bez připojení. Servery se neukládají."))
        key = input(tr(lang,"R Refresh · Enter back: ","R Obnovit · Enter zpět: ")).strip().lower()
        if key!="r":
            return
        tick += 1


def add_server(lang):
    print(tr(lang,"Enter a server you manage. Leave the key blank to set up Vault later.",
             "Zadej vlastní server. Pro pozdější nastavení trezoru nech cestu ke klíči prázdnou."))
    candidate = menus.edit_entry("servers",lang)
    print(f'{candidate["name"]} · {candidate["user"]}@{candidate["host"]}:{candidate["port"]}')
    if input(tr(lang,"Save profile? [y/N] ","Uložit profil? [a/N] ")).strip().lower() not in ("a","ano","y","yes"):
        return
    profiles = tools.read_profiles("servers")
    if candidate in profiles:
        print(tr(lang,"Already saved","Profil už je uložený"))
        return
    tools.write_profiles("servers",profiles+[candidate])
    print(tr(lang,"Saved. Choose 3 to test SSH.","Uloženo. Volbou 3 otestuješ SSH."))


def check(lang,agent,docker=False):
    profiles = tools.read_profiles("servers")
    if not profiles:
        print(tr(lang,"Add a server with option 1 first.","Nejdřív přidej server volbou 1."))
        return
    i = menus.index_for(profiles,lang)
    if i is None:
        return
    p = profiles[i]
    print(f'{p["name"]} · {p["user"]}@{p["host"]}:{p["port"]}')
    print(tr(lang,"Verify the host fingerprint on first connection.",
             "Při prvním připojení ověř otisk serveru."))
    if input(tr(lang,"Connect and test? [y/N] ","Připojit a otestovat? [a/N] ")).strip().lower() not in ("a","ano","y","yes"):
        return
    if agent.vault.matches(p):
        agent.vault.unlock()
    args = tools.ssh_args(p)
    command = "docker version --format '{{.Server.Version}}'" if docker else "true"
    args = args[:1]+["-T","-o","ConnectTimeout=10"]+args[1:]+[command]
    try:
        # OpenSSH prompts use the controlling terminal. Never echo remote output.
        code = subprocess.run(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                              timeout=60,check=False).returncode
    except subprocess.TimeoutExpired:
        print(tr(lang,"Timed out. Check the address, VPN and port.",
                 "Čas vypršel. Ověř adresu, VPN a port."))
        return
    if code==0:
        print("✓ "+("Docker" if docker else "SSH")+tr(lang," is accessible"," je dostupný"))
    elif code==255:
        print(tr(lang,"SSH failed. Check host, port, VPN, username, key and fingerprint.",
                 "SSH selhalo. Ověř adresu, port, VPN, uživatele, klíč a otisk serveru."))
    elif docker:
        print(tr(lang,"Check Docker installation, daemon and account permissions. Tested without sudo.",
                 "Ověř instalaci Dockeru, běh služby a oprávnění účtu. Test proběhl bez sudo."))
    else:
        print(tr(lang,"Remote command failed. Check shell access.",
                 "Vzdálený příkaz selhal. Ověř přístup k shellu."))


def run(data,agent,choose_theme):
    lang = data["language"]
    while True:
        theme = data["theme"]
        data_ui.clear()
        menus.heading(tr(lang,"Getting started","Průvodce nastavením"),theme)
        print(f'✓ {data["name"]} · {lang.upper()} · {theme}')
        dependencies(lang)
        for key,en,cs in (("1","Add an SSH server","Přidat SSH server"),
                          ("2","Set up Secure Vault","Nastavit trezor SSH"),
                          ("3","Test SSH login","Otestovat SSH přihlášení"),
                          ("4","Check remote Docker","Ověřit Docker na serveru"),
                          ("5","Try offline demo","Vyzkoušet ukázku offline"),
                          ("6","Choose theme","Vybrat motiv"),
                          ("0","Finish / skip","Dokončit / přeskočit")):
            menus.option(key,tr(lang,en,cs),theme)
        print(tr(lang,"Reopen in Setup (17).","Znovu otevřeš v Nastavení (17)."))
        choice = input("> ").strip()
        if choice in ("","0","00"):
            return data
        try:
            if choice=="1":
                add_server(lang)
            elif choice=="2":
                if not tools.read_profiles("servers"):
                    print(tr(lang,"Use option 1 to add a server.","Přidej server volbou 1."))
                else:
                    vault.wizard(agent.vault,lang,theme)
            elif choice in ("3","4"):
                check(lang,agent,docker=choice=="4")
            elif choice=="5":
                demo(lang,theme)
                continue
            elif choice=="6":
                data = choose_theme(data)
                continue
            else:
                continue
        except (ValueError,OSError,TypeError,KeyError) as exc:
            print(tr(lang,"Error: ","Chyba: ")+data_ui.value_text(exc))
        menus.pause(lang)
