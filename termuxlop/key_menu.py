# SPDX-License-Identifier: GPL-3.0-only
"""Interactive key management; all unlocks explicitly requested by the user."""
from . import data_ui, menus, secure_access, tools
from .key_agent import LIFETIMES
from .i18n import confirmation_token, t

def menu(agent,lang,theme):
    while True:
        try:
            profiles=tools.read_profiles("servers")
            available,rows=agent.status(profiles)
            data_ui.clear()
            print(data_ui.pairs(t(lang, 'key_menu.ssh_key_manager'),[
                ("SSH agent", ("PRIVATE" if agent.owned else "EXTERNAL") if available else "UNAVAILABLE"),
                (t(lang, 'key_menu.new_key_lifetime'),f"{agent.minutes} min")
            ],theme,lang))
            print(data_ui.render(t(lang, 'key_menu.server_keys'),("#",t(lang, 'key_menu.server'),t(lang, 'key_menu.key_state')),rows,theme))
            print(t(lang, 'key_menu.external_keys_are_never_changed_only_selected'))
            print(t(lang, 'key_menu.locking_keys_prevents_new_authentication_not_existing'))
            for n,message_id in (("1",'key_menu.unlock_key'),
                            ("2",'key_menu.unlock_all_configured_keys'),
                            ("3",'key_menu.lock_key'),
                            ("4",'key_menu.lock_all_private_agent_keys'),
                            ("5",'key_menu.set_lifetime_for_future_unlocks'),
                            ("6",'key_menu.generate_encrypted_key'),
                            ("7",'key_menu.unlock_generated_key'),
                            ("8",'key_menu.install_public_key_and_assign_profile'),
                            ("9",'key_menu.verify_and_assign_existing_key'),
                            ("0",'common.back')):
                menus.option(n,t(lang, message_id),theme)
            choice=input("> ").strip()
            if choice in ("","0","00"):
                return
            if choice=="5":
                value=input("5 / 15 / 30 / 60 min: ").strip()
                if value in tuple(map(str,LIFETIMES)):
                    agent.set_lifetime(int(value))
                continue
            if choice == "6":
                name = input(t(lang, 'key_menu.new_key_name')).strip()
                if not name:
                    continue
                print(t(lang, 'key_menu.choose_a_strong_non_empty_passphrase'))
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
            print(t(lang, 'key_menu.ok') if ok else t(lang, 'key_menu.not_completed_check_key_and_agent_status'))
            menus.pause(lang)
        except (ValueError,OSError,KeyError,TypeError) as exc:
            print(t(lang, 'common.error_prefix')+data_ui.value_text(exc))
            menus.pause(lang)


def managed_action(agent, profiles, choice, lang):
    names = secure_access.names()
    if not names:
        print(t(lang, 'key_menu.no_generated_keys'))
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
        print(t(lang, 'key_menu.create_a_server_profile_first'))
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
        print(t(lang, 'key_menu.only_the_public_key_is_installed_verify'))
    else:
        print(t(lang, 'key_menu.verify_key_only_login_and_then_save'))
    answer = input(t(lang, 'key_menu.type_token_to_continue', token=confirmation_token(lang))).strip()
    if answer != confirmation_token(lang):
        return None
    from .key_agent import Agent
    if isinstance(agent,Agent) and agent.vault and agent.vault.path == secure_access.key_path(name):
        agent = agent.vault.agent
    updated = secure_access.provision(agent, profile, name, deploy=choice == "8")
    if tools.read_profiles("servers") != profiles:
        raise ValueError(t(lang, 'key_menu.profiles_changed_retry_assignment'))
    changes = list(profiles)
    changes[index] = updated
    tools.write_profiles("servers", changes)
    return True
