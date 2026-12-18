# SPDX-License-Identifier: GPL-3.0-only
"""BIOS AI inventory. All network checks are explicit."""
from pathlib import Path
from . import ai_models as models, bios, data_ui, menus, tools, ai_local_menu, infra_menu
from .i18n import affirmative_answers, t

def kind_choice(lang):
    value=input(t(lang, 'ai.menu.provider_choices')).strip()
    return {"1":"ollama","2":"openai"}.get(value)

def show_models(title,status,rows,theme,lang):
    print(data_ui.pairs(title,[(t(lang, 'ai.menu.api_status'),status),
                              (t(lang, 'ai.menu.models_listed'),len(rows) if status=="OK" else "N/A")],theme,lang))
    if status=="OK":
        data_ui.browse(t(lang, 'ai.menu.advertised_models'),
                       ("Model",t(lang, 'ai.menu.size'),"Quant."),
                       [(name,models.size_label(size),quant) for name,size,quant in rows],theme,lang)
        print(t(lang, 'ai.menu.listed_does_not_guarantee_loaded_or_inference'))
    else:
        print(t(lang, 'ai.menu.check_api_permissions_ssh_keys_and_port'))

def local_files(lang,theme):
    print(data_ui.render(t(lang, 'ai.menu.local_engines'),("Engine",t(lang, 'ai.menu.path')),models.local_engines(),theme))
    root=input(t(lang, 'ai.menu.model_directory_home')).strip()
    rows,partial=models.scan_gguf(Path(root).expanduser() if root else Path.home())
    data_ui.browse(t(lang, 'ai.menu.local_gguf'),("Model",t(lang, 'ai.menu.size'),t(lang, 'ai.menu.header'),t(lang, 'ai.menu.path')),
                   [(name,models.size_label(size),status,path) for name,path,size,status in rows],theme,lang)
    print(t(lang, 'ai.menu.files_found')+str(len(rows)))
    if partial:
        print(t(lang, 'ai.menu.scan_limited_try_a_specific_model_folder'))
    print(t(lang, 'ai.menu.gguf_header_only_runtime_compatibility_not_tested'))

def local_api(lang,theme):
    kind=kind_choice(lang)
    if not kind:
        return
    default=11434 if kind=="ollama" else 8080
    port=tools.port(input(t(lang, 'ai.menu.local_port')+f" [{default}]: ").strip() or default)
    p=dict(name="Local",kind=kind,url=f"http://127.0.0.1:{port}")
    show_models(t(lang, 'ai.menu.local_api'),*models.direct_models(p),theme,lang)

def ssh_api(lang,theme):
    profiles=tools.read_profiles("servers")
    if not profiles:
        print(t(lang, 'ai.menu.add_an_ssh_profile_first'))
        return
    i=menus.index_for(profiles,lang)
    if i is None:
        return
    kind=kind_choice(lang)
    if not kind:
        return
    default=11434 if kind=="ollama" else 8080
    port=tools.port(input(t(lang, 'ai.menu.remote_localhost_port')+f" [{default}]: ").strip() or default)
    p=profiles[i]
    show_models(p["name"]+" / SSH / "+str(port),*models.remote_models(p,kind,port),theme,lang)

def endpoints(lang,theme):
    while True:
        rows=models.read_endpoints()
        print(data_ui.render("AI API PROFILES",("#","Name","API","URL"),
                             [(i,p["name"],p["kind"],p["url"]) for i,p in enumerate(rows,1)],theme))
        choice=input(t(lang, 'ai.menu.profile_choices')).strip()
        if choice in ("","0"):
            return
        if choice=="2":
            kind=kind_choice(lang)
            if kind:
                name=input(t(lang, 'ai.menu.name')).strip()
                url=input(t(lang, 'ai.menu.base_url_no_credentials')).strip()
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
        elif input(t(lang, 'common.delete_profile_confirm')).strip().lower() in affirmative_answers(lang):
            del rows[i]
            models.write_endpoints(rows)

def menu(lang,theme,cache=None,state=None):
    cache={} if cache is None else cache
    state={} if state is None else state
    choices=[("1",t(lang, 'ai.menu.local_gguf_files_and_engines')),
             ("2",t(lang, 'ai.menu.local_model_api')),
             ("3",t(lang, 'ai.menu.remote_model_api_via_ssh')),
             ("4",t(lang, 'ai.menu.direct_api_profiles_vpn_https')),
             ("5",t(lang, 'ai.menu.local_ai_runtime_commander')),
             ("6",t(lang, 'ai.menu.quick_ai_chat')),
             ("7",t(lang, 'ai.menu.infrastructure_memory_git')),
             ("0",t(lang, 'common.back'))]
    while True:
        used,choice=bios.choose(t(lang, 'ai.menu.ai_model_manager'),choices,theme,
            t(lang, 'ai.menu.local_inference_read_only_tools_no_cloud'),lang=lang)
        if not used:
            menus.heading(t(lang, 'ai.menu.ai_model_manager'),theme)
            for number,label in choices:
                menus.option(number,label,theme)
            menus.finish(theme)
            choice=input("> ").strip()
        if choice in ("","0","00"):
            return
        launch(choice,lang,theme,cache,state)


def center_options(lang):
    return [
        ("C6",t(lang, 'ai.menu.quick_chat')),
        ("C5",t(lang, 'ai.menu.local_runtime')),
        ("C1",t(lang, 'ai.menu.gguf_engines')),
        ("C2",t(lang, 'ai.menu.local_api_2')),
        ("C3",t(lang, 'ai.menu.api_via_ssh')),
        ("C4",t(lang, 'ai.menu.api_profiles')),
        ("C7",t(lang, 'ai.menu.memory_git')),
    ]


def launch(choice,lang,theme,cache,state):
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
            print(t(lang, 'common.error_prefix')+data_ui.value_text(exc))
        menus.pause(lang)
