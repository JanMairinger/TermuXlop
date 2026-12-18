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
# Verify required input files before replacing any installed module.
files="__init__.py __main__.py ai_commander.py ai_diagnostics.py ai_discovery.py \
    ai_local_menu.py ai_menu.py ai_models.py ai_router.py ai_runtime.py \
    banner.py catalog.py hub.py i18n.py onboarding.py vault.py neon.py bios.py config.py control.py dashboard_extra.py \
    dashboard_live.py data_ui.py docker.py docker_list.py docker_ui.py \
    docker_views.py docker_web.py infra_memory.py infra_menu.py key_agent.py key_menu.py \
    menus.py monitor.py network_views.py secure_access.py ssh_session.py \
    tools.py"
for file in $files; do
    test -f "$src/termuxlop/$file" || { echo "Missing program file: $file" >&2; exit 1; }
done
python -I -B - "$src" <<'PYTHON'
import sys
sys.path.insert(0, sys.argv[1])
from termuxlop.i18n import validate
for locale in ("en", "cs"):
    validate(locale, complete=True)
PYTHON
mkdir -p "$app/termuxlop/locales"
for locale in en cs; do
    install -m 644 "$src/termuxlop/locales/$locale.json" "$app/termuxlop/locales/$locale.json"
done
for file in $files; do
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
