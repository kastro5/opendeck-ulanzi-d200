"""Checks that need no deck: python -m unittest discover -s tests -v

They cover what the firmware and OpenDeck are strict about. How the deck really
behaves (blinking, resets, the wide screen) still has to be seen on one.
"""

import io
import json
import re
import struct
import subprocess
import sys
import unittest
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "io.github.kastro5.ulanzi-d200.sdPlugin"
sys.path.insert(0, str(PLUGIN))

import d200x_plugin as plugin  # noqa: E402


def picture(colour, size=(144, 144)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, format="PNG")
    return out.getvalue()


def report(index: int, kind: int, value: int, command: int = plugin.CMD_IN_BUTTON) -> bytes:
    data = plugin.HEADER + struct.pack(">H", command) + struct.pack("<I", 4)
    return (data + bytes([0, index, kind, value])).ljust(plugin.PACKET_SIZE, b"\x00")


class Protocol(unittest.TestCase):
    def test_packet_layout(self):
        packet = plugin.build_packet(plugin.CMD_SET_BRIGHTNESS, b"50", 2)
        self.assertEqual(len(packet), 1024)
        self.assertEqual(packet[:10], b"\x7c\x7c\x00\x0a\x02\x00\x00\x00" + b"50")

    def test_bundle_is_split_into_whole_packets(self):
        class Device:
            def __init__(self):
                self.writes = []

            def write(self, data):
                self.writes.append(bytes(data))

        device, data = Device(), bytes(range(1, 101)) * 30
        plugin.send_bundle(device, data)
        # Some platforms need a report ID byte in front of the 1024.
        packets = [w[-plugin.PACKET_SIZE:] for w in device.writes]
        self.assertTrue(all(len(w) in (1024, 1025) for w in device.writes))
        self.assertEqual(struct.unpack("<I", packets[0][4:8])[0], len(data))
        self.assertEqual((packets[0][8:] + b"".join(packets[1:]))[:len(data)], data)

    def test_input_reports(self):
        self.assertEqual(plugin.parse_input(report(3, 1, 1)), (3, True, None))
        self.assertEqual(plugin.parse_input(report(3, 1, 0)), (3, False, None))
        self.assertEqual(plugin.parse_input(b"\x00" + report(3, 1, 1)), (3, True, None))
        self.assertEqual(plugin.parse_input(report(17, 2, 3)), (17, False, 3))
        self.assertIsNone(plugin.parse_input(b""))
        self.assertIsNone(plugin.parse_input(report(3, 1, 1, command=0x0999)))

    def test_getbase_logs_only_firmware_version(self):
        body = json.dumps({
            "Dversion": "2.0.3",
            "SerialNumber": "SECRET-SERIAL-1234",
            "error": "0",
        }).encode("utf-8")
        pkt = (
            plugin.HEADER
            + struct.pack(">H", plugin.CMD_IN_GET_BASE)
            + struct.pack("<I", len(body))
            + body
        ).ljust(plugin.PACKET_SIZE, b"\x00")

        for raw in (pkt, b"\x00" + pkt):
            with self.assertLogs(plugin.logger, level="INFO") as captured:
                self.assertIsNone(plugin.parse_input(raw))
            joined = "\n".join(captured.output)
            self.assertIn("2.0.3", joined)
            self.assertNotIn("SECRET-SERIAL-1234", joined)
            self.assertNotIn("SerialNumber", joined)

        bad_body = b"not-json-SECRET-999"
        bad_pkt = (
            plugin.HEADER
            + struct.pack(">H", plugin.CMD_IN_GET_BASE)
            + struct.pack("<I", len(bad_body))
            + bad_body
        ).ljust(plugin.PACKET_SIZE, b"\x00")
        with self.assertLogs(plugin.logger, level="DEBUG") as captured:
            self.assertIsNone(plugin.parse_input(bad_pkt))
        self.assertNotIn("SECRET-999", "\n".join(captured.output))


class Images(unittest.TestCase):
    def test_icons_are_native_size(self):
        for wide in (False, True):
            with Image.open(io.BytesIO(plugin.render_icon(picture("red"), wide=wide))) as icon:
                self.assertEqual(icon.size, (196, 196))

    def test_key_border(self):
        with Image.open(io.BytesIO(plugin.render_icon(picture("white"), wide=False, margin=8))) as icon:
            self.assertEqual(icon.getpixel((7, 98)), (0, 0, 0))
            self.assertEqual(icon.getpixel((8, 98)), (255, 255, 255))

    def test_bundle_names_every_cell_but_the_omitted(self):
        icons = {i: plugin.render_icon(picture((i * 15, 80, 120)), wide=False) for i in plugin.SCREEN_KEYS}
        data = plugin.build_bundle(icons, frozenset({plugin.WIDE_KEY}))
        with zipfile.ZipFile(io.BytesIO(data)) as bundle:
            self.assertIsNone(bundle.testzip())
            cells = json.loads(bundle.read("manifest.json"))
            names = set(bundle.namelist())
        self.assertEqual(set(cells), {f"{i % 5}_{i // 5}" for i in range(13)})
        self.assertTrue(all(cell["ViewParam"][0]["Icon"] in names for cell in cells.values()))
        # The firmware mis-parses a bundle with either byte on a packet boundary.
        boundaries = data[plugin.CHUNK_DATA::plugin.PACKET_SIZE]
        self.assertFalse(set(boundaries) & {0x00, 0x7C})


class OpenDeck(unittest.TestCase):
    def test_manifest_matches_the_plugin(self):
        manifest = json.loads((PLUGIN / "manifest.json").read_text(encoding="utf-8"))
        self.assertRegex(manifest["Version"], r"^\d+\.\d+\.\d+$")
        self.assertEqual(manifest["Actions"][0]["UUID"], plugin.ACTION_WIDE_SCREEN)
        for model in plugin.MODELS.values():
            self.assertEqual(model.id[:2], manifest["DeviceNamespace"])

    def test_layout_fits_its_canvas(self):
        for name, model in plugin.MODELS.items():
            layout = plugin.build_layout(model)
            canvas, seen = layout["canvas"], set()
            for control in layout["controls"]:
                with self.subTest(model=name, control=control):
                    if control["shape"] == "circle":
                        right, bottom = control["cx"] + control["r"], control["cy"] + control["r"]
                    else:
                        right, bottom = control["x"] + control["width"], control["y"] + control["height"]
                    self.assertLessEqual(right, canvas["width"])
                    self.assertLessEqual(bottom, canvas["height"])
                    key = (control["controller"], control["position"])
                    self.assertNotIn(key, seen)
                    seen.add(key)

    def test_settings_page_offers_every_wide_mode(self):
        page = (PLUGIN / "propertyInspector" / "widescreen.html").read_text(encoding="utf-8")
        select = re.search(r'<select id="mode">(.*?)</select>', page, re.S).group(1)
        self.assertEqual(set(re.findall(r'value="(\w+)"', select)), set(plugin.WIDE_MODES))

    def test_starts_and_reaches_the_websocket(self):
        # Nothing listens on port 1, so "refused" means every import worked.
        result = subprocess.run(
            [sys.executable, str(PLUGIN / "d200x_plugin.py"), "-port", "1", "-pluginUUID", "test"],
            capture_output=True, text=True, timeout=60)
        self.assertIn("refused", result.stderr.lower())


if __name__ == "__main__":
    unittest.main()
