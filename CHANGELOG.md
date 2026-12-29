***English** · [Español](CHANGELOG.es.md)*

# Changelog

## Unreleased

### Changed

- **Faster page switches.** The new page is sent as soon as OpenDeck has
  reported all of its keys, in one go and without a black page before it. Icons
  that were already drawn are reused, and packing a bundle no longer tries
  layouts at random. On a D200X the typical switch went from 0.84 s to 0.50 s.

## 1.5.0 — 2026-12-28

### Added

- **macOS support**: runs via `launch.sh` with a dedicated Python virtualenv
  (`$HOME/.local/share/opendeck-ulanzi-d200/venv`, overridable via
  `D200X_PYTHON`), handling macOS HID report-ID bytes, vendor HID interface
  selection, and `psutil` CPU/RAM stats.
- **Digital clocks on the wide screen**: *Digital clock*, *with date*, *with
  weekday* and *with date and weekday*, the modes Ulanzi Studio offers. Date and
  weekday follow OpenDeck's language (English, German, Spanish). These clocks
  don't run on their own, so the plugin restates the time at every minute change.
- **Key border**: a black border of 4, 8 or 12 pixels around every key, set in
  the Wide screen action's settings, so pictures don't run into the screen's
  edge.
- **Background picture on the wide screen**: a `wide_background.png` in the
  plugin's folder is drawn under the clocks and gauges.
- **Ignore double presses**: an optional setting in the Wide screen action that
  drops a second press of the same key within 0.4, 0.8 or 1.2 s, so tapping a
  page-switching key twice doesn't also press a key on the new page. Off by
  default.

### Changed

- **Only changed keys are sent.** A bundle now carries just the keys whose
  icon changed; the others keep their picture. A live key (a timer, a meter)
  no longer makes the whole deck blink.
- **Updates every 0.5 s instead of 1.5 s.** With smaller bundles the firmware
  keeps up: 0.5 s held for minutes of back-to-back bundles without a reset.
  `D200X_MIN_INTERVAL` overrides it.

### Fixed

- **A key updated faster than 0.35 s froze the deck.** Each update restarted
  the wait for quiet, so no bundle went out until it stopped. Updates are now
  collected in fixed 0.35 s windows.
- **Startup handshake and reconnect queue**: sends `GETBASE` on connect so the
  firmware switches out of standalone mode immediately, drains stale writes
  queued while disconnected, and logs the firmware version.
- **Wide screen image mode on press**: re-asserts image mode when key 13 is
  pressed so the firmware's built-in clock does not remain overlaid on custom
  wide-screen images.

### Security

- **Pillow 13.0.0**, the image library in the release builds, which fixes known
  security problems in 12.3.0.

## 1.4.0 — 2026-11-06

### Changed

- **New plugin ID: `io.github.kastro5.ulanzi-d200`.** The `dev.kastro5` one
  implied a domain this project doesn't own; `io.github.kastro5` is tied to the
  GitHub account. The plugin's folder is now `io.github.kastro5.ulanzi-d200.sdPlugin`.
  Remove the old one (OpenDeck's Plugins tab), since both would claim the deck;
  the installers do it for you. The model and wide screen settings carry over
  from either earlier ID and keys stay as they are, but a **Wide screen** action
  you had placed has to be placed again.

## 1.3.1 — 2026-10-15

### Changed

- **The Linux zip no longer needs Python.** It carries a self-contained build,
  like the Windows exe, so installing from the catalogue or the release page
  works without `hidapi`, `pillow` and `websockets` on the system. `launch.sh`
  runs that build when it's there, and the system `python3` otherwise (a source
  checkout installed with `install.sh`). The build talks to `/dev/hidraw*` as
  before, so the same udev rule applies.
- **The udev rule ships in the zip**, so a zip install doesn't need the
  repository to set it up.

## 1.3.0 — 2026-10-15

### Changed

- **New bundle ID: `dev.kastro5.ulanzi-d200`** (was `com.ulanzi.d200x`, inherited
  from the upstream project and named after Ulanzi itself). It prepares the
  plugin for OpenDeck's plugin catalogue. Device IDs are unchanged, so profiles
  and keys stay as they are. On first start the plugin carries over the old
  global settings (model and wide screen mode). The installers remove the old
  copy; otherwise remove `com.ulanzi.d200x.sdPlugin` in OpenDeck's Plugins tab,
  because both would claim the deck. A *Wide screen* action placed on a key must
  be added again.
- **Author is now `kastro5`**; the README credits the upstream project.
- **Release zips work on Windows and Linux.** Each model's zip carries the
  Windows exe and the Linux launcher; they're named
  `opendeck-ulanzi-<model>-v<version>.zip`.

### Added

- **Explicit device layout** for OpenDeck builds that support it
  ([nekename/OpenDeck#359](https://github.com/nekename/OpenDeck/pull/359),
  `layoutVersion` 1): the wide screen is described as one key spanning two
  cells, and the D200X's side buttons at half height. Stock OpenDeck ignores the
  extra fields and keeps drawing the plain grid.

## 1.2.2 — 2026-10-14

### Changed

- **Idle CPU use is now effectively zero.** The HID thread used to poll for
  input every 5 ms, waking about 200 times a second (around 0.4% of a core on
  an idle deck). It now waits for input with a blocking read that times out
  every 100 ms. Key presses are picked up the moment they arrive.

## 1.2.1 — 2026-10-14

### Fixed

- **The deck fell back to the Ulanzi boot logo after less than a minute idle.**
  The firmware treats a silent host as gone, and in clock mode the plugin sent
  nothing once the icons were pushed. The plugin now re-sends the current
  brightness whenever nothing has been written for 5 seconds. This keep-alive
  redraws nothing, unlike restating the clock mode, which blinks.

## 1.2.0 — 2026-10-14

### Added

- **Windows support.** `install.ps1` builds a self-contained
  `d200x_plugin.exe` and installs it into OpenDeck. On Windows, output reports
  get the leading report ID byte the HID stack requires, interface 0 is opened
  explicitly, and the stats screen reads CPU and RAM through `psutil`.
- **D200H support.** It shares the D200X's USB ID and protocol but has no dials
  or side buttons. Pick the model with `install.ps1 -Model d200h` or from the
  Wide screen action's settings. Each model registers as its own OpenDeck
  device, with its own profiles.

## 1.1.3 — 2026-08-05

### Fixed

- **The wide screen came up as a frozen system monitor.** With the clock
  selected, the device started on its own default screen — the gauges, stuck at
  zero — until the setting was changed and changed back. The black background
  1.1.2 lays down at connect is a bundle that names the wide cell, and painting
  that cell drops the firmware out of clock and stats mode; the mode was only
  ever sent when it *changed*, so nothing put it back, and the zeros were
  whatever that one command had carried. The mode is now restated behind any
  bundle that paints the cell.
- The wide screen mode now appears in the plugin log, which said nothing about
  it before.

## 1.1.2 — 2026-08-01

### Fixed

- **Occasional flicker of the whole device.** The firmware mis-parses a bundle
  when a `0x00` or `0x7c` byte lands on a 1024-byte packet boundary, so the
  bundle is rebuilt with different padding until the layout is clean — but it
  gave up after 31 tries and sent the malformed bundle anyway. A page with live
  keys bundles ~217 KiB, which puts ~216 bytes on a boundary and leaves barely
  8% of layouts clean, so roughly one push in thirteen went out malformed: with
  a bundle every three seconds, a visible glitch about once a minute. The
  search now runs up to 200 tries, which costs nothing in the common case
  (about twelve tries are needed) and makes giving up vanishingly unlikely.

## 1.1.1 — 2026-08-01

### Fixed

- **The wide screen kept whatever was behind the clock.** The firmware draws the
  clock and the gauges over that cell instead of clearing it first, and 1.1.0
  stopped naming the cell in the bundle in order to kill the flicker — so
  nothing was clearing it either. After the device had been unplugged from the
  mains its boot logo stayed visible behind the time; the icon of an action that
  used to sit on the key did the same. The plugin now lays down a black
  background the first time it takes the cell over, and goes back to leaving it
  alone afterwards, so the flicker does not come back.

## 1.1.0 — 2026-07-31

### Added

- **Configurable wide screen.** A new **Wide screen** action
  (`com.ulanzi.d200x.widescreen`) with a property inspector that chooses what the
  bottom-right double key shows: the device's built-in **clock** (default), a
  **system monitor**, or **off** (black). The choice is a plugin-wide setting, so
  it also governs the key while it is empty; dropping any other action there
  still shows that action's icon. The inspector is in English or Spanish
  depending on OpenDeck's language.
- **Real CPU / RAM / GPU figures** behind the system monitor, sampled from
  `/proc/stat`, `/proc/meminfo` and `gpu_busy_percent` (amdgpu) or `nvidia-smi`.
  The gauges previously received hardcoded zeroes, because the device measures
  nothing itself and only draws what it is sent.

### Fixed

- **Wide screen flicker.** Every cell named in a bundle's `manifest.json` is
  repainted when that bundle lands, so the clock was being overdrawn — and
  briefly showing what was underneath — on every push, which with live keys on
  the page meant every few seconds. The cell is now left out of the bundle
  entirely whenever the firmware is the one drawing it.
- **Clock blink.** The wide-screen mode was restated every two seconds, and each
  command made the firmware repaint. It is now sent only when the mode actually
  changes; the device keeps time on its own.

### Changed

- `install.sh` no longer copies `__pycache__` into the plugin directory.

## 1.0.0

Initial release: the D200X registers with OpenDeck as a 5×3 device — 14 screens
(the bottom-right pair is a single double-width screen), the two side buttons as
touchpoints and the three dials as encoders — with icons packed into the ZIP
bundle the firmware expects, USB reconnects absorbed silently, and a single udev
rule for hidraw access.
