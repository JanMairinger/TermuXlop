# TermuXlop

**Your terminal. Your rules.**

An independent open-source terminal toolkit for Android / Termux by [XLOP.cz](https://xlop.cz/).

## v0.1.0 — early development preview

- Ice Blue Unicode banner with true-color ANSI output and a compact fallback.
- First-run setup: display name and language (English / Czech).
- Editable profile and three themes: Ice Blue, Matrix and Minimal.
- Local system information and version / banner commands.
- No required account, root, telemetry, external Python dependencies or XLOP infrastructure.
- Local settings in `$XDG_CONFIG_HOME/termuxlop/settings.json` (defaults to `~/.config/termuxlop/settings.json`).

### Install on Termux

```bash
pkg install git python
git clone https://github.com/JanMairinger/TermuXlop.git
cd TermuXlop
bash install.sh
termuxlop
```

The installer copies the application into `~/.local/share/termuxlop` and creates a launcher in `$PREFIX/bin`. It does not modify shell startup files. To update, review changes, run `git pull --ff-only` and repeat `bash install.sh`. To uninstall, run `bash uninstall.sh` from the checkout; personal settings are retained.

### Try without installation

```bash
python -m termuxlop
python -m termuxlop --banner
python -m termuxlop --version
python -m unittest discover -s tests -v
```

## Roadmap (not implemented yet)

SSH profiles and network tools; terminal customization and custom commands; application launcher; Docker and AI connections; VPN integration and plugin system. All connections will be user-configured.

## Privacy and security

Do not commit passwords, tokens, private keys or personal server configurations. This preview stores only display name, language and theme. No automatic remote connections or software updates are performed.

## Čeština

TermuXlop je univerzální terminálový nástroj pro Android. Při prvním spuštění si zvolíš vlastní jméno a jazyk; motiv můžeš změnit v menu. Instalace neupravuje `.bashrc` ani jinou konfiguraci shellu. SSH, Docker a AI jsou zatím v plánu.

## License

GNU General Public License v3.0 only (GPL-3.0-only). See [LICENSE](LICENSE).
