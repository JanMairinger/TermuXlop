#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -eu
src="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
command -v python >/dev/null || { echo "Install Python first: pkg install python" >&2; exit 1; }
: "${PREFIX:?Run this script in Termux}"
python -I -B "$src/scripts/manage_install.py" install
echo "Installed. Start with: termuxlop"
