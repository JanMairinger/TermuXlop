# SPDX-License-Identifier: GPL-3.0-only
"""Infrastructure memory screens; all network operations explicit."""
from . import infra_memory as mem, tools, data_ui, menus, bios

def yes(lang,prompt):
    return input(prompt+(" [a/N]: " if lang=="cs" else " [y/N]: ")).strip().lower() in (("a","ano") if lang=="cs" else ("y","yes"))

def overview(lang,theme):
    observed=mem.read("observed")
    documented=mem.read("documented")
    tr=menus.tr
    print(data_ui.pairs("INFRASTRUCTURE MEMORY",[
        ("SSH snapshot",observed["checked"] if observed else "N/A"),
        ("GitHub",documented["repo"] if documented else "N/A"),
        ("Commit",documented["commit"] if documented else "N/A"),
        ("Imported",documented["imported"] if documented else "N/A")],theme,lang))
    if observed:
        print(data_ui.render("OBSERVED / LAST SSH SCAN",("Server","Scan","Complete","Containers","Checked"),
              [(s["name"],s["status"],str(s["complete"]),len(s["containers"]),s["checked"]) for s in observed["servers"]],theme))
    if documented:
        print(data_ui.render("DOCUMENTED / GITHUB",("Server","Recorded containers"),
              [(s["name"],len(s["containers"])) for s in documented["manifest"]["servers"]],theme))
    print(tr(lang,"Stored snapshots are not live status. GitHub is documentation, not authority to execute.",
                  "Uložené snímky nejsou živý stav. GitHub je dokumentace, nikoliv oprávnění k provádění akcí."))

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
    previous=old["repo"] if old else ""
    repo=input("GitHub owner/repo"+(" ["+previous+"]" if previous else "")+": ").strip() or previous
    ref=input("Branch or commit [main]: ").strip() or "main"
    repo,ref=mem.repo_ref(repo,ref)
    print(data_ui.pairs("GITHUB READ ONLY",[("Repo",repo),("Ref",ref),("File",mem.MANIFEST)],theme,lang))
    if yes(lang,menus.tr(lang,"Import documentation via existing gh login?","Načíst dokumentaci přes existující gh přihlášení?")):
        mem.sync(repo,ref)
        overview(lang,theme)

def differences(lang,theme):
    a,b=mem.read("observed"),mem.read("documented")
    if not a or not b:
        raise ValueError("An SSH snapshot and GitHub documentation are required")
    print(data_ui.pairs("COMPARE", [("SSH snapshot",a["checked"]),("GitHub commit",b["commit"])],theme,lang))
    rows=mem.compare(a,b)
    data_ui.browse("DIFFERENCES",("Server","Container","Result","Note"),rows,theme,lang)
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
        ("0",tr(lang,"Back","Zpět"))]
    while True:
        used,choice=bios.choose("INFRASTRUCTURE MEMORY",choices,theme,"LOCAL / GITHUB READ ONLY")
        if not used:
            menus.heading("INFRASTRUCTURE MEMORY",theme)
            for number,label in choices:
                menus.option(number,label,theme)
            menus.finish(theme)
            choice=input("> ").strip()
        if choice in ("","0","00"):
            return
        action={"1":overview,"2":refresh,"3":inventory,"4":sync,"5":differences,"6":export}.get(choice)
        if action:
            try:
                action(lang,theme)
            except (OSError,ValueError,TypeError,KeyError) as exc:
                print(tr(lang,"Infrastructure error: ","Chyba infrastruktury: ")+data_ui.value_text(exc))
            menus.pause(lang)
