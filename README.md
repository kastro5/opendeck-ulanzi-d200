***English** · [Español](README.es.md)*

<p align="center"><img src="docs/images/banner.svg" alt="Drawing of the D200X and D200H with colourful keys, a clock and system gauges" width="820"></p>

<h1 align="center">Ulanzi D200X / D200H plugin for OpenDeck</h1>

<p align="center">Use your Ulanzi deck with <a href="https://github.com/nekename/OpenDeck">OpenDeck</a>, the free, open-source Stream Deck software,<br>on <b>Windows</b>, <b>Linux</b> and <b>macOS</b>. You don't need Ulanzi Studio.</p>

<p align="center">
  <a href="https://github.com/kastro5/opendeck-ulanzi-d200/releases/latest"><img src="https://img.shields.io/github/v/release/kastro5/opendeck-ulanzi-d200?label=release" alt="release"></a>
  <a href="https://github.com/kastro5/opendeck-ulanzi-d200/releases"><img src="https://img.shields.io/github/downloads/kastro5/opendeck-ulanzi-d200/total?label=downloads" alt="downloads"></a>
  <a href="https://github.com/kastro5/opendeck-ulanzi-d200/actions/workflows/checks.yml"><img src="https://github.com/kastro5/opendeck-ulanzi-d200/actions/workflows/checks.yml/badge.svg?branch=main" alt="Checks"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/kastro5/opendeck-ulanzi-d200?label=license" alt="license"></a>
</p>

<p align="center"><b><a href="https://github.com/kastro5/opendeck-ulanzi-d200/releases/latest">Download</a></b> · <a href="#install">Install</a> · <a href="#using-the-deck-in-opendeck">Use it</a> · <a href="#troubleshooting">Troubleshooting</a> · <a href="CHANGELOG.md">What's new</a></p>

## What you get

- **Any OpenDeck action, from any plugin,** on the keys and the wide screen, plus
  the D200X's dials and side buttons.
- **A useful wide screen:** a clock, four digital clocks with date and weekday,
  CPU/RAM/GPU gauges, or a picture of your own behind them.
- **Smooth live keys:** only the keys that change are redrawn, up to twice a
  second, so the rest of the deck doesn't blink.
- **Small comforts:** a black border around the keys, and an option to ignore
  accidental double presses.
- **Nothing else to install** on Windows and Linux: the download is self-contained.

## Supported decks

| | Windows 10 / 11 | Linux | macOS |
|---|---|---|---|
| **D200X**: 13 keys, wide screen, 3 dials, 2 side buttons | tested | supported | supported |
| **D200H** (deck dock): 13 keys, wide screen | tested | supported | tested |

*Tested* means someone tried a recent version on that deck and system.
*Supported* means it should work, but we haven't had a recent report; if you use
one, [tell us how it went](https://github.com/kastro5/opendeck-ulanzi-d200/issues).

Both models use the same USB ID (`2207:0019`), so the plugin can't tell them apart
and you choose yours: by picking the right download, or later in OpenDeck (see
[Choosing the model](#choosing-the-model)).

## Install

### Windows

No Python needed.

1. **Quit Ulanzi Studio** (`UlanziDeck.exe`, in the system tray) and turn off its
   autostart. It drives the same device and would fight OpenDeck over it.
2. Install [OpenDeck](https://github.com/nekename/OpenDeck/releases) and start
   it once.
3. From the [latest release](https://github.com/kastro5/opendeck-ulanzi-d200/releases/latest),
   download the zip for your model: `opendeck-ulanzi-d200h-…zip` or
   `opendeck-ulanzi-d200x-…zip`.
4. Extract it into `%APPDATA%\opendeck\plugins\` (paste that path into the
   Explorer address bar). You should end up with
   `%APPDATA%\opendeck\plugins\io.github.kastro5.ulanzi-d200.sdPlugin\d200x_plugin.exe`.
5. Quit OpenDeck from the tray and start it again.

If Windows SmartScreen or your antivirus flags `d200x_plugin.exe`, that's because
it's an unsigned PyInstaller build. If you'd rather not trust a downloaded exe,
build it yourself as described below.

<details>
<summary><b>Build it from source instead</b></summary>

**Prerequisites**

- **OpenDeck** for Windows ([releases](https://github.com/nekename/OpenDeck/releases)).
  Start it once so it creates its config folder.
- **Python 3.10 or newer**, used only to *build* the plugin. Get it from
  [python.org](https://www.python.org/downloads/) or run
  `winget install Python.Python.3.13`. The built plugin is a standalone `.exe`,
  so OpenDeck doesn't need Python at runtime.
- **Quit Ulanzi Studio** (`UlanziDeck.exe`, in the system tray) and turn off its
  autostart. It drives the same device and would fight OpenDeck over it.

No driver is needed. Windows lets any user open the deck.

**Build and install**

Clone or download this repository, open PowerShell in its folder, and run:

```powershell
# D200H owners:
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Model d200h

# D200X owners:
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Model d200x
```

The script:

1. Creates a private Python environment in `.venv` and installs `hidapi`,
   `pillow`, `websockets`, `psutil` and `pyinstaller` into it. Your system Python
   is left alone.
2. Builds `dist\d200x_plugin.exe`.
3. Copies the plugin to `%APPDATA%\opendeck\plugins\io.github.kastro5.ulanzi-d200.sdPlugin`.
4. Warns you if Ulanzi Studio or another D200 plugin is running.

**Restart OpenDeck**

Quit OpenDeck from the tray icon and start it again. The deck appears in the
device selector at the top left, as **Ulanzi D200H** or **Ulanzi D200X**.

**Other installer options**

```powershell
.\install.ps1 -SkipBuild    # reinstall the last build without rebuilding
.\install.ps1 -Uninstall    # remove the plugin from OpenDeck
```

`-Model` is remembered, so later reinstalls keep it unless you pass it again.

</details>

### Linux

No Python needed: the zip carries a self-contained Linux build.

1. From the [latest release](https://github.com/kastro5/opendeck-ulanzi-d200/releases/latest),
   download the zip for your model and extract it into OpenDeck's plugins
   folder: `~/.config/opendeck/plugins/`, or
   `~/.var/app/me.amankhanna.opendeck/config/opendeck/plugins/` for the
   Flatpak.
2. **Add the udev rule.** By default `/dev/hidraw*` is root-only, so the plugin
   can't see the deck until the rule grants access. The rule is in the plugin
   folder:

   ```sh
   sudo cp ~/.config/opendeck/plugins/io.github.kastro5.ulanzi-d200.sdPlugin/60-ulanzi-d200x.rules /etc/udev/rules.d/
   sudo udevadm control --reload-rules && sudo udevadm trigger
   # then unplug and replug the deck
   ```

3. Restart OpenDeck.

<details>
<summary><b>Run it from source instead</b></summary>

Python 3 with three packages:

```sh
# Arch / CachyOS
sudo pacman -S python-hidapi python-pillow python-websockets
# Debian / Ubuntu
sudo apt install python3-hid python3-pil python3-websockets
```

If OpenDeck runs as a Flatpak, install these **on the host**. The plugin
re-launches itself there with `flatpak-spawn --host`.

Then add the udev rule and install:

```sh
sudo cp 60-ulanzi-d200x.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger
# then unplug and replug the deck

./install.sh             # copy into OpenDeck's plugins directory
./install.sh --link      # symlink instead, for development
./install.sh --uninstall
```

Then restart OpenDeck.

</details>

The rule uses `TAG+="uaccess"`, which gives the logged-in user access, rather
than the world-writable `MODE="0666"` many guides suggest. Without
systemd-logind, add `GROUP="input"` to the rule and join that group.
`install.sh` checks that the device node is writable and tells you if it isn't.

The release zip already has the model set. With `install.sh`, choose it from OpenDeck, as
described below.

### macOS

macOS runs the Python plugin through `launch.sh` (there is no standalone macOS
binary yet).

1. **Quit Ulanzi Studio** and disable its autostart so it doesn't compete with
   OpenDeck for the deck.
2. Install [OpenDeck](https://github.com/nekename/OpenDeck/releases) and start
   it once.
3. Create a Python 3 virtualenv for the plugin and install its dependencies:

   ```sh
   python3 -m venv "$HOME/.local/share/opendeck-ulanzi-d200/venv"
   "$HOME/.local/share/opendeck-ulanzi-d200/venv/bin/pip" install hidapi pillow websockets psutil
   ```

   OpenDeck launches GUI plugins with a minimal `PATH`, so `launch.sh` looks for
   `$HOME/.local/share/opendeck-ulanzi-d200/venv/bin/python3` automatically
   (you can override this with the `D200X_PYTHON` environment variable).
4. From the [latest release](https://github.com/kastro5/opendeck-ulanzi-d200/releases/latest),
   download the zip for your model (or clone this repository) and place
   `io.github.kastro5.ulanzi-d200.sdPlugin` in
   `~/Library/Application Support/opendeck/plugins/`.
5. Quit OpenDeck and start it again.

No driver is needed. If you installed from a source checkout rather than a
model-specific release zip, choose your model inside OpenDeck (see
[Choosing the model](#choosing-the-model)).

### Updating

1. Quit OpenDeck.
2. Replace the `io.github.kastro5.ulanzi-d200.sdPlugin` folder with the one from
   the new zip. If you use a `wide_background.png`, copy it over first.
3. Start OpenDeck.

Your keys and settings are stored by OpenDeck, outside that folder, so they stay.

**From a version before 1.4.0:** the plugin's folder changed to
`io.github.kastro5.ulanzi-d200.sdPlugin` (it was `dev.kastro5.ulanzi-d200.sdPlugin`
in 1.3.x and `com.ulanzi.d200x.sdPlugin` before that). Delete the old folder (or
remove the old plugin in OpenDeck's Plugins tab), because both would claim the
deck. Your model and wide screen settings carry over by themselves, and your keys
stay as they are; only the **Wide screen** action, if you had placed it, has to be
placed again.

## Choosing the model

The plugin needs to know whether it's driving a D200X (dials and side buttons)
or a D200H (keys only). There are two ways to set it:

- **At install time (Windows):** `install.ps1 -Model d200h` or `-Model d200x`.
  This writes `defaults.json` next to the plugin. Without it, the plugin
  assumes D200X.
- **From inside OpenDeck:**
  1. Find **Wide screen** under the *Ulanzi D200* category in the action list on
     the right.
  2. **Drag** it onto a key. Clicking it in the list does nothing.
  3. Click that key in the grid. Its settings appear below the grid.
  4. Choose the model under **Model**.
  5. **Restart OpenDeck.** The plugin switches immediately, but OpenDeck's
     editor stays on the old device and shows an empty grid until it restarts.

A model chosen in OpenDeck overrides the installer's. Each model is its own
device in OpenDeck (`ulanzi-d200x` / `ulanzi-d200h`) with its own profiles, so
switching doesn't carry your key setup across.

## Using the deck in OpenDeck

<p align="center"><img src="docs/images/layout.svg" alt="Key numbers: 0 to 12 on the square screens, 13 on the wide screen, then side buttons 1 and 2 and dials 1 to 3 on the D200X" width="360"></p>

The deck appears as a 5 × 3 grid, numbered from 0. The bottom row in the drawing
exists only on the D200X.

| On the deck | In OpenDeck | Notes |
|---|---|---|
| 13 square screens | keys 0–12 | icons scaled to the 196×196 screen |
| the wide screen (bottom right) | **key 13** | put its action here, not on 14 |
| — | key 14 | unused, the right half of the wide screen |
| 3 dials (D200X) | encoders 1–3 | turn and press |
| 2 side buttons (D200X) | touchpoints 1–2 | buttons only, no display |

### The wide screen

By default the wide screen shows the deck's own **clock**. To change it, drag the
**Wide screen** action onto it, click it, and pick a mode:

| Mode | What the screen shows |
|---|---|
| **Clock** (default) | the clock built into the device |
| **Digital clock** | a large digital clock, as Ulanzi Studio offers it |
| **Digital clock with date** / **with weekday** / **with date and weekday** | the same, with the date and/or weekday below |
| **System monitor** | CPU, RAM and GPU gauges, fed by the plugin every 2 s |
| **Off** | black |

<p align="center"><img src="docs/images/settings.png" alt="The Wide screen action's settings: wide screen mode, model, key border and ignoring double presses" width="480"></p>

The setting is global: it applies even when the action isn't on the wide screen.
If you put any **other** action on key 13, the wide screen shows that action's
icon instead, letterboxed so it isn't stretched. Either way, pressing the wide
screen fires key 13.

The digital clocks write the date and weekday in OpenDeck's language (English,
German or Spanish; English otherwise).

The system monitor gets CPU and RAM from the OS. GPU load comes from
`nvidia-smi` on NVIDIA cards, or from `gpu_busy_percent` on Linux AMD cards. On
other GPUs the gauge reads 0.

**Background picture.** Put a picture named `wide_background.png` in the
plugin's folder and restart OpenDeck: the clocks and gauges are drawn over it.
Any size works; it's scaled and cropped to cover the screen (458×196). Keep a
copy elsewhere, because reinstalling the plugin replaces its folder.

### Key border

Pictures that fill their whole square run right into the edge of the key's
screen. The **Wide screen** action's settings also have **Key border** (none,
thin, medium, wide): a black border of 0, 4, 8 or 12 pixels around every key's
picture, the wide screen excepted. It's global like the mode.

### Ignore double presses

A key that opens another page is easily tapped twice, because the deck shows the
new page only after a moment; the second tap then presses whatever the new page
has in the same place. **Ignore double presses** in the **Wide screen** action's
settings drops a second press of the same key within 0.4, 0.8 or 1.2 s. It's off
by default, because it also drops intentional fast presses such as volume or
undo, and it's global like the mode.

### Brightness

OpenDeck's brightness setting and the **Device Brightness** action are passed straight to the deck.

## Known limitations

- **The wide screen can't be one big key in OpenDeck's editor.** OpenDeck draws
  every device as a uniform grid of square keys, and a plugin can't merge cells.
  So the wide screen is key 13, with an empty key 14 beside it. On the deck it's
  one screen. Fixing this needs a change in OpenDeck itself.
  [OpenDeck PR #359](https://github.com/nekename/OpenDeck/pull/359) proposes
  letting plugins describe their exact layout, and this plugin already sends
  one: key 13 as a single double-width key, with the side buttons at half
  height. Stock OpenDeck ignores it. A build with #359 should draw the deck
  correctly with no plugin update.
- **D200X side buttons get their own row** in the editor, at full size, rather
  than sitting beside the dials. This is the same OpenDeck layout limitation.
- **Icons go out in bundles.** The firmware takes icons only as a ZIP bundle
  (see [How it works](docs/how-it-works.md)), so the deck updates at most every 0.5 s,
  however fast a key changes.
- **Only one program can drive the deck.** Close Ulanzi Studio, and don't install
  a second D200 plugin such as `com.glmagalhaes.ulanzi.d200.sdPlugin`.

## Troubleshooting

**The deck doesn't appear in OpenDeck**

- *Windows:* make sure Ulanzi Studio is fully closed (check the tray), then
  restart OpenDeck. Check the plugin log (below) for `Deck connected`.
- *Linux:* this is almost always the udev rule. Install it, then unplug and
  replug the deck.
- Make sure the plugin is in OpenDeck's plugins folder (`%APPDATA%\opendeck\plugins`
  on Windows, `~/.config/opendeck/plugins` on Linux,
  `~/Library/Application Support/opendeck/plugins` on macOS) and that OpenDeck
  was restarted after installing.

**The grid is empty after changing the model.** Restart OpenDeck. Its editor
doesn't follow a device that is swapped while it is running.

**Wrong layout (dials shown on a D200H, or none on a D200X).** Set the model:
see [Choosing the model](#choosing-the-model).

**The screens don't change.** Look for `Pushed icon bundle` in the log. If it's
there but the deck doesn't update, another program is talking to the deck.

**The GPU gauge is stuck at 0.** Your GPU isn't NVIDIA (or Linux AMD). See
[The wide screen](#the-wide-screen).

### Logs

| Platform | Plugin log |
|---|---|
| Windows | `%LOCALAPPDATA%\opendeck\logs\plugins\io.github.kastro5.ulanzi-d200.sdPlugin.log` |
| Linux (native) | `~/.local/share/opendeck/logs/plugins/io.github.kastro5.ulanzi-d200.sdPlugin.log` |
| Linux (Flatpak) | `~/.var/app/me.amankhanna.opendeck/data/opendeck/logs/plugins/io.github.kastro5.ulanzi-d200.sdPlugin.log` |
| macOS | `~/Library/Logs/opendeck/plugins/io.github.kastro5.ulanzi-d200.sdPlugin.log` |

Set the environment variable `D200X_DEBUG=1` before starting OpenDeck for verbose
logs.

Still stuck? [Open an issue](https://github.com/kastro5/opendeck-ulanzi-d200/issues/new/choose) with your deck model, your
system and the plugin log.

## Developing and contributing

- [How it works](docs/how-it-works.md): how the plugin talks to the deck, and the
  protocol.
- [MAINTAINING.md](MAINTAINING.md): the repository's layout, and how to test,
  review and release.

Pull requests are welcome. Please say which deck and system you tried your change on.

## Credits and license

- Original plugin and protocol work, for the D200X on Linux:
  [edubox/opendeck-ulanzi-d200x](https://github.com/edubox/opendeck-ulanzi-d200x),
  which this is a fork of.
- Windows and D200H support: this fork.
- Digital clocks, key border, redrawing only changed keys, double presses and
  background picture: [TheBigS1981](https://github.com/TheBigS1981).
- macOS support: [comicchang](https://github.com/comicchang).
- [OpenDeck](https://github.com/nekename/OpenDeck) by nekename.

Licensed under the **GNU GPL v3.0**, the same as the original. See
[LICENSE](LICENSE). Not affiliated with Ulanzi.
