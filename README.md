# screen_markup

Marks up Mac screenshots by hand on a reMarkable tablet. Each new screenshot goes to the tablet as a
one-page PDF; once it has been drawn on and closed, the strokes are baked into the original image
at full resolution and the result replaces the screenshot.

It runs in the background from login, and notifies you when a screenshot is marked up or when it
needs you. With [terminal-notifier](https://github.com/julienXX/terminal-notifier) installed and
allowed to notify, clicking the notice opens the screenshot.

## Requirements

- macOS, [uv](https://docs.astral.sh/uv/) and Python 3.12.
- [ddvk/rmapi](https://github.com/ddvk/rmapi) on the path at `~/.local/bin/rmapi` (or set
  `SCREEN_MARKUP_RMAPI`), already paired with the tablet's cloud account.
- A folder named `screenshots` at the tablet's root. The tool reads and writes nothing else there.

## Install

From this checkout:

```sh
uv run screen-markup install --prefix <name>
```

This installs the tool with `uv tool install` and registers a LaunchAgent that starts at login and
restarts if it stops. `--prefix` is this Mac's name for its screenshots: install sets macOS to
start every screenshot's file name with it (`<name> 2026-10-22 at 2.18.11 PM.png`), and the tool
handles only files named that way. With several Macs sharing one screenshot folder through iCloud,
give each Mac its own prefix: each sends and bakes only its own screenshots, without waiting for
the others' to sync. `--label` sets the LaunchAgent's reverse-DNS label (default
`local.screen-markup`).

`uv run screen-markup uninstall` removes the tool and the LaunchAgent and sets macOS back to the
screenshot name it used before install; screenshots, their marked-up versions and the state stay.
`uv run screen-markup status` shows whether it runs and what it is doing. Logs go to
`~/Library/Logs/screen-markup.log`.

macOS may ask whether screen-markup (it shows as Python) may access iCloud Drive. Until you allow
it in System Settings → Privacy & Security → Files and Folders, the tool waits, logs the denial
and notifies you once.

## Usage

To run it in a terminal instead:

```sh
uv run screen-markup run --prefix <name>
```

This watches the macOS screenshot folder (`--folder` to override). Screenshots already there on the
first run stay put, and so do files without the prefix; renaming a screenshot it already sent, with
or without the prefix, keeps it the same document. Each new one goes to the tablet, set to open
with the red fine liner (`PEN` in `rmcloud.py`). When you close a document you drew on, the
strokes are baked into the screenshot and into the tablet's copy, usually within half a minute
(up to a minute and a half for a document untouched for 20 minutes). Drawing on the same document
again adds to it. A document holding anything the tool cannot draw (added pages, typed text,
or ink in a format it does not know) is left alone and announced; once that is removed it is
baked at the next retry, within half an hour. A document deleted on the tablet is never sent again. State lives in
`~/Library/Application Support/screen_markup/`.

To compose a downloaded document by hand:

```sh
uv run screen-markup compose <document>.rmdoc <screenshot>.png <output>.png
```

`<document>.rmdoc` is what `rmapi get` downloads. The output keeps the screenshot's transparency,
resolution and colour profile.

To check alignment on another tablet, write a target image and its PDF, draw on the targets, and
compose the result:

```sh
uv run screen-markup targets <width> <height> <target>.png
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
