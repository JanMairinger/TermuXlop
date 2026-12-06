# Changelog

## 0.6.0rc13 — release candidate

- SSH: a single key manager for existing keys and generated encrypted Ed25519 keys.
  Selected keys use a private agent; the inherited agent is not modified.
  Unlocks default to 15 minutes. A public key can be installed after confirmation,
  and the profile is saved only after key-only authentication succeeds.
- Monitoring: responsive tables, a live dashboard, and a 64 KiB cap per captured
  SSH monitoring stream. An incomplete reading is not shown as a successful snapshot.
- Docker: compact and wide tables, local pagination, and explicitly confirmed
  start, stop and restart actions. Displaying a table does not change containers.
- AI and infrastructure previews: inspect explicitly configured model endpoints,
  run a compatible local model, and compare a read-only Docker inventory with a
  manifest imported from GitHub or Gitea. No model, account, or repository is
  required to use the core toolkit.
- Installation: the Termux launcher receives all runtime modules. Reinstall and
  uninstall preserve user settings and SSH keys. Updates remain manual.

### Validation scope

- Automated checks cover argument construction, output limits, confirmations,
  SSH-agent isolation, and install/reinstall/uninstall with temporary fixtures.
- The SSH session flow was tested on Android/Termux with a disposable SSH
  account: generate, unlock, lock, provision, and reconnect with the saved profile
  without entering either the account password or the key passphrase.
- Optional AI and infrastructure integrations need live compatibility testing
  with a supported local model and disposable repositories. Do not treat
  automated fixtures as proof of compatibility with an arbitrary model or host.
