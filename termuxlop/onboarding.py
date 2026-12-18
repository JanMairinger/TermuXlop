# SPDX-License-Identifier: GPL-3.0-only
"""Optional first-run checklist. Only explicit actions contact a server."""
import shutil
import subprocess
from . import data_ui, menus, tools, vault, monitor
from .i18n import t


def dependencies(lang):
    commands = ("ssh", "ssh-keygen", "ssh-agent", "ssh-add", "ssh-copy-id")
    missing = [command for command in commands if not shutil.which(command)]
    if missing:
        print(t(lang, 'onboarding.missing_ssh_tools')+", ".join(missing))
        print("pkg install openssh")
    else:
        print("✓ OpenSSH")
    optional = [pkg for cmd,pkg in (("git","git"),("ip","iproute2"),
                ("termux-notification","termux-api")) if not shutil.which(cmd)]
    if optional:
        print(t(lang, 'onboarding.optional_packages')+", ".join(optional))


def demo(lang,theme):
    tick = 0
    while True:
        data_ui.clear()
        menus.heading(t(lang, 'onboarding.demo_simulated_data'),theme)
        values = [("Web",24+tick*9%50,42,36),("DB",41+tick*7%40,78,92)]
        for name,cpu,ram,disk in values:
            print(name+"  ·  "+("OK" if disk<90 else t(lang, 'onboarding.disk_almost_full')))
            for label,value in (("CPU",cpu),("RAM",ram),("DSK",disk)):
                print(f"  {label}  {monitor.meter(value,12)}  {value}%")
        print(t(lang, 'onboarding.offline_demo_no_servers_are_saved'))
        key = input(t(lang, 'onboarding.r_refresh_enter_back')).strip().lower()
        if key!="r":
            return
        tick += 1


def add_server(lang):
    print(t(lang, 'onboarding.enter_a_server_you_manage_leave_the'))
    candidate = menus.edit_entry("servers",lang)
    print(f'{candidate["name"]} · {candidate["user"]}@{candidate["host"]}:{candidate["port"]}')
    if input(t(lang, 'onboarding.save_profile_y_n')).strip().lower() not in ("a","ano","y","yes"):
        return
    profiles = tools.read_profiles("servers")
    if candidate in profiles:
        print(t(lang, 'onboarding.already_saved'))
        return
    tools.write_profiles("servers",profiles+[candidate])
    print(t(lang, 'onboarding.saved_choose_3_to_test_ssh'))


def check(lang,agent,docker=False):
    profiles = tools.read_profiles("servers")
    if not profiles:
        print(t(lang, 'onboarding.add_a_server_with_option_1_first'))
        return
    i = menus.index_for(profiles,lang)
    if i is None:
        return
    p = profiles[i]
    print(f'{p["name"]} · {p["user"]}@{p["host"]}:{p["port"]}')
    print(t(lang, 'onboarding.verify_the_host_fingerprint_on_first_connection'))
    if input(t(lang, 'onboarding.connect_and_test_y_n')).strip().lower() not in ("a","ano","y","yes"):
        return
    if agent.vault.matches(p):
        agent.vault.unlock()
    args = tools.ssh_args(p)
    command = "docker version --format '{{.Server.Version}}'" if docker else "true"
    args = args[:1]+["-T","-o","ConnectTimeout=10"]+args[1:]+[command]
    try:
        # OpenSSH prompts use the controlling terminal. Never echo remote output.
        code = subprocess.run(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                              timeout=60,check=False).returncode
    except subprocess.TimeoutExpired:
        print(t(lang, 'onboarding.timed_out_check_the_address_vpn_and'))
        return
    if code==0:
        print("✓ "+("Docker" if docker else "SSH")+t(lang, 'onboarding.is_accessible'))
    elif code==255:
        print(t(lang, 'onboarding.ssh_failed_check_host_port_vpn_username'))
    elif docker:
        print(t(lang, 'onboarding.check_docker_installation_daemon_and_account_permissions'))
    else:
        print(t(lang, 'onboarding.remote_command_failed_check_shell_access'))


def run(data,agent,choose_theme):
    lang = data["language"]
    while True:
        theme = data["theme"]
        data_ui.clear()
        menus.heading(t(lang, 'app.getting_started'),theme)
        print(f'✓ {data["name"]} · {lang.upper()} · {theme}')
        dependencies(lang)
        for key,message_id in (("1",'onboarding.add_an_ssh_server'),
                          ("2",'onboarding.set_up_secure_vault'),
                          ("3",'onboarding.test_ssh_login'),
                          ("4",'onboarding.check_remote_docker'),
                          ("5",'onboarding.try_offline_demo'),
                          ("6",'onboarding.choose_theme'),
                          ("0",'onboarding.finish_skip')):
            menus.option(key,t(lang, message_id),theme)
        print(t(lang, 'onboarding.reopen_in_setup_17'))
        choice = input("> ").strip()
        if choice in ("","0","00"):
            return data
        try:
            if choice=="1":
                add_server(lang)
            elif choice=="2":
                if not tools.read_profiles("servers"):
                    print(t(lang, 'onboarding.use_option_1_to_add_a_server'))
                else:
                    vault.wizard(agent.vault,lang,theme)
            elif choice in ("3","4"):
                check(lang,agent,docker=choice=="4")
            elif choice=="5":
                demo(lang,theme)
                continue
            elif choice=="6":
                data = choose_theme(data)
                continue
            else:
                continue
        except (ValueError,OSError,TypeError,KeyError) as exc:
            print(t(lang, 'common.error_prefix')+data_ui.value_text(exc))
        menus.pause(lang)
