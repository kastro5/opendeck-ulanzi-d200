# Maintaining this plugin

For whoever reviews and merges here. How the plugin works, and the problems
already solved once, are in [CLAUDE.md](CLAUDE.md); read its "Gotchas" section
before changing how the deck is written to.

## Who can do what

| | Maintainers | Repository owner |
|---|---|---|
| Triage issues, review and merge pull requests | yes | yes |
| Push to `main` directly | no, use a pull request | no, use a pull request |
| Create `v*` tags, which publishes a release | not yet | yes |

People install and run what is released, so treat access and releases with care:
use two-factor authentication, and never merge code you haven't read.

## Reviewing a pull request

1. **Read the diff**, workflows and scripts included. GitHub holds back the
   checks of first-time contributors until a maintainer approves them; read the
   diff before you do.
2. **Wait for the checks.** They run the tests on Windows and Linux, but
   without a deck.
3. **Have it tried on a real deck** if it touches HID, images, the wide screen or
   settings. Say in the pull request which model and system it was tested on.
   The D200X and D200H differ, so if only one was tried, say so.
4. **Check the paperwork:** a user-visible change needs an entry under
   `## Unreleased` in both `CHANGELOG.md` and `CHANGELOG.es.md`, and any README
   change goes in both languages.
5. **Squash with a clear title.** GitHub may suggest an old commit's title;
   use the pull request's current one, since it can't be changed on `main` later.
6. **Prefer off by default** for anything that changes how existing decks behave,
   and a setting in the *Wide screen* action over an environment variable.

### Trying one on a deck

Quit OpenDeck first, then:

```sh
gh pr checkout <number>
.\install.ps1        # Windows: builds and installs
./install.sh         # Linux
```

Start OpenDeck, try the change, and read the plugin's log (see
[Logs](README.md#logs)). Good things to cover: the wide screen in each mode, a
page switch, unplugging and replugging the deck, and leaving it alone for a few
minutes.

## Running the tests

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
```

## Releasing

Releases are built by GitHub Actions, not on a developer's PC:

1. Bump `Version` in `io.github.kastro5.ulanzi-d200.sdPlugin/manifest.json`, and add a
   `## <version>` entry to `CHANGELOG.md` (and `CHANGELOG.es.md`). The English
   entry becomes the release notes.
2. Merge that into `main` with a pull request.
3. Tag the merged commit and push the tag (only the repository owner can):
   `git switch main && git pull && git tag -a v1.2.3 -m "v1.2.3" && git push origin v1.2.3`

The [Release workflow](.github/workflows/release.yml) builds the exe on
Windows, checks that it starts, packages both zips, and publishes the release.
It refuses a tag that doesn't match the manifest version. To test a build
without publishing, run the workflow by hand from the Actions tab and download
the zips from its artifacts.

Before tagging:

- run the Release workflow by hand from the Actions tab and try the zip it
  builds on a deck, because the checks don't test the packaged build;
- make sure nothing merged since the last release is still untested.

If a release turns out to be broken, publish a fixed version with a higher
number. Don't move or reuse a tag.

## Repository layout

| Path | What it is |
|---|---|
| `io.github.kastro5.ulanzi-d200.sdPlugin/` | the plugin: `d200x_plugin.py`, `manifest.json`, icons, settings panel |
| `install.ps1` | Windows build + install script |
| `requirements-build.txt` | pinned build dependencies, shared by `install.ps1` and CI |
| `scripts/package_release.py` | packages the exe into the per-model release zips |
| `.github/workflows/release.yml` | builds and publishes releases |
| `.github/workflows/checks.yml` | runs the tests on every pull request |
| `tests/` | tests that need no deck |
| `docs/` | how the plugin works, and the README's pictures |
| `install.sh` | Linux install script |
| `60-ulanzi-d200x.rules` | Linux udev rule |
| `CHANGELOG.md` | release notes |
