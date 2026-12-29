#!/usr/bin/env python3
"""OpenDeck device plugin for the Ulanzi D200X and D200H.

Both share one USB ID and protocol, and nothing the device reports tells them
apart, so the model is a global setting (``model``). The D200X is exposed to
OpenDeck as a device with:

    * 14 LCD keys  -- a 5x3 grid where the last two cells of the bottom row are
      a single, double-width screen (device index 13).
    * 2 side buttons (device indices 15/16), reported to OpenDeck as touchpoints.
    * 3 rotary encoders (device indices 17/18/19), reported as encoders.

The D200H has the same 14 screens and neither the side buttons nor the dials.
Each model registers under its own device ID, so OpenDeck keeps a separate set
of profiles for each layout.

OpenDeck grid position -> D200X hardware index is the identity mapping:

    Keypad  0..12  -> screens 0..12          (rows 1 and 2, plus 10/11/12)
    Keypad  13     -> the double-width screen
    Keypad  14     -> unused (right half of the double-width screen)
    Keypad  15/16  -> the two small side buttons  (touchpoints 1 and 2)
    Encoder 0/1/2  -> dials 17/18/19

OpenDeck renders every key to a 144x144 JPEG data URL and pushes it with
`setImage`; the plugin batches those into a single ZIP bundle (the only way the
D200X accepts icons) and writes it over raw HID.
"""

from __future__ import annotations

import argparse
import asyncio
import glob
import hashlib
import io
import json
import logging
import os
import queue
import shutil
import struct
import subprocess
import sys
import threading
import time
import zipfile
from base64 import b64decode
from typing import Dict, List, Optional, Tuple

try:
    # The pip hidapi wheel's `hid` goes through libusb on Linux, which needs a USB
    # udev rule and detaches the kernel driver; its `hidraw` twin has the same API
    # over /dev/hidraw*, like the distro packages' `hid`. The frozen Linux build
    # ships the wheel, so prefer `hidraw` there.
    if sys.platform.startswith("linux"):
        try:
            import hidraw as hid
        except ImportError:
            import hid
    else:
        import hid
except ImportError:  # pragma: no cover - reported at runtime
    hid = None

try:
    from PIL import Image
except ImportError:  # pragma: no cover - reported at runtime
    Image = None

try:
    import websockets
except ImportError:  # pragma: no cover - reported at runtime
    websockets = None

try:
    import psutil
except ImportError:  # optional on Linux, where /proc is read directly
    psutil = None


# --------------------------------------------------------------------------- #
# Device constants
# --------------------------------------------------------------------------- #

VENDOR_ID = 0x2207
PRODUCT_ID = 0x0019

PACKET_SIZE = 1024
VENDOR_INTERFACE = 0  # interface 1 is a boot keyboard, locked by Windows
CHUNK_DATA = 1016  # payload bytes carried by the first packet
HEADER = b"\x7c\x7c"

CMD_SET_BUTTONS = 0x0001
CMD_GET_BASE = 0x0003
CMD_SET_SMALL_WINDOW = 0x0006
CMD_SET_BRIGHTNESS = 0x000A
CMD_SET_LABEL_STYLE = 0x000B
CMD_IN_BUTTON = 0x0101
CMD_IN_BUTTON_ALT = 0x0102
CMD_IN_GET_BASE = 0x0303

ICON_SIZE = 196          # native icon resolution of a single screen
WIDE_ICON_WIDTH = 392    # the double-width screen is squeezed from 392 -> 196
# The wide screen's real panel is 458x196 (bitfocus/companion-surface-ulanzi-
# stream-controller), so pictures composed for it -- the background --
# are laid out at that ratio before being squeezed into the 196x196 icon.
WIDE_SCREEN_WIDTH = 458

# How many paddings to pack before giving up on a clean bundle layout. They are
# picked by looking up which ones fit (see build_bundle), so the first or second
# one is nearly always clean.
BUNDLE_LAYOUT_ATTEMPTS = 20

# Small-window (double-width screen) modes understood by the firmware.
WINDOW_MODE_STATS = 0
WINDOW_MODE_CLOCK = 1
WINDOW_MODE_IMAGE = 2
# Digital clock variants, as Ulanzi Studio sends them (IDs from USBPcap captures
# in bitfocus/companion-surface-ulanzi-stream-controller). Each takes a suffix
# after the 12H/24H marker; see _push_window_mode.
WINDOW_MODE_DATE_TIME_WEEKDAY = 200
WINDOW_MODE_TIME_WEEKDAY = 201
WINDOW_MODE_TIME_DATE = 202
WINDOW_MODE_TIME = 203
DIGITAL_CLOCK_MODES = frozenset({WINDOW_MODE_DATE_TIME_WEEKDAY, WINDOW_MODE_TIME_WEEKDAY,
                                 WINDOW_MODE_TIME_DATE, WINDOW_MODE_TIME})

# What the wide screen shows when no other action occupies it. Stored in the
# plugin's global settings and edited from the "Wide screen" property inspector.
ACTION_WIDE_SCREEN = "io.github.kastro5.ulanzi-d200.widescreen"
WIDE_SETTING = "wideMode"
# Milliseconds in which a second press of the same key is ignored; 0 is off.
REPRESS_SETTING = "repressGuard"
MAX_REPRESS_GUARD = 2000
# Global setting: a black border of this many pixels (of 196) around every key's
# picture, so artwork that fills its square doesn't run into the screen's edge.
KEY_MARGIN_SETTING = "keyMargin"
MAX_KEY_MARGIN = 24
WIDE_MODES = {
    "clock": WINDOW_MODE_CLOCK,   # the firmware's own clock
    "stats": WINDOW_MODE_STATS,   # the firmware's CPU/RAM/GPU gauges
    "off": WINDOW_MODE_IMAGE,     # image mode fed a black icon
    "time": WINDOW_MODE_TIME,
    "timedate": WINDOW_MODE_TIME_DATE,
    "timeweekday": WINDOW_MODE_TIME_WEEKDAY,
    "datetimeweekday": WINDOW_MODE_DATE_TIME_WEEKDAY,
}
# Date and weekday text for the digital clocks, which the firmware prints as
# given. Picked by OpenDeck's UI language (-info), English otherwise.
CLOCK_LOCALES = {
    "en": ("%Y/%m/%d", ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")),
    "de": ("%d.%m.%Y", ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")),
    "es": ("%d/%m/%Y", ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")),
}
# Optional picture under the firmware's clock/gauges: the firmware draws them
# over the wide cell without clearing it, so whatever we paint there once is
# the background. Any aspect works; it is scaled to cover the wide screen.
WIDE_BACKGROUND_FILE = "wide_background.png"
WIDE_DEFAULT = "clock"

# --------------------------------------------------------------------------- #
# OpenDeck device description
# --------------------------------------------------------------------------- #

DEVICE_TYPE = 0  # plain key grid (type 7 would enable Stream Deck+ LCD strips)

ROWS = 3
COLUMNS = 5
ENCODERS = 3      # on the D200X; see MODELS
TOUCHPOINTS = 2

KEY_COUNT = ROWS * COLUMNS          # 15 grid slots
WIDE_KEY = 13                       # the double-width screen
PHANTOM_KEY = 14                    # right half of WIDE_KEY, not addressable
SCREEN_KEYS = [i for i in range(KEY_COUNT) if i != PHANTOM_KEY]  # 0..13
TOUCHPOINT_KEYS = [KEY_COUNT + i for i in range(TOUCHPOINTS)]    # 15, 16
DIAL_BASE = 17                      # hardware index of encoder 0


class Model:
    def __init__(self, device_id: str, name: str, encoders: int, touchpoints: int):
        self.id = device_id  # first two chars must match DeviceNamespace ("ul")
        self.name = name
        self.encoders = encoders
        self.touchpoints = touchpoints


MODELS = {
    "d200x": Model("ulanzi-d200x", "Ulanzi D200X", ENCODERS, TOUCHPOINTS),
    "d200h": Model("ulanzi-d200h", "Ulanzi D200H", 0, 0),
}
MODEL_SETTING = "model"

# Explicit layout for OpenDeck builds that accept one (nekename/OpenDeck#359,
# layoutVersion 1), so the wide screen is drawn as one key spanning both cells.
# Stock OpenDeck ignores these fields and keeps drawing the rows x columns grid.
# Metrics match OpenDeck's legacy grid: 112 px keys on a 132 px pitch.
LAYOUT_VERSION = 1
LAYOUT_KEY = 112
LAYOUT_PITCH = 132
LAYOUT_MARGIN = 10


def build_layout(model: "Model") -> dict:
    def at(column: float, row: float) -> Tuple[int, int]:
        return (LAYOUT_MARGIN + round(column * LAYOUT_PITCH),
                LAYOUT_MARGIN + round(row * LAYOUT_PITCH))

    def rect(controller: str, position: int, x: int, y: int, width: int, height: int,
             surface: Optional[str] = None) -> dict:
        control = {"controller": controller, "position": position, "shape": "rect",
                   "x": x, "y": y, "width": width, "height": height}
        if surface:
            control["surface"] = surface
        return control

    controls = []
    for index in SCREEN_KEYS:
        x, y = at(index % COLUMNS, index // COLUMNS)
        span = 2 if index == WIDE_KEY else 1
        controls.append(rect("Keypad", index, x, y,
                             LAYOUT_KEY + (span - 1) * LAYOUT_PITCH, LAYOUT_KEY, "screen"))

    grid_width = COLUMNS * LAYOUT_PITCH - (LAYOUT_PITCH - LAYOUT_KEY)
    height = ROWS * LAYOUT_PITCH

    # D200X extras, in the order the legacy renderer shows them: a row of
    # dials under the keys, then the two small side buttons.
    for i in range(model.encoders):
        x, y = at(i * (COLUMNS - 1) / max(model.encoders - 1, 1), ROWS)
        controls.append({"controller": "Encoder", "position": i, "shape": "circle",
                         "cx": x + LAYOUT_KEY // 2, "cy": y + LAYOUT_KEY // 2, "r": LAYOUT_KEY // 2})
    if model.encoders:
        height += LAYOUT_PITCH
    if model.touchpoints:
        _, y = at(0, height // LAYOUT_PITCH)
        row_width = model.touchpoints * LAYOUT_PITCH - (LAYOUT_PITCH - LAYOUT_KEY)
        left = LAYOUT_MARGIN + (grid_width - row_width) // 2
        for i, position in enumerate(TOUCHPOINT_KEYS[:model.touchpoints]):
            controls.append(rect("Keypad", position, left + i * LAYOUT_PITCH, y,
                                 LAYOUT_KEY, LAYOUT_KEY // 2))
        height += LAYOUT_KEY // 2 + (LAYOUT_PITCH - LAYOUT_KEY)

    screen_height = ROWS * LAYOUT_PITCH - (LAYOUT_PITCH - LAYOUT_KEY)
    return {
        "canvas": {"width": grid_width + 2 * LAYOUT_MARGIN,
                   "height": height - (LAYOUT_PITCH - LAYOUT_KEY) + 2 * LAYOUT_MARGIN,
                   "unit": "px"},
        "surfaces": [{"id": "screen", "kind": "display", "x": LAYOUT_MARGIN, "y": LAYOUT_MARGIN,
                      "width": grid_width, "height": screen_height}],
        "controls": controls,
    }


DEFAULTS_FILE = "defaults.json"  # written by the installer, e.g. {"model": "d200h"}


def plugin_dir() -> str:
    # A PyInstaller build unpacks the script to a temp dir; the exe is what
    # sits in the plugin folder.
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def default_model() -> str:
    """The model to assume until the global settings name one."""
    try:
        with open(os.path.join(plugin_dir(), DEFAULTS_FILE), encoding="utf-8") as handle:
            model = str(json.load(handle).get(MODEL_SETTING, "")).lower()
    except (OSError, ValueError, AttributeError):
        model = ""
    return model if model in MODELS else "d200x"


MODEL_DEFAULT = default_model()

# Earlier bundle IDs, newest first: the upstream one before 1.3.0, then
# dev.kastro5.* until 1.4.0 (a domain we don't own). OpenDeck keeps global
# settings per bundle ID, so the first start under the new ID carries them over.
LEGACY_PLUGINS = ("dev.kastro5.ulanzi-d200.sdPlugin", "com.ulanzi.d200x.sdPlugin")


def legacy_settings() -> tuple[str, dict]:
    """The newest old plugin's global settings, from OpenDeck's config dir (<config>/plugins/<us>)."""
    config = os.path.dirname(os.path.dirname(plugin_dir()))
    for legacy in LEGACY_PLUGINS:
        try:
            with open(os.path.join(config, "settings", legacy + ".json"), encoding="utf-8") as handle:
                settings = json.load(handle)
        except (OSError, ValueError):
            continue
        if isinstance(settings, dict) and settings:
            return legacy, settings
    return "", {}


def legacy_plugins_installed() -> list[str]:
    """Old copies would claim the same USB device; they cannot run alongside."""
    plugins = os.path.dirname(plugin_dir())
    return [legacy for legacy in LEGACY_PLUGINS if os.path.isdir(os.path.join(plugins, legacy))]

# --------------------------------------------------------------------------- #
# Timing
# --------------------------------------------------------------------------- #

FLUSH_DEBOUNCE = 0.35    # coalesce a burst of setImage events into one bundle
# A page switch starts with OpenDeck clearing the whole deck; 0.1-0.2 s later it
# reports every key of the new page, the empty ones too. Send the page once all
# are in, and never the cleared deck in between: that would be a black page, and
# MIN_BUNDLE_INTERVAL would hold the real one back behind it.
PAGE_SETTLE = 0.03       # after the last report, for pictures replaced right away
PAGE_TIMEOUT = 0.6       # send what there is if the next key takes longer than this
FLUSH_RETRY = 0.05       # a flush that is due while another one is running
ICON_CACHE_SIZE = 256    # rendered pictures kept, about 20 KiB each
# Never push ZIP bundles faster than this. D200X_MIN_INTERVAL overrides it,
# for measuring how far a given firmware can be pushed.
# 0.5 s held for 2.5 min of 1- to 4-key bundles (~125 KiB) back to back without a
# single firmware reset once bundles carry only the changed cells.
MIN_BUNDLE_INTERVAL = float(os.environ.get("D200X_MIN_INTERVAL", "0.5"))
CLOCK_INTERVAL = 2.0     # how often the CPU/RAM/GPU gauges are refreshed
GPU_INTERVAL = 5.0       # GPU utilisation is the expensive one to sample
# After a short reset every cell is sent again. That full bundle is the largest
# there is and may itself reset the deck, so repeats wait longer and longer.
RESEND_BACKOFF = (10.0, 300.0)   # seconds: first wait, longest wait
BUNDLE_TRIES = 3         # give up on a bundle the deck keeps failing on
RECONNECT_GRACE = 30.0   # tolerate this long of HID absence before deregistering
SETTINGS_WAIT = 2.0      # how long the first registration waits to learn the model
HID_READ_TIMEOUT_MS = 25  # also the longest a queued write waits to go out
# The firmware falls back to its boot logo when the host goes quiet for well
# under a minute (homedeck pings it every second). Restating the brightness is
# a keep-alive that redraws nothing; restating the clock mode would blink.
KEEPALIVE_INTERVAL = 5.0

IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"
# Both Windows and macOS HIDAPI expect the leading report ID byte on writes.
NEEDS_REPORT_ID = IS_WINDOWS or IS_MACOS
# psutil is the portable CPU/RAM source where /proc is unavailable.
USES_PSUTIL = IS_WINDOWS or IS_MACOS

logger = logging.getLogger("d200x")


# --------------------------------------------------------------------------- #
# Raw HID protocol
# --------------------------------------------------------------------------- #

def build_packet(command: int, data: bytes, length: int) -> bytes:
    """Build a 1024-byte control packet."""
    packet = bytearray(PACKET_SIZE)
    packet[0:2] = HEADER
    packet[2:4] = struct.pack(">H", command)
    packet[4:8] = struct.pack("<I", length)
    packet[8:8 + len(data)] = data
    return bytes(packet)


def write_packet(dev, packet: bytes) -> None:
    """Write one 1024-byte output report.

    The device uses no report IDs. hidraw takes the report as-is, but the
    Windows and macOS HID stacks want a leading report ID byte (0) -- without
    it hidapi sends the 0x7c header as the ID and everything shifts by one byte.
    On macOS, hidapi may also hand the leading zero back on input reports, so
    parse_input() strips it when present.
    """
    dev.write(b"\x00" + packet if NEEDS_REPORT_ID else packet)


def send_command(dev, command: int, payload: bytes) -> None:
    write_packet(dev, build_packet(command, payload, len(payload)))


def send_bundle(dev, data: bytes) -> None:
    """Send a ZIP bundle: one header packet followed by raw 1024-byte chunks."""
    first = data[:CHUNK_DATA].ljust(CHUNK_DATA, b"\x00")
    write_packet(dev, build_packet(CMD_SET_BUTTONS, first, len(data)))
    for offset in range(CHUNK_DATA, len(data), PACKET_SIZE):
        write_packet(dev, data[offset:offset + PACKET_SIZE].ljust(PACKET_SIZE, b"\x00"))


def parse_input(data: bytes) -> Optional[Tuple[int, bool, Optional[int]]]:
    """Decode an input report.

    Returns ``(index, pressed, dial_event)`` where ``dial_event`` is None for
    normal keys and 0=release, 1=press, 2=turn left, 3=turn right for dials.
    """
    if len(data) > 2 and data[0] == 0 and data[1:3] == HEADER:
        data = data[1:]
    if len(data) < 12 or data[0:2] != HEADER:
        return None
    command = struct.unpack(">H", data[2:4])[0]
    if command == CMD_IN_GET_BASE:
        length = struct.unpack("<I", data[4:8])[0]
        raw_json = data[8:8 + min(length, len(data) - 8)].rstrip(b"\x00")
        version = None
        try:
            payload = json.loads(raw_json.decode("utf-8", errors="replace"))
            if isinstance(payload, dict):
                raw_version = payload.get("Dversion") or payload.get("version")
                if isinstance(raw_version, str) and raw_version.strip():
                    version = raw_version.strip()
        except ValueError:
            pass
        if version:
            logger.info("Deck firmware: %s", version)
        else:
            logger.debug("Deck GETBASE response without firmware version")
        return None
    if command not in (CMD_IN_BUTTON, CMD_IN_BUTTON_ALT):
        return None

    body = data[8:12]
    index = body[1]
    if index in (17, 18, 19) or body[2] == 2:
        return index, body[3] == 1, body[3]
    return index, body[3] == 0x01, None


# --------------------------------------------------------------------------- #
# Image handling
# --------------------------------------------------------------------------- #

def _decode_data_url(image: str) -> Optional[bytes]:
    if not image:
        return None
    if "," in image and image.startswith("data:"):
        image = image.split(",", 1)[1]
    try:
        return b64decode(image)
    except Exception:
        return None


def render_icon(raw: bytes, wide: bool, margin: int = 0) -> bytes:
    """Convert an OpenDeck-rendered image into a D200X icon PNG.

    The double-width screen is driven by a 196x196 icon that the firmware
    stretches to 2:1, so a wide icon is composed on a 392x196 canvas (square
    artwork centred, black bars either side) and then squeezed back down.
    ``margin`` shrinks a key's picture inside a black border of that many pixels.
    """
    with Image.open(io.BytesIO(raw)) as src:
        img = src.convert("RGB").resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS)
        if margin and not wide:
            inner = img.resize((ICON_SIZE - 2 * margin,) * 2, Image.Resampling.LANCZOS)
            img = Image.new("RGB", (ICON_SIZE, ICON_SIZE), (0, 0, 0))
            img.paste(inner, (margin, margin))
        if wide:
            canvas = Image.new("RGB", (WIDE_ICON_WIDTH, ICON_SIZE), (0, 0, 0))
            canvas.paste(img, ((WIDE_ICON_WIDTH - ICON_SIZE) // 2, 0))
            img = canvas.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        img.save(out, format="PNG", optimize=True)
        return out.getvalue()


def render_background(path: str) -> Optional[bytes]:
    """Scale-and-crop a picture to the wide screen, then squeeze it like a wide icon."""
    try:
        with Image.open(path) as src:
            img = src.convert("RGB")
    except (OSError, ValueError):
        return None
    scale = max(WIDE_SCREEN_WIDTH / img.width, ICON_SIZE / img.height)
    img = img.resize((round(img.width * scale), round(img.height * scale)), Image.Resampling.LANCZOS)
    left, top = (img.width - WIDE_SCREEN_WIDTH) // 2, (img.height - ICON_SIZE) // 2
    img = img.crop((left, top, left + WIDE_SCREEN_WIDTH, top + ICON_SIZE))
    img = img.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()


def blank_icon() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (ICON_SIZE, ICON_SIZE), (0, 0, 0)).save(out, format="PNG", optimize=True)
    return out.getvalue()


def _pack(icons: Dict[int, bytes], omit: frozenset, padding: int) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        # First, and stored as is: each byte of it moves everything behind it
        # by exactly one byte.
        zf.writestr("dummy.txt", "x" * padding, zipfile.ZIP_STORED)

        manifest: Dict[str, dict] = {}
        written: Dict[str, bool] = {}
        for index in SCREEN_KEYS:
            if index in omit:
                continue
            entry = {"State": 0, "ViewParam": [{"Text": ""}]}
            png = icons.get(index)
            if png:
                # Content-addressed so identical icons are stored once and a
                # changed icon always gets a name the firmware hasn't cached.
                name = f"icons/{hashlib.sha1(png).hexdigest()[:12]}.png"
                if name not in written:
                    zf.writestr(name, png)
                    written[name] = True
                entry["ViewParam"][0]["Icon"] = name
            manifest[f"{index % COLUMNS}_{index // COLUMNS}"] = entry

        zf.writestr("manifest.json", json.dumps(manifest, sort_keys=True,
                                               separators=(",", ":"), indent=2))
    return buffer.getvalue()


def _clean_layout(data: bytes, shift: int = 0) -> bool:
    """Whether no packet would start with a byte the firmware chokes on, with
    the contents moved back by ``shift`` bytes."""
    start = CHUNK_DATA - shift
    if start < 0:
        start += PACKET_SIZE
    packet_starts = data[start::PACKET_SIZE]
    return b"\x00" not in packet_starts and b"\x7c" not in packet_starts


def build_bundle(icons: Dict[int, bytes], omit: Optional[frozenset] = None) -> bytes:
    """Pack icons + manifest into the ZIP bundle the firmware expects.

    Cells listed in ``omit`` get no manifest entry at all. A cell that is named
    in the manifest is repainted when the bundle lands, so the wide screen is
    left out whenever the firmware is the one drawing it -- otherwise every
    push flashes the icon underneath for as long as the repaint takes.

    The firmware chokes on 0x00/0x7c bytes landing on a 1024-byte packet
    boundary. Compressing a full page takes over 10 ms and most layouts are bad,
    so pack once, look up which paddings would move the contents to a clean
    layout, and only pack again with those.
    """
    omit = omit or frozenset()
    base = data = _pack(icons, omit, 1)
    if _clean_layout(base):
        return base
    attempts = 0
    for shift in range(1, PACKET_SIZE):
        if not _clean_layout(base, shift):
            continue
        # The ZIP's own offsets and checksums differ a little, so check again.
        data = _pack(icons, omit, 1 + shift)
        if _clean_layout(data):
            return data
        attempts += 1
        if attempts >= BUNDLE_LAYOUT_ATTEMPTS:
            break

    logger.warning("No clean bundle layout after %d attempts; sending anyway",
                   BUNDLE_LAYOUT_ATTEMPTS)
    return data


# --------------------------------------------------------------------------- #
# System statistics
# --------------------------------------------------------------------------- #

class SystemStats:
    """CPU / RAM / GPU utilisation, read straight from /proc and /sys.

    The firmware has no way of measuring the host, so the three percentages it
    draws on the status screen are whatever the last SET_SMALL_WINDOW command
    carried -- send zeroes and the gauges sit at zero.

    Where there is no /proc (Windows), CPU and RAM come from psutil instead,
    and the GPU only from nvidia-smi.
    """

    def __init__(self) -> None:
        self._cpu_prev: Optional[Tuple[int, int]] = None
        self._gpu_nodes = sorted(glob.glob("/sys/class/drm/card*/device/gpu_busy_percent"))
        self._nvidia = None if self._gpu_nodes else shutil.which("nvidia-smi")
        self._gpu_value = 0
        self._gpu_read = 0.0

    def read(self) -> Tuple[int, int, int]:
        return self._cpu(), self._memory(), self._gpu()

    def _cpu(self) -> int:
        if USES_PSUTIL and psutil is not None:
            # Like /proc/stat, the first call only sets the baseline.
            return max(0, min(100, round(psutil.cpu_percent(interval=None))))
        try:
            with open("/proc/stat") as handle:
                fields = [int(value) for value in handle.readline().split()[1:]]
        except (OSError, ValueError):
            return 0
        if len(fields) < 5:
            return 0

        idle = fields[3] + fields[4]  # idle + iowait
        total = sum(fields)
        previous, self._cpu_prev = self._cpu_prev, (idle, total)
        if previous is None:
            return 0

        total_delta = total - previous[1]
        if total_delta <= 0:
            return 0
        busy = total_delta - (idle - previous[0])
        return max(0, min(100, round(100 * busy / total_delta)))

    def _memory(self) -> int:
        if USES_PSUTIL and psutil is not None:
            return max(0, min(100, round(psutil.virtual_memory().percent)))
        values: Dict[str, int] = {}
        try:
            with open("/proc/meminfo") as handle:
                for line in handle:
                    key, _, rest = line.partition(":")
                    if key in ("MemTotal", "MemAvailable"):
                        values[key] = int(rest.split()[0])
                        if len(values) == 2:
                            break
        except (OSError, ValueError):
            return 0

        total = values.get("MemTotal", 0)
        if total <= 0:
            return 0
        return max(0, min(100, round(100 * (total - values.get("MemAvailable", 0)) / total)))

    def _gpu(self) -> int:
        now = time.monotonic()
        if now - self._gpu_read < GPU_INTERVAL:
            return self._gpu_value
        self._gpu_read = now

        for node in self._gpu_nodes:  # amdgpu exposes this directly
            try:
                with open(node) as handle:
                    self._gpu_value = max(0, min(100, int(handle.read().strip())))
                return self._gpu_value
            except (OSError, ValueError):
                continue

        if self._nvidia:
            try:
                result = subprocess.run(
                    [self._nvidia, "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, timeout=2, check=True,
                    # Don't flash a console window for every sample.
                    creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0)
                self._gpu_value = max(0, min(100, int(result.stdout.split()[0])))
            except Exception:
                # Don't keep paying for a query that does not work.
                self._nvidia = None
                self._gpu_value = 0
        return self._gpu_value


# --------------------------------------------------------------------------- #
# HID worker
# --------------------------------------------------------------------------- #

class HidWorker(threading.Thread):
    """Owns the HID handle: all reads and writes happen on this thread.

    The D200X briefly resets its USB interface while it decodes a large icon
    bundle. That looks exactly like an unplug, so the worker silently reopens
    the handle and only reports a disconnect once the device has been missing
    for ``RECONNECT_GRACE`` seconds.
    """

    def __init__(self, loop: asyncio.AbstractEventLoop, on_connect, on_reacquire, on_disconnect, on_input):
        super().__init__(name="d200x-hid", daemon=True)
        self._loop = loop
        self._on_connect = on_connect
        self._on_reacquire = on_reacquire
        self._on_disconnect = on_disconnect
        self._on_input = on_input
        self._commands: "queue.Queue[Tuple[str, tuple]]" = queue.Queue()
        self._retry: Optional[Tuple[str, tuple]] = None  # failed write, goes first
        self._failures = 0
        self._stop = threading.Event()
        self._dev = None
        self._announced = False
        self._missing_since: Optional[float] = None
        self._last_write = 0.0
        self._brightness: Optional[bytes] = None  # last SET_BRIGHTNESS payload

    # -- public API (thread safe) ------------------------------------------- #

    def submit(self, kind: str, *args) -> None:
        self._commands.put((kind, args))

    def stop(self) -> None:
        self._stop.set()

    # -- internals ---------------------------------------------------------- #

    def _dispatch(self, callback, *args) -> None:
        self._loop.call_soon_threadsafe(callback, *args)

    def _open(self) -> bool:
        try:
            devices = hid.enumerate(VENDOR_ID, PRODUCT_ID)
            if not devices:
                return False
            # Prefer the vendor interface; hidraw has always listed it first,
            # Windows makes no such promise, and macOS hidapi may report
            # interface_number as -1. Exclude the keyboard-emulation interface
            # (usage page 0x01, usage 0x06) when another collection exists.
            candidates = [
                d for d in devices
                if not ((d.get("usage_page") or 0) == 0x01 and (d.get("usage") or 0) == 0x06)
            ] or devices
            candidates.sort(key=lambda d: (
                d.get("interface_number") != VENDOR_INTERFACE,
                (d.get("usage_page") or 0) < 0xFF00,
            ))
            dev = hid.device()
            dev.open_path(candidates[0]["path"])
        except Exception as exc:
            logger.debug("Open failed: %s", exc)
            return False

        self._dev = dev
        self._missing_since = None
        if not self._announced:
            # Drop stale writes queued while the deck was disconnected so
            # _on_device_connected() sends GETBASE and style commands first.
            while True:
                try:
                    self._commands.get_nowait()
                except queue.Empty:
                    break
            self._retry, self._failures = None, 0
            self._announced = True
            logger.info("Deck connected")
            self._dispatch(self._on_connect)
        else:
            logger.info("Deck HID handle reacquired")
            self._dispatch(self._on_reacquire)
        return True

    def _drop(self, reason: str) -> None:
        if self._dev is not None:
            try:
                self._dev.close()
            except Exception:
                pass
            self._dev = None
        if self._missing_since is None:
            self._missing_since = time.monotonic()
            logger.debug("HID handle lost (%s)", reason)

    def _check_gone(self) -> None:
        if (self._announced and self._missing_since is not None
                and time.monotonic() - self._missing_since > RECONNECT_GRACE):
            self._announced = False
            self._missing_since = None
            logger.warning("Deck gone for %.0fs — reporting disconnect", RECONNECT_GRACE)
            self._dispatch(self._on_disconnect)

    def _run_commands(self) -> None:
        while True:
            if self._retry is not None:
                kind, args = self._retry
            else:
                try:
                    kind, args = self._commands.get_nowait()
                except queue.Empty:
                    return
            try:
                if kind == "bundle":
                    send_bundle(self._dev, args[0])
                elif kind == "command":
                    send_command(self._dev, args[0], args[1])
                    if args[0] == CMD_SET_BRIGHTNESS:
                        self._brightness = args[1]
                self._last_write = time.monotonic()
                self._retry, self._failures = None, 0
            except Exception as exc:
                # Keep the write for after the reconnect, ahead of the queue: a
                # bundle carries only some cells, so an older one landing after
                # a newer one would put old pictures back.
                self._retry = (kind, args)
                self._failures += 1
                if kind == "bundle" and self._failures >= BUNDLE_TRIES:
                    # Don't hold up everything behind it. Its cells are sent
                    # again after the reacquire that follows.
                    logger.warning("Gave up on a bundle after %d tries", self._failures)
                    self._retry, self._failures = None, 0
                self._drop(f"write: {exc}")
                return

    def _keep_alive(self) -> None:
        if self._brightness is None or time.monotonic() - self._last_write < KEEPALIVE_INTERVAL:
            return
        try:
            send_command(self._dev, CMD_SET_BRIGHTNESS, self._brightness)
            self._last_write = time.monotonic()
        except Exception as exc:
            self._drop(f"keep-alive: {exc}")

    def run(self) -> None:
        while not self._stop.is_set():
            if self._dev is None:
                if not self._open():
                    self._check_gone()
                    time.sleep(1.0)
                continue

            self._run_commands()
            if self._dev is not None:
                self._keep_alive()
            if self._dev is None:
                continue

            try:
                # Blocks (without the GIL) until a report arrives or the timeout
                # passes, so an idle deck costs a few wakeups a second rather
                # than a busy poll, and key presses are picked up immediately.
                report = self._dev.read(PACKET_SIZE, HID_READ_TIMEOUT_MS)
            except Exception as exc:
                self._drop(f"read: {exc}")
                continue

            if report:
                event = parse_input(bytes(report))
                if event:
                    self._dispatch(self._on_input, event)

        self._drop("shutdown")


# --------------------------------------------------------------------------- #
# Plugin
# --------------------------------------------------------------------------- #

class D200XPlugin:
    def __init__(self, port: int, uuid: str, register_event: str, language: str = "en"):
        self._clock_locale = CLOCK_LOCALES.get(language[:2].lower(), CLOCK_LOCALES["en"])
        self._port = port
        self._uuid = uuid
        self._register_event = register_event
        self._ws = None
        self._loop: asyncio.AbstractEventLoop
        self._hid: Optional[HidWorker] = None

        self._icons: Dict[int, bytes] = {}
        self._blank = b""
        # What each cell is known to show, as the SHA-1 of the icon last sent to
        # it. Only cells that differ go into the next bundle: a cell named in the
        # manifest is repainted, so naming unchanged ones blinks the whole deck.
        # Cleared whenever the device may have lost its picture (reconnect,
        # firmware reset, model switch) so the next bundle is a full one.
        self._sent_cells: Dict[int, bytes] = {}
        self._resend_handle: Optional[asyncio.TimerHandle] = None
        self._last_resend = float("-inf")
        self._resend_wait = 0.0
        self._flush_handle: Optional[asyncio.TimerHandle] = None
        self._flush_task: Optional[asyncio.Task] = None
        self._last_bundle = 0.0
        self._registered = False
        self._window_mode = WINDOW_MODE_CLOCK
        self._window_mode_sent: Optional[int] = None
        self._wide_setting = WIDE_DEFAULT
        self._settings_seen = False
        self._wide_blanked = False         # is our background in the wide cell?
        self._wide_contexts: set = set()   # our own action sitting on the wide key
        self._stats = SystemStats()
        self._stats_cache: Tuple[int, int, int] = (0, 0, 0)
        self._model = MODELS[MODEL_DEFAULT]
        self._hid_started = False
        self._raw_icons: Dict[int, bytes] = {}      # OpenDeck's images, to redraw on a border change
        self._key_margin = 0
        self._repress_guard = 0.0                   # seconds, 0 = off
        self._last_press: Dict[int, float] = {}     # key -> monotonic time of its last press
        self._swallowed: set = set()                # keys whose release must be dropped too
        self._icon_cache: Dict[tuple, bytes] = {}   # see _rendered
        self._page_deadline: Optional[float] = None  # loop time; set while a page switch comes in
        self._page_missing: set = set()             # keys not reported yet since it started
        self._background: Optional[bytes] = None    # wide-cell picture under the clock

    # -- websocket ---------------------------------------------------------- #

    async def _send(self, payload: dict) -> None:
        if self._ws is None:
            logger.warning("Dropped %s: no websocket", payload.get("event"))
            return
        try:
            await self._ws.send(json.dumps(payload))
        except Exception as exc:
            logger.warning("Failed to send %s: %s", payload.get("event"), exc)

    async def run(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._blank = await asyncio.to_thread(blank_icon)
        background = os.path.join(plugin_dir(), WIDE_BACKGROUND_FILE)
        if os.path.isfile(background):
            self._background = await asyncio.to_thread(render_background, background)
            logger.info("Wide background: %s", "loaded" if self._background else "unreadable")

        self._hid = HidWorker(
            self._loop,
            lambda: self._loop.create_task(self._on_device_connected()),
            self._on_device_reacquired,
            lambda: self._loop.create_task(self._on_device_disconnected()),
            self._on_hid_input,
        )

        clock: Optional[asyncio.Task] = None
        try:
            async with websockets.connect(f"ws://127.0.0.1:{self._port}") as ws:
                self._ws = ws
                await self._send({"event": self._register_event, "uuid": self._uuid})
                logger.info("Registered plugin %s on port %d", self._uuid, self._port)
                await self._send({"event": "getGlobalSettings", "context": self._uuid})

                # Only now may the HID worker report a connection: registerDevice
                # has nowhere to go before the socket is up. Hold it a little
                # longer, until the settings say which model this is, so the
                # wrong layout never shows up first.
                self._loop.call_later(SETTINGS_WAIT, self._start_hid)
                clock = self._loop.create_task(self._clock_loop())
                minute = self._loop.create_task(self._minute_loop())

                async for message in ws:
                    try:
                        await self._on_message(json.loads(message))
                    except Exception:
                        logger.exception("Error handling message")
        finally:
            if clock is not None:
                clock.cancel()
                minute.cancel()
            self._hid.stop()
        logger.info("Websocket closed, exiting")

    def _start_hid(self) -> None:
        if not self._hid_started:
            self._hid_started = True
            self._hid.start()

    # -- device lifecycle --------------------------------------------------- #

    async def _register_device(self) -> None:
        await self._send({
            "event": "registerDevice",
            "payload": {
                "id": self._model.id,
                "plugin": self._uuid,
                "name": self._model.name,
                "rows": ROWS,
                "columns": COLUMNS,
                "encoders": self._model.encoders,
                "touchpoints": self._model.touchpoints,
                "infobars": 0,
                "type": DEVICE_TYPE,
                "layoutVersion": LAYOUT_VERSION,
                "layout": build_layout(self._model),
            },
        })
        self._registered = True
        logger.info("Registered device %s with OpenDeck", self._model.id)

    async def _on_device_connected(self) -> None:
        await self._register_device()

        # A device that has just been powered up is showing its boot logo, and
        # one that was merely replugged is showing whatever it had before. Either
        # way we no longer know what is in the wide cell, so the next bundle has
        # to repaint it. The same goes for every key, so forget what we sent.
        self._wide_blanked = False
        self._sent_cells.clear()

        # Mirror Ulanzi Studio's initial GETBASE handshake so the firmware
        # transitions immediately from standalone mode to host mode.
        self._hid.submit("command", CMD_GET_BASE, b"")

        # OpenDeck bakes titles into the images it renders, so the firmware must
        # not draw labels of its own on top.
        self._hid.submit("command", CMD_SET_LABEL_STYLE, json.dumps({
            "Align": "bottom",
            "Color": 0xFFFFFF,
            "FontName": "Roboto",
            "ShowTitle": False,
            "Size": 10,
            "Weight": 80,
        }).encode("utf-8"))
        self._push_window_mode("device connected")

        if self._icons:
            # Re-arm the cached bundle rather than asking OpenDeck to re-render:
            # a rerender request on every firmware reset turns into a loop.
            logger.info("Restoring %d cached icons", len(self._icons))
            self._schedule_flush()
        else:
            await self._send({"event": "rerenderImages", "payload": self._model.id})

    def _on_device_reacquired(self) -> None:
        """The deck was away for a moment and may have lost some pictures."""
        if self._resend_handle is not None:
            return
        since = time.monotonic() - self._last_resend
        first, longest = RESEND_BACKOFF
        if since > 2 * longest:
            self._resend_wait = 0.0
        delay = max(0.0, self._resend_wait - since)
        self._resend_wait = min(max(2 * self._resend_wait, first), longest)
        self._resend_handle = self._loop.call_later(delay, self._resend_all)

    def _resend_all(self) -> None:
        self._resend_handle = None
        self._last_resend = time.monotonic()
        logger.info("Sending every key again after a short reset")
        self._sent_cells.clear()
        self._wide_blanked = False
        self._schedule_flush()

    async def _on_device_disconnected(self) -> None:
        if not self._registered:
            return
        self._registered = False
        await self._send({"event": "deregisterDevice", "payload": self._model.id})
        logger.info("Deregistered device %s", self._model.id)

    async def _switch_model(self, model: Model) -> None:
        """Swap the layout OpenDeck sees, without touching the hardware."""
        registered = self._registered
        if registered:
            await self._on_device_disconnected()
        self._model = model
        # The other model has its own profile, so nothing cached carries over.
        self._icons.clear()
        self._sent_cells.clear()
        self._raw_icons.clear()
        self._wide_contexts.clear()
        if registered:
            await self._register_device()
            await self._send({"event": "rerenderImages", "payload": self._model.id})

    # -- inbound events ----------------------------------------------------- #

    async def _on_message(self, message: dict) -> None:
        event = message.get("event")
        if event == "setImage":
            self._on_set_image(message)
        elif event == "setBrightness":
            brightness = max(0, min(100, int(message.get("brightness", 100))))
            self._hid.submit("command", CMD_SET_BRIGHTNESS, str(brightness).encode("ascii"))
            logger.debug("Brightness -> %d", brightness)
        elif event == "didReceiveGlobalSettings":
            self._on_global_settings((message.get("payload") or {}).get("settings") or {})
        elif event in ("willAppear", "willDisappear"):
            self._on_appearance(event, message)
        elif event in ("deviceDidConnect", "deviceDidDisconnect"):
            pass
        else:
            logger.debug("Ignoring event %s", event)

    def _on_global_settings(self, settings: dict) -> None:
        if not settings and not self._settings_seen:
            legacy, settings = legacy_settings()
            if settings:
                logger.info("Carried over the settings of %s", legacy)
                self._loop.create_task(self._send(
                    {"event": "setGlobalSettings", "context": self._uuid, "payload": settings}))
        model = MODELS.get(str(settings.get(MODEL_SETTING, MODEL_DEFAULT)).lower(),
                           MODELS[MODEL_DEFAULT])
        if model is not self._model:
            logger.info("Model: %s", model.name)
            self._loop.create_task(self._switch_model(model))
        self._start_hid()
        try:
            margin = max(0, min(MAX_KEY_MARGIN, int(settings.get(KEY_MARGIN_SETTING, 0))))
        except (TypeError, ValueError):
            margin = 0
        self._set_key_margin(margin)
        try:
            guard = max(0, min(MAX_REPRESS_GUARD, int(settings.get(REPRESS_SETTING, 0)))) / 1000
        except (TypeError, ValueError):
            guard = 0.0
        if guard != self._repress_guard:
            self._repress_guard = guard
            logger.info("Ignore double presses: %s", f"{guard:.1f} s" if guard else "off")

        mode = str(settings.get(WIDE_SETTING, WIDE_DEFAULT)).lower()
        if mode not in WIDE_MODES:
            mode = WIDE_DEFAULT
        if mode == self._wide_setting and self._settings_seen:
            return
        self._settings_seen = True
        self._wide_setting = mode
        logger.info("Wide screen: %s", mode)
        self._apply_wide_mode()

    def _on_appearance(self, event: str, message: dict) -> None:
        """Track our own 'Wide screen' action so its icon does not fight the mode."""
        if message.get("action") != ACTION_WIDE_SCREEN or message.get("device") != self._model.id:
            return

        payload = message.get("payload") or {}
        coordinates = payload.get("coordinates") or {}
        if payload.get("controller", "Keypad") != "Keypad":
            return
        if coordinates.get("row", 0) * COLUMNS + coordinates.get("column", 0) != WIDE_KEY:
            return

        context = json.dumps(message.get("context"), sort_keys=True)
        if event == "willAppear":
            self._wide_contexts.add(context)
        else:
            self._wide_contexts.discard(context)
        logger.info("Wide screen action %s (%s)",
                    "placed" if event == "willAppear" else "removed", self._wide_setting)
        self._apply_wide_mode()

    def _on_set_image(self, message: dict) -> None:
        if message.get("device") not in (None, self._model.id):
            return

        controller = message.get("controller")
        position = message.get("position")

        if controller is None and position is None:
            self._icons.clear()
            self._raw_icons.clear()
            self._start_page()
            return

        # The dials have no displays of their own.
        if controller != "Keypad" or not isinstance(position, int):
            return
        if position == PHANTOM_KEY or position not in SCREEN_KEYS:
            # 14 is the right half of the wide screen; 15/16 are the side
            # buttons, which have no display.
            return

        raw = _decode_data_url(message.get("image") or "")
        if raw is None:
            self._icons.pop(position, None)
            self._raw_icons.pop(position, None)
            self._key_changed(position)
            return

        try:
            icon = self._rendered(raw, wide=(position == WIDE_KEY))
        except Exception as exc:
            logger.warning("Could not decode image for key %s: %s", position, exc)
            return

        self._raw_icons[position] = raw
        self._icons[position] = icon
        self._key_changed(position)

    def _rendered(self, raw: bytes, wide: bool) -> bytes:
        """render_icon, remembering the result: OpenDeck sends a page's pictures
        two or three times on every switch, and each takes about 10 ms."""
        key = (hashlib.sha1(raw).digest(), wide, self._key_margin)
        icon = self._icon_cache.pop(key, None)
        if icon is None:
            icon = render_icon(raw, wide=wide, margin=self._key_margin)
            if len(self._icon_cache) >= ICON_CACHE_SIZE:
                self._icon_cache.pop(next(iter(self._icon_cache)))  # least recently used
        self._icon_cache[key] = icon
        return icon

    def _set_key_margin(self, margin: int) -> None:
        """Redraw every key with a new border; OpenDeck won't resend the images."""
        if margin == self._key_margin:
            return
        self._key_margin = margin
        logger.info("Key border: %d px", margin)
        for position, raw in self._raw_icons.items():
            try:
                self._icons[position] = render_icon(raw, wide=(position == WIDE_KEY), margin=margin)
            except Exception as exc:
                logger.warning("Could not redraw key %s: %s", position, exc)
        self._schedule_flush()

    # -- outbound HID input ------------------------------------------------- #

    def _on_hid_input(self, event: Tuple[int, bool, Optional[int]]) -> None:
        index, pressed, dial = event

        if dial is not None:
            if not (DIAL_BASE <= index < DIAL_BASE + self._model.encoders):
                return
            position = index - DIAL_BASE
            if dial == 1:
                payload = {"event": "encoderDown", "payload": {"device": self._model.id, "position": position}}
            elif dial == 0:
                payload = {"event": "encoderUp", "payload": {"device": self._model.id, "position": position}}
            elif dial in (2, 3):
                payload = {"event": "encoderChange", "payload": {
                    "device": self._model.id, "position": position, "ticks": -1 if dial == 2 else 1}}
            else:
                return
        elif index in SCREEN_KEYS or index in TOUCHPOINT_KEYS[:self._model.touchpoints]:
            if index == WIDE_KEY and pressed and self._window_mode == WINDOW_MODE_IMAGE:
                # The firmware toggles its local small-window page on wide-key
                # presses; re-assert image mode immediately so its built-in
                # clock does not stay overlaid on a custom wide-screen image.
                self._push_window_mode("wide key pressed")
            # A key that switches pages is often tapped again because the deck
            # shows the new page only after a moment, and that tap lands on
            # whatever the new page has in the same place. Off by default: it
            # would also drop intentional fast presses (volume, undo, counters).
            if pressed:
                now = time.monotonic()
                last = self._last_press.get(index)
                if self._repress_guard and last is not None and now - last < self._repress_guard:
                    self._swallowed.add(index)
                    logger.debug("Ignored a second press of key %d", index)
                    return
                self._last_press[index] = now
            elif index in self._swallowed:
                self._swallowed.discard(index)
                return
            payload = {"event": "keyDown" if pressed else "keyUp",
                       "payload": {"device": self._model.id, "position": index}}
        else:
            logger.debug("Unmapped hardware index %d", index)
            return

        self._loop.create_task(self._send(payload))

    # -- icon bundle flushing ----------------------------------------------- #

    def _start_page(self) -> None:
        """OpenDeck cleared the deck: hold everything until the new page is in."""
        self._page_deadline = self._loop.time() + PAGE_TIMEOUT
        self._page_missing = set(SCREEN_KEYS) - {WIDE_KEY}
        if self._flush_handle is not None:
            self._flush_handle.cancel()
        self._flush_handle = self._loop.call_at(self._page_deadline, self._start_flush)

    def _key_changed(self, position: int) -> None:
        if self._page_deadline is None:
            self._schedule_flush()
            return
        if position in self._page_missing:
            # Only a key's first report buys more time, so this can't go on forever.
            self._page_missing.discard(position)
            self._page_deadline = self._loop.time() + PAGE_TIMEOUT
            if self._page_missing:
                self._flush_handle.cancel()
                self._flush_handle = self._loop.call_at(self._page_deadline, self._start_flush)
        if not self._page_missing:
            self._flush_handle.cancel()
            self._flush_handle = self._loop.call_at(
                min(self._loop.time() + PAGE_SETTLE, self._page_deadline), self._start_flush)

    def _schedule_flush(self) -> None:
        # A fixed window, not a trailing debounce: restarting the timer on every
        # event starves the deck completely while a plugin updates faster than
        # FLUSH_DEBOUNCE (an animation, a countdown, a dial being turned).
        if self._flush_handle is not None:
            return
        self._flush_handle = self._loop.call_later(FLUSH_DEBOUNCE, self._start_flush)

    def _start_flush(self) -> None:
        self._flush_handle = None
        if self._page_deadline is not None:
            self._page_deadline = None
            if self._page_missing:
                logger.info("Page switch: nothing from OpenDeck for keys %s", sorted(self._page_missing))
        if self._flush_task is None or self._flush_task.done():
            self._flush_task = self._loop.create_task(self._flush())
        else:
            # A bundle is already on its way out; queue another pass after it.
            self._flush_handle = self._loop.call_later(FLUSH_RETRY, self._start_flush)

    async def _flush(self) -> None:
        if not self._registered:
            return
        wait = MIN_BUNDLE_INTERVAL - (time.monotonic() - self._last_bundle)
        if wait > 0:
            await asyncio.sleep(wait)
        if self._page_deadline is not None:
            return  # the deck was cleared meanwhile; the new page has its own flush

        icons = {index: self._icons.get(index, self._blank) for index in SCREEN_KEYS}

        mode = self._wide_mode()
        if mode != self._window_mode:
            self._window_mode = mode
            self._push_window_mode()

        # In clock and stats mode the firmware draws the wide screen itself, so
        # keep that cell out of the bundle entirely: naming it would repaint it
        # on every push, which reads as a flicker. "Off" is image mode fed a
        # black icon, so it stays in.
        omit = frozenset() if mode == WINDOW_MODE_IMAGE else frozenset({WIDE_KEY})

        # The firmware draws the clock and the gauges *over* the wide cell rather
        # than clearing it first, and a cell left out of the bundle is painted by
        # nobody else, so whatever was there shows through from behind: the boot
        # logo after the device has been off the mains, or the icon of an action
        # that used to sit on the key. Lay down a black background the first time
        # we take the cell over, then go back to omitting it -- one repaint at
        # connect costs nothing, one on every push is the flicker we just fixed.
        under = self._background or self._blank
        if omit and not self._wide_blanked:
            omit = frozenset()
            icons[WIDE_KEY] = under

        # While the firmware draws the wide cell, whatever we last sent there is
        # gone from view; forget it so taking the cell back repaints it.
        if WIDE_KEY in omit:
            self._sent_cells.pop(WIDE_KEY, None)

        # Delta bundle: a cell named in the manifest is repainted, a cell left out
        # keeps its picture (the wide-screen omit above relies on the same rule).
        # So only the cells whose icon actually changed go out, and a live key no
        # longer makes every other key blink with it.
        digests = {i: hashlib.sha1(icons[i]).digest() for i in SCREEN_KEYS if i not in omit}
        changed = [i for i, d in digests.items() if self._sent_cells.get(i) != d]
        if not changed:
            return
        omit = frozenset(SCREEN_KEYS) - frozenset(changed)

        bundle = await asyncio.to_thread(build_bundle, icons, omit)
        for i in changed:
            self._sent_cells[i] = digests[i]
        self._last_bundle = time.monotonic()
        self._hid.submit("bundle", bundle)
        logger.info("Pushed icon bundle (%d of %d cells, %.1f KiB%s)", len(changed), len(digests),
                    len(bundle) / 1024, "" if WIDE_KEY in omit else ", wide cell repainted")
        if WIDE_KEY not in omit:
            # This bundle paints the wide cell, so its background stops being a
            # guess: ours if that is what went out, an icon otherwise -- and an
            # icon has to be cleared again once the firmware takes the cell back.
            self._wide_blanked = icons[WIDE_KEY] == under
            if mode != WINDOW_MODE_IMAGE:
                # Painting the cell drops the firmware out of clock and stats
                # mode, and _apply_wide_mode will not restate a mode it believes
                # is already set, so the device would sit on its own default
                # screen -- the gauges, frozen at whatever the last command
                # carried. Restate it behind the bundle; the queue is FIFO.
                self._push_window_mode("wide cell repainted")

    # -- small window ------------------------------------------------------- #

    def _wide_shows_action(self) -> bool:
        """True when the wide screen is displaying another action's icon."""
        return WIDE_KEY in self._icons and not self._wide_contexts

    def _wide_mode(self) -> int:
        if self._wide_shows_action():
            return WINDOW_MODE_IMAGE
        return WIDE_MODES[self._wide_setting]

    def _apply_wide_mode(self) -> None:
        mode = self._wide_mode()
        if mode != self._window_mode:
            self._window_mode = mode
            self._push_window_mode()
        self._schedule_flush()

    def _push_window_mode(self, note: str = "") -> None:
        cpu, memory, gpu = self._stats_cache
        now = time.localtime()
        date_format, weekdays = self._clock_locale
        date, weekday = time.strftime(date_format, now), weekdays[now.tm_wday]
        suffix = {
            WINDOW_MODE_DATE_TIME_WEEKDAY: f"{date} {weekday}",
            WINDOW_MODE_TIME_WEEKDAY: weekday,
            WINDOW_MODE_TIME_DATE: date,
        }.get(self._window_mode, "")
        # The 7-field form Ulanzi Studio sends: the digital clocks need the
        # 12H/24H marker and their suffix; the older modes ignore both.
        payload = (f"{self._window_mode}|{cpu}|{memory}|{time.strftime('%H:%M:%S', now)}|{gpu}"
                   f"|24H|{suffix}")
        self._hid.submit("command", CMD_SET_SMALL_WINDOW, payload.encode("utf-8"))
        # Worth a line whenever the mode itself is at stake: a mode command that
        # never lands leaves the wide screen on a display nobody asked for, and
        # without this the log says nothing about it. The gauge refresh restates
        # the same mode twice a second-ish and stays quiet.
        if note or self._window_mode != self._window_mode_sent:
            logger.info("Small window mode %d%s", self._window_mode,
                        f" ({note})" if note else "")
        self._window_mode_sent = self._window_mode

    async def _clock_loop(self) -> None:
        while True:
            await asyncio.sleep(CLOCK_INTERVAL)
            if not self._registered or self._window_mode != WINDOW_MODE_STATS:
                # Only the gauges need feeding. Restating clock or image mode
                # just makes the firmware repaint the screen, which blinks.
                continue
            self._stats_cache = await asyncio.to_thread(self._stats.read)
            self._push_window_mode()

    async def _minute_loop(self) -> None:
        # Unlike the old clock (mode 1), the digital clocks don't run on their
        # own: they show the time they were last sent and stay frozen there. So
        # restate it at every minute boundary, where the digits change anyway
        # and the repaint can't be seen as a blink.
        while True:
            await asyncio.sleep(60.05 - time.time() % 60)
            if self._registered and self._window_mode in DIGITAL_CLOCK_MODES:
                self._push_window_mode()


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #

def parse_args(argv: List[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("-port", type=int, required=True)
    parser.add_argument("-pluginUUID", dest="uuid", required=True)
    parser.add_argument("-registerEvent", dest="register_event", default="registerPlugin")
    parser.add_argument("-info", dest="info", default="{}")
    known, _ = parser.parse_known_args(argv)
    return known


def main() -> int:
    logging.basicConfig(
        level=logging.DEBUG if os.environ.get("D200X_DEBUG") else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        stream=sys.stderr,
    )

    required = [("hidapi", hid), ("Pillow", Image), ("websockets", websockets)]
    if USES_PSUTIL:
        required.append(("psutil", psutil))
    missing = [name for name, module in required if module is None]
    if missing:
        logger.error("Missing Python packages: %s", ", ".join(missing))
        if IS_WINDOWS or IS_MACOS:
            logger.error("Install them with: pip install hidapi pillow websockets psutil")
        else:
            logger.error("Install them on the host, e.g. "
                         "sudo pacman -S python-hidapi python-pillow python-websockets")
        return 1

    for legacy in legacy_plugins_installed():
        logger.warning("An older copy of this plugin (%s) is still installed and claims the same "
                       "deck; remove it from OpenDeck's Plugins tab and restart OpenDeck.", legacy)

    args = parse_args(sys.argv[1:])
    try:
        language = str(json.loads(args.info).get("application", {}).get("language") or "en")
    except (ValueError, AttributeError):
        language = "en"
    plugin = D200XPlugin(args.port, args.uuid, args.register_event, language)
    try:
        asyncio.run(plugin.run())
    except KeyboardInterrupt:
        pass
    except Exception:
        logger.exception("Plugin terminated")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
