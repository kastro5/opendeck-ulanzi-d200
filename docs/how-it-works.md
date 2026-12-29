*[README](../README.md) · **English** · [Español](how-it-works.es.md)*

# How it works

The whole plugin is one Python file,
[`d200x_plugin.py`](../io.github.kastro5.ulanzi-d200.sdPlugin/d200x_plugin.py). OpenDeck starts
it and talks to it over a websocket using the Stream Deck plugin protocol. The
plugin talks to the deck over raw USB HID.

**Images.** OpenDeck renders each key as a JPEG and sends it with `setImage`.
The deck's firmware doesn't accept per-key images. It only takes a **ZIP
bundle** containing a `manifest.json` and icons, sent in 1024-byte packets.
So the plugin:

1. scales each image to 196×196 and caches it;
2. collects the updates of 0.35 s into one bundle and sends at most one bundle
   every 0.5 s (`D200X_MIN_INTERVAL` overrides it). After a page switch it sends
   the new page as soon as its images are in;
3. puts only the keys whose icon changed into the bundle: a key named in the
   bundle is repainted, one left out keeps its picture, so a live key doesn't
   make the others blink;
4. pads the ZIP until no `0x00` or `0x7c` byte lands on a packet boundary, which
   works around a firmware parsing bug.

After a reconnect or firmware reset every key is sent again. If the deck keeps
resetting, those full bundles are spaced out, from 10 s up to 5 min.

While the firmware draws the wide screen itself (clock or system monitor), that
cell is left out of the bundle, so it doesn't flicker on every update.

**Input.** Key presses, dial turns and dial presses arrive as HID input reports.
The HID thread waits for them with a blocking read that times out every 100 ms,
so an idle deck uses next to no CPU. They're forwarded to OpenDeck as `keyDown`/`keyUp` and
`encoderChange`/`encoderDown`/`encoderUp`.

**Keep-alive.** The firmware falls back to its boot logo if the host is silent
for less than a minute. Whenever nothing has been written for 5 s, the plugin
re-sends the current brightness, which keeps the deck awake without redrawing
anything.

**Reconnects.** The deck briefly resets its USB connection while it unpacks a
large bundle. The plugin reopens the device quietly and only tells OpenDeck the
deck is gone after 30 s of absence. On reconnect it re-sends its cached icons.

## Windows and macOS differences

- **Report ID byte.** The deck's HID descriptor has no report IDs and 1024-byte
  reports. On Linux (hidraw) the plugin writes the 1024 bytes as they are. Windows
  and macOS require a leading report ID byte, so every write is sent as `0x00` +
  1024 bytes. Without it, hidapi takes the `0x7c` header as the ID and the payload
  shifts by one byte. Windows strips the ID from reads; macOS may hand it back, so
  the plugin removes it.
- **Interface choice.** The deck has two HID interfaces: interface 0 is the
  vendor channel, and interface 1 is a boot keyboard that Windows locks. The
  plugin opens interface 0. macOS may not report interface numbers, so the
  keyboard is also recognised by its HID usage and skipped.
- **System stats.** Without `/proc`, CPU and RAM come from `psutil`.
- **Packaging.** On Windows, OpenDeck launches the plugin's `CodePathWin`
  directly, so it's shipped as a console `.exe` built with PyInstaller. On macOS,
  `launch.sh` runs the Python script from its own virtual environment. Either way,
  stderr goes to OpenDeck's plugin log.

## Protocol reference

Every packet is 1024 bytes: header `7c 7c`, a 2-byte big-endian command, a
4-byte little-endian payload length, then the payload.

| Command | Value | Purpose |
|---|---|---|
| `SET_BUTTONS` | `0x0001` | icon + manifest ZIP bundle |
| `GETBASE` | `0x0003` | sent on connect, as Ulanzi Studio does; the deck answers with `0x0303` and a JSON that includes its firmware version |
| `SET_SMALL_WINDOW` | `0x0006` | wide screen: `mode\|cpu\|ram\|HH:MM:SS\|gpu`, then a 12/24 h marker and a suffix; mode `0` stats, `1` clock, `2` image, `200`–`203` digital clocks |
| `SET_BRIGHTNESS` | `0x000a` | `0`–`100`, as ASCII |
| `SET_LABEL_STYLE` | `0x000b` | label font and colour (titles are hidden; OpenDeck draws them into the image) |
| `IN_BUTTON` | `0x0101` / `0x0102` | input from the deck |

Input hardware indices: screens `0`–`13`, side buttons `15`/`16`, dials
`17`/`18`/`19`. Dial event byte: `0` release, `1` press, `2` turn left,
`3` turn right.
