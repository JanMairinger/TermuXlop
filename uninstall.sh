#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -eu
: "${PREFIX:?Run this uninstaller in Termux}"
launcher="$PREFIX/bin/termuxlop"
if [ -e "$launcher" ] || [ -L "$launcher" ]; then
    if [ -L "$launcher" ] || ! grep -Fxq '# TermuXlop managed launcher' "$launcher"; then
        echo "Refusing to remove an unrelated launcher." >&2
        exit 1
    fi
    rm -- "$launcher"
fi
app="$HOME/.local/share/termuxlop/termuxlop"
for file in __init__.py __main__.py ai_commander.py ai_diagnostics.py ai_discovery.py \
    ai_local_menu.py ai_menu.py ai_models.py ai_router.py ai_runtime.py \
    banner.py catalog.py hub.py i18n.py onboarding.py vault.py neon.py bios.py config.py control.py dashboard_extra.py \
    dashboard_live.py data_ui.py docker.py docker_list.py docker_ui.py \
    docker_views.py docker_web.py infra_memory.py infra_menu.py key_agent.py key_menu.py \
    menus.py monitor.py network_views.py secure_access.py ssh_session.py \
    tools.py; do
    rm -f -- "$app/$file"
done
for locale in en cs; do
    rm -f -- "$app/locales/$locale.json"
done
rmdir -- "$app/locales" 2>/dev/null || true
rm -f -- "$HOME/.local/share/termuxlop/REVISION"
echo "Launcher and program removed. User settings and SSH keys retained."
