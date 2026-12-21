"""Capture only the official VVD window. No desktop or keyboard fallback."""
import io
import json
import subprocess
import tempfile
from pathlib import Path

import Quartz
from PIL import Image

BUTTONS = dict(up="UP", down="DOWN", left="LEFT", right="RIGHT", select="ENTER",
               back="BACK", home="HOMEPAGE", menu="MENU", rewind="REWIND",
               play="PLAYPAUSE", forward="FASTFORWARD")


def cli(*args):
    return subprocess.check_output(["vega", *args], timeout=200).decode()


def connect():
    if not json.loads(cli("virtual-device", "status"))["running"]:
        print(cli("virtual-device", "start", "--timeout", "180"))
    devices = cli("device", "list")
    for line in devices.splitlines():
        if line.strip().startswith("VirtualDevice :"):
            print(line, flush=True)
            return line.split(" - ")[1]
    raise RuntimeError("Vega VirtualDevice is not yet connected. Retry ./tvlab local")


def press(key):
    return cli("device", "run-cmd", "-d", "VirtualDevice", "-c",
               "inputd-cli button_press KEY_" + BUTTONS[key]).strip()


def frame():
    windows = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll, 0)
    matches = [int(w["kCGWindowNumber"]) for w in windows
               if w.get("kCGWindowOwnerName") == "vega-virtual-device"
               and w.get("kCGWindowName") == "Vega Virtual Device"]
    if len(matches) != 1:
        raise ValueError("Open one VVD window and allow Screen Recording for your terminal.")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "window.png"
        subprocess.run(["/usr/sbin/screencapture", "-x", "-o", "-l" + str(matches[0]), str(path)],
                       timeout=6, check=True, capture_output=True)
        with Image.open(path) as window:
            window.thumbnail((1440, 900))
            out = io.BytesIO()
            window.convert("RGB").save(out, "JPEG", quality=88)
            return out.getvalue()
