# SPDX-License-Identifier: GPL-3.0-only
"""Infrastructure memory screens; all network operations explicit."""
from . import infra_memory as mem, tools, data_ui, menus, bios

def yes(lang,prompt):
    return input(prompt+(" [a/N]: " if lang=="cs" else " [y/N]: ")).strip().lower() in (("a","ano") if lang=="cs" else ("y","yes"))

def overview(lang,theme):
    observed=mem.read("observed")
    documented=mem.read("documented")
    tr=menus.tr
    print(data_ui.pairs(tr(lang,"INFRASTRUCTURE MEMORY","PAMĚŤ INFRASTRUKTURY"),[
        ("SSH snapshot",observed["checked"] if observed else "N/A"),
        ("Source",documented["source"] if documented else "N/A"),
        ("Repository",documented["repo"] if documented else "N/A"),
        ("Commit",documented["commit"] if documented else "N/A"),
        ("Imported",documented["imported"] if documented else "N/A")],theme,lang))
    if observed:
        print(data_ui.render("OBSERVED / LAST SSH SCAN",("Server","Scan","Complete","Containers","Checked"),
              [(s["name"],s["status"],str(s["complete"]),len(s["containers"]),s["checked"]) for s in observed["servers"]],theme))
    if documented:
        print(data_ui.render("DOCUMENTED / REPOSITORY",("Server","Recorded containers"),
              [(s["name"],len(s["containers"])) for s in documented["manifest"]["servers"]],theme))
    print(tr(lang,"Stored snapshots are not live status. Repository data is documentation, not authority to execute.",
                  "Uložené snímky nejsou živý stav. Repozitář je dokumentace, nikoliv oprávnění k provádění akcí."))

def inventory(lang,theme):
    for kind in ("observed","documented"):
        doc=mem.read(kind)
        if not doc:
            continue
        servers=doc["servers"] if kind=="observed" else doc["manifest"]["servers"]
        data_ui.browse(kind.upper()+" / "+(doc["checked"] if kind=="observed" else doc["commit"][:12]),
            ("Server","Container","Image","Recorded state"),
            [(s["name"],r["name"],r["image"],r["state"]) for s in servers for r in s["containers"]],theme,lang)
        if kind=="observed":
            print(data_ui.render("SCAN COVERAGE",("Server","Status","Complete"),
                [(s["name"],s["status"],str(s["complete"])) for s in servers],theme))

def refresh(lang,theme):
    profiles=tools.read_profiles("servers")
    if not profiles:
        raise ValueError("No SSH profiles")
    print(data_ui.render("SSH TARGETS",("Server",),[(p["name"],) for p in profiles],theme))
    if yes(lang,menus.tr(lang,"Read Docker inventories and save privately?","Načíst Docker inventuru a uložit soukromě?")):
        mem.refresh(profiles)
        overview(lang,theme)

def sync(lang,theme):
    old=mem.read("documented")
    previous=old["repo"] if old and old["source"]=="GitHub documentation" else ""
    repo=input(menus.tr(lang,"GitHub owner/repo","GitHub vlastník/repozitář")+(" ["+previous+"]" if previous else "")+": ").strip() or previous
    ref=input(menus.tr(lang,"Branch or commit [main]: ","Větev nebo commit [main]: ")).strip() or "main"
    repo,ref=mem.repo_ref(repo,ref)
    print(data_ui.pairs("GITHUB READ ONLY",[("Repo",repo),("Ref",ref),("File",mem.MANIFEST)],theme,lang))
    if yes(lang,menus.tr(lang,"Import documentation via existing gh login?","Načíst dokumentaci přes existující gh přihlášení?")):
        mem.sync(repo,ref)
        overview(lang,theme)

def sync_gitea(lang,theme):
    tr=menus.tr
    profiles=tools.read_profiles("servers")
    if not profiles:
        raise ValueError("No SSH profiles")
    old=mem.read("documented")
    old=old if old and old["source"]=="Gitea documentation via SSH" else {}
    print(data_ui.render("GITEA SSH HOST",("#","Server"),[(j,p["name"]) for j,p in enumerate(profiles,1)],theme))
    index=menus.index_for(profiles,lang)
    if index is None:
        return
    p=profiles[index]
    previous=old.get("repo","")
    repo=input(menus.tr(lang,"Gitea owner/repo","Gitea vlastník/repozitář")+(" ["+previous+"]" if previous else "")+": ").strip() or previous
    ref_default=old.get("ref","main")
    ref=input(menus.tr(lang,"Branch [","Větev [")+ref_default+"]: ").strip() or ref_default
    default=old.get("gitea_container","gitea")
    container=input(menus.tr(lang,"Gitea Docker container [","Kontejner Gitea [")+default+"]: ").strip() or default
    mem.gitea_args(p,repo,ref,container)
    print(data_ui.pairs("GITEA / SSH READ ONLY",[
        ("SSH server",p["name"]),("Repository",repo),("Branch",ref),
        ("Docker",container),("File",mem.MANIFEST)],theme,lang))
    if yes(lang,tr(lang,"Read committed inventory from Gitea and store locally?",
                       "Načíst verzovanou inventuru z Gitey a uložit lokálně?")):
        mem.sync_gitea(p,repo,ref,container)
        overview(lang,theme)

def find_documented(term,lang,theme):
    doc=mem.read("documented")
    if not doc:
        raise ValueError("Import repository documentation first")
    rows=mem.documented_matches(doc,term)
    print(data_ui.pairs("DOCUMENTED SEARCH",[
        ("Source",doc["source"]),("Repo",doc["repo"]),
        ("Commit",doc["commit"]),("Imported",doc["imported"])],theme,lang))
    if rows:
        data_ui.browse("DOCUMENTED / "+term,("Server","Container","Image","Recorded state"),rows,theme,lang)
    else:
        print(menus.tr(lang,"No matching record in imported documentation.","V importované dokumentaci nebyla nalezena shoda."))
    print(menus.tr(lang,"Saved documentation only. Import time is not measurement time.",
                        "Pouze uložená dokumentace. Čas importu není čas měření."))

def differences(lang,theme):
    a,b=mem.read("observed"),mem.read("documented")
    if not a or not b:
        raise ValueError("An SSH snapshot and repository documentation are required")
    print(data_ui.pairs("COMPARE", [("SSH snapshot",a["checked"]),("Repository commit",b["commit"])],theme,lang))
    rows=mem.compare(a,b)
    if rows:
        data_ui.browse("DIFFERENCES",("Server","Container","Result","Note"),rows,theme,lang)
    else:
        print(menus.tr(lang,"No differences in compared records.","V porovnaných záznamech nebyly nalezeny rozdíly."))
    print(menus.tr(lang,"Comparison of saved data only, not current live state.",
                        "Porovnání uložených dat, nikoliv aktuálního živého stavu."))

def export(lang,theme):
    print(menus.tr(lang,"WARNING: container names, images and server labels are sensitive. Review before sharing. Use a private repository. No upload.",
                        "POZOR: názvy serverů, kontejnerů a obrazů jsou citlivé. Před sdílením zkontroluj. Použij soukromý repozitář. Bez uploadu."))
    if yes(lang,menus.tr(lang,"Create or replace local export?","Vytvořit nebo přepsat lokální export?")):
        print("LOCAL FILE: "+str(mem.export_observed(mem.read("observed"))))

def menu(lang,theme):
    tr=menus.tr
    choices=[("1",tr(lang,"Overview","Přehled infrastruktury")),
        ("2",tr(lang,"Refresh SSH inventory","Aktualizovat inventuru přes SSH")),
        ("3",tr(lang,"Read stored containers","Zobrazit uložené kontejnery")),
        ("4",tr(lang,"Import GitHub documentation","Načíst dokumentaci z GitHubu")),
        ("5",tr(lang,"Compare snapshots","Porovnat skutečný a dokumentovaný stav")),
        ("6",tr(lang,"Export local manifest (no upload)","Export záznamu (bez uploadu)")),
        ("7",tr(lang,"Import Gitea via SSH","Načíst dokumentaci z Gitey přes SSH")),
        ("8",tr(lang,"Search imported documentation","Hledat v importované dokumentaci")),
        ("0",tr(lang,"Back","Zpět"))]
    while True:
        used,choice=bios.choose(tr(lang,"INFRASTRUCTURE MEMORY","PAMĚŤ INFRASTRUKTURY"),choices,theme,tr(lang,"LOCAL / GIT READ ONLY","MÍSTNÍ / GIT JEN PRO ČTENÍ"),lang=lang)
        if not used:
            menus.heading(tr(lang,"INFRASTRUCTURE MEMORY","PAMĚŤ INFRASTRUKTURY"),theme)
            for number,label in choices:
                menus.option(number,label,theme)
            menus.finish(theme)
            choice=input("> ").strip()
        if choice in ("","0","00"):
            return
        action={"1":overview,"2":refresh,"3":inventory,"4":sync,"5":differences,"6":export,
                "7":sync_gitea,"8":lambda l,t:find_documented(input(menus.tr(lang,"Search: ","Hledat: ")).strip(),l,t)}.get(choice)
        if action:
            try:
                action(lang,theme)
            except (OSError,ValueError,TypeError,KeyError) as exc:
                print(tr(lang,"Infrastructure error: ","Chyba infrastruktury: ")+data_ui.value_text(exc))
            menus.pause(lang)
