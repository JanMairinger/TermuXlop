![TermuXlop](assets/TermuXlop.svg)

# TermuXlop

**Your terminal. Your rules.**

An independent open-source terminal toolkit for Android / Termux by [XLOP.cz](https://xlop.cz/).

**Project introduction (in Czech):** [TermuXlop on Xlop.cz](https://xlop.cz/termuxlop-terminalove-centrum-spravy-serveru/).

## Language / Jazyk

English and Czech are available at first launch. To switch later, open Setup → Profile (05), choose 1 for English and press Enter to keep your name. The choice persists after restart.

Při prvním spuštění vyber 2 pro češtinu. Jazyk změníš i později v Nastavení → Profil (05). V anglickém rozhraní vyber Setup → Profile. Stisknutím Enter ponecháš své jméno. Volba zůstane uložená i po restartu. Některé technické stavy, diagnostika a výstupy externích nástrojů mohou zůstat anglicky.

## 0.12.0 · Getting started

The optional first-run wizard checks local tools, helps add a server and enroll
its SSH key, and offers an offline demo and theme selection. SSH and Docker
tests require a selected server and confirmation. Docker is tested without
sudo. Press Enter or 0 to skip. Reopen from Setup → Getting started (17).

Průvodce se zobrazí po prvním nastavení jazyka a jména. Enter nebo 0 ho
přeskočí. Znovu ho otevřeš přes Nastavení → Průvodce nastavením (17).
Volbou 5 vyzkoušíš ukázku bez serveru. Test Dockeru běží bez sudo.

## 0.11.0 · Docker web access and live logs

Open Docker manager → All containers → select a running web app → 7.
Choose a published TCP mapping and confirm the local port. Option 1 tries
`termux-open-url` and also prints the URL. Option 2 opens the tunnel only.
Keep the screen open, then press Enter to stop listening. If a port is busy,
select another local port. Option 8 streams the last 100 lines and new logs
until Ctrl+C. Terminal color codes are stripped, but logs can contain secrets.

Správce Dockeru → Všechny kontejnery → vyber aplikaci → 7. Pro mapování
`127.0.0.1:3033->3001/tcp` ponech port 3033, zvol 1 pro prohlížeč nebo
2 pro samotný tunel. Pokud port zabírá jiný tunel, zadej třeba 4033.
Enter ukončí naslouchání. Volba 8 zobrazí živé logy, Ctrl+C sledování zastaví.

The target is always server loopback. Only explicit IPv4 loopback or wildcard
TCP mappings are offered. Check the displayed destination before connecting.
HTTPS is suggested for container ports 443 and 8443. SSH must allow local
forwarding. Other apps on the phone may access localhost during the session.
Closing a listener does not necessarily terminate already connected clients
on a shared SSH connection. Exit Docker manager to close the shared session.

## 0.10.0 · Docker catalog

Choose Docker manager (09), select the SSH server, then choose 14. Unlock any
vault key first (16). Pick Nginx, Apache HTTP Server, Caddy, Uptime Kuma or
Traefik Whoami. Set a unique container name, unused host port and optional
restart policy. Review the SSH destination, exact image tag, volumes and
command. Enter YES (ANO in Czech) to pull and start. Enter alone cancels.

The published HTTP port binds to 127.0.0.1 on the Docker host. Use a current
Docker Engine (28+ for localhost isolation) and a trusted reverse proxy or
SSH tunnel for access from another device. For example, from Termux run
`ssh -N -L 127.0.0.1:8080:127.0.0.1:8080 user@server` for the default Nginx
port, substituting your SSH destination. Open http://127.0.0.1:8080 on the
phone while the tunnel is active. The external SSH command uses your own
SSH configuration, independent of the app vault.

Tags can change. Each deployment pulls the current tag. Caddy and Uptime Kuma
create fresh named volumes. Record the names for backup. Existing containers
are never replaced. A failed start can leave a stopped container or volumes.
Check the container list and logs before retrying. Running status alone does
not verify HTTP readiness.

## 0.9.1 · Secure Vault

Open Servers → Secure Vault (16) → 1. Select an SSH profile. OpenSSH creates
one encrypted Ed25519 key named `termuxlop-vault` on first use. Choose a
strong passphrase and unlock the key. Verify the destination and host
fingerprint before confirming installation. The server may ask for its
password once. Choose verify-only for a key already installed. Repeat for
each trusted server. The profile is saved only after key-only login succeeds.

In Server Hub (13), enter a vault profile number to unlock and connect.
Use e followed by the number for editing, or L to lock. You can also unlock
from action 16 before starting monitoring. Option 4 remembers 5, 15 (default),
30 or 60 idle minutes, or 0 for the session (24-hour maximum). Main navigation
and vault interactions renew idle time. Background monitoring and typing
inside an SSH session do not. Existing connections survive locking.
After restarting, profiles and the timeout persist but the vault is locked.

All enrolled accounts trust one key. Use separate keys via action 11 for
unrelated trust domains. Servers requiring additional factors may not support
key-only login. A failed verification can leave an installed public key.
Remove it on each server to revoke access. Keep a separate recovery login.

## 0.9.0

Press / in the control center or plain main menu, search for a main action and enter its number.
The Servers tab also contains the three new actions.

- **13 Server Hub** lists favorites first. Search with `/text`, filter favorites with `/*`, or reset with `/`. Select the original number, then 1 to connect, 2 to toggle the star, or 3 for group and comma-separated tags (up to 16). Enter keeps a field and `-` clears it. Add and remove profiles in SSH manager (02). Older versions may discard these optional fields when saving profiles.
- **14 History** shows up to 24 hours of readings in this session. Use R or A on the dashboard to collect data. Minute buckets retain peaks and failed check counts. Hourly rows show maxima for CPU, RAM, disk, CPU temperature if available, and receive/transmit rates between successive readings. Hours without data are omitted. Closing the app clears history.
- **15 Android notifications** toggles alerts for this session. Install the Termux:API companion from the same source as Termux, run `pkg install termux-api`, and allow notifications. Enabling sends a test. Server names and alert details may be visible on the lock screen. Changes in SSH failures, resource warnings and recoveries trigger notifications only when new samples arrive. There is no background service.

## 0.8.0

- Hi-Tech startup animation takes about half a second. Press any key to skip or set `TERMUXLOP_ANIMATION=0`.
- G switches between meters and CPU, memory and disk history. A cycles automatic refresh (5, 15, 30, 60 seconds or off). R refreshes once. History holds up to 60 samples per server in memory. Dots mark missing readings.
- ! cycles through current alerts across all pages. Critical readings (90% or higher) come first, then SSH failures, then warnings (80% or higher). Alerts clear on recovery and stay inside the dashboard.
- The Hi-Tech AI tab offers seven direct shortcuts (1–7) and checks for llama-server locally. Opening the tab does not load a model or query a remote service.

## 0.7.0

Hi-Tech is the default for new installations. Existing settings are preserved.
Choose Setup → Theme → Hi-Tech (5) or Retro · Ice Blue (1) for the original
binary design. In plain mode use 06. With no profiles, S, D and T jump to
Servers, Docker and Setup on the Hi-Tech dashboard. Use ←/→ or Tab for all tabs.
R refreshes snapshots, A cycles automatic refresh and D toggles Docker metrics
when servers are configured. The timestamp is the last measurement.


TermuXlop includes a dedicated SSH key manager, responsive server monitoring, and remote Docker views. Local AI and infrastructure tools are optional and experimental. See [the changelog](CHANGELOG.md) for the tested configurations and limitations.

- Ice Blue Unicode banner with true-color ANSI output and a compact fallback.
- First-run setup: display name and language (English / Czech).
- Editable profile and five themes: Hi-Tech, Retro · Ice Blue, Matrix, Minimal and Award BIOS.
- Local system information and version / banner commands.
- SSH profile manager: add, edit, delete and connect via OpenSSH; optional identity file path, no stored passwords.
- Network tools: ping, DNS resolution, single TCP port check, local interfaces (Android may restrict visibility).
- Application launcher: user-owned commands with arguments, explicit confirmation before execution; no implicit shell.
- In numbered profile pickers, type `/text` to filter by name, host or SSH username. Original numbers stay valid for visible entries. Use `/` to show all or Enter to cancel.
- Remote Docker manager: list containers, CPU/RAM snapshot, last 100 log lines, images, Compose projects, disk usage and Docker version; explicitly confirmed start/stop/restart.
- Read-only GitHub main revision check; updates remain manual.
- No required account, root, telemetry, external Python dependencies or XLOP infrastructure.
- Local settings in `$XDG_CONFIG_HOME/termuxlop/settings.json` (defaults to `~/.config/termuxlop/settings.json`).

### Install on Termux

```bash
pkg install git python openssh iproute2
git clone https://github.com/JanMairinger/TermuXlop.git
cd TermuXlop
bash install.sh
termuxlop
```

The installer validates a full program copy under `~/.local/share/termuxlop` before switching the launcher in `$PREFIX/bin`. It does not modify shell startup files. To update, review changes, run `git pull --ff-only` and repeat `bash install.sh`. To uninstall, exit TermuXlop and run `bash uninstall.sh` from the matching checkout; settings, SSH keys and Vault are retained. See [installation recovery and rollback](docs/stability-0.13.md).

Ping normally uses the existing Termux/Android `ping` command; `iputils` is not a required package. Check availability with `command -v ping`. OpenSSH and iproute2 are only needed for their respective tools; Android may restrict local interface information. AI model API checks additionally need curl where the request runs. Local inference needs a compatible llama-server and a GGUF model you supply.

### Try without installation

```bash
python -m termuxlop
python -m termuxlop --banner
python -m termuxlop --version
python -m unittest discover -s tests -v
```

## Control Center

The main UI has Dashboard, Servers, Docker, Tools and Setup tabs (left/right arrows, Enter). The Dashboard uses the user's saved SSH profiles, without hard-coded hosts. BIOS-style resource panels show CPU, RAM and root filesystem usage for every server on the current page; wider terminals display two panels side by side, narrower terminals stack them. Arrow keys and Page Up/Down keep the list and panels synchronized. Amber starts at 80%, red at 90%; missing or failed readings remain N/A. Dashboard A cycles OFF / 5 / 15 / 30 / 60 seconds (OFF initially). Refresh runs outside curses, serially, only while the dashboard is open, with the next interval measured after completion. D toggles an optional bounded read-only Docker inventory without sudo; inaccessible Docker is N/A, never zero. CPU/RAM history keeps 60 observations per host in memory; missing samples are dots. Network rates are aggregate non-loopback interface counter deltas (virtual interfaces may double-count), not VPN throughput. CPU temperature is the highest available recognized CPU sensor; missing sensors show N/A. SSH check duration includes sampling and is not ping latency. The award-bios theme uses a blue curses background and cyan/yellow status colors. No background service, server config changes, or persisted metrics. When screen height permits, additional BIOS panels show resource threshold status (not a service-health audit), hardware/OS/capacity/uptime, last checked SSH and local key-agent state, and up to five recent monitoring events from a bounded 40-entry in-memory session log. Short screens prioritize the server list and meters. Key status is sampled outside curses when opening or refreshing the dashboard; no passphrase or raw diagnostic is recorded in the event log. Press R to collect read-only Linux snapshots concurrently (up to four hosts); no SSH password prompts in this mode. Unknown host keys or encrypted keys without an agent may prevent collection. Enter opens a selected host's details and allows an explicit interactive SSH refresh. The status AUTH/SSH ERROR/TIMEOUT does not mean the host is offline. Captured SSH monitoring output is limited to 64 KiB per stream; excessive output aborts the snapshot. Interactive SSH diagnostics remain on the terminal. Metrics are in-memory snapshots, not continuous monitoring; missing measurements show N/A. No remote agent or sudo is required for these Linux metrics. CPU is sampled over one second, RAM uses MemAvailable, disk usage refers to the root filesystem, and load is the 1/5/15-minute average. Use the existing SSH agent or manually unlock a key for password-free batch monitoring. No passwords are saved. The numeric fallback has menu 10 for server monitoring.

## BIOS interface

The main and Docker menus plus the Docker container list support optional Python curses navigation (arrow keys, Enter, Page Up/Down, Esc). Docker list R refreshes the snapshot; Enter opens details and actions. If curses or an interactive terminal is unavailable, the numeric interface remains available. Force it with `TERMUXLOP_PLAIN=1 termuxlop`. SSH and sudo prompts run outside curses. Other modules still use the existing numeric interface.

## Remote Docker manager

Select menu 09, choose an existing SSH profile and select normal Docker access or sudo (interactive authentication). Docker must already be installed on the remote host. The remote SSH account must be authorized to use Docker; do not grant new permissions merely to use this toolkit. No local Docker installation, exposed Docker socket or new server agent is required.

Start with the BIOS-style container table or version check. Container details show image, ports, networks, creation time, mounts and full ID; explicit inspection additionally shows restart count, PID, health, OOM status, resource limits and restart policy. Environment variables and full raw inspect output are intentionally excluded. Per-container and global resource snapshots include CPU, RAM, network I/O, block I/O and PIDs. Docker host information, networks and volumes are read-only menu entries. The table adapts to terminal width, shows totals and health, and pages locally with N/P; enter a container number to see full details. Long names are shortened only for display. Status colors distinguish running, healthy, unhealthy, starting, paused, restarting and exited containers. On narrow screens the status detail column is omitted. No extra remote calls are needed while paging. Start, stop and restart select the container by number, bind the operation to its full ID and require an explicit YES (English) or ANO (Czech). These operations can interrupt services. No container/image deletion, prune, arbitrary remote shell commands or automatic updates are included. Optional SSH connection reuse uses a private temporary OpenSSH control socket and a five-minute idle timeout. It is closed on leaving the Docker menu (best effort); an expired or unavailable socket may require fresh authentication. Existing SSH agent support and host-key verification apply. Sudo may still prompt separately for each operation; the app never stores passwords or changes sudo policy. Compose listing requires the Compose plugin on the remote server. Logs may contain sensitive data; treat output accordingly.

## Roadmap (not implemented yet)

Advanced terminal customization, native VPN integration, and a plugin system. AI and infrastructure tooling is already available as an optional preview.

## Structured results preview

Docker stats, images, Compose projects, disk usage, version, host information, networks, volumes and container inspection use width-aware tables with local pagination. On narrow terminals, labeled fields stack and long values wrap. Server monitoring, saved profiles, local system information, network diagnostics, update checks and the About screen share the same visual style. Logs and interactive SSH remain streaming terminal output; confirmations and authentication are unchanged. No new remote dependencies.

## SSH key manager

Open Servers → SSH key manager (numeric menu 11). Unlock an existing configured identity or generate a passphrase-encrypted Ed25519 key in `~/.ssh/termuxlop` without overwriting existing files. TermuXlop never reads the passphrase. The default lifetime is 15 minutes; choose 5, 15, 30 or 60 minutes for subsequent unlocks during this app session. For a generated key, explicitly select a server profile to install only the public key (using `ssh-copy-id`), or verify a key that is already installed. In both cases the profile changes only after key-only login verifies against a trusted host key. A failed verification does not roll back a public key already installed on the server.

An inherited external agent is read-only and stays available for other profiles. Keys unlocked into the TermuXlop agent use a private socket selected per SSH command. Local programs launched from the application menu do not inherit that socket. Lock one/all private-agent keys, or exit TermuXlop to terminate its agent. Locking does not end existing connections or remove server authorization. Forced termination can leave keys loaded until their finite lifetime expires. Processes under the same local user account can potentially access the socket; SSH agent forwarding remains disabled. The key manager loads private keys, not companion SSH certificates. The installer and uninstaller leave keys and user settings in place.

## Privacy and security

Do not commit passwords, tokens, private keys or personal server configurations. This preview stores display name, language, theme, SSH connection metadata (including optional key paths), and user-defined application commands locally. Never put secrets into command arguments. SSH explicitly checks host keys (interactive ask, batch yes), disables agent/X11 forwarding and incidental port forwarding, local commands and implicit multiplexing. Optional Docker connection reuse is explicit. Configuration permissions are repaired on access and symlinks/non-regular/hard-linked files are rejected. Docker output control characters are filtered; logs may still contain secrets. Common credential arguments are rejected in saved application commands; this is only a heuristic. See [SECURITY.md](SECURITY.md). Run `python scripts/check_secrets.py` before pushing; the GitHub workflow repeats this check and the tests. Network queries and application commands execute only when explicitly selected. No automatic remote connections or software updates are performed.

## Čeština

TermuXlop je univerzální terminálový nástroj pro Android. Při prvním spuštění si zvolíš vlastní jméno a jazyk; motiv můžeš změnit v menu. Instalace neupravuje `.bashrc` ani jinou konfiguraci shellu. SSH, síťové nástroje a vlastní aplikace jsou dostupné; správce Dockeru je dostupný přes SSH. V nabídce AI najdeš experimentální správu modelů, lokálního asistenta a přehled infrastruktury. Pro základní nástroje AI nepotřebuješ.

## License

GNU General Public License v3.0 only (GPL-3.0-only). See [LICENSE](LICENSE).


## AI model manager (0.6.0rc5)

AI tab (numeric menu 12) inventories GGUF files and local llama.cpp/Ollama executables, queries running local model APIs, and queries model APIs bound to remote localhost using an existing SSH profile and an explicitly chosen port. Ollama uses GET /api/tags; llama.cpp and compatible APIs use GET /v1/models. SSH uses known-host verification and batch authentication without SSH port or agent forwarding. Direct endpoint profiles can be stored locally in a private ai_endpoints.json file (no credentials); HTTP is restricted to localhost/private IP literals, public URLs require HTTPS. Direct checks require curl on the client; SSH checks require curl on the remote host. Requests do not follow redirects, use proxies, run inference, or upload data. No automatic port scanning, model downloading, starting or configuration changes. API key authentication is not supported in this preview. A model listed by an API is not necessarily loaded or ready for inference. Local GGUF scanning is bounded, skips directory symlinks, and checks file headers only. Select an explicit model directory if default home scan is incomplete. Shared storage is not scanned by default.


### Local AI Runtime / Commander (0.6.0rc6)

AI > option 5 starts an explicitly selected local GGUF (Gemma 3 1B IT is preferred if found). Requires an existing compatible llama-server with --api-key-file, --alias and JSON schema response support. Default 4 CPU threads (or fewer if unavailable), 2048 context, CPU only, one inference slot. The session-owned server binds only 127.0.0.1 on an ephemeral port with a random API key in a private temporary file. Leaving the runtime menu or normal interrupt stops only its own child. No download, cloud fallback, external model API execution or shell from the model. Inference is local; chat uses /chat TEXT and does not have tools. Commander proposes one strict JSON action: local_system, list_servers, server_stats, docker_stats, all_servers, none. The human chooses SSH target and confirms every tool call. Results are rendered by Python and not fed back into the model. No restarts, writes, installs, shell commands or arbitrary model-generated arguments are supported. Benchmark reports engine generation speed when provided and separately end-to-end rate. RSS is best-effort. Basic local chat and a confirmed device RAM read passed on Android 14 / Termux with Gemma 3 1B IT Q4_K_M. This single-device test does not establish performance or broader model compatibility.


### Conversational Commander (0.6.0rc7)

After the local runtime starts, the AI text prompt opens directly. Normal greetings and explanatory questions route to chat; /chat forces text-only inference. A failed JSON routing response falls back to chat, never tool execution. Read-only tools still require explicit target selection and approval. The deterministic tables remain authoritative; a second local inference can explain a bounded set of measured facts without raw logs, credentials or shell access. Responses are display-only and cannot trigger additional tools. Two short conversational turns are retained in RAM. /exit or 0 returns to the runtime menu; empty input stays in chat. The opening greeting is a UI message, not an inference result. Broader routing and response quality have not been established.


### Direct mode (0.6.0rc8)

A conservative Czech/English rules router now handles known read-only requests without model inference. Explicit all-server requests use every configured profile; a unique configured name, IP or first-label alias selects a single server, otherwise the human chooses. Explicit follow-ups may reuse the last unambiguous target. Every operation still requires confirmation. Unrecognized queries go to chat only; common write commands are refused. Diagnostic summaries are deterministic and separate from chat history, with no second model pass or claims of general service health. Chat uses one short prior turn, up to 128 output tokens, and asks for direct answers. The runtime requests enable_thinking=false and detects --reasoning off or --reasoning-budget 0 when supported by the installed llama-server. Older builds may not expose CLI controls; the UI reports that. Gemma 3 IT is not a dedicated thinking model. No streaming is added in this revision. Performance and engine option support vary by device and build.


### Streaming and diagnostic tools (0.6.0rc9)

Chat uses authenticated local SSE streaming and displays only content deltas, with terminal control characters filtered. Thinking remains disabled where supported. The stream is bounded and incomplete responses are reported, not silently replayed. AI menu 6 quick-starts the last successfully selected local model (or the sole discovered Gemma 3 1B IT if no preference exists); the preference contains only a local file path in a private configuration file. No download or alternate model fallback. The Commander has a dedicated text header, not a full curses chat yet. Read-only SSH tools now list mounted filesystems (excluding tmpfs/devtmpfs/overlay), top 20 processes by CPU without arguments, network-interface cumulative byte counters, Docker containers and one-shot Docker CPU/RAM statistics. All use fixed commands with strict known-host checking, no sudo, bounded output and explicit approval. Long lists may be limited to 200 rows. Results are not passed to the model. Short follow-ups such as "A RAM?" reuse a single previously approved target; ambiguous targets require selection. Summaries show actual server names and separate lines; unavailable Docker metrics are N/A. No automatic approvals or remote writes. Device streaming and SSH diagnostic compatibility still need a practical test.


### Docker service discovery (0.6.0rc10)

Explicit location questions such as "Na jakém serveru běží Nginx Proxy Manager?" and "Which server runs Ghost?" select a fixed read-only Docker inventory across configured SSH profiles after confirmation. The search term stays local: it is matched as whole-token sequences against container names and image references, with a small NPM alias group. No shell argument is constructed from the question. Stopped containers are included, and per-host scan coverage indicates errors and inventory truncation (200 records per host). Matches are evidence of name/image similarity, not proof of application identity or service health. Native services are not searched. Results are displayed directly, without model inference or persistent inventory. No deployment, network exposure or configuration changes.


### Infrastructure memory / GitHub (0.6.0rc11)

AI menu 7 or Commander /infra, /infra refresh, /infra sync, /infra diff. A confirmed SSH inventory captures Docker container names, images and recorded states; each server has its own check time, status and completeness. Data is saved as private atomic JSON (0600 in the existing private config directory), with a separate imported GitHub document. A confirmed GitHub import uses the existing GitHub CLI login (install gh and run gh auth login separately), an explicitly selected owner/repo and simple branch or commit, resolves the exact commit and reads only infrastructure.json from that commit. No repository checkout, execution, write permission request or push. Use a separate private repository: even names and image references can disclose infrastructure. Imported data is strict schema 1, not instructions. The local export requires complete scans and explicit confirmation; review before manually committing to the private repository. Example manifest in examples/infrastructure.json. Compare by matching server label and container name; errors/truncation are UNVERIFIED, not deletion. Neither source proves live service health. No passwords, environment variables, SSH keys, IP addresses, logs, arbitrary files, native services, domains or dependency graph collected. No automatic synchronization or direct model access to the saved data yet. Bounds: 50 servers, 200 inventory rows per server, 2000 total records, 128 KiB manifest. Device and private GitHub access still require real testing.

### Gitea SSH sync and offline lookup (0.6.0rc12)

Infrastructure menu 7 imports one committed infrastructure.json from a Gitea Docker host via an existing SSH profile. Select the host, owner/repo, branch and container explicitly; standard Gitea Docker storage layout /data/git/repositories is required. Strict known-host checking and noninteractive SSH apply. The selected SSH account needs existing Docker access; this is a read-only application operation, not a read-only SSH account or sandbox. No token, checkout, push or automatic sync. GitHub import remains available. Menu 8 or Commander /infra find NAME searches the stored manifest without network calls or inference. /infra gitea imports; /infra diff compares snapshots. Import timestamp is not measurement time. Failed imports leave the old document unchanged. The import passed an isolated live Gitea, Docker and OpenSSH integration test on Linux; the Android smoke test did not cover Gitea.

## Localization / Překlady

[Translator and developer guide / Návod pro překladatele a vývojáře](docs/localization.md).
