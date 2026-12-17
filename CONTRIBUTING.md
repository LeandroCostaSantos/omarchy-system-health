# Contributing to Omarchy System Health

Thank you for your interest in contributing! Whether you are fixing a bug, adding support for new hardware sensors, improving RGB device detection, or translating the UI into another language, your help is welcome.

## Local Development Setup

1. Fork and clone the repository:
   ```bash
   git clone https://github.com/<your-username>/omarchy-system-health.git
   cd omarchy-system-health
   ```
2. Install the plugin into your Omarchy plugins directory (re-run after edits; Omarchy forbids symlinks in plugin directories):
   ```bash
   ./install.sh
   ```
3. Run the safety and logic test suite:
   ```bash
   python3 plugin/tests/test_safety.py
   ```
4. Validate and preview the plugin with Omarchy tools:
   ```bash
   omarchy plugin validate ./plugin
   omarchy agent look plugin ./plugin
   ```

## Coding & Safety Guidelines

Plugins run inside `omarchy-shell` with full user privileges, so please follow these rules strictly:

- **No raw `Text {}` in QML:** Always use `PlainText` (`textFormat: Text.PlainText`) for plugin-owned text, and pass any dynamic text going into tooltips or notifications through `Model.neutralizeMarkup()`.
- **No shell interpolation:** Always execute subprocesses with argument lists (both in Python `subprocess.run([...])` and QML `Process.command = [...]`).
- **Validate all inputs and bounds:** Bound response sizes, string lengths, numeric ranges, and validate commands against explicit allowlists.
- **No external network calls or secrets:** Keep all integrations local (`127.0.0.1`) and never commit personal tariff values, device serials, tokens, or local config files.
- **Keep animations theme-friendly:** Always wrap animation durations in `Style.duration(ms)`.
- **Keep translations in sync:** If you add or rename a string key in `plugin/i18n/en.json`, update `plugin/i18n/pt-BR.json` (and any other locale files) so `test_i18n_parity` stays green.

## Adding a New Translation

Omarchy supports 50 locales (`$OMARCHY_PATH/default/i18n/locales.json`). To contribute a translation:

1. Copy `plugin/i18n/en.json` to `plugin/i18n/<locale>.json` (for example `es.json`, `de.json`, `fr.json`).
2. Translate the values while keeping `%1`, `%2`, etc. placeholders intact.
3. Run `python3 plugin/tests/test_safety.py` to verify JSON syntax and key parity.

## Pull Request Process

1. Create a descriptive branch from `main` (e.g. `feat/amd-cpu-power` or `fix/intel-coretemp`).
2. Add or update tests in `plugin/tests/test_safety.py` for any logic or safety changes.
3. Ensure all checks pass locally before pushing.
4. Open a pull request using the PR template and explain the motivation and testing steps clearly.
