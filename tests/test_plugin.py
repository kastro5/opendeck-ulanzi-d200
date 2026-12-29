"""Checks that need no deck: python -m unittest discover -s tests -v

They cover what the firmware and OpenDeck are strict about. How the deck really
behaves (blinking, resets, the wide screen) still has to be seen on one.
"""

import asyncio
import io
import json
import random
import re
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from base64 import b64encode
from pathlib import Path
from unittest import mock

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


class FakeDeck:
    """Fails the first ``failures`` writes and records the rest."""

    def __init__(self, failures=0):
        self.failures, self.sent = failures, []

    def write(self, data):
        if self.failures:
            self.failures -= 1
            raise OSError("gone")
        self.sent.append(bytes(data)[-plugin.PACKET_SIZE:][8:9])
        return len(data)

    def close(self):
        pass


class FakeLoop:
    """Collects timers instead of running them."""

    def __init__(self):
        self.timers = []

    def call_later(self, delay, callback, *args):
        self.timers.append((delay, callback))
        return object()

    def call_soon_threadsafe(self, callback, *args):
        callback(*args)


class Resets(unittest.TestCase):
    def worker(self, deck):
        worker = plugin.HidWorker(FakeLoop(), None, None, None, None)
        worker._dev = deck
        return worker

    def test_failed_write_goes_out_before_newer_ones(self):
        deck = FakeDeck(failures=1)
        worker = self.worker(deck)
        worker.submit("bundle", b"1")
        worker.submit("bundle", b"2")
        worker._run_commands()
        self.assertIsNone(worker._dev)
        worker._dev = deck
        worker._run_commands()
        self.assertEqual(deck.sent, [b"1", b"2"])

    def test_bundle_that_keeps_failing_does_not_block_the_queue(self):
        deck = FakeDeck(failures=plugin.BUNDLE_TRIES)
        worker = self.worker(deck)
        worker.submit("bundle", b"1")
        worker.submit("bundle", b"2")
        for _ in range(plugin.BUNDLE_TRIES + 1):
            worker._dev = deck
            worker._run_commands()
        self.assertEqual(deck.sent, [b"2"])

    def test_silent_reacquire_is_reported(self):
        calls = []
        worker = plugin.HidWorker(FakeLoop(), lambda: calls.append("connect"),
                                  lambda: calls.append("reacquire"), None, None)
        device = type("Device", (), {"open_path": lambda self, path: None})
        with mock.patch.object(plugin.hid, "enumerate", return_value=[{"path": b""}]), \
                mock.patch.object(plugin.hid, "device", device):
            worker._open()
            worker._open()
        self.assertEqual(calls, ["connect", "reacquire"])

    def test_reacquire_forgets_every_cell_and_backs_off(self):
        deck = plugin.D200XPlugin(1, "test", "registerPlugin")
        deck._loop = loop = FakeLoop()
        delays = []
        for _ in range(3):
            deck._sent_cells = {0: b"x"}
            deck._wide_blanked = True
            deck._on_device_reacquired()
            deck._on_device_reacquired()  # already pending: no second one
            delay, resend = loop.timers.pop()
            delays.append(round(delay))
            resend()
            self.assertEqual((deck._sent_cells, deck._wide_blanked), ({}, False))
            loop.timers.clear()
            deck._flush_handle = None
        self.assertEqual(delays, [0, 10, 20])


class DeltaBundles(unittest.TestCase):
    def test_only_changed_keys_are_named(self):
        async def run():
            deck = plugin.D200XPlugin(1, "test", "registerPlugin")
            deck._loop, deck._blank = asyncio.get_running_loop(), plugin.blank_icon()
            deck._hid, deck._wide_blanked = mock.Mock(), True
            deck._registered = True
            cells = []
            for colour in ("red", "red", "blue"):
                deck._icons[2] = plugin.render_icon(picture(colour), wide=False)
                deck._hid.reset_mock()
                deck._last_bundle = 0.0
                await deck._flush()
                sent = [c.args[1] for c in deck._hid.submit.call_args_list if c.args[0] == "bundle"]
                cells.append([len(json.loads(zipfile.ZipFile(io.BytesIO(b)).read("manifest.json"))) for b in sent])
            return cells
        self.assertEqual(asyncio.run(run()), [[13], [], [1]])


class Packing(unittest.TestCase):
    def test_layouts_of_full_pages_are_clean(self):
        rng = random.Random(1)
        for size in (300, 5000, 17000, 21000):
            for _ in range(10):
                icons = {i: rng.randbytes(size) for i in plugin.SCREEN_KEYS}
                with mock.patch.object(plugin, "_pack", wraps=plugin._pack) as pack:
                    data = plugin.build_bundle(icons)
                self.assertFalse(set(data[plugin.CHUNK_DATA::plugin.PACKET_SIZE]) & {0x00, 0x7C})
                self.assertLess(pack.call_count, 10)
                with zipfile.ZipFile(io.BytesIO(data)) as bundle:
                    self.assertIsNone(bundle.testzip())


class PageSwitches(unittest.TestCase):
    def bundles(self, steps):
        """(seconds, cells, black cells) of every bundle sent for (delay, key, colour) steps."""
        async def run():
            deck = plugin.D200XPlugin(1, "test", "registerPlugin")
            deck._loop, deck._blank = asyncio.get_running_loop(), plugin.blank_icon()
            deck._hid, deck._wide_blanked, deck._registered = mock.Mock(), True, True
            for key in range(13):
                deck._icons[key] = plugin.render_icon(picture("green"), wide=False)
            await deck._flush()
            deck._last_bundle, start, sent = 0.0, time.monotonic(), []

            def submit(kind, *args):
                if kind == "bundle":
                    with zipfile.ZipFile(io.BytesIO(args[0])) as bundle:
                        cells = json.loads(bundle.read("manifest.json")).values()
                        black = [c for c in cells if bundle.read(c["ViewParam"][0]["Icon"]) == deck._blank]
                    sent.append((time.monotonic() - start, len(cells), len(black)))
            deck._hid.submit.side_effect = submit
            for delay, key, colour in steps:
                await asyncio.sleep(delay)
                message = {"event": "setImage"}
                if key is not None:
                    message.update(controller="Keypad", position=key)
                if colour:
                    message["image"] = "data:image/png;base64," + b64encode(picture(colour)).decode()
                deck._on_set_image(message)
            await asyncio.sleep(1.0)
            return sent
        return asyncio.run(run())

    def test_page_goes_out_once_and_without_a_black_one_before_it(self):
        # A live key was just updated, so a flush is already due when the page is cleared.
        steps = [(0, 3, "red"), (0.25, None, None)]
        steps += [(0.2 if key == 0 else 0.01, key, "blue") for key in range(13)]
        (when, cells, black), = self.bundles(steps)
        self.assertEqual((cells, black), (13, 0))
        self.assertLess(when, 1.0)

    def test_empty_keys_reported_first_do_not_send_a_black_page(self):
        steps = [(0, None, None)] + [(0.01, key, None) for key in range(8, 13)]
        steps += [(0.15 if key == 0 else 0.01, key, "blue") for key in range(8)]
        (_, cells, black), = self.bundles(steps)
        self.assertEqual((cells, black), (13, 5))

    def test_page_with_a_key_that_is_never_reported_still_goes_out(self):
        with self.assertLogs(plugin.logger, "INFO") as logs:
            (when, cells, black), = self.bundles([(0, None, None)] + [(0.01, key, "blue") for key in range(12)])
        self.assertEqual((cells, black), (13, 1))
        self.assertLess(when, plugin.PAGE_TIMEOUT + 0.3)
        self.assertIn("nothing from OpenDeck for keys [12]", "\n".join(logs.output))

    def test_empty_page_is_cleared(self):
        (when, cells, black), = self.bundles([(0, None, None)])
        self.assertEqual((cells, black), (13, 13))
        self.assertGreaterEqual(when, plugin.PAGE_TIMEOUT - 0.05)

    def test_repeated_pictures_are_rendered_once(self):
        deck = plugin.D200XPlugin(1, "test", "registerPlugin")
        with mock.patch.object(plugin, "render_icon", wraps=plugin.render_icon) as render:
            first = deck._rendered(picture("red"), False)
            self.assertIs(deck._rendered(picture("red"), False), first)
            deck._key_margin = 8
            self.assertNotEqual(deck._rendered(picture("red"), False), first)
        self.assertEqual(render.call_count, 2)


class DoublePresses(unittest.TestCase):
    def presses(self, settings, times):
        """The events OpenDeck gets when key 3 is tapped at these times."""
        deck, events = plugin.D200XPlugin(1, "test", "registerPlugin"), []
        deck._loop, deck._start_hid = mock.Mock(), lambda: None
        deck._send = lambda payload: events.append(payload["event"])
        deck._on_global_settings({"wideMode": "clock", **settings})
        events.clear()
        for now in times:
            with mock.patch.object(plugin.time, "monotonic", return_value=now):
                deck._on_hid_input((3, True, None))
                deck._on_hid_input((3, False, None))
        return events

    def test_off_by_default(self):
        self.assertEqual(self.presses({}, [10.0, 10.1]), ["keyDown", "keyUp"] * 2)

    def test_second_press_is_dropped_with_its_release(self):
        self.assertEqual(self.presses({"repressGuard": 800}, [10.0, 10.5]), ["keyDown", "keyUp"])
        self.assertEqual(self.presses({"repressGuard": 800}, [10.0, 10.9]), ["keyDown", "keyUp"] * 2)

    def test_bad_setting_means_off(self):
        self.assertEqual(self.presses({"repressGuard": "x"}, [10.0, 10.1]), ["keyDown", "keyUp"] * 2)


class Background(unittest.TestCase):
    def test_covers_the_wide_screen(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "wide_background.png"
            for size in ((458, 196), (300, 900), (1600, 200)):
                path.write_bytes(picture("white", size))
                with Image.open(io.BytesIO(plugin.render_background(str(path)))) as icon:
                    self.assertEqual(icon.size, (196, 196))
                    self.assertEqual(icon.getpixel((0, 0)), (255, 255, 255))
                    self.assertEqual(icon.getpixel((195, 195)), (255, 255, 255))

    def test_unreadable_file_is_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "wide_background.png"
            path.write_bytes(b"not a picture")
            self.assertIsNone(plugin.render_background(str(path)))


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
