# TermuXlop 0.13.0: installation and recovery

This is the follow-up to [issue #10](https://github.com/JanMairinger/TermuXlop/issues/10),
stacked on the localization-only [PR #9](https://github.com/JanMairinger/TermuXlop/pull/9)
at `8d299940d47d514c7ab894c13c5ffbb0aaefbeb8`. It does not change the release
version, user settings or the legacy configuration format.

## Install, retry, roll back and uninstall

- Use `bash install.sh` from a reviewed checkout. A complete program copy,
  including both dictionaries, is staged and validated before the active
  launcher changes. The launcher switches with one rename in its own directory.
  Existing sessions keep their old program generation during an upgrade.
- After an interrupted update, run the launcher to check which build is active,
  then repeat `bash install.sh` from the same checkout. An interrupted staged
  write is discarded on retry. Do not remove settings, the Vault or SSH keys.
- Use one Termux `PREFIX` per `HOME`. Matching install/uninstall scripts exclude
  each other and release the lock when the process exits, including after a
  forced kill. A legacy installer does not participate in this lock: never run
  0.12.0 or the PR #9 installer concurrently with this installer/uninstaller.
- To roll back, re-run `bash install.sh` from the reviewed earlier checkout in
  the same scope. The legacy 0.12.0 commit used in testing is
  `432b125284242ac447f8c29ec1a25bc67add590e`. Exit the program before running a
  legacy installer. The old launcher and program layout remain compatible.
- To uninstall, first exit all TermuXlop sessions and close any TermuXlop tunnels
  you no longer want. Run `bash uninstall.sh` from this candidate checkout.
  The launcher is removed first; repeating the uninstall finishes cleanup after
  an interruption. Only managed program files are removed. A clean uninstall
  leaves the installer lock as an inert file. No settings, keys or Vault data are
  removed. Older uninstallers cannot clean up the new generated program copies.
- Old program generations are deliberately retained through upgrades so running
  sessions do not lose code. Repeating an identical install reuses its copy.
  Uninstall reclaims the generations; budget disk space for the staged copy and
  any earlier installed versions. A forced kill may also leave a small inactive
  `.termuxlop-activate-*` temporary launcher in `$PREFIX/bin`; do not execute it.
  The tested guarantee covers process interruption, not filesystem failure or
  physical loss of power.

## Docker command deadlines

| Operation | Local deadline, including authentication |
| --- | ---: |
| Finite reads: list, details, recent logs, stats, images, Compose, disk, host info, networks, volumes | 60 s |
| Confirmed start, stop, restart | 120 s |
| Confirmed catalog pull and start | 300 s |

Finite commands accept up to 8 MiB of standard output before stopping. Terminal
authentication and host-key prompts still work. Live log following and explicit
SSH tunnels are not subject to these finite command limits. Local SSH and
children in its process group are stopped on timeout or cancellation, with a
short cleanup grace. A local timeout or cancellation does **not** prove that
Docker stopped the operation on the server. Nothing is retried automatically:
read the current container state before deciding whether to repeat a mutation.
Unchanged existing host-key, sudo authorization, and exact YES/ANO confirmations
still apply. Log output is not secret redacted.

## Android smoke

Use a fresh Termux shell. This procedure does not copy or replace a normal
installation, settings, agent socket, private keys or Vault. Use the reviewed
**head SHA from the PR** when prompted. Inspect changes before running them.

```bash
(
  set -eu
  real_prefix="$PREFIX"
  base="$(mktemp -d "$PREFIX/tmp/termuxlop-qa.XXXXXX")"
  git clone --single-branch --branch feature/0.13.0-install-docker-stability \
    https://github.com/JanMairinger/TermuXlop.git "$base/src"
  printf 'Reviewed head SHA: '; read -r sha
  test "$(git -C "$base/src" rev-parse HEAD)" = "$sha"
  mkdir -p "$base/home" "$base/prefix/bin"
  ln -s "$real_prefix/bin/sh" "$base/prefix/bin/sh"
  export HOME="$base/home" XDG_CONFIG_HOME="$base/home/.config"
  export PREFIX="$base/prefix"
  unset SSH_AUTH_SOCK SSH_AGENT_PID
  bash "$base/src/install.sh"
  cat "$PREFIX/bin/termuxlop"
  test "$(cat "$HOME"/.local/share/termuxlop/program-generations-v1/build-*/REVISION)" = "$sha"
  "$PREFIX/bin/termuxlop"
  bash "$base/src/uninstall.sh"
  test ! -e "$PREFIX/bin/termuxlop"
)
```

A fresh isolated installation has one generation. Check its `REVISION`, not
just `--version`; the latter still says `0.12.0` before release approval.
Try the offline demo and Czech/English in the narrow terminal, then exit cleanly.
Do not connect to a real server for this smoke. Report the Android/Termux version,
tested SHA and any layout or startup failure without screenshots containing secrets.
