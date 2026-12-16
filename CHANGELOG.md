# Changelog

## 0.12.0

- Optional Czech and English setup wizard, offline demo, local dependency
  checks and confirmed SSH and Docker diagnostics. Reopen with action 17.

## 0.11.0

- Open a published Docker web app through a temporary loopback SSH tunnel from
  container details or after deployment. Choose an alternate phone port if busy.
- Follow live Docker logs and remove ANSI sequences across streamed chunks.

## 0.10.0

- Improved Czech navigation, AI, Docker and SSH vault prompts in plain and curses modes.

- Docker manager action 14 adds five Docker Hub templates, loopback publishing,
  a command preview, explicit deployment confirmation and a running-state check.

## 0.9.1

- Secure Vault with verified enrollment, remembered idle timeout, and an isolated SSH agent.
- Direct connection for enrolled servers in Server Hub, key state indicators and L to lock.

## 0.9.0

- Server Hub with favorites, groups, tags and filtered SSH selection.
- Search main actions with / in curses and plain mode.
- In-memory 24-hour monitoring summaries and optional Termux:API alerts.

## 0.8.2

- New X emblem, single-line mobile wordmark and vector logo in assets/TermuXlop.svg.

## 0.8.1

- Responsive Hi-Tech wordmark with a contrasting X, stacked mobile lettering and a mixed-case header. Retro is unchanged.

## 0.8.0

- Hi-Tech startup animation takes about half a second. Press any key to skip or set `TERMUXLOP_ANIMATION=0`.
- G switches between meters and CPU, memory and disk history. A cycles automatic refresh (5, 15, 30, 60 seconds or off). R refreshes once. History holds up to 60 samples per server in memory. Dots mark missing readings.
- ! cycles through current alerts across all pages. Critical readings (90% or higher) come first, then SSH failures, then warnings (80% or higher). Alerts clear on recovery and stay inside the dashboard.
- The Hi-Tech AI tab offers seven direct shortcuts (1–7) and checks for llama-server locally. Opening the tab does not load a model or query a remote service.

## 0.7.0

- Hi-Tech dashboard with responsive server cards, snapshot times and colored meters.
- New terminal banner, menus and palette. Retro preserves the ice-blue setting.
- Filter numbered profile lists with /text. Clear with / or cancel with Enter.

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
