# Security Policy

## Supported Versions

Security fixes are applied to the latest release on the `main` branch.

| Version | Supported |
| --- | --- |
| `1.x` (`main`) | Yes |

## Security Architecture

Omarchy System Health runs inside `omarchy-shell` (an unsandboxed user desktop process) and is designed around minimal attack surface:

- **Zero external network access:** All optional integrations (`OpenLinkHub` on `127.0.0.1:27003`, `OpenRGB` on `127.0.0.1:6742`) are strictly loopback-only with short timeouts and response-size caps.
- **Zero credentials or API keys:** The plugin stores no secrets. User energy preferences live locally in `~/.config/omarchy/system-health.json` with `0600` permissions.
- **No shell injection vectors:** External commands are invoked strictly via argument arrays (`Process.command` / `subprocess.run([...])`) with allowlisted arguments and regex/numeric bounds checks.
- **Rich-text / markup neutralization:** All display text uses `Text.PlainText` via `PlainText.qml`, and dynamic strings passed into shared Omarchy tooltip components are escaped via `Model.neutralizeMarkup()`.
- **User-isolated runtime files:** Temporary RGB worker state and PID files are stored under `$XDG_RUNTIME_DIR/omarchy-system-health/` (`0700`) rather than shared `/tmp` paths.

## Reporting a Vulnerability

Please **do not** report security vulnerabilities through public GitHub issues.

Instead, report them privately using **GitHub Security Advisories** (`Security` tab -> `Report a vulnerability`) on this repository.

Please include:
- A clear description of the vulnerability and potential impact
- Steps to reproduce or a minimal proof of concept
- Any suggested remediation, if known

We aim to acknowledge reports within **72 hours** and provide a fix or mitigation plan as quickly as possible.
