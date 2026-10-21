# screen_markup

Marks up Mac screenshots by hand on a reMarkable tablet. Each new screenshot goes to the tablet as a
one-page PDF; once it has been drawn on and closed, the strokes are baked into the original image
at full resolution and the result replaces the screenshot.

Work in progress: today it composes a downloaded document's strokes onto its image by hand. The
watcher and the background agent come next.

## Requirements

- macOS, [uv](https://docs.astral.sh/uv/) and Python 3.12.
- [ddvk/rmapi](https://github.com/ddvk/rmapi) on the path at `~/.local/bin/rmapi` (or set
  `SCREEN_MARKUP_RMAPI`), already paired with the tablet's cloud account.
- A folder named `screenshots` at the tablet's root. The tool reads and writes nothing else there.

## Usage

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
