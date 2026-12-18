# TermuXlop localization / Překlady TermuXlopu

## English

The only shipped languages are English (`en`) and Czech (`cs`). Their UTF-8
catalogs are in [`termuxlop/locales/`](../termuxlop/locales); English is canonical.
At a call site, use `t(lang, "section.message_id", name=value)`. An ID describes
where and why a string is used; do not rename it when correcting wording. Reuse an
existing ID only if both texts should always evolve together. Keep menu numbers,
theme identifiers, and configuration values outside translations.

1. Add the same ID to both catalogs. Use simple named placeholders such as
   `{name}`; use `{{` and `}}` for literal braces. Preserve the same fields, leading
   spaces, newlines and trailing prompt spaces. Do not copy real logs or secrets
   to the catalogs.
2. Keep commands, flags, keyboard shortcuts, fingerprints, Docker/API field names,
   and exact confirmation tokens unchanged. Prompts can use `{token}` from
   `confirmation_token(lang)` or the reserved `{yes_key}`. Never read the action's
   authorization token from a translated string.
3. Run `python3 -m unittest discover -s tests -p test_i18n.py -v`, then the full
   suite. On a narrow terminal check the onboarding, profile switch, dashboard,
   and Docker/SSH confirmation prompts in both languages before review.
4. To preview a future locale, copy the English catalog in a development checkout
   to a separate locale file and call `t` with that locale from a test. No menu
   call-site changes are needed. Do not advertise a new language until reviewed,
   fully validated, registered in the profile/configuration chooser, and included
   in both installer and uninstaller.

Catalogs are loaded relative to the installed package and cached per process;
restart the app after editing. Missing optional keys and unsupported locales use
English. A malformed optional catalog is ignored, and installer preflight rejects
a malformed or incomplete shipped dictionary before it replaces installed files.
A missing or invalid English catalog, or an unknown English ID, is an explicit
developer error, not empty output.

**Text inventory for this PR:** main menus and profile, plain/Retro/Hi-Tech
navigation, onboarding/demo, dashboard/monitor headings, Server Hub, Docker views
and prompts, SSH/key/Vault flows, network views, AI menus/direct mode and
Infrastructure Memory use the shared catalogs for the existing bilingual UI.
The initial language chooser remains bilingual by design. Brand and theme names,
protocol fields, state labels from machine output, model prompts/format contracts,
remote stdout/stderr (OpenSSH, Docker, OS tools), units/version info, visual
decorations and low-level diagnostics are not translated by this change.
The installer/uninstaller shell diagnostics also keep their existing language.

## Česky

Podporované jsou jen čeština a angličtina. Slovníky v UTF-8 jsou v
[`termuxlop/locales/`](../termuxlop/locales); referenční je anglický. Nové
stabilní ID přidej do obou souborů a v UI použij
`t(lang, "sekce.identifikator", name=hodnota)`. Při změně formulace ID neměň.

- Zachovej pojmenované zástupné hodnoty (`{name}`), mezery, nové řádky i klávesové
  zkratky. Pro doslovné složené závorky použij `{{` a `}}`.
- Nepřekládej příkazy, přepínače, ID voleb, názvy protokolových polí ani přesné
  potvrzovací hodnoty. Pro výzvu použij `{token}` nebo rezervované `{yes_key}`.
- Spusť `python3 -m unittest discover -s tests -p test_i18n.py -v` a plnou sadu
  testů. Na úzkém terminálu zkontroluj průvodce, přepnutí jazyka, dashboard a
  potvrzování v SSH a Dockeru. Po změně slovníku aplikaci restartuj.
- Třetí jazyk lze ověřit v testu bez přepisování obrazovek. Do nabídky a instalace
  ho přidej až po zkompletování, kontrole a schválení.

Chybějící klíč v překladu nebo nepodporovaný jazyk použije angličtinu. Chybný
nepovinný slovník se nepoužije, ale chybný distribuovaný slovník zastaví instalaci
dříve, než se přepíšou soubory. Chybějící anglický slovník či ID je chyba k opravě.
