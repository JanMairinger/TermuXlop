# TermuXlop

**Your terminal. Your rules.**

An independent open-source terminal toolkit for Android / Termux by [XLOP.cz](https://xlop.cz/).

## v0.2.0 — development preview

- Ice Blue Unicode banner with true-color ANSI output and a compact fallback.
- First-run setup: display name and language (English / Czech).
- Editable profile and three themes: Ice Blue, Matrix and Minimal.
- Local system information and version / banner commands.
- SSH profile manager: add, edit, delete and connect via OpenSSH; optional identity file path, no stored passwords.
- Network tools: ping, DNS resolution, single TCP port check, local interfaces (Android may restrict visibility).
- Application launcher: user-owned commands with arguments, explicit confirmation before execution; no implicit shell.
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

The installer copies the application into `~/.local/share/termuxlop` and creates a launcher in `$PREFIX/bin`. It does not modify shell startup files. To update, review changes, run `git pull --ff-only` and repeat `bash install.sh`. To uninstall, run `bash uninstall.sh` from the checkout; personal settings are retained.

Ping normally uses the existing Termux/Android `ping` command; `iputils` is not a required package. Check availability with `command -v ping`. OpenSSH and iproute2 are only needed for their respective tools; Android may restrict local interface information.

### Try without installation

```bash
python -m termuxlop
python -m termuxlop --banner
python -m termuxlop --version
python -m unittest discover -s tests -v
```

## Roadmap (not implemented yet)

Advanced terminal customization; Docker and AI connections; VPN integration and plugin system. All connections will be user-configured.

## Privacy and security

Do not commit passwords, tokens, private keys or personal server configurations. This preview stores display name, language, theme, SSH connection metadata (including optional key paths), and user-defined application commands locally. Never put secrets into command arguments. SSH uses normal OpenSSH host-key verification. Network queries and application commands execute only when explicitly selected. No automatic remote connections or software updates are performed.

## Čeština

TermuXlop je univerzální terminálový nástroj pro Android. Při prvním spuštění si zvolíš vlastní jméno a jazyk; motiv můžeš změnit v menu. Instalace neupravuje `.bashrc` ani jinou konfiguraci shellu. SSH, síťové nástroje a vlastní aplikace jsou dostupné; Docker a AI jsou zatím v plánu.

## License

GNU General Public License v3.0 only (GPL-3.0-only). See [LICENSE](LICENSE).
