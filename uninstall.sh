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
for file in __init__.py __main__.py banner.py config.py tools.py menus.py docker.py docker_list.py ssh_session.py docker_ui.py bios.py monitor.py control.py secure_access.py; do
    rm -f -- "$app/$file"
done
rm -f -- "$HOME/.local/share/termuxlop/REVISION"
echo "Launcher and program removed. User settings and SSH keys retained."
