# SPDX-License-Identifier: GPL-3.0-only
"""Local model runtime manager; process lifetime is scoped to the AI menu."""
import http.client
import os
from pathlib import Path
from . import ai_models, ai_runtime, ai_commander, bios, data_ui, menus
from .i18n import affirmative_answers, t

def start(runtime,lang,theme):
    root=input(t(lang, 'ai.local.model_folder_home')).strip()
    rows,partial=ai_models.scan_gguf(Path(root).expanduser() if root else Path.home())
    rows=ai_runtime.preferred(rows)
    if not rows:
        raise ValueError("No valid GGUF models found")
    print(data_ui.render("SELECT GGUF",("#","Model","Size"),
        [(i,r[0],ai_models.size_label(r[2])) for i,r in enumerate(rows,1)],theme))
    if partial:
        print(t(lang, 'ai.local.scan_limited_try_specific_folder'))
    choice=input(t(lang, 'ai.local.model_1_enter_0_cancel')).strip() or "1"
    if choice=="0":
        return
    if not choice.isascii() or not choice.isdigit() or not 1<=int(choice)<=len(rows):
        raise ValueError("Invalid model")
    row=rows[int(choice)-1]
    threads=min(4,os.cpu_count() or 1)
    print(data_ui.pairs("LOCAL AI CONFIG",[
        ("Model",row[0]),("Threads",threads),("Context",2048),("Bind","127.0.0.1"),
        ("API","Private session / random port"),("Mode","DIRECT / NO THINKING REQUESTED")],theme,lang))
    if input(t(lang, 'ai.local.start_model_y_n')).strip().lower() not in affirmative_answers(lang):
        return
    print(t(lang, 'ai.local.loading_model'),flush=True)
    runtime.start(row[1],threads=threads,context=2048)
    try:
        ai_runtime.remember_model(row[1])
    except (OSError,ValueError):
        print(t(lang, 'ai.local.model_preference_could_not_be_saved'))
    print(t(lang, 'ai.local.local_ai_ready'))
    print("Reasoning: "+(" ".join(runtime.reasoning_flags) if runtime.reasoning_flags else "CLI flag not available; request-level off"))

def quick_start(runtime,lang,theme,cache,state):
    if not runtime.running:
        path=ai_runtime.quick_model()
        print(data_ui.pairs("QUICK START",[("Model",path.name),("Context",2048),
             ("Threads",min(4,os.cpu_count() or 1)),("Bind","127.0.0.1")],theme,lang))
        print(t(lang, 'ai.local.loading_model'),flush=True)
        runtime.start(path,threads=min(4,os.cpu_count() or 1),context=2048)
        try:
            ai_runtime.remember_model(path)
        except (OSError,ValueError):
            print(t(lang, 'ai.local.model_preference_could_not_be_saved'))
    ai_commander.run(runtime,lang,theme,cache,state)

def menu(lang,theme,cache,state,quick=False):
    with ai_runtime.Runtime() as runtime:
        if quick:
            try:
                quick_start(runtime,lang,theme,cache,state)
            except (OSError,ValueError,RuntimeError,KeyError,TypeError,http.client.HTTPException) as exc:
                print(t(lang, 'ai_commander.ai_error')+data_ui.value_text(exc))
            menus.pause(lang)
            return
        while True:
            status="RUNNING" if runtime.running else "STOPPED"
            model=runtime.model.name if runtime.model is not None and runtime.running else "-"
            choices=[("1",t(lang, 'ai.local.select_and_start_model')),
                     ("2",t(lang, 'ai.local.stop_local_model')),
                     ("3",t(lang, 'ai.local.ai_commander_chat')),
                     ("4",t(lang, 'ai.local.benchmark')),
                     ("5",t(lang, 'ai.local.runtime_status')),
                     ("6",t(lang, 'ai.local.quick_start_preferred_model_chat')),
                     ("0",t(lang, 'ai.local.back_stops_local_model'))]
            used,choice=bios.choose(t(lang, 'ai.local.local_ai_runtime'),choices,theme,status+" | "+model,lang=lang)
            if not used:
                menus.heading(t(lang, 'ai.local.local_ai_runtime_2')+status,theme)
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
                elif choice=="6":
                    quick_start(runtime,lang,theme,cache,state)
                elif choice=="5":
                    print(data_ui.pairs("AI RUNTIME",[("State",status),("Model",model),
                        ("Local port",runtime.port if runtime.running else None),
                        ("Process RSS",ai_models.size_label(runtime.rss()))],theme,lang))
                else:
                    continue
            except (OSError,ValueError,RuntimeError,KeyError,TypeError,http.client.HTTPException) as exc:
                print(t(lang, 'ai_commander.ai_error')+data_ui.value_text(exc))
            menus.pause(lang)
