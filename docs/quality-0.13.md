# TermuXlop 0.13.0: release-readiness review

Scope: static defensive review against `432b125284242ac447f8c29ec1a25bc67add590e`
and localization regressions. No production hosts, real credentials or remote
security probes were used. This is not a claim that the app is free of vulnerabilities.

## Previous PRs

| PR | Decision | Evidence on reviewed main |
| --- | --- | --- |
| [#1](https://github.com/JanMairinger/TermuXlop/pull/1) | Superseded; do not merge. | `monitor.py` already caps each captured stream to 64 KiB, bounds the batch to 15 seconds and kills/reaps expired children; `tests/test_monitor.py` covers the limits and cleanup. |
| [#3](https://github.com/JanMairinger/TermuXlop/pull/3) | Superseded; do not merge. | `key_agent.py`, `key_menu.py`, `secure_access.py` and `vault.py` provide the newer workflow, including separate agent state, encrypted keys and a 15-minute default for ordinary key unlocks. The old PR's eight-hour default should not replace this. |

Neither PR, [independent testing issue #6](https://github.com/JanMairinger/TermuXlop/issues/6),
nor the published release was changed.

## SSH / Vault review

- **Verified in code:** interactive SSH asks about new host keys; noninteractive
  monitoring, AI diagnostics, inventory and key-only verification use
  `StrictHostKeyChecking=yes` with `BatchMode=yes`. Independently verify the
  fingerprint at first use. Forwarding is off by default; explicitly requested
  tunnels and session reuse are separate flows.
- **Verified in code and test fixtures:** Docker mutations show the action/target
  and require exact YES/ANO; Vault enrollment sends only the public key and
  verifies key-only access before storing the key assignment. Localization keeps
  these tokens in code and preserves existing defaults and accepted answers.
- **Medium, availability:** finite interactive Docker commands do not all enforce
  an overall command deadline (`docker_list.py`, `docker.py`). An SSH keepalive
  is not a command timeout. Add a total deadline for finite commands in a
  separate change, preserving intentional live logs and interactive prompts.
- **Medium, operational:** installer preflight now verifies the input files and
  both catalogs before touching the installed copy. Actual file copy is still
  in-place; interruption or filesystem failure can leave mixed code. Reinstall
  the reviewed previous commit using the rollback steps below. Transactional
  program activation is a separate change.
- **Low, confidentiality/UX:** Docker logs are terminal-sanitized, not secret
  redacted. Saved-command secret detection is heuristic. A Vault lock prevents
  new use through the app; it does not terminate existing SSH connections or
  revoke remote keys. An abrupt app termination can leave an agent key until its
  configured lifetime cap. See [SECURITY.md](../SECURITY.md); avoid collecting
  sensitive output, and use short sessions with explicit disconnects.

## Safe Android smoke (separate from normal settings)

This procedure is for the localization-only PR #9. For the stacked installer
and Docker changes, use the [stability candidate smoke](stability-0.13.md#android-smoke).
The version string remains `0.12.0` until a release is approved. Verify the
exact PR #9 checkout inside the QA subshell using `REVISION`.

Use a fresh shell in Termux with `bash`, `git`, and `python` already installed.
This uses a temporary HOME and fake PREFIX to avoid replacing your normal launcher
or copying any settings, real keys or Vault. Use the reviewed PR head SHA when
prompted, not an unreviewed newer branch tip.

```bash
(
  set -eu
  real_prefix="$PREFIX"
  base="$(mktemp -d "$PREFIX/tmp/termuxlop-qa.XXXXXX")"
  git clone --single-branch --branch feature/0.13.0-i18n \
    https://github.com/JanMairinger/TermuXlop.git "$base/src"
  printf 'Reviewed head SHA: '; read -r sha
  test "$(git -C "$base/src" rev-parse HEAD)" = "$sha"
  mkdir -p "$base/home" "$base/prefix/bin"
  ln -s "$real_prefix/bin/sh" "$base/prefix/bin/sh"
  export HOME="$base/home" XDG_CONFIG_HOME="$base/home/.config"
  export PREFIX="$base/prefix"
  unset SSH_AUTH_SOCK SSH_AGENT_PID
  bash "$base/src/install.sh"
  cd "$base"
  test "$(cat "$HOME/.local/share/termuxlop/REVISION")" = "$sha"
  "$PREFIX/bin/termuxlop" --version
  "$PREFIX/bin/termuxlop"
)
```

Choose Czech, run the offline demo, and switch between Hi-Tech, Retro and plain
(`TERM=dumb` if needed). Verify the profile survives relaunch and test English the
same way. Open Server Hub, Docker, AI and Vault without adding real targets;
cancel prompts. Do not reset the existing Vault. Linux PTY tests are not a
substitute for this Android check.

**Rollback:** in the same scope as the installation, run `bash install.sh` from
the known-good checkout (for this comparison: pinned `432b125284242ac447f8c29ec1a25bc67add590e`).
That restores previous program files without touching settings, SSH keys, or the
Vault. An older installer may leave unused locale files; this PR's uninstaller
removes its own catalogs. Never delete or overwrite the user's configuration
directory as part of rollback.

## Local evidence for this change

- `python3 -m unittest discover -s tests -v`: 201 cases; 200 pass locally.
  `test_private_agent_integration` cannot open a Unix socket in this sandbox.
  The identical failure occurs at the reviewed main commit in the same runner;
  run the unchanged test on GitHub Actions for the real local-agent check.
- `python3 scripts/check_secrets.py`, `bash -n install.sh uninstall.sh` and
  `git diff --check` passed. Python source also parses with Python 3.10 syntax.
- Isolated Linux PTY: Czech and English each launched and exited via the installed
  launcher from a different directory in plain (36 columns), Hi-Tech and Retro
  (42 columns). Installed actual 0.12.0 source, upgraded to the candidate,
  rolled back to 0.12.0 and uninstalled. Fixture settings, key and Vault bytes
  survived the upgrade; settings and key bytes survived rollback and uninstall.
  The automated installer test checks Vault preservation through uninstall.
- Not verified: physical Android/Termux, real remotes, and independent feedback
  on issue #6. All security review findings above remain visible for follow-up.
