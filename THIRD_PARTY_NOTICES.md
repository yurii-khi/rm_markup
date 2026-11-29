# Third-party notices

RM Markup is MIT-licensed (see `LICENSE`). It installs the Python packages below from PyPI, each under its own
license, and runs rmapi as a separate program; no rmapi code is linked into this project. It bundles none of
them. The versions are those in `uv.lock`.

| Component | Version | License | Copyright |
|-----------|---------|---------|-----------|
| [rmscene](https://github.com/ricklupton/rmscene) | 0.8.0 | MIT | Copyright (c) 2023 Rick Lupton |
| [Pillow](https://github.com/python-pillow/Pillow) | 13.0.0 | MIT-CMU | Copyright © 1997-2011 by Secret Labs AB; Copyright © 1995-2011 by Fredrik Lundh and contributors; Copyright © 2010 by Jeffrey 'Alex' Clark and contributors |
| [watchdog](https://github.com/gorakhargosh/watchdog) | 6.0.0 | Apache-2.0 | Copyright 2018-2024 Mickaël Schoentgen & contributors; Copyright 2014-2018 Thomas Amland & contributors; Copyright 2012-2014 Google, Inc.; Copyright 2011-2012 Yesudeep Mangalapilly |
| [packaging](https://github.com/pypa/packaging) (required by rmscene) | 23.2 | Apache-2.0 or BSD-2-Clause | Copyright (c) Donald Stufft and individual contributors |
| [rmapi](https://github.com/ddvk/rmapi), the ddvk fork of [juruen/rmapi](https://github.com/juruen/rmapi) | any; not distributed | AGPL-3.0 | The license file names no copyright holder |

Each package's full license text ships with the package itself.

## rmc

Three colours in `rm_markup/strokes.py` (`PALETTE`: yellow, the grey of overlapping strokes, and the second yellow)
are taken from `RM_PALETTE` in [rmc](https://github.com/ricklupton/rmc) (`src/rmc/exporters/writing_tools.py`),
under this license:

```
MIT License

Copyright (c) 2023 Rick Lupton

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
