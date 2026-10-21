from pathlib import Path

from PIL import Image, ImageChops, ImageDraw
from rmscene import scene_items as si

from .page import POINTS_PER_INCH, flatten
from .strokes import Stroke

RM_UNITS_PER_INCH = 227  # measured on a Paper Pro Move; tools that assume 226 drift ~0.45 %
PIXELS_PER_RM_UNIT = POINTS_PER_INCH / RM_UNITS_PER_INCH
SUPERSAMPLE = 2
TRANSLUCENT = {si.Pen.HIGHLIGHTER_1, si.Pen.HIGHLIGHTER_2, si.Pen.SHADER}


def to_pixels(x: float, y: float, image_width: int) -> tuple[float, float]:
    """reMarkable units put x = 0 at the page's horizontal centre and y = 0 at its top."""
    return x * PIXELS_PER_RM_UNIT + image_width / 2, y * PIXELS_PER_RM_UNIT


def compose(image: Image.Image, strokes: list[Stroke]) -> Image.Image:
    base = image.convert("RGBA")
    ink = _render(base.size, [s for s in strokes if s.pen not in TRANSLUCENT])
    highlight = _render(base.size, [s for s in strokes if s.pen in TRANSLUCENT])
    highlight_alpha = highlight.getchannel("A")

    highlighted = ImageChops.multiply(flatten(base), highlight.convert("RGB")).convert("RGBA")
    highlighted.putalpha(ImageChops.lighter(base.getchannel("A"), highlight_alpha))

    result = Image.alpha_composite(Image.composite(highlighted, base, highlight_alpha), ink)
    return result if image.has_transparency_data else result.convert("RGB")


def save(image: Image.Image, path: Path, like: Image.Image) -> None:
    image.save(path, **{key: like.info[key] for key in ("dpi", "icc_profile") if key in like.info})


def _render(size: tuple[int, int], strokes: list[Stroke]) -> Image.Image:
    width, height = size
    layer = Image.new("RGBA", (width * SUPERSAMPLE, height * SUPERSAMPLE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    for stroke in strokes:
        colour = (*stroke.rgb, 255)
        previous = None
        for x, y, w in stroke.points:
            px, py = to_pixels(x, y, width)
            point = (px * SUPERSAMPLE, py * SUPERSAMPLE)
            radius = max(w * PIXELS_PER_RM_UNIT * SUPERSAMPLE / 2, 0.5)
            if previous:
                draw.line((previous, point), fill=colour, width=round(radius * 2))
            draw.ellipse(
                (point[0] - radius, point[1] - radius, point[0] + radius, point[1] + radius),
                fill=colour,
            )
            previous = point
    return layer.resize(size, Image.Resampling.LANCZOS)
