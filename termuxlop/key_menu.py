# SPDX-License-Identifier: GPL-3.0-only
"""Interactive key management; all unlocks explicitly requested by the user."""
from . import data_ui, menus, secure_access, tools
from .key_agent import LIFETIMES

def menu(agent,lang,theme):
    tr=menus.tr
    while True:
        try:
            profiles=tools.read_profiles("servers")
            available,rows=agent.status(profiles)
            data_ui.clear()
            print(data_ui.pairs(tr(lang,"SSH KEY MANAGER","SPRÁVCE SSH KLÍČŮ"),[
                ("SSH agent", ("PRIVATE" if agent.owned else "EXTERNAL") if available else "UNAVAILABLE"),
                (tr(lang,"New key lifetime","Doba odemknutí nových klíčů"),f"{agent.minutes} min")
            ],theme,lang))
            print(data_ui.render(tr(lang,"SERVER KEYS","KLÍČE SERVERŮ"),("#",tr(lang,"Server","Server"),tr(lang,"Key state","Stav klíče")),rows,theme))
            print(tr(lang,"External keys are never changed. Only selected keys use the private agent.",
                          "Cizí agent neměníme. Vlastní agent používají jen vybrané klíče."))
            print(tr(lang,"Locking keys prevents new authentication, not existing SSH connections.",
                          "Zamknutí brání novému přihlášení, neukončuje existující SSH spojení."))
            for n,en,cs in (("1","Unlock key","Odemknout klíč"),
                            ("2","Unlock all configured keys","Odemknout všechny klíče"),
                            ("3","Lock key","Zamknout klíč"),
                            ("4","Lock all private-agent keys","Zamknout všechny vlastní klíče"),
                            ("5","Set lifetime for future unlocks","Nastavit dobu dalších odemknutí"),
                            ("6","Generate encrypted key","Vytvořit šifrovaný klíč"),
                            ("7","Unlock generated key","Odemknout vygenerovaný klíč"),
                            ("8","Install public key and assign profile","Nainstalovat veřejný klíč a přiřadit profil"),
                            ("9","Verify and assign existing key","Ověřit a přiřadit existující klíč"),
                            ("0","Back","Zpět")):
                menus.option(n,tr(lang,en,cs),theme)
            choice=input("> ").strip()
            if choice in ("","0","00"):
                return
            if choice=="5":
                value=input("5 / 15 / 30 / 60 min: ").strip()
                if value in tuple(map(str,LIFETIMES)):
                    agent.set_lifetime(int(value))
                continue
            if choice == "6":
                name = input(tr(lang, "New key name: ", "Název nového klíče: ")).strip()
                if not name:
                    continue
                print(tr(lang, "Choose a strong, non-empty passphrase.",
                         "Zvol silnou neprázdnou přístupovou frázi."))
                secure_access.generate(name)
                ok = True
            elif choice in ("7", "8", "9"):
                ok = managed_action(agent, profiles, choice, lang)
                if ok is None:
                    continue
            elif choice in ("1","3"):
                if not profiles:
                    continue
                i=menus.index_for(profiles,lang)
                if i is None:
                    continue
                ok=agent.unlock([profiles[i]]) if choice=="1" else agent.lock(profiles[i])
            elif choice=="2":
                ok=agent.unlock(profiles)
            elif choice=="4":
                ok=agent.lock()
            else:
                continue
            print(tr(lang,"OK","Hotovo") if ok else tr(lang,"Not completed; check key and agent status.","Nedokončeno; zkontroluj klíč a stav agenta."))
            menus.pause(lang)
        except (ValueError,OSError,KeyError,TypeError) as exc:
            print(tr(lang,"Error: ","Chyba: ")+data_ui.value_text(exc))
            menus.pause(lang)


def managed_action(agent, profiles, choice, lang):
    tr = menus.tr
    names = secure_access.names()
    if not names:
        print(tr(lang, "No generated keys.", "Žádné vygenerované klíče."))
        menus.pause(lang)
        return None
    for i, name in enumerate(names, 1):
        print(f"{i}. {name}")
    index = menus.index_for([{"name": name} for name in names], lang)
    if index is None:
        return None
    name = names[index]
    if choice == "7":
        path = secure_access.key_path(name)
        return agent.unlock([{"key": str(path)}])
    if not profiles:
        print(tr(lang, "Create a server profile first.", "Nejdřív vytvoř profil serveru."))
        menus.pause(lang)
        return None
    for i, profile in enumerate(profiles, 1):
        print(f"{i}. {profile['name']}")
    index = menus.index_for(profiles, lang)
    if index is None:
        return None
    profile = profiles[index]
    print(f"{profile['user']}@{profile['host']}:{profile['port']} | {name}")
    if choice == "8":
        print(tr(lang, "Only the public key is installed. Verify the server fingerprint.",
                 "Instaluje se jen veřejný klíč. Ověř otisk serveru."))
    else:
        print(tr(lang, "Verify key-only login and then save the profile.",
                 "Ověřit přihlášení klíčem a pak uložit profil."))
    answer = input(tr(lang, "Type YES to continue: ", "Pro pokračování napiš ANO: ")).strip()
    if answer != tr(lang, "YES", "ANO"):
        return None
    from .key_agent import Agent
    if isinstance(agent,Agent) and agent.vault and agent.vault.path == secure_access.key_path(name):
        agent = agent.vault.agent
    updated = secure_access.provision(agent, profile, name, deploy=choice == "8")
    if tools.read_profiles("servers") != profiles:
        raise ValueError(tr(lang, "Profiles changed; retry assignment.", "Profily se změnily; zkus přiřazení znovu."))
    changes = list(profiles)
    changes[index] = updated
    tools.write_profiles("servers", changes)
    return True
