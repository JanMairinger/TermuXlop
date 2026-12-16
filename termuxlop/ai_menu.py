# SPDX-License-Identifier: GPL-3.0-only
"""BIOS AI inventory. All network checks are explicit."""
from pathlib import Path
from . import ai_models as models, bios, data_ui, menus, tools, ai_local_menu, infra_menu

def kind_choice(lang):
    value=input(menus.tr(lang,"1 Ollama | 2 llama.cpp / OpenAI-compatible | 0 Back: ","1 Ollama | 2 llama.cpp / kompatibilní s OpenAI | 0 Zpět: ")).strip()
    return {"1":"ollama","2":"openai"}.get(value)

def show_models(title,status,rows,theme,lang):
    tr=menus.tr
    print(data_ui.pairs(title,[(tr(lang,"API status","Stav API"),status),
                              (tr(lang,"Models listed","Modely v nabídce"),len(rows) if status=="OK" else "N/A")],theme,lang))
    if status=="OK":
        data_ui.browse(tr(lang,"ADVERTISED MODELS","DOSTUPNÉ MODELY"),
                       ("Model",tr(lang,"Size","Velikost"),"Quant."),
                       [(name,models.size_label(size),quant) for name,size,quant in rows],theme,lang)
        print(tr(lang,"Listed does not guarantee loaded or inference-ready.","Seznam neznamená, že je model načtený nebo připravený ke generování."))
    else:
        print(tr(lang,"Check API, permissions, SSH keys and port. No changes were made.",
                      "Zkontroluj API, oprávnění, SSH klíč a port. Nic nebylo změněno."))

def local_files(lang,theme):
    tr=menus.tr
    print(data_ui.render(menus.tr(lang,"LOCAL ENGINES","MÍSTNÍ ENGINY"),("Engine",tr(lang,"Path","Cesta")),models.local_engines(),theme))
    root=input(tr(lang,"Model directory [home]: ","Složka modelů [domovská]: ")).strip()
    rows,partial=models.scan_gguf(Path(root).expanduser() if root else Path.home())
    data_ui.browse(menus.tr(lang,"LOCAL GGUF","MÍSTNÍ GGUF"),("Model",tr(lang,"Size","Velikost"),menus.tr(lang,"Header","Hlavička"),tr(lang,"Path","Cesta")),
                   [(name,models.size_label(size),status,path) for name,path,size,status in rows],theme,lang)
    print(tr(lang,"Files found: ","Nalezené soubory: ")+str(len(rows)))
    if partial:
        print(tr(lang,"Scan limited; try a specific model folder.","Omezená inventura; zadej přímo složku modelů."))
    print(tr(lang,"GGUF header only; runtime compatibility not tested.","Ověřena jen hlavička GGUF, kompatibilita při spuštění netestována."))

def local_api(lang,theme):
    kind=kind_choice(lang)
    if not kind:
        return
    default=11434 if kind=="ollama" else 8080
    port=tools.port(input(menus.tr(lang,"Local port","Místní port")+f" [{default}]: ").strip() or default)
    p=dict(name="Local",kind=kind,url=f"http://127.0.0.1:{port}")
    show_models(menus.tr(lang,"LOCAL API","MÍSTNÍ API"),*models.direct_models(p),theme,lang)

def ssh_api(lang,theme):
    profiles=tools.read_profiles("servers")
    if not profiles:
        print(menus.tr(lang,"Add an SSH profile first.","Nejprve přidej SSH profil."))
        return
    i=menus.index_for(profiles,lang)
    if i is None:
        return
    kind=kind_choice(lang)
    if not kind:
        return
    default=11434 if kind=="ollama" else 8080
    port=tools.port(input(menus.tr(lang,"Remote localhost port","Port na vzdáleném localhostu")+f" [{default}]: ").strip() or default)
    p=profiles[i]
    show_models(p["name"]+" / SSH / "+str(port),*models.remote_models(p,kind,port),theme,lang)

def endpoints(lang,theme):
    tr=menus.tr
    while True:
        rows=models.read_endpoints()
        print(data_ui.render("AI API PROFILES",("#","Name","API","URL"),
                             [(i,p["name"],p["kind"],p["url"]) for i,p in enumerate(rows,1)],theme))
        choice=input(tr(lang,"1 Check | 2 Add | 3 Delete | 0 Back: ",
                             "1 Ověřit | 2 Přidat | 3 Odstranit | 0 Zpět: ")).strip()
        if choice in ("","0"):
            return
        if choice=="2":
            kind=kind_choice(lang)
            if kind:
                name=input(tr(lang,"Name: ","Název: ")).strip()
                url=input(tr(lang,"Base URL (no credentials): ","Základní URL (bez tajných údajů): ")).strip()
                rows.append(models.endpoint(dict(name=name,kind=kind,url=url)))
                models.write_endpoints(rows)
            continue
        if choice not in ("1","3") or not rows:
            continue
        i=menus.index_for(rows,lang)
        if i is None:
            continue
        if choice=="1":
            show_models(rows[i]["name"],*models.direct_models(rows[i]),theme,lang)
            menus.pause(lang)
        elif input(tr(lang,"Delete profile? [y/N]: ","Odstranit profil? [a/N]: ")).strip().lower() in (("a","ano") if lang=="cs" else ("y","yes")):
            del rows[i]
            models.write_endpoints(rows)

def menu(lang,theme,cache=None,state=None):
    cache={} if cache is None else cache
    state={} if state is None else state
    tr=menus.tr
    choices=[("1",tr(lang,"Local GGUF files and engines","Místní GGUF modely a enginy")),
             ("2",tr(lang,"Local model API","Místní modelové API")),
             ("3",tr(lang,"Remote model API via SSH","Vzdálené modely přes SSH")),
             ("4",tr(lang,"Direct API profiles / VPN / HTTPS","Přímá API připojení / VPN / HTTPS")),
             ("5",tr(lang,"Local AI Runtime / Commander","Místní AI Runtime / Commander")),
             ("6",tr(lang,"Quick AI chat","Rychlý AI chat")),
             ("7",tr(lang,"Infrastructure memory / Git","Paměť infrastruktury / Git")),
             ("0",tr(lang,"Back","Zpět"))]
    while True:
        used,choice=bios.choose(menus.tr(lang,"AI MODEL MANAGER","SPRÁVCE AI MODELŮ"),choices,theme,
            tr(lang,"Local inference | Read-only tools | No cloud fallback",
                    "Lokální inference | Nástroje pouze pro čtení | Bez cloudu"),lang=lang)
        if not used:
            menus.heading(menus.tr(lang,"AI MODEL MANAGER","SPRÁVCE AI MODELŮ"),theme)
            for number,label in choices:
                menus.option(number,label,theme)
            menus.finish(theme)
            choice=input("> ").strip()
        if choice in ("","0","00"):
            return
        launch(choice,lang,theme,cache,state)


def center_options(lang):
    tr = menus.tr
    return [
        ("C6",tr(lang,"Quick chat","Rychlý chat")),
        ("C5",tr(lang,"Local runtime","Místní AI")),
        ("C1",tr(lang,"GGUF & engines","GGUF a enginy")),
        ("C2",tr(lang,"Local API","Místní API")),
        ("C3",tr(lang,"API via SSH","API přes SSH")),
        ("C4",tr(lang,"API profiles","API profily")),
        ("C7",tr(lang,"Memory & Git","Paměť a Git")),
    ]


def launch(choice,lang,theme,cache,state):
    tr = menus.tr
    if choice=="7":
        infra_menu.menu(lang,theme)
        return
    if choice in ("5","6"):
        ai_local_menu.menu(lang,theme,cache,state,quick=choice=="6")
        return
    action={"1":local_files,"2":local_api,"3":ssh_api,"4":endpoints}.get(choice)
    if action:
        try:
            action(lang,theme)
        except (ValueError,OSError,KeyError,TypeError) as exc:
            print(tr(lang,"Error: ","Chyba: ")+data_ui.value_text(exc))
        menus.pause(lang)
