#!/usr/bin/env python3
"""Regression tests for Omarchy System Health UI safety, config validation, and energy math."""

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_DIR = os.path.join(PLUGIN_DIR, "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)


def load_module(name, rel_path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(PLUGIN_DIR, rel_path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_collect_sanitization():
    collect = load_module("collect", "scripts/collect.py")
    dirty = '<img src="https://example.invalid/tracker">\n<b>CPU</b>\x00'
    cleaned = collect.clean_str(dirty)
    assert "<" not in cleaned and ">" not in cleaned
    assert "\x00" not in cleaned and "\n" not in cleaned
    assert len(cleaned) <= collect.MAX_STR


def test_energy_math_custom_tariffs():
    collect = load_module("collect", "scripts/collect.py")
    config = load_module("config", "scripts/config.py")

    # Test USD tariff: 90W DC at 90% PSU efficiency => 100W wall draw => 0.1 kW * $0.20 = $0.02/h
    usd_cfg = config.normalize_config({
        "tariffName": "Home Flat",
        "currencyCode": "USD",
        "currencySymbol": "$",
        "currencySubunit": "¢",
        "unitRate": 0.20,
        "standingChargePerDay": 0.0,
        "baseSystemWatts": 35.0,
        "psuEfficiency": 0.90,
    })
    energy = collect.compute_energy({"powerW": 25.0}, {"powerW": 30.0}, usd_cfg)
    assert abs(energy["wallW"] - 100.0) < 0.05
    assert abs(energy["costPerHour"] - 0.02) < 0.0005
    assert abs(energy["costDay24h"] - 0.48) < 0.02
    assert abs(energy["costWeek247"] - 3.36) < 0.02
    assert abs(energy["costMonth247"] - 14.40) < 0.05

    # Test BRL tariff with comma decimal string
    brl_cfg = config.normalize_config({
        "tariffName": "Residencial",
        "currencyCode": "BRL",
        "currencySymbol": "R$",
        "currencySubunit": "",
        "unitRate": "0,95",
        "standingChargePerDay": "0",
        "baseSystemWatts": 35.0,
        "psuEfficiency": 0.90,
    })
    assert abs(brl_cfg["unitRate"] - 0.95) < 1e-4
    brl_energy = collect.compute_energy({"powerW": 25.0}, {"powerW": 30.0}, brl_cfg)
    assert abs(brl_energy["costPerHour"] - 0.095) < 0.001

    # Test legacy UK pence backwards compatibility
    legacy_cfg = config.normalize_config({
        "tariffName": "UK Tariff",
        "unitRatePence": 24.50,
        "standingChargePence": 50.00,
    })
    assert legacy_cfg["currencyCode"] == "GBP"
    assert legacy_cfg["currencySymbol"] == "£"
    assert legacy_cfg["currencySubunit"] == "p"
    assert abs(legacy_cfg["unitRate"] - 0.245) < 1e-4
    assert abs(legacy_cfg["standingChargePerDay"] - 0.50) < 1e-4


def test_config_persistence_and_bounds():
    config = load_module("config", "scripts/config.py")
    with tempfile.TemporaryDirectory() as tmpdir:
        cfg_path = os.path.join(tmpdir, "system-health.json")
        saved = config.save_user_config({
            "tariffName": "<script>My Tariff</script>",
            "currencyCode": "eur!!",
            "currencySymbol": "€",
            "currencySubunit": "c",
            "unitRate": 0.32,
            "standingChargePerDay": 0.15,
            "baseSystemWatts": 40.0,
            "psuEfficiency": 0.92,
        }, path=cfg_path)
        assert "<" not in saved["tariffName"] and ">" not in saved["tariffName"]
        assert saved["currencyCode"] == "EUR"
        assert (os.stat(cfg_path).st_mode & 0o777) == 0o600

        reloaded = config.load_user_config(path=cfg_path)
        assert abs(reloaded["unitRate"] - 0.32) < 1e-4
        assert abs(reloaded["psuEfficiency"] - 0.92) < 1e-4

        # Out-of-bounds values must fall back safely
        bad = config.normalize_config({
            "unitRate": -99,
            "psuEfficiency": 5.0,
            "baseSystemWatts": 9999,
        })
        assert bad["unitRate"] == config.DEFAULT_CONFIG["unitRate"]
        assert bad["psuEfficiency"] == config.DEFAULT_CONFIG["psuEfficiency"]
        assert bad["baseSystemWatts"] == config.DEFAULT_CONFIG["baseSystemWatts"]


def test_config_cli_rejects_bad_input():
    proc = subprocess.run(
        [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "config.py"),
            "set",
            "Tariff",
            "USD",
            "$",
            "¢",
            "not-a-number;rm -rf /",
            "0",
            "35",
            "90",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    res = json.loads(proc.stdout)
    assert res["ok"] is False


def test_rgb_validation_and_runtime_dir():
    rgb = load_module("rgb", "scripts/rgb.py")
    rdir = rgb.get_runtime_dir()
    assert "leandro" not in os.path.basename(rdir).lower()
    assert os.path.isdir(rdir)

    proc = subprocess.run(
        [sys.executable, os.path.join(SCRIPTS_DIR, "rgb.py"), "color", "not-a-hex;rm -rf /"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(proc.stdout)["ok"] is False

    proc2 = subprocess.run(
        [sys.executable, os.path.join(SCRIPTS_DIR, "rgb.py"), "effect", "<script>alert(1)</script>"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(proc2.stdout)["ok"] is False

    proc3 = subprocess.run(
        [sys.executable, os.path.join(SCRIPTS_DIR, "rgb.py"), "speed", "Extreme;whoami"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(proc3.stdout)["ok"] is False


def test_model_js_markup_and_currency():
    model_js = open(os.path.join(PLUGIN_DIR, "Model.js"), encoding="utf-8").read()
    qml = open(os.path.join(PLUGIN_DIR, "BarWidget.qml"), encoding="utf-8").read()
    assert "function neutralizeMarkup" in model_js
    assert "Model.neutralizeMarkup" in qml
    assert not re.search(r"(?<!Plain)\bText\s*\{", qml), "Use PlainText instead of raw Text in BarWidget.qml"

    if subprocess.run(["which", "node"], capture_output=True).returncode == 0:
        js_body = model_js.replace(".pragma library", "")
        script = js_body + """
const out = neutralizeMarkup('<img src="https://example.invalid/x"> & <b>Hot</b>');
if (out.includes('<') || out.includes('>')) process.exit(2);
if (!out.includes('&lt;img')) process.exit(3);
const wh = accumulateSessionWh(0, 100, 36000);
if (Math.abs(wh - 1.0) > 1e-6) process.exit(4);
const sleepGap = accumulateSessionWh(1.0, 100, 3600000);
if (Math.abs(sleepGap - 1.0) > 1e-6) process.exit(5);
if (formatCurrency(0.25, '£', 'p') !== '25.0p') process.exit(6);
if (formatCurrency(1.5, '£', 'p') !== '£1.50') process.exit(7);
if (formatCurrency(0.05, 'R$', '') !== 'R$ 0.05') process.exit(8);
if (formatUnitRate(0.245, '£', 'p') !== '24.50p') process.exit(9);
if (formatUnitRate(0.95, 'R$', '') !== 'R$ 0.95') process.exit(10);
"""
        r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
        assert r.returncode == 0, f"node test failed ({r.returncode}): {r.stderr}"


def test_i18n_parity():
    en = json.load(open(os.path.join(PLUGIN_DIR, "i18n/en.json"), encoding="utf-8"))
    pt = json.load(open(os.path.join(PLUGIN_DIR, "i18n/pt-BR.json"), encoding="utf-8"))
    assert set(en.keys()) == set(pt.keys()), f"Mismatched i18n keys: {set(en.keys()) ^ set(pt.keys())}"


if __name__ == "__main__":
    test_collect_sanitization()
    test_energy_math_custom_tariffs()
    test_config_persistence_and_bounds()
    test_config_cli_rejects_bad_input()
    test_rgb_validation_and_runtime_dir()
    test_model_js_markup_and_currency()
    test_i18n_parity()
    print("ALL SAFETY & LOGIC TESTS PASSED")
