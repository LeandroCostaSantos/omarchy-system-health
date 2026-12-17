#!/usr/bin/env python3
"""Synchronized OpenRGB SDK effect worker for Breathing (all components in sync)
and Rainbow (for Direct-only Corsair iCUE LINK hubs).

Reads state from $XDG_RUNTIME_DIR/omarchy-system-health/rgb-fx-state.json
and streams smooth frames at ~18 FPS over a single persistent TCP socket to
127.0.0.1:6742. Exits automatically when no animated entries remain (0% CPU idle).
"""

import colorsys
import json
import math
import os
import signal
import socket
import struct
import tempfile
import time

OPENRGB_HOST = "127.0.0.1"
OPENRGB_PORT = 6742

NET_PACKET_ID_REQUEST_PROTOCOL_VERSION = 40
NET_PACKET_ID_SET_CLIENT_NAME = 50
NET_PACKET_ID_RGBCONTROLLER_UPDATELEDS = 1050
NET_PACKET_ID_RGBCONTROLLER_UPDATEZONELEDS = 1051

running = True


def get_runtime_dir():
    base = os.environ.get("XDG_RUNTIME_DIR")
    if base and os.path.isdir(base) and os.access(base, os.W_OK):
        path = os.path.join(base, "omarchy-system-health")
    else:
        path = os.path.join(tempfile.gettempdir(), f"omarchy-system-health-{os.getuid()}")
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


STATE_PATH = os.path.join(get_runtime_dir(), "rgb-fx-state.json")
PID_PATH = os.path.join(get_runtime_dir(), "rgb-fx.pid")


def handle_sig(_signum, _frame):
    global running
    running = False


def send_pkt(sock, dev_id, pkt_id, data=b""):
    sock.sendall(struct.pack("<4sIII", b"ORGB", dev_id, pkt_id, len(data)) + data)


def recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise EOFError("OpenRGB SDK closed connection")
        buf.extend(chunk)
    return bytes(buf)


def recv_pkt(sock):
    magic, dev_id, pkt_id, length = struct.unpack("<4sIII", recv_exact(sock, 16))
    data = recv_exact(sock, length) if length else b""
    return dev_id, pkt_id, data


def connect_sdk():
    sock = socket.create_connection((OPENRGB_HOST, OPENRGB_PORT), timeout=2.0)
    sock.settimeout(2.0)
    send_pkt(sock, 0, NET_PACKET_ID_REQUEST_PROTOCOL_VERSION, struct.pack("<I", 3))
    recv_pkt(sock)
    send_pkt(sock, 0, NET_PACKET_ID_SET_CLIENT_NAME, b"OmarchySystemHealthFX\x00")
    return sock


def update_device_leds(sock, dev_id, rgb_tuples):
    count = len(rgb_tuples)
    payload = bytearray(4 + 2 + count * 4)
    struct.pack_into("<IH", payload, 0, len(payload), count)
    off = 6
    for r, g, b in rgb_tuples:
        payload[off] = r
        payload[off + 1] = g
        payload[off + 2] = b
        payload[off + 3] = 0
        off += 4
    send_pkt(sock, dev_id, NET_PACKET_ID_RGBCONTROLLER_UPDATELEDS, bytes(payload))


def update_zone_leds(sock, dev_id, zone_idx, rgb_tuples):
    count = len(rgb_tuples)
    payload = bytearray(4 + 4 + 2 + count * 4)
    struct.pack_into("<IIH", payload, 0, len(payload), zone_idx, count)
    off = 10
    for r, g, b in rgb_tuples:
        payload[off] = r
        payload[off + 1] = g
        payload[off + 2] = b
        payload[off + 3] = 0
        off += 4
    send_pkt(sock, dev_id, NET_PACKET_ID_RGBCONTROLLER_UPDATEZONELEDS, bytes(payload))


def load_state():
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("zones"), list):
            return data["zones"]
    except (OSError, ValueError):
        pass
    return []


def parse_hex(hex_str):
    s = str(hex_str or "00E5FF").lstrip("#")
    if len(s) != 6:
        return 0, 229, 255
    try:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except ValueError:
        return 0, 229, 255


def main():
    signal.signal(signal.SIGTERM, handle_sig)
    signal.signal(signal.SIGINT, handle_sig)

    try:
        with open(PID_PATH, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
        os.chmod(PID_PATH, 0o600)
    except OSError:
        pass

    sock = None
    last_mtime = 0.0
    entries = []
    t0 = time.monotonic()

    try:
        while running:
            try:
                st = os.stat(STATE_PATH)
                if st.st_mtime != last_mtime:
                    last_mtime = st.st_mtime
                    entries = load_state()
            except OSError:
                entries = []

            if not entries:
                break

            if sock is None:
                try:
                    sock = connect_sdk()
                except OSError:
                    time.sleep(0.5)
                    continue

            now = time.monotonic() - t0
            raw_wave = 0.5 - 0.5 * math.cos(now * 1.65)
            breath_level = 0.05 + 0.95 * (raw_wave ** 1.6)
            base_hue = (now * 0.16) % 1.0

            try:
                for entry in entries:
                    dev_id = int(entry["devId"])
                    zone_idx = entry.get("zoneIdx")
                    led_count = max(1, min(512, int(entry["ledCount"])))
                    effect = entry.get("effect")

                    if effect == "rainbow":
                        leds = []
                        for i in range(led_count):
                            h = (base_hue + (i / float(led_count))) % 1.0
                            r, g, b = colorsys.hsv_to_rgb(h, 1.0, 0.9)
                            leds.append((int(r * 255), int(g * 255), int(b * 255)))
                    elif effect == "breathing":
                        br, bg, bb = parse_hex(entry.get("color"))
                        r = int(round(br * breath_level))
                        g = int(round(bg * breath_level))
                        b = int(round(bb * breath_level))
                        leds = [(r, g, b)] * led_count
                    else:
                        continue

                    if zone_idx is None:
                        update_device_leds(sock, dev_id, leds)
                    else:
                        update_zone_leds(sock, dev_id, int(zone_idx), leds)
            except OSError:
                try:
                    sock.close()
                except OSError:
                    pass
                sock = None
                time.sleep(0.3)
                continue

            time.sleep(0.055)
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        try:
            if os.path.exists(PID_PATH):
                with open(PID_PATH, "r", encoding="utf-8") as f:
                    if f.read().strip() == str(os.getpid()):
                        os.unlink(PID_PATH)
        except OSError:
            pass


if __name__ == "__main__":
    main()
