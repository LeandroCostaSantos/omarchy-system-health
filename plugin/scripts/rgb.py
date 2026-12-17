#!/usr/bin/env python3
"""Fast, safe RGB lighting (all or per-component) and Corsair cooling controller."""

import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

OPENLINKHUB_BASE = "http://127.0.0.1:27003"
OPENRGB_HOST = "127.0.0.1"
OPENRGB_PORT = 6742
FX_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rgb_fx.py")

ALLOWED_EFFECTS = {"rainbow", "breathing", "static"}
ALLOWED_SPEEDS = {"Quiet", "Normal", "Performance"}
ALLOWED_TARGETS = {"all", "aio", "fans", "ram", "strimer", "mobo", "keyboard"}
HEX_RE = re.compile(r"^[0-9a-fA-F]{6}$")


def get_runtime_dir():
    base = os.environ.get("XDG_RUNTIME_DIR")
    if base and os.path.isdir(base) and os.access(base, os.W_OK):
        path = os.path.join(base, "omarchy-system-health")
    else:
        path = os.path.join(tempfile.gettempdir(), f"omarchy-system-health-{os.getuid()}")
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def fx_state_path():
    return os.path.join(get_runtime_dir(), "rgb-fx-state.json")


def fx_pid_path():
    return os.path.join(get_runtime_dir(), "rgb-fx.pid")


def read_theme_accent():
    path = os.path.expanduser("~/.local/state/omarchy/current/theme/colors.toml")
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read(8192)
        m = re.search(r'^\s*accent\s*=\s*"#([0-9a-fA-F]{6})"', text, re.MULTILINE)
        if m:
            return m.group(1).upper()
    except OSError:
        pass
    return "00E5FF"


def openrgb_server_running():
    try:
        with socket.create_connection((OPENRGB_HOST, OPENRGB_PORT), timeout=0.2):
            return True
    except OSError:
        return False


def openlinkhub_post(endpoint, payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        OPENLINKHUB_BASE + endpoint,
        data=data,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            return resp.status == 200
    except (urllib.error.URLError, OSError, TimeoutError):
        return False


def openlinkhub_active_hubs():
    req = urllib.request.Request(
        OPENLINKHUB_BASE + "/api/devices/",
        headers={"Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=0.5) as resp:
            if resp.status != 200:
                return []
            data = json.loads(resp.read(512 * 1024).decode("utf-8", errors="replace"))
            devs = data.get("devices") if isinstance(data, dict) else None
            if not isinstance(devs, dict):
                return []
            return [
                dev for key, dev in devs.items()
                if key != "cluster" and isinstance(dev, dict)
            ]
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        return []


def openrgb_base_args():
    if openrgb_server_running():
        return ["openrgb"]
    return ["openrgb", "--noautoconnect"]


def parse_quoted_tokens(raw):
    tokens = re.findall(r"'([^']+)'|\[([^\]]+)\]|(\S+)", raw)
    out = []
    for a, b, c in tokens:
        tok = (a or b or c).strip("'")
        if tok:
            out.append(tok)
    return out


def list_openrgb_devices():
    if not shutil.which("openrgb"):
        return []
    base = openrgb_base_args()
    try:
        proc = subprocess.run(
            base + ["--list-detailed"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []

    devices = []
    cur = None
    for line in proc.stdout.splitlines():
        m = re.match(r"^(\d+):\s+(.+)$", line)
        if m:
            if cur is not None:
                devices.append(cur)
            cur = {"id": int(m.group(1)), "name": m.group(2).strip(), "type": "", "modes": [], "zones": [], "leds": []}
        elif cur is not None:
            stripped = line.strip()
            if stripped.startswith("Type:"):
                cur["type"] = stripped.split("Type:", 1)[1].strip()
            elif stripped.startswith("Modes:"):
                cur["modes"] = parse_quoted_tokens(stripped.split("Modes:", 1)[1].strip())
            elif stripped.startswith("Zones:"):
                cur["zones"] = parse_quoted_tokens(stripped.split("Zones:", 1)[1].strip())
            elif stripped.startswith("LEDs:"):
                cur["leds"] = parse_quoted_tokens(stripped.split("LEDs:", 1)[1].strip())
    if cur is not None:
        devices.append(cur)
    return devices


def estimate_zone_led_counts(dev):
    """Derive per-zone LED count from repeated 'LED 1'..'LED N' sequences in OpenRGB output."""
    zones = dev.get("zones") or []
    leds = dev.get("leds") or []
    if not zones:
        return []
    if len(zones) == 1:
        return [max(1, len(leds))]

    counts = []
    cur_count = 0
    for led in leds:
        if led == "LED 1" and cur_count > 0:
            counts.append(cur_count)
            cur_count = 1
        else:
            cur_count += 1
    if cur_count > 0:
        counts.append(cur_count)

    if len(counts) == len(zones):
        return counts
    per = max(1, len(leds) // len(zones))
    return [per] * len(zones)


def classify_device_targets(dev):
    """Map an OpenRGB device to (target_name, zone_indices_or_None)."""
    name = dev["name"].lower()
    dtype = dev.get("type", "").lower()
    zones = dev.get("zones") or []

    if "icue link" in name:
        aio_zones = []
        fan_zones = []
        for idx, zname in enumerate(zones):
            zl = zname.lower()
            if any(k in zl for k in ("h100", "h150", "h170", "aio", "pump", "titan", "lcd", "block")):
                aio_zones.append(idx)
            else:
                fan_zones.append(idx)
        res = []
        if aio_zones:
            res.append(("aio", aio_zones))
        if fan_zones:
            res.append(("fans", fan_zones))
        return res

    if "dram" in dtype or "vengeance" in name or "dominator" in name:
        return [("ram", None)]
    if "strimer" in name or "lian li" in name or "led strip" in dtype:
        return [("strimer", None)]
    if "motherboard" in dtype or "asus" in name or "rog" in name or "aura" in name:
        return [("mobo", None)]
    if "keyboard" in dtype or "keychron" in name:
        return [("keyboard", None)]
    return [("other", None)]


def pick_mode(modes, candidates):
    lower_map = {m.lower(): m for m in modes}
    for cand in candidates:
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    return None


def load_fx_zones():
    try:
        with open(fx_state_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("zones"), list):
            return data["zones"]
    except (OSError, ValueError):
        pass
    return []


def fx_worker_alive():
    try:
        with open(fx_pid_path(), "r", encoding="utf-8") as f:
            pid = int(f.read().strip())
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return None


def sync_fx_worker(new_zones):
    state_file = fx_state_path()
    if not new_zones:
        try:
            os.unlink(state_file)
        except OSError:
            pass
        pid = fx_worker_alive()
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
        return

    tmp = f"{state_file}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"zones": new_zones}, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, state_file)

    if not fx_worker_alive():
        subprocess.Popen(
            [sys.executable, FX_SCRIPT],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )


def apply_openrgb(action, hex_color=None, target="all", skip_corsair_hubs=False):
    devices = list_openrgb_devices()
    if not devices:
        return False, 0

    base = openrgb_base_args()
    server_up = openrgb_server_running()
    targeted = 0
    ok_any = False

    fx_zones = load_fx_zones()
    cleared_keys = set()
    added_fx = []

    # Run per-device commands so a mode quirk on one device never blocks others.
    for dev in devices:
        if skip_corsair_hubs and "icue link" in dev["name"].lower():
            continue

        mappings = classify_device_targets(dev)
        matched_zones = None
        matched = False

        if target == "all":
            matched = True
            matched_zones = None
        else:
            for tname, zlist in mappings:
                if tname == target:
                    matched = True
                    matched_zones = zlist
                    break

        if not matched:
            continue

        dev_id = dev["id"]
        modes = dev["modes"]
        zones = dev.get("zones") or []
        total_leds = max(1, len(dev.get("leds") or []))
        zone_counts = estimate_zone_led_counts(dev)
        is_corsair_hub = "icue link" in dev["name"].lower()
        zone_indices = matched_zones if matched_zones is not None else (list(range(len(zones))) if is_corsair_hub else [])
        is_direct_only = (len(modes) == 1 and modes[0].lower() == "direct")
        sync_mode = pick_mode(modes, ["Direct", "Custom"])

        if is_corsair_hub and zone_indices:
            for zi in zone_indices:
                cleared_keys.add((dev_id, zi))
        else:
            cleared_keys.add((dev_id, None))
            for zi in range(len(zones)):
                cleared_keys.add((dev_id, zi))

        use_sync_fx = server_up and (
            (action == "breathing" and sync_mode is not None)
            or (action == "rainbow" and is_direct_only)
        )
        if use_sync_fx:
            subprocess.run(base + ["-d", str(dev_id), "-m", sync_mode], capture_output=True, timeout=5, check=False)
            col = hex_color or read_theme_accent()
            if is_corsair_hub and zone_indices:
                for zi in zone_indices:
                    lc = zone_counts[zi] if zi < len(zone_counts) else 20
                    added_fx.append({
                        "devId": dev_id,
                        "zoneIdx": zi,
                        "ledCount": lc,
                        "effect": action,
                        "color": col,
                    })
            else:
                added_fx.append({
                    "devId": dev_id,
                    "zoneIdx": None,
                    "ledCount": total_leds,
                    "effect": action,
                    "color": col,
                })
            targeted += 1
            ok_any = True
            continue

        cmd = list(base)
        if action == "off":
            off_mode = pick_mode(modes, ["Off"])
            if off_mode and matched_zones is None:
                cmd += ["-d", str(dev_id), "-m", off_mode]
            else:
                mode = pick_mode(modes, ["Direct", "Static", "Custom"])
                if matched_zones is not None:
                    for zi in matched_zones:
                        cmd += ["-d", str(dev_id), "-z", str(zi)]
                        if mode:
                            cmd += ["-m", mode]
                        cmd += ["-c", "000000"]
                else:
                    cmd += ["-d", str(dev_id)]
                    if mode:
                        cmd += ["-m", mode]
                    cmd += ["-c", "000000"]

        elif action == "color" and hex_color:
            mode = pick_mode(modes, ["Static", "Direct", "Custom"])
            if matched_zones is not None:
                for zi in matched_zones:
                    cmd += ["-d", str(dev_id), "-z", str(zi)]
                    if mode:
                        cmd += ["-m", mode]
                    cmd += ["-c", hex_color]
            else:
                cmd += ["-d", str(dev_id)]
                if mode:
                    cmd += ["-m", mode]
                cmd += ["-c", hex_color]

        elif action == "rainbow":
            mode = pick_mode(
                modes,
                [
                    "Rainbow Wave",
                    "Rainbow",
                    "Horizontal gradient / Rainbow wave",
                    "Spectrum Cycle",
                    "Spectrum cycle",
                ],
            )
            if not mode:
                continue
            cmd += ["-d", str(dev_id), "-m", mode]
            if "horizontal gradient" in mode.lower():
                cmd += ["-c", hex_color or "FF0000"]

        elif action == "breathing":
            mode = pick_mode(modes, ["Breathing", "Color Pulse", "Breathing Cycle"])
            if not mode:
                continue
            col = hex_color or read_theme_accent()
            cmd += ["-d", str(dev_id), "-m", mode]
            if mode.lower() == "color pulse":
                cmd += ["-c", f"{col},{col}"]
            else:
                cmd += ["-c", col]

        elif action == "static":
            mode = pick_mode(modes, ["Static", "Direct", "Custom"])
            if not mode:
                continue
            cmd += ["-d", str(dev_id), "-m", mode]
            if hex_color:
                cmd += ["-c", hex_color]
        else:
            continue

        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=8, check=False)
            if proc.returncode == 0:
                ok_any = True
                targeted += 1
        except (OSError, subprocess.TimeoutExpired):
            continue

    remaining_fx = [
        z for z in fx_zones
        if (
            int(z.get("devId", -1)),
            None if z.get("zoneIdx") is None else int(z.get("zoneIdx")),
        ) not in cleared_keys
    ]
    sync_fx_worker(remaining_fx + added_fx)

    return ok_any, targeted


def set_color(hex_color, target="all"):
    hex_color = hex_color.lstrip("#").upper()
    if not HEX_RE.match(hex_color):
        return {"ok": False, "error": "invalid color"}
    if target not in ALLOWED_TARGETS:
        return {"ok": False, "error": "invalid target"}

    r = int(hex_color[0:2], 16)
    g = int(hex_color[2:4], 16)
    b = int(hex_color[4:6], 16)

    hubs = openlinkhub_active_hubs()
    olh_ok = False
    if hubs and target in ("all", "aio", "fans"):
        olh_ok = openlinkhub_post(
            "/api/color/all",
            {"color": {"red": r, "green": g, "blue": b, "brightness": 1}},
        )

    orgb_ok, orgb_count = apply_openrgb("color", hex_color, target=target, skip_corsair_hubs=bool(hubs))
    return {
        "ok": olh_ok or orgb_ok,
        "color": hex_color,
        "target": target,
        "devices": orgb_count + (len(hubs) if olh_ok else 0),
    }


def set_off(target="all"):
    if target not in ALLOWED_TARGETS:
        return {"ok": False, "error": "invalid target"}

    hubs = openlinkhub_active_hubs()
    olh_ok = False
    if hubs and target in ("all", "aio", "fans"):
        olh_ok = openlinkhub_post("/api/color/global", {"profile": "off"})

    orgb_ok, orgb_count = apply_openrgb("off", None, target=target, skip_corsair_hubs=bool(hubs))
    return {"ok": olh_ok or orgb_ok, "target": target, "devices": orgb_count + (len(hubs) if olh_ok else 0)}


def set_effect(effect, target="all", hex_color=None):
    if effect not in ALLOWED_EFFECTS:
        return {"ok": False, "error": "invalid effect"}
    if target not in ALLOWED_TARGETS:
        return {"ok": False, "error": "invalid target"}

    if hex_color:
        hex_color = hex_color.lstrip("#").upper()
        if not HEX_RE.match(hex_color):
            hex_color = None
    col = hex_color or read_theme_accent()

    hubs = openlinkhub_active_hubs()
    olh_ok = False
    if hubs and target in ("all", "aio", "fans"):
        olh_map = {"rainbow": "rainbow", "breathing": "colorpulse", "static": "static"}
        olh_ok = openlinkhub_post("/api/color/global", {"profile": olh_map[effect]})

    orgb_ok, orgb_count = apply_openrgb(effect, col, target=target, skip_corsair_hubs=bool(hubs))
    return {"ok": olh_ok or orgb_ok, "effect": effect, "target": target, "devices": orgb_count + (len(hubs) if olh_ok else 0)}


def set_cooling_profile(profile):
    if profile not in ALLOWED_SPEEDS:
        return {"ok": False, "error": "invalid speed profile"}
    hubs = openlinkhub_active_hubs()
    if not hubs:
        return {"ok": False, "error": "no openlinkhub hubs"}
    applied = 0
    for dev in hubs:
        serial = dev.get("Serial")
        get_dev = dev.get("GetDevice")
        if not serial or not isinstance(get_dev, dict):
            continue
        sub_devs = get_dev.get("devices") or get_dev.get("Devices")
        if not isinstance(sub_devs, dict):
            continue
        for ch in sub_devs.values():
            if not isinstance(ch, dict):
                continue
            if ch.get("HasSpeed") or ch.get("hasSpeed") or ch.get("rpm") is not None:
                ch_id = ch.get("channelId")
                if ch_id is not None:
                    if openlinkhub_post(
                        "/api/speed",
                        {"deviceId": str(serial), "channelId": int(ch_id), "profile": profile},
                    ):
                        applied += 1
    return {"ok": applied > 0, "profile": profile, "channels": applied}


def main():
    if len(sys.argv) < 2:
        sys.stdout.write(json.dumps({"ok": False, "error": "missing command"}))
        return

    cmd = sys.argv[1]
    if cmd == "color" and len(sys.argv) >= 3:
        target = sys.argv[3] if len(sys.argv) >= 4 else "all"
        res = set_color(sys.argv[2], target)
    elif cmd == "theme":
        target = sys.argv[2] if len(sys.argv) >= 3 else "all"
        res = set_color(read_theme_accent(), target)
    elif cmd == "off":
        target = sys.argv[2] if len(sys.argv) >= 3 else "all"
        res = set_off(target)
    elif cmd == "effect" and len(sys.argv) >= 3:
        target = sys.argv[3] if len(sys.argv) >= 4 else "all"
        color = sys.argv[4] if len(sys.argv) >= 5 else None
        res = set_effect(sys.argv[2], target, color)
    elif cmd == "speed" and len(sys.argv) >= 3:
        res = set_cooling_profile(sys.argv[2])
    else:
        res = {"ok": False, "error": "unknown command"}

    sys.stdout.write(json.dumps(res))


if __name__ == "__main__":
    main()
