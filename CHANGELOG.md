# Changelog

## 0.6.0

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
- On Linux x86-64, a real llama.cpp b13026 process loaded Gemma 3 270M IT.
  Verified GGUF discovery, model inventory, authenticated streaming chat,
  a confirmed local RAM read, refusal of a restart request, and process cleanup.
  This does not establish compatibility with every GGUF.
- On Android 14 (aarch64) in Termux, Gemma 3 1B IT Q4_K_M loaded and
  produced a streamed chat reply; a local RAM read required confirmation and
  returned measured device data. The app reported 0.1 tokens/s on one short
  prompt. Local AI remains experimental; no performance guarantee.
- Gitea import passed against a disposable private repository using real
  Gitea, Docker and OpenSSH, including an offline lookup and cache preservation
  after a failed refresh.
- The standalone AI endpoint listing does not support API-key authentication;
  the app-managed local runtime is authenticated and uses a separate path.
- Gitea repository names are matched to Gitea's lowercase storage layout.
  Git branch names retain their original case.
