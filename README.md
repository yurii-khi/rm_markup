# RM Markup

Mark up Mac screenshots by hand on a reMarkable tablet. Each new screenshot goes to the tablet as a
one-page PDF. Once you have drawn on it and closed it, the strokes are baked into the original image
at full resolution, and the result replaces the screenshot.

It runs in the background from login, and notifies you when a screenshot is marked up or when it
needs you. With [terminal-notifier](https://github.com/julienXX/terminal-notifier) installed and
allowed to notify, clicking the notice opens the screenshot.

macOS only. It talks to the reMarkable cloud through [rmapi](https://github.com/ddvk/rmapi), which
uses reMarkable's unofficial cloud API: a change on reMarkable's side can break it without notice.

## Requirements

- macOS, [uv](https://docs.astral.sh/uv/) and Python 3.12.
- A reMarkable tablet with a reMarkable cloud account, and the tablet syncing to it.
- rmapi, the [ddvk fork](https://github.com/ddvk/rmapi), paired with that account (below).

## Set up rmapi

1. Download the macOS build from the [rmapi releases](https://github.com/ddvk/rmapi/releases/) and put
   the `rmapi` binary at `~/.local/bin/rmapi`. Anywhere else works too: pass `--rmapi <path>` to
   `install`. The release is not notarized, so clear the quarantine flag macOS puts on
   the download: `xattr -d com.apple.quarantine ~/.local/bin/rmapi`.
2. Run `~/.local/bin/rmapi` once in a terminal. It asks for a one-time code from your reMarkable
   account and stores the pairing in its own config file. RM Markup never reads that file.
3. Make a folder named `screenshots` at the root of the tablet (`~/.local/bin/rmapi mkdir /screenshots`
   does it), or the folder the `tablet_folder` setting names. RM Markup reads and writes nothing else
   on the tablet.

## Install

From a checkout of this repository:

```sh
uv run rm-markup install --prefix <name>
```

This installs the tool with `uv tool install` and registers a LaunchAgent that starts at login and
restarts if it stops (unless `start_at_login` is `false`). `--prefix` is this Mac's name for its
screenshots: install sets macOS to start every screenshot's file name with it
(`<name> 2026-10-22 at 2.18.11 PM.png`), and the tool handles only files named that way. With
several Macs sharing one screenshot folder through iCloud, give each Mac its own prefix: each sends
and bakes only its own screenshots, without waiting for the others' to sync. `--label` sets the
LaunchAgent's reverse-DNS label (default `local.rm-markup`), and `--rmapi` the path to rmapi.
Install saves the flags it is given to the settings file (below), and the LaunchAgent reads
everything from there.

- `uv run rm-markup status` shows whether it runs, where the settings file is, and what it is doing.
- `uv run rm-markup uninstall` removes the tool and the LaunchAgent, and sets macOS back to the
  screenshot name it used before install. Screenshots, their marked-up versions and the state stay.
- Logs go to `~/Library/Logs/rm-markup.log`; state lives in `~/Library/Application Support/rm_markup/`.

### The iCloud Drive permission

When the screenshots folder is in iCloud Drive, macOS asks whether RM Markup (it shows as Python)
may access it. Until you allow it in System Settings → Privacy & Security → Files and Folders, the
tool waits, logs the denial and notifies you once.

If you once said no, macOS may deny at once without asking again, and the switch for `python3.12`
under Files and Folders → iCloud Drive won't turn on. Remove that entry with −, restart the agent
with `launchctl kickstart -k gui/$(id -u)/local.rm-markup` (or your `--label`), and allow the new
dialog. A uv Python upgrade may ask again, because the permission belongs to the Python binary.

## Settings

One JSON file, `~/Library/Application Support/rm_markup/config.json`, holds the settings. It holds
only the keys someone set; a key left out keeps its default. A missing file means all defaults,
except that `prefix` has none, so the tool waits until one is set. When the file is not valid, the
tool logs the problem, notifies you once and reads the file again every minute until it is fixed.
Keys it does not know are logged and ignored.

| Key | Default | What it does |
|-----|---------|--------------|
| `prefix` | none, required | This Mac's screenshot name; only screenshots starting with it are handled |
| `folder` | the macOS screenshot location | The folder to watch |
| `rmapi` | `~/.local/bin/rmapi` | The rmapi executable |
| `pen` | `{"tool": "Finelinerv2", "color": "Red", "size": "3"}` | The pen a new document opens with, in reMarkable's own names; only the fine liner is known to work so far |
| `tablet_folder` | `screenshots` | The folder at the tablet's root that the tool uses, and the only one it touches. Changing it stops tracking the documents in the old one |
| `jpeg_quality` | `95` | Quality for JPEG screenshots written back (1–100); PNGs are lossless |
| `notify_when_marked_up` | `true` | Notify when a screenshot is marked up; problems are always announced |
| `start_at_login` | `true` | Start at login and restart if it stops; when `false`, start it with `launchctl kickstart gui/$(id -u)/<label>` |
| `label` | `local.rm-markup` | The LaunchAgent's label |

For example:

```json
{
  "prefix": "work",
  "jpeg_quality": 90,
  "notify_when_marked_up": false
}
```

Changes apply when the tool restarts: `launchctl kickstart -k gui/$(id -u)/<label>`. A change to
`prefix`, `label` or `start_at_login` also needs `uv run rm-markup install` again, because those
change macOS's screenshot name or the LaunchAgent itself.

## Usage

Take a screenshot, open it on the tablet, draw, close it. The screenshot on the Mac and the
tablet's copy are replaced with the marked-up version, usually within half a minute (up to a
minute and a half for a document untouched for 20 minutes). Drawing on the same document again
adds to it.

- New documents open with the red fine liner (the `pen` setting).
- Screenshots already in the folder on the first run stay put, and so do files without the prefix.
  Renaming a screenshot it already sent, with or without the prefix, keeps it the same document.
- A document holding anything the tool cannot draw (added pages, typed text, or ink in a format it
  does not know) is left alone and announced. Once that is removed, it is baked at the next retry,
  within half an hour.
- A document deleted on the tablet is never sent again.

To run it in a terminal instead of the LaunchAgent:

```sh
uv run rm-markup run
```

It reads the settings file; `--prefix` and `--folder` override it for that run.

To compose a downloaded document by hand:

```sh
uv run rm-markup compose <document>.rmdoc <screenshot>.png <output>.png
```

`<document>.rmdoc` is what `rmapi get` downloads. The output keeps the screenshot's transparency,
resolution and colour profile.

To check alignment on another tablet, write a target image and its PDF, draw on the targets, and
compose the result:

```sh
uv run rm-markup targets <width> <height> <target>.png
```

## How strokes line up

The PDF page is the image, flattened onto white and stored losslessly: one point per pixel, no
margins. reMarkable stores strokes in page space, with x = 0 at the page's horizontal centre and
y = 0 at its top, at 227 units per inch of page. On a Paper Pro Move that puts strokes within
0.15 mm of where they were drawn. Strokes outside the page are clipped.

## Tests

```sh
uv run pytest
```

## License

MIT, see [LICENSE](LICENSE). The libraries it uses, rmapi and the colours taken from rmc are credited
in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

reMarkable is a trademark of reMarkable AS. This project is not affiliated with or endorsed by
reMarkable.
