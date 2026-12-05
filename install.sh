#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -eu
src="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
command -v python >/dev/null || { echo "Install Python first: pkg install python"; exit 1; }
: "${PREFIX:?Run this installer in Termux}"
app="$HOME/.local/share/termuxlop"
launcher="$PREFIX/bin/termuxlop"
if [ -e "$launcher" ] || [ -L "$launcher" ]; then
    if [ -L "$launcher" ] || ! grep -Fxq '# TermuXlop managed launcher' "$launcher"; then
        echo "Refusing to overwrite an unrelated launcher: $launcher" >&2
        exit 1
    fi
fi
mkdir -p "$app/termuxlop"
for file in __init__.py __main__.py banner.py config.py tools.py menus.py docker.py docker_list.py ssh_session.py docker_ui.py bios.py monitor.py control.py secure_access.py; do
    install -m 644 "$src/termuxlop/$file" "$app/termuxlop/$file"
done
if command -v git >/dev/null && git -C "$src" rev-parse HEAD > "$app/REVISION.tmp" 2>/dev/null; then
    mv -f -- "$app/REVISION.tmp" "$app/REVISION"
else
    rm -f -- "$app/REVISION.tmp" "$app/REVISION"
fi
tmp="$(mktemp "$PREFIX/bin/.termuxlop.XXXXXX")"
trap 'rm -f -- "$tmp"' EXIT
{
    printf '#!%s/bin/sh\n' "$PREFIX"
    printf '%s\n' '# TermuXlop managed launcher'
    printf '%s\n' 'cd "$HOME/.local/share/termuxlop" || exit 1' 'exec python -m termuxlop "$@"'
} > "$tmp"
chmod 755 "$tmp"
mv -f -- "$tmp" "$launcher"
echo "Installed. Start with: termuxlop"
