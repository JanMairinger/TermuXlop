# SPDX-License-Identifier: GPL-3.0-only
"""Infrastructure memory screens; all network operations explicit."""
from . import infra_memory as mem, tools, data_ui, menus, bios
from .i18n import affirmative_answers, t

def yes(lang,prompt):
    return input(prompt+t(lang, "common.yes_no_suffix")).strip().lower() in affirmative_answers(lang)

def overview(lang,theme):
    observed=mem.read("observed")
    documented=mem.read("documented")
    print(data_ui.pairs(t(lang, 'infra_menu.infrastructure_memory'),[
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
    print(t(lang, 'infra_menu.stored_snapshots_are_not_live_status_repository'))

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
    if yes(lang,t(lang, 'infra_menu.read_docker_inventories_and_save_privately')):
        mem.refresh(profiles)
        overview(lang,theme)

def sync(lang,theme):
    old=mem.read("documented")
    previous=old["repo"] if old and old["source"]=="GitHub documentation" else ""
    repo=input(t(lang, 'infra_menu.github_owner_repo')+(" ["+previous+"]" if previous else "")+": ").strip() or previous
    ref=input(t(lang, 'infra_menu.branch_or_commit_main')).strip() or "main"
    repo,ref=mem.repo_ref(repo,ref)
    print(data_ui.pairs("GITHUB READ ONLY",[("Repo",repo),("Ref",ref),("File",mem.MANIFEST)],theme,lang))
    if yes(lang,t(lang, 'infra_menu.import_documentation_via_existing_gh_login')):
        mem.sync(repo,ref)
        overview(lang,theme)

def sync_gitea(lang,theme):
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
    repo=input(t(lang, 'infra_menu.gitea_owner_repo')+(" ["+previous+"]" if previous else "")+": ").strip() or previous
    ref_default=old.get("ref","main")
    ref=input(t(lang, 'infra_menu.branch')+ref_default+"]: ").strip() or ref_default
    default=old.get("gitea_container","gitea")
    container=input(t(lang, 'infra_menu.gitea_docker_container')+default+"]: ").strip() or default
    mem.gitea_args(p,repo,ref,container)
    print(data_ui.pairs("GITEA / SSH READ ONLY",[
        ("SSH server",p["name"]),("Repository",repo),("Branch",ref),
        ("Docker",container),("File",mem.MANIFEST)],theme,lang))
    if yes(lang,t(lang, 'infra_menu.read_committed_inventory_from_gitea_and_store')):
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
        print(t(lang, 'infra_menu.no_matching_record_in_imported_documentation'))
    print(t(lang, 'infra_menu.saved_documentation_only_import_time_is_not'))

def differences(lang,theme):
    a,b=mem.read("observed"),mem.read("documented")
    if not a or not b:
        raise ValueError("An SSH snapshot and repository documentation are required")
    print(data_ui.pairs("COMPARE", [("SSH snapshot",a["checked"]),("Repository commit",b["commit"])],theme,lang))
    rows=mem.compare(a,b)
    if rows:
        data_ui.browse("DIFFERENCES",("Server","Container","Result","Note"),rows,theme,lang)
    else:
        print(t(lang, 'infra_menu.no_differences_in_compared_records'))
    print(t(lang, 'infra_menu.comparison_of_saved_data_only_not_current'))

def export(lang,theme):
    print(t(lang, 'infra_menu.warning_container_names_images_and_server_labels'))
    if yes(lang,t(lang, 'infra_menu.create_or_replace_local_export')):
        print("LOCAL FILE: "+str(mem.export_observed(mem.read("observed"))))

def menu(lang,theme):
    choices=[("1",t(lang, 'infra_menu.overview')),
        ("2",t(lang, 'infra_menu.refresh_ssh_inventory')),
        ("3",t(lang, 'infra_menu.read_stored_containers')),
        ("4",t(lang, 'infra_menu.import_github_documentation')),
        ("5",t(lang, 'infra_menu.compare_snapshots')),
        ("6",t(lang, 'infra_menu.export_local_manifest_no_upload')),
        ("7",t(lang, 'infra_menu.import_gitea_via_ssh')),
        ("8",t(lang, 'infra_menu.search_imported_documentation')),
        ("0",t(lang, 'common.back'))]
    while True:
        used,choice=bios.choose(t(lang, 'infra_menu.infrastructure_memory'),choices,theme,t(lang, 'infra_menu.local_git_read_only'),lang=lang)
        if not used:
            menus.heading(t(lang, 'infra_menu.infrastructure_memory'),theme)
            for number,label in choices:
                menus.option(number,label,theme)
            menus.finish(theme)
            choice=input("> ").strip()
        if choice in ("","0","00"):
            return
        action={"1":overview,"2":refresh,"3":inventory,"4":sync,"5":differences,"6":export,
                "7":sync_gitea,"8":lambda l,t:find_documented(input(t(lang, 'infra_menu.search')).strip(),l,t)}.get(choice)
        if action:
            try:
                action(lang,theme)
            except (OSError,ValueError,TypeError,KeyError) as exc:
                print(t(lang, 'infra_menu.infrastructure_error')+data_ui.value_text(exc))
            menus.pause(lang)
