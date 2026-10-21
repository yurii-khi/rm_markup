# screen_markup

Marks up Mac screenshots by hand on a reMarkable tablet. Each new screenshot goes to the tablet as a
one-page PDF; once it has been drawn on and closed, the strokes are baked into the original image
at full resolution and the result replaces the screenshot.

Work in progress: it runs in a terminal for now; starting at login comes next.

## Requirements

- macOS, [uv](https://docs.astral.sh/uv/) and Python 3.12.
- [ddvk/rmapi](https://github.com/ddvk/rmapi) on the path at `~/.local/bin/rmapi` (or set
  `SCREEN_MARKUP_RMAPI`), already paired with the tablet's cloud account.
- A folder named `screenshots` at the tablet's root. The tool reads and writes nothing else there.

## Usage

```sh
uv run screen-markup run
```

This watches the macOS screenshot folder (`--folder` to override). Screenshots already there on the
first run stay put. Each new one goes to the tablet. When you close a document you drew on, the
strokes are baked into the screenshot and into the tablet's copy, usually within half a minute
(up to a minute and a half for a document untouched for 20 minutes). Drawing on the same document
again adds to it. A document with added pages is left alone; once they are removed it is baked at
the next retry, within half an hour. A document deleted on the tablet is never sent again. State lives in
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
