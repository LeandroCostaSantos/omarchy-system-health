#!/usr/bin/env python3
"""Read, validate, and safely persist user energy configuration."""

import json
import os
import re
import sys

CONFIG_PATH = os.path.expanduser("~/.config/omarchy/system-health.json")
MAX_CONFIG_BYTES = 16384

DEFAULT_CONFIG = {
    "tariffName": "Standard Electricity",
    "currencyCode": "USD",
    "currencySymbol": "$",
    "currencySubunit": "¢",
    "unitRate": 0.16,
    "standingChargePerDay": 0.0,
    "baseSystemWatts": 35.0,
    "psuEfficiency": 0.90,
}

CURRENCY_PRESETS = {
    "USD": {"currencyCode": "USD", "currencySymbol": "$", "currencySubunit": "¢", "unitRate": 0.16, "standingChargePerDay": 0.0},
    "EUR": {"currencyCode": "EUR", "currencySymbol": "€", "currencySubunit": "c", "unitRate": 0.30, "standingChargePerDay": 0.0},
    "GBP": {"currencyCode": "GBP", "currencySymbol": "£", "currencySubunit": "p", "unitRate": 0.25, "standingChargePerDay": 0.50},
    "BRL": {"currencyCode": "BRL", "currencySymbol": "R$", "currencySubunit": "", "unitRate": 0.95, "standingChargePerDay": 0.0},
}


def clean_str(value, limit=48):
    text = str(value or "")
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", text).strip()
    text = text.replace("<", "").replace(">", "")
    return text[:limit]


def parse_bounded_float(raw, lo, hi, default=None):
    if raw is None:
        return default
    try:
        text = str(raw).strip().replace(",", ".")
        val = float(text)
    except (TypeError, ValueError):
        return default
    if val != val:  # NaN check
        return default
    if lo <= val <= hi:
        return val
    return default


def normalize_config(raw, base=None):
    cfg = dict(base if isinstance(base, dict) else DEFAULT_CONFIG)
    if not isinstance(raw, dict):
        return cfg

    if isinstance(raw.get("tariffName"), str):
        cleaned = clean_str(raw["tariffName"], 48)
        if cleaned:
            cfg["tariffName"] = cleaned

    if isinstance(raw.get("currencyCode"), str):
        code = re.sub(r"[^A-Za-z]", "", raw["currencyCode"]).upper()[:6]
        if code:
            cfg["currencyCode"] = code

    if isinstance(raw.get("currencySymbol"), str):
        sym = clean_str(raw["currencySymbol"], 6)
        if sym:
            cfg["currencySymbol"] = sym

    if "currencySubunit" in raw and isinstance(raw.get("currencySubunit"), str):
        cfg["currencySubunit"] = clean_str(raw["currencySubunit"], 4)

    # Modern schema (price per kWh and daily standing charge in major currency unit)
    rate = parse_bounded_float(raw.get("unitRate"), 0.0, 1000.0)
    if rate is not None:
        cfg["unitRate"] = round(rate, 4)
    elif "unitRatePence" in raw:
        # Backwards compatibility with legacy UK pence-based config
        pence = parse_bounded_float(raw.get("unitRatePence"), 0.0, 5000.0)
        if pence is not None:
            cfg["unitRate"] = round(pence / 100.0, 4)
            if "currencySymbol" not in raw:
                cfg["currencySymbol"] = "£"
            if "currencyCode" not in raw:
                cfg["currencyCode"] = "GBP"
            if "currencySubunit" not in raw:
                cfg["currencySubunit"] = "p"

    standing = parse_bounded_float(raw.get("standingChargePerDay"), 0.0, 1000.0)
    if standing is not None:
        cfg["standingChargePerDay"] = round(standing, 4)
    elif "standingChargePence" in raw:
        standing_p = parse_bounded_float(raw.get("standingChargePence"), 0.0, 5000.0)
        if standing_p is not None:
            cfg["standingChargePerDay"] = round(standing_p / 100.0, 4)

    base_w = parse_bounded_float(raw.get("baseSystemWatts"), 0.0, 500.0)
    if base_w is not None:
        cfg["baseSystemWatts"] = round(base_w, 1)

    eff = parse_bounded_float(raw.get("psuEfficiency"), 0.50, 1.0)
    if eff is not None:
        cfg["psuEfficiency"] = round(eff, 3)

    return cfg


def load_user_config(path=CONFIG_PATH):
    try:
        if os.path.isfile(path) and os.path.getsize(path) <= MAX_CONFIG_BYTES:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            return normalize_config(raw)
    except (OSError, ValueError, TypeError):
        pass
    return dict(DEFAULT_CONFIG)


def save_user_config(updates, path=CONFIG_PATH):
    current = load_user_config(path)
    merged = normalize_config(updates, base=current)

    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    tmp_path = f"{path}.tmp.{os.getpid()}"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.chmod(tmp_path, 0o600)
    os.replace(tmp_path, path)
    return merged


def main():
    if len(sys.argv) < 2 or sys.argv[1] == "get":
        sys.stdout.write(json.dumps({"ok": True, "config": load_user_config()}))
        return

    cmd = sys.argv[1]
    if cmd == "set":
        # Usage: config.py set <tariffName> <currencyCode> <currencySymbol> <currencySubunit> <unitRate> <standingChargePerDay> <baseSystemWatts> <psuEfficiencyPct>
        if len(sys.argv) < 10:
            sys.stdout.write(json.dumps({"ok": False, "error": "missing arguments"}))
            return

        rate = parse_bounded_float(sys.argv[6], 0.0, 1000.0)
        standing = parse_bounded_float(sys.argv[7], 0.0, 1000.0)
        base_w = parse_bounded_float(sys.argv[8], 0.0, 500.0)
        eff_pct = parse_bounded_float(sys.argv[9], 50.0, 100.0)

        if rate is None or standing is None or base_w is None or eff_pct is None:
            sys.stdout.write(json.dumps({"ok": False, "error": "invalid numeric value"}))
            return

        updates = {
            "tariffName": sys.argv[2],
            "currencyCode": sys.argv[3],
            "currencySymbol": sys.argv[4],
            "currencySubunit": sys.argv[5],
            "unitRate": rate,
            "standingChargePerDay": standing,
            "baseSystemWatts": base_w,
            "psuEfficiency": eff_pct / 100.0,
        }
        try:
            saved = save_user_config(updates)
            sys.stdout.write(json.dumps({"ok": True, "config": saved}))
        except OSError:
            sys.stdout.write(json.dumps({"ok": False, "error": "write failed"}))
        return

    if cmd == "preset" and len(sys.argv) >= 3:
        code = sys.argv[2].upper()
        if code not in CURRENCY_PRESETS:
            sys.stdout.write(json.dumps({"ok": False, "error": "unknown preset"}))
            return
        try:
            saved = save_user_config(CURRENCY_PRESETS[code])
            sys.stdout.write(json.dumps({"ok": True, "config": saved}))
        except OSError:
            sys.stdout.write(json.dumps({"ok": False, "error": "write failed"}))
        return

    sys.stdout.write(json.dumps({"ok": False, "error": "unknown command"}))


if __name__ == "__main__":
    main()
