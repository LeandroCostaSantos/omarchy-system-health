# Omarchy System Health

[![CI](https://github.com/LeandroCostaSantos/omarchy-system-health/actions/workflows/ci.yml/badge.svg)](https://github.com/LeandroCostaSantos/omarchy-system-health/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Omarchy Shell Plugin](https://img.shields.io/badge/Omarchy-Shell%20Plugin-111111.svg)](https://omarchy.org)

A lightweight, theme-aware bar widget and popup dashboard for the **Omarchy** desktop shell (`omarchy-shell` / Quickshell) that monitors hardware health, cooling, live electricity cost, and RGB lighting — all **100% local** with zero external network calls or telemetry.

## Features

- **CPU & GPU Telemetry**
  - Live CPU usage, temperature (`k10temp`, `zenpower`, `coretemp`, `acpitz`), CCD temps, load average, and package power draw.
  - NVIDIA (`nvidia-smi`) and AMD (`amdgpu` sysfs) GPU usage, temperature, VRAM, fan speed, and wattage.
  - Bar badge displays live CPU/GPU temps and automatically highlights in your theme's urgent color when temperatures run hot.
- **Memory & Storage**
  - RAM & swap usage, top memory-consuming processes, DDR5 DIMM temperature sensors (`spd5118`), mounted disk usage, and NVMe temperatures.
- **Cooling & Fan Control**
  - Integrates with local **OpenLinkHub** (`127.0.0.1:27003`) for Corsair iCUE LINK hubs, liquid temperature, pump/fan RPMs, and one-click cooling curves (`Quiet`, `Normal`, `Performance`).
  - Automatic fallback to motherboard `hwmon` fan sensors when OpenLinkHub is not installed.
- **Configurable Live Energy & Electricity Cost**
  - Real-time estimated wall power draw (CPU + GPU + configurable base system overhead adjusted for PSU efficiency).
  - Live hourly cost, 24h / 7-day / 30-day projections, session Wh & cost tracker, and optional daily standing charge.
  - **Built-in Settings Editor (⚙)** directly inside the popup with one-click currency presets (`USD $`, `EUR €`, `GBP £`, `BRL R$`) or custom tariff values saved to `~/.config/omarchy/system-health.json`.
- **RGB Lighting Controls**
  - Unified RGB control across **OpenRGB** (`127.0.0.1:6742`) and **OpenLinkHub**.
  - Sync lighting to your current Omarchy theme accent color, pick preset swatches, run synchronized **Breathing** or **Rainbow** effects, or target individual components (All, Water Cooler, Fans, RAM, LED Strip, Motherboard, Keyboard).
- **Native Omarchy Experience**
  - Follows Omarchy's active theme, animations toggle, and live language switching (`en` and `pt-BR` included).
  - Quick actions: refresh sensors, launch `btop` (or middle-click the bar button), and open Corsair OpenLinkHub UI.

## Requirements

- **Required**
  - [Omarchy](https://omarchy.org) with `omarchy-shell` (Quickshell)
  - Python 3 (standard library only — no third-party `pip` packages needed)
- **Optional (auto-detected if present)**
  - `nvidia-smi` for NVIDIA GPU metrics
  - [OpenLinkHub](https://github.com/jurkovic-nikola/OpenLinkHub) on `127.0.0.1:27003` for Corsair iCUE LINK hubs & cooling profiles
  - [OpenRGB](https://openrgb.org/) (ideally running in SDK server mode on `127.0.0.1:6742`) for RGB lighting and synchronized software effects

## Installation

```bash
git clone https://github.com/LeandroCostaSantos/omarchy-system-health.git
cd omarchy-system-health
./install.sh
```

Then add the widget to your Omarchy bar:

```bash
omarchy bar put leandro.system-health --section right
```

> **Tip for contributors:** Run `./install.sh --link` instead to symlink the plugin directory so edits hot-reload automatically in `omarchy-shell`.

### Uninstall

```bash
./uninstall.sh
# Or also remove your saved electricity tariff config:
./uninstall.sh --purge-config
```

## Customizing Your Electricity Rate (kWh & Currency)

### Option 1: Directly in the Widget (Recommended)

1. Click the **System Health** widget on your bar.
2. Click the **⚙** button next to the **Live Energy** header.
3. Choose a currency preset (`USD $`, `EUR €`, `GBP £`, `BRL R$`) or enter your exact tariff name, currency symbol, price per kWh, daily standing charge, base system watts, and PSU efficiency (%).
4. Click **Save** — settings are validated and saved immediately to `~/.config/omarchy/system-health.json`.

### Option 2: Edit `~/.config/omarchy/system-health.json`

Copy [`config.example.json`](config.example.json) or edit `~/.config/omarchy/system-health.json` directly:

| Field | Description | Example |
| --- | --- | --- |
| `tariffName` | Display name for your electricity plan | `"Home Standard"` |
| `currencyCode` | ISO currency code | `"USD"`, `"BRL"`, `"EUR"`, `"GBP"` |
| `currencySymbol` | Currency symbol shown in UI | `"$"`, `"R$"`, `"€"`, `"£"` |
| `currencySubunit` | Optional subunit for amounts `< 1.00` (leave `""` to always show major units) | `"¢"`, `"c"`, `"p"`, `""` |
| `unitRate` | Electricity cost per **1 kWh** in major currency units | `0.16`, `0.95`, `0.30`, `0.24` |
| `standingChargePerDay` | Optional fixed daily charge in major currency units (`0` hides it) | `0.0`, `0.52` |
| `baseSystemWatts` | Estimated watts for motherboard, RAM, SSDs, fans, AIO not reported by CPU/GPU | `35.0` |
| `psuEfficiency` | Power supply efficiency ratio (`0.50` – `1.00`, e.g., `0.90` for 80+ Gold) | `0.90` |

<details>
<summary>Regional Configuration Examples (Brazil, UK, EU, US)</summary>

**Brazil (BRL — R$ 0,95/kWh):**
```json
{
  "tariffName": "Residencial",
  "currencyCode": "BRL",
  "currencySymbol": "R$",
  "currencySubunit": "",
  "unitRate": 0.95,
  "standingChargePerDay": 0.0,
  "baseSystemWatts": 35.0,
  "psuEfficiency": 0.90
}
```

**United Kingdom (GBP — 24.00p/kWh + 50.00p/day standing charge):**
```json
{
  "tariffName": "UK Standard",
  "currencyCode": "GBP",
  "currencySymbol": "£",
  "currencySubunit": "p",
  "unitRate": 0.24,
  "standingChargePerDay": 0.50,
  "baseSystemWatts": 35.0,
  "psuEfficiency": 0.90
}
```

**European Union (EUR — €0.30/kWh):**
```json
{
  "tariffName": "Standard EU",
  "currencyCode": "EUR",
  "currencySymbol": "€",
  "currencySubunit": "c",
  "unitRate": 0.30,
  "standingChargePerDay": 0.0,
  "baseSystemWatts": 35.0,
  "psuEfficiency": 0.90
}
```

</details>

## Security & Privacy

- **100% local execution:** No cloud services, no external HTTP requests, no analytics, and no API keys required.
- **Loopback-only integrations:** Optional communication with OpenLinkHub and OpenRGB is restricted strictly to `127.0.0.1` with short timeouts and bounded response sizes.
- **UI markup safety:** All QML text elements use `PlainText` (`Text.PlainText`), and dynamic strings passed to shared tooltip components are sanitized via `Model.neutralizeMarkup()`.
- **Strict input validation:** All CLI arguments for RGB, cooling profiles, and energy config are validated via allowlists/bounds; commands are invoked with argument arrays (never shell string interpolation).
- **User-isolated runtime files:** Background RGB effect state/PID files live under `$XDG_RUNTIME_DIR/omarchy-system-health/` (`0700`) with `0600` file permissions.

See [SECURITY.md](SECURITY.md) for our vulnerability disclosure policy.

## Development & Testing

```bash
# Run unit & security regression tests
python3 plugin/tests/test_safety.py

# Validate plugin manifest & QML with Omarchy
omarchy plugin validate ./plugin

# Preview the widget offscreen with your active Omarchy theme
omarchy agent look plugin ./plugin
```

## Contributing

Contributions, translations (add a locale file under `plugin/i18n/`), and hardware sensor improvements are very welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) and our [Code of Conduct](CODE_OF_CONDUCT.md) before opening a pull request.

## License

Released under the [MIT License](LICENSE).
