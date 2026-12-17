#!/usr/bin/env python3
"""Collect system health, cooling, and configurable live energy telemetry as bounded JSON."""

import glob
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

from config import DEFAULT_CONFIG, clean_str, load_user_config

MAX_STR = 64
MAX_ITEMS = 16
OPENLINKHUB_URL = "http://127.0.0.1:27003/api/devices/"
OPENLINKHUB_MAX_BYTES = 512 * 1024

STANDARD_RAM_GB = (4, 8, 12, 16, 24, 32, 48, 64, 96, 128, 192, 256, 512)


def read_text(path):
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read().strip()
    except OSError:
        return ""


def infer_physical_ram_gb(total_gib):
    if total_gib <= 0:
        return 0
    for size in STANDARD_RAM_GB:
        if size * 0.85 <= total_gib <= size * 1.03:
            return size
    return int(round(total_gib))


def read_cpu(prev_total, prev_idle):
    model = "CPU"
    try:
        with open("/proc/cpuinfo", "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if line.startswith("model name"):
                    raw = line.split(":", 1)[1].strip()
                    raw = re.sub(r"\s+\d+-Core Processor$", "", raw)
                    raw = re.sub(r"^AMD\s+", "", raw)
                    raw = re.sub(r"^Intel\(R\)\s+Core\(TM\)\s+", "Intel ", raw)
                    raw = re.sub(r"\s+CPU\s+@.*$", "", raw)
                    model = clean_str(raw, 40)
                    break
    except OSError:
        pass

    total = 0
    idle = 0
    usage = 0.0
    try:
        line = read_text("/proc/stat").splitlines()[0]
        parts = [int(x) for x in line.split()[1:11]]
        idle = parts[3] + (parts[4] if len(parts) > 4 else 0)
        total = sum(parts)
        if prev_total > 0 and total > prev_total:
            dt = total - prev_total
            di = max(0, idle - prev_idle)
            usage = max(0.0, min(100.0, (1.0 - di / float(dt)) * 100.0))
    except (OSError, IndexError, ValueError):
        pass

    load1 = 0.0
    try:
        load1 = round(os.getloadavg()[0], 2)
    except OSError:
        pass

    tctl = None
    fallback_temp = None
    ccds = []
    ppt_watts = None

    for hdir in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        name = read_text(os.path.join(hdir, "name"))
        if name in ("k10temp", "zenpower"):
            for tpath in sorted(glob.glob(os.path.join(hdir, "temp*_input"))):
                raw_val = read_text(tpath)
                if not raw_val:
                    continue
                try:
                    c = float(raw_val) / 1000.0
                except ValueError:
                    continue
                if not (-20.0 <= c <= 140.0):
                    continue
                label = read_text(tpath.replace("_input", "_label")) or "Temp"
                if label == "Tctl":
                    tctl = round(c, 1)
                elif fallback_temp is None:
                    fallback_temp = round(c, 1)
                if label.startswith("Tccd"):
                    ccds.append({"label": clean_str(label, 12), "tempC": round(c, 1)})
        elif name == "coretemp":
            for tpath in sorted(glob.glob(os.path.join(hdir, "temp*_input"))):
                raw_val = read_text(tpath)
                if not raw_val:
                    continue
                try:
                    c = float(raw_val) / 1000.0
                except ValueError:
                    continue
                if not (-20.0 <= c <= 140.0):
                    continue
                label = read_text(tpath.replace("_input", "_label")) or "Temp"
                if "package" in label.lower() and tctl is None:
                    tctl = round(c, 1)
                elif fallback_temp is None:
                    fallback_temp = round(c, 1)
        elif name == "acpitz" and fallback_temp is None:
            raw_val = read_text(os.path.join(hdir, "temp1_input"))
            if raw_val:
                try:
                    c = float(raw_val) / 1000.0
                    if -20.0 <= c <= 140.0:
                        fallback_temp = round(c, 1)
                except ValueError:
                    pass
        elif name in ("amdgpu", "amd_energy"):
            p_label = read_text(os.path.join(hdir, "power1_label"))
            p_in = read_text(os.path.join(hdir, "power1_input"))
            if p_in and (p_label == "PPT" or ppt_watts is None):
                try:
                    w = float(p_in) / 1_000_000.0
                    if 0.0 <= w <= 500.0:
                        ppt_watts = round(w, 1)
                except ValueError:
                    pass

    if tctl is None:
        tctl = ccds[0]["tempC"] if ccds else fallback_temp

    return {
        "model": model,
        "usagePct": round(usage, 1),
        "tempC": tctl,
        "ccds": ccds[:4],
        "powerW": ppt_watts,
        "load1": load1,
        "statTotal": total,
        "statIdle": idle,
    }


def read_nvidia_gpu():
    cmd = [
        "nvidia-smi",
        "--query-gpu=name,temperature.gpu,utilization.gpu,utilization.memory,memory.used,memory.total,fan.speed,power.draw,power.limit",
        "--format=csv,noheader,nounits",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1.5, check=False)
        if proc.returncode != 0 or not proc.stdout.strip():
            return None
        line = proc.stdout.strip().splitlines()[0]
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 9:
            return None

        def fnum(idx):
            try:
                v = float(parts[idx])
                return v if v == v else None
            except ValueError:
                return None

        name = re.sub(r"^NVIDIA\s+GeForce\s+", "", parts[0])
        vram_used = fnum(4) or 0.0
        vram_total = fnum(5) or 0.0
        vram_pct = round((vram_used / vram_total) * 100.0, 1) if vram_total > 0 else 0.0

        return {
            "name": clean_str(name, 40),
            "tempC": round(fnum(1), 1) if fnum(1) is not None else None,
            "usagePct": round(fnum(2), 1) if fnum(2) is not None else 0.0,
            "memUtilPct": round(fnum(3), 1) if fnum(3) is not None else 0.0,
            "vramUsedGiB": round(vram_used / 1024.0, 2),
            "vramTotalGiB": round(vram_total / 1024.0, 1),
            "vramPct": vram_pct,
            "fanPct": round(fnum(6), 0) if fnum(6) is not None else None,
            "powerW": round(fnum(7), 1) if fnum(7) is not None else None,
            "powerLimitW": round(fnum(8), 0) if fnum(8) is not None else None,
        }
    except (OSError, subprocess.TimeoutExpired):
        return None


def read_amd_gpu():
    """Fallback telemetry for discrete AMD GPUs via Linux DRM sysfs."""
    for card in sorted(glob.glob("/sys/class/drm/card[0-9]*/device")):
        if read_text(os.path.join(card, "vendor")).lower() != "0x1002":
            continue
        busy_raw = read_text(os.path.join(card, "gpu_busy_percent"))
        vram_total_raw = read_text(os.path.join(card, "mem_info_vram_total"))
        vram_used_raw = read_text(os.path.join(card, "mem_info_vram_used"))
        if not vram_total_raw or not vram_total_raw.isdigit():
            continue
        vram_total_b = int(vram_total_raw)
        # Skip tiny integrated framebuffers (< 1 GiB) unless no discrete GPU exists
        if vram_total_b < 1024 * 1024 * 1024:
            continue
        vram_used_b = int(vram_used_raw) if vram_used_raw.isdigit() else 0
        usage = float(busy_raw) if busy_raw.isdigit() else 0.0

        temp_c = None
        power_w = None
        for hdir in sorted(glob.glob(os.path.join(card, "hwmon", "hwmon*"))):
            t_raw = read_text(os.path.join(hdir, "temp1_input"))
            if t_raw.isdigit():
                c = float(t_raw) / 1000.0
                if -20.0 <= c <= 140.0:
                    temp_c = round(c, 1)
            p_raw = read_text(os.path.join(hdir, "power1_average")) or read_text(os.path.join(hdir, "power1_input"))
            if p_raw.isdigit():
                w = float(p_raw) / 1_000_000.0
                if 0.0 <= w <= 800.0:
                    power_w = round(w, 1)
            break

        return {
            "name": "AMD Radeon GPU",
            "tempC": temp_c,
            "usagePct": round(usage, 1),
            "memUtilPct": 0.0,
            "vramUsedGiB": round(vram_used_b / (1024.0 ** 3), 2),
            "vramTotalGiB": round(vram_total_b / (1024.0 ** 3), 1),
            "vramPct": round((vram_used_b / float(vram_total_b)) * 100.0, 1) if vram_total_b > 0 else 0.0,
            "fanPct": None,
            "powerW": power_w,
            "powerLimitW": None,
        }
    return None


def read_gpu():
    return read_nvidia_gpu() or read_amd_gpu()


def read_memory():
    info = {}
    try:
        with open("/proc/meminfo", "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if ":" in line:
                    k, v = line.split(":", 1)
                    num = v.strip().split()[0]
                    if num.isdigit():
                        info[k] = int(num)
    except OSError:
        pass

    mem_total_kb = info.get("MemTotal", 0)
    mem_avail_kb = info.get("MemAvailable", 0)
    mem_used_kb = max(0, mem_total_kb - mem_avail_kb)
    swap_total_kb = info.get("SwapTotal", 0)
    swap_free_kb = info.get("SwapFree", 0)
    swap_used_kb = max(0, swap_total_kb - swap_free_kb)

    dimm_temps = []
    has_ddr5_sensors = False
    idx = 1
    for hdir in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        if read_text(os.path.join(hdir, "name")) == "spd5118":
            has_ddr5_sensors = True
            raw = read_text(os.path.join(hdir, "temp1_input"))
            if raw:
                try:
                    c = round(float(raw) / 1000.0, 1)
                    if -10.0 <= c <= 120.0:
                        dimm_temps.append({"label": f"DIMM {idx}", "tempC": c})
                        idx += 1
                except ValueError:
                    pass

    top_procs = []
    totals_kb = {}
    try:
        for entry in os.scandir("/proc"):
            if not entry.name.isdigit():
                continue
            status_path = os.path.join(entry.path, "status")
            try:
                name = ""
                rss_kb = 0
                with open(status_path, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        if line.startswith("Name:"):
                            name = line.split(":", 1)[1].strip()
                        elif line.startswith("VmRSS:"):
                            parts = line.split()
                            if len(parts) >= 2 and parts[1].isdigit():
                                rss_kb = int(parts[1])
                            break
                if name and rss_kb > 0:
                    totals_kb[name] = totals_kb.get(name, 0) + rss_kb
            except OSError:
                continue
        ranked = sorted(totals_kb.items(), key=lambda kv: kv[1], reverse=True)[:3]
        for proc_name, kb in ranked:
            top_procs.append({
                "name": clean_str(proc_name, 18),
                "gib": round(kb / (1024.0 * 1024.0), 1),
            })
    except OSError:
        pass

    total_gib = mem_total_kb / (1024.0 * 1024.0)
    return {
        "usedGiB": round(mem_used_kb / (1024.0 * 1024.0), 1),
        "totalGiB": round(total_gib, 1),
        "physicalGB": infer_physical_ram_gb(total_gib),
        "memType": "DDR5" if has_ddr5_sensors else "",
        "pct": round((mem_used_kb / float(mem_total_kb)) * 100.0, 1) if mem_total_kb > 0 else 0.0,
        "swapUsedGiB": round(swap_used_kb / (1024.0 * 1024.0), 1),
        "swapTotalGiB": round(swap_total_kb / (1024.0 * 1024.0), 1),
        "dimms": dimm_temps[:8],
        "topProcs": top_procs,
    }


def read_storage():
    disks = []
    seen_devs = set()
    preferred_mounts = ["/", "/boot"]
    mount_devs = {}

    try:
        with open("/proc/mounts", "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                parts = line.split()
                if len(parts) < 3:
                    continue
                dev, mnt, fstype = parts[0], parts[1], parts[2]
                if not dev.startswith("/dev/"):
                    continue
                if fstype in ("tmpfs", "devtmpfs", "squashfs", "overlay", "proc", "sysfs"):
                    continue
                mount_devs[mnt] = dev
    except OSError:
        pass

    candidate_mounts = [m for m in preferred_mounts if m in mount_devs]
    for m in sorted(mount_devs.keys()):
        if m not in candidate_mounts and (m.startswith("/mnt/") or m.startswith("/run/media/")):
            candidate_mounts.append(m)

    for mnt in candidate_mounts:
        dev = mount_devs.get(mnt, "")
        if dev in seen_devs:
            continue
        seen_devs.add(dev)
        try:
            st = os.statvfs(mnt)
            total = st.f_blocks * st.f_frsize
            avail = st.f_bavail * st.f_frsize
            used = max(0, total - st.f_bfree * st.f_frsize)
            if total <= 0:
                continue
            disks.append({
                "mount": clean_str(mnt, 24),
                "usedGB": round(used / 1e9, 1),
                "totalGB": round(total / 1e9, 1),
                "freeGB": round(avail / 1e9, 1),
                "pct": round((used / float(total)) * 100.0, 1),
            })
        except OSError:
            continue
        if len(disks) >= 4:
            break

    nvmes = []
    for hdir in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        if read_text(os.path.join(hdir, "name")) == "nvme":
            raw = read_text(os.path.join(hdir, "temp1_input"))
            model = read_text(os.path.join(hdir, "device", "model"))
            if not model:
                model = "NVMe"
            model = re.sub(r"\s+with Heatsink.*$", "", model, flags=re.IGNORECASE).strip()
            model = re.sub(r"^Samsung SSD\s+", "Samsung ", model)
            if raw:
                try:
                    c = round(float(raw) / 1000.0, 1)
                    if -10.0 <= c <= 120.0:
                        nvmes.append({"name": clean_str(model, 28), "tempC": c})
                except ValueError:
                    pass

    return {"disks": disks, "nvmes": nvmes[:6]}


def read_cooling():
    openlinkhub_online = False
    hubs = []
    channels = []
    liquid_temp = None
    active_profile = ""

    req = urllib.request.Request(OPENLINKHUB_URL, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=0.6) as resp:
            if resp.status == 200:
                openlinkhub_online = True
                raw = resp.read(OPENLINKHUB_MAX_BYTES)
                payload = json.loads(raw.decode("utf-8", errors="replace"))
                devices = payload.get("devices") if isinstance(payload, dict) else None
                if isinstance(devices, dict):
                    for key, dev in devices.items():
                        if key == "cluster" or not isinstance(dev, dict):
                            continue
                        serial = clean_str(dev.get("Serial") or key, 48)
                        product = clean_str(dev.get("Product") or "Corsair Hub", 40)
                        hubs.append({"serial": serial, "product": product})

                        get_dev = dev.get("GetDevice")
                        if not isinstance(get_dev, dict):
                            continue
                        sub_devs = get_dev.get("devices") or get_dev.get("Devices")
                        if isinstance(sub_devs, dict):
                            for ch_key, ch in sub_devs.items():
                                if not isinstance(ch, dict):
                                    continue
                                name = clean_str(ch.get("name") or ch.get("Name") or f"Ch {ch_key}", 32)
                                rpm = ch.get("rpm") if "rpm" in ch else ch.get("Rpm")
                                temp = ch.get("temperature") if "temperature" in ch else ch.get("Temperature")
                                prof = clean_str(ch.get("profile") or ch.get("Profile") or "", 24)
                                is_pump = bool(
                                    ch.get("AIO")
                                    or ch.get("isPump")
                                    or ch.get("IsPump")
                                    or ch.get("IsCpuBlock")
                                    or "pump" in name.lower()
                                    or "aio" in name.lower()
                                    or "titan" in name.lower()
                                    or "h100" in name.lower()
                                    or "h150" in name.lower()
                                    or "h170" in name.lower()
                                )
                                try:
                                    rpm_val = int(round(float(rpm))) if rpm is not None else None
                                except (TypeError, ValueError):
                                    rpm_val = None
                                try:
                                    temp_val = round(float(temp), 1) if temp is not None and float(temp) > 0 else None
                                except (TypeError, ValueError):
                                    temp_val = None

                                if temp_val is not None and (is_pump or liquid_temp is None):
                                    liquid_temp = temp_val
                                if prof and not active_profile:
                                    active_profile = prof

                                if rpm_val is not None or temp_val is not None:
                                    channels.append({
                                        "serial": serial,
                                        "channelId": ch.get("channelId", ch_key),
                                        "name": name,
                                        "rpm": rpm_val,
                                        "tempC": temp_val,
                                        "isPump": is_pump,
                                        "profile": prof,
                                    })
                        else:
                            temp = get_dev.get("temperature") or get_dev.get("Temperature")
                            rpm = get_dev.get("rpm") or get_dev.get("Rpm")
                            try:
                                temp_val = round(float(temp), 1) if temp is not None and float(temp) > 0 else None
                            except (TypeError, ValueError):
                                temp_val = None
                            try:
                                rpm_val = int(round(float(rpm))) if rpm is not None else None
                            except (TypeError, ValueError):
                                rpm_val = None
                            if temp_val is not None and liquid_temp is None:
                                liquid_temp = temp_val
                            if rpm_val is not None or temp_val is not None:
                                channels.append({
                                    "serial": serial,
                                    "channelId": 0,
                                    "name": product,
                                    "rpm": rpm_val,
                                    "tempC": temp_val,
                                    "isPump": True,
                                    "profile": "",
                                })
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        pass

    # Fallback: motherboard hwmon fan sensors
    for hdir in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        chip = read_text(os.path.join(hdir, "name"))
        for fpath in sorted(glob.glob(os.path.join(hdir, "fan*_input"))):
            raw = read_text(fpath)
            if not raw or not raw.isdigit():
                continue
            rpm = int(raw)
            if rpm <= 0:
                continue
            label = read_text(fpath.replace("_input", "_label")) or os.path.basename(fpath).replace("_input", "")
            channels.append({
                "serial": "",
                "channelId": -1,
                "name": clean_str(f"{chip} {label}", 28),
                "rpm": rpm,
                "tempC": None,
                "isPump": "pump" in label.lower() or "aio" in label.lower(),
                "profile": "",
            })

    return {
        "openlinkhubOnline": openlinkhub_online,
        "hubCount": len(hubs),
        "liquidTempC": liquid_temp,
        "activeProfile": active_profile,
        "channels": channels[:MAX_ITEMS],
    }


def read_theme_accent():
    path = os.path.expanduser("~/.local/state/omarchy/current/theme/colors.toml")
    text = read_text(path)
    m = re.search(r'^\s*accent\s*=\s*"#([0-9a-fA-F]{6})"', text, re.MULTILINE)
    return m.group(1).upper() if m else "00E5FF"


def compute_energy(cpu, gpu, cfg):
    cpu_w = float(cpu.get("powerW") or 0.0)
    gpu_w = float(gpu.get("powerW") or 0.0) if gpu else 0.0
    base_w = float(cfg["baseSystemWatts"])
    eff = float(cfg["psuEfficiency"])
    unit_rate = float(cfg["unitRate"])
    standing = float(cfg["standingChargePerDay"])

    dc_w = cpu_w + gpu_w + base_w
    wall_w = dc_w / eff if eff > 0 else dc_w

    cost_per_hour = (wall_w / 1000.0) * unit_rate
    cost_day_24h = cost_per_hour * 24.0
    cost_week_247 = cost_per_hour * 168.0
    cost_month_247 = cost_per_hour * 720.0

    return {
        "tariffName": cfg["tariffName"],
        "currencyCode": cfg["currencyCode"],
        "currencySymbol": cfg["currencySymbol"],
        "currencySubunit": cfg["currencySubunit"],
        "unitRate": round(unit_rate, 4),
        "standingChargePerDay": round(standing, 4),
        "cpuW": round(cpu_w, 1),
        "gpuW": round(gpu_w, 1),
        "baseW": round(base_w, 0),
        "psuEffPct": int(round(eff * 100)),
        "wallW": round(wall_w, 1),
        "costPerHour": round(cost_per_hour, 5),
        "costDay24h": round(cost_day_24h, 2),
        "costWeek247": round(cost_week_247, 2),
        "costMonth247": round(cost_month_247, 2),
    }


def main():
    prev_total = 0
    prev_idle = 0
    if len(sys.argv) >= 3:
        try:
            prev_total = max(0, int(sys.argv[1]))
            prev_idle = max(0, int(sys.argv[2]))
        except ValueError:
            pass

    cfg = load_user_config()
    cpu = read_cpu(prev_total, prev_idle)
    gpu = read_gpu()
    memory = read_memory()
    storage = read_storage()
    cooling = read_cooling()
    energy = compute_energy(cpu, gpu, cfg)

    out = {
        "cpu": cpu,
        "gpu": gpu,
        "memory": memory,
        "storage": storage,
        "cooling": cooling,
        "energy": energy,
        "themeAccentHex": read_theme_accent(),
    }
    sys.stdout.write(json.dumps(out, separators=(",", ":")))


if __name__ == "__main__":
    main()
