# SPDX-License-Identifier: GPL-3.0-only
"""Interactive key management; all unlocks explicitly requested by the user."""
from . import data_ui, menus, tools
from .key_agent import LIFETIMES

def menu(agent,lang,theme):
    tr=menus.tr
    while True:
        try:
            profiles=tools.read_profiles("servers")
            available,rows=agent.status(profiles)
            data_ui.clear()
            print(data_ui.pairs("SSH KEY MANAGER",[
                ("SSH agent", ("PRIVATE" if agent.owned else "EXTERNAL") if available else "UNAVAILABLE"),
                (tr(lang,"New key lifetime","Doba odemknutí nových klíčů"),f"{agent.minutes} min")
            ],theme,lang))
            print(data_ui.render(tr(lang,"SERVER KEYS","KLÍČE SERVERŮ"),("#",tr(lang,"Server","Server"),tr(lang,"Key state","Stav klíče")),rows,theme))
            print(tr(lang,"External keys are never changed. Unlocking a missing key switches to a private agent.",
                          "Cizí agent neměníme. Odemknutí chybějícího klíče přepne na vlastní agent."))
            print(tr(lang,"Locking keys prevents new authentication, not existing SSH connections.",
                          "Zamknutí brání novému přihlášení, neukončuje existující SSH spojení."))
            for n,en,cs in (("1","Unlock key","Odemknout klíč"),
                            ("2","Unlock all configured keys","Odemknout všechny klíče"),
                            ("3","Lock key","Zamknout klíč"),
                            ("4","Lock all private-agent keys","Zamknout všechny vlastní klíče"),
                            ("5","Set lifetime for future unlocks","Nastavit dobu dalších odemknutí"),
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
            if choice in ("1","3"):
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
