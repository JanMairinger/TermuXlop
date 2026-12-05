# SPDX-License-Identifier: GPL-3.0-only
"""Local model runtime manager; process lifetime is scoped to the AI menu."""
import http.client
import os
from pathlib import Path
from . import ai_models, ai_runtime, ai_commander, bios, data_ui, menus

def start(runtime,lang,theme):
    tr=menus.tr
    root=input(tr(lang,"Model folder [home]: ","Složka modelů [domovská]: ")).strip()
    rows,partial=ai_models.scan_gguf(Path(root).expanduser() if root else Path.home())
    rows=ai_runtime.preferred(rows)
    if not rows:
        raise ValueError("No valid GGUF models found")
    print(data_ui.render("SELECT GGUF",("#","Model","Size"),
        [(i,r[0],ai_models.size_label(r[2])) for i,r in enumerate(rows,1)],theme))
    if partial:
        print(tr(lang,"Scan limited; try specific folder.","Omezená inventura; zadej konkrétní složku."))
    choice=input(tr(lang,"Model [1, Enter] / 0 cancel: ","Model [1, Enter] / 0 zrušit: ")).strip() or "1"
    if choice=="0":
        return
    if not choice.isascii() or not choice.isdigit() or not 1<=int(choice)<=len(rows):
        raise ValueError("Invalid model")
    row=rows[int(choice)-1]
    threads=min(4,os.cpu_count() or 1)
    print(data_ui.pairs("LOCAL AI CONFIG",[
        ("Model",row[0]),("Threads",threads),("Context",2048),("Bind","127.0.0.1"),
        ("API","Private session / random port"),("Mode","DIRECT / NO THINKING REQUESTED")],theme,lang))
    if input(tr(lang,"Start model? [y/N]: ","Spustit model? [a/N]: ")).strip().lower() not in (("a","ano") if lang=="cs" else ("y","yes")):
        return
    print(tr(lang,"Loading model...","Načítám model..."),flush=True)
    runtime.start(row[1],threads=threads,context=2048)
    print(tr(lang,"Local AI ready.","Lokální AI připravena."))
    print("Reasoning: "+(" ".join(runtime.reasoning_flags) if runtime.reasoning_flags else "CLI flag not available; request-level off"))

def menu(lang,theme,cache,state):
    tr=menus.tr
    with ai_runtime.Runtime() as runtime:
        while True:
            status="RUNNING" if runtime.running else "STOPPED"
            model=runtime.model.name if runtime.model is not None and runtime.running else "-"
            choices=[("1",tr(lang,"Select and start model","Vybrat a spustit model")),
                     ("2",tr(lang,"Stop local model","Zastavit místní model")),
                     ("3",tr(lang,"AI Commander / chat","AI Commander / chat")),
                     ("4",tr(lang,"Benchmark","Test rychlosti")),
                     ("5",tr(lang,"Runtime status","Stav AI enginu")),
                     ("0",tr(lang,"Back (stops local model)","Zpět (zastaví model)"))]
            used,choice=bios.choose("LOCAL AI RUNTIME",choices,theme,status+" | "+model)
            if not used:
                menus.heading("LOCAL AI RUNTIME | "+status,theme)
                for number,label in choices:
                    menus.option(number,label,theme)
                menus.finish(theme)
                choice=input("> ").strip()
            if choice in ("","0","00"):
                return
            try:
                if choice=="1":
                    if runtime.running:
                        raise ValueError("Stop the current model first")
                    start(runtime,lang,theme)
                    if runtime.running:
                        ai_commander.run(runtime,lang,theme,cache,state)
                elif choice=="2":
                    runtime.stop()
                    print("STOPPED")
                elif choice=="3":
                    if not runtime.running:
                        raise ValueError("Start a local model first")
                    ai_commander.run(runtime,lang,theme,cache,state)
                elif choice=="4":
                    text,speed,rate=runtime.complete(
                        "Napiš česky šest krátkých vět o Linuxu, bez seznamu.",max_tokens=128)
                    print(data_ui.pairs("AI BENCHMARK",[("Output",text),
                        ("Generation tok/s",None if speed is None else f"{speed:.1f}"),
                        ("End-to-end tok/s",None if rate is None else f"{rate:.1f}")],theme,lang))
                elif choice=="5":
                    print(data_ui.pairs("AI RUNTIME",[("State",status),("Model",model),
                        ("Local port",runtime.port if runtime.running else None),
                        ("Process RSS",ai_models.size_label(runtime.rss()))],theme,lang))
                else:
                    continue
            except (OSError,ValueError,RuntimeError,KeyError,TypeError,http.client.HTTPException) as exc:
                print(tr(lang,"AI error: ","Chyba AI: ")+data_ui.value_text(exc))
            menus.pause(lang)
