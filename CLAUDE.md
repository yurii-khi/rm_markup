# rm_markup

Python 3.12 `uv` package: Mac screenshots go to a reMarkable as one-page PDFs, and the strokes
drawn there come back baked into the original image.

- Gate: `uv run pytest`.
- Every `rmapi` call goes through `rmcloud.py`; the reMarkable cloud API is unofficial.
- On the tablet the tool touches only one folder at the root: the configured `tablet_folder`
  (default `screenshots`).
- Never read, print or log rmapi's config file; it holds the pairing token.
- Stroke placement depends on two constants: the PDF page has one point per image pixel
  (`page.py`), and strokes use 227 units per inch (`compose.py`). Change either only with a new
  alignment measurement.
- Rewrite a screenshot only through `files.replace_keeping_metadata`: a dot-named temporary file
  in iCloud Drive gets flagged hidden, and a plain rename resets Finder's dates and sort order.
