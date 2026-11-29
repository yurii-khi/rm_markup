from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageDraw, ImageStat
from rmscene import scene_items as si

from rm_markup.compose import RM_UNITS_PER_INCH, compose, save, to_pixels
from rm_markup.config import Config
from rm_markup.page import POINTS_PER_INCH
from rm_markup.strokes import Stroke, read_page
from rm_markup.targets import target_centres

FIXTURE = Path(__file__).parent / "fixtures/portrait-targets.rm"


def to_rm(px: float, py: float, image_width: int) -> tuple[float, float]:
    scale = RM_UNITS_PER_INCH / POINTS_PER_INCH
    return (px - image_width / 2) * scale, py * scale


def test_drawn_crosses_land_on_their_targets():
    width, height = 1179, 2556
    strokes = read_page(FIXTURE.read_bytes())

    for tx, ty in target_centres(width, height):
        near = [
            to_pixels(x, y, width)
            for stroke in strokes
            for x, y, _ in stroke.points
            if abs(to_pixels(x, y, width)[0] - tx) < 100 and abs(to_pixels(x, y, width)[1] - ty) < 100
        ]
        xs, ys = zip(*near)
        assert (min(xs) + max(xs)) / 2 == pytest.approx(tx, abs=6)
        assert (min(ys) + max(ys)) / 2 == pytest.approx(ty, abs=6)


def test_reads_live_strokes_and_skips_erased_ones():
    pens = [stroke.pen for stroke in read_page(FIXTURE.read_bytes())]

    assert pens == 2 * [si.Pen.BALLPOINT_2] + 2 * [si.Pen.FINELINER_2] + 2 * [si.Pen.MARKER_2] + 2 * [
        si.Pen.PENCIL_2
    ] + 2 * [si.Pen.HIGHLIGHTER_2]


def test_ink_covers_the_image_and_highlighter_keeps_it_visible():
    image = Image.new("RGB", (400, 200), "white")
    image.paste((0, 0, 0), (0, 0, 400, 100))
    row = lambda y, pen, rgb: Stroke(pen, rgb, [(*to_rm(px, y, 400), 40) for px in range(20, 381, 10)])

    result = compose(
        image,
        [
            row(150, si.Pen.FINELINER_2, (217, 7, 7)),
            row(50, si.Pen.HIGHLIGHTER_2, (255, 237, 117)),
            row(180, si.Pen.HIGHLIGHTER_2, (255, 237, 117)),
        ],
    )

    assert result.size == image.size
    assert result.getpixel((200, 150)) == (217, 7, 7)
    assert result.getpixel((200, 50)) == (0, 0, 0)
    assert result.getpixel((200, 180)) == (255, 237, 117)


def test_ink_shows_on_transparent_pixels_and_the_rest_keeps_its_alpha():
    image = Image.new("RGBA", (400, 200), (0, 0, 0, 0))
    image.paste((40, 40, 40, 255), (100, 50, 300, 150))
    stroke = Stroke(si.Pen.FINELINER_2, (217, 7, 7), [(*to_rm(px, 20, 400), 40) for px in range(20, 381, 10)])

    result = compose(image, [stroke])

    assert result.mode == "RGBA"
    assert result.getpixel((200, 20)) == (217, 7, 7, 255)
    assert result.getpixel((200, 180))[3] == 0
    assert result.getpixel((200, 100)) == (40, 40, 40, 255)


def test_saved_output_keeps_the_resolution_and_colour_profile(tmp_path):
    source = tmp_path / "source.png"
    Image.new("RGB", (10, 10), "white").save(source, dpi=(144, 144), icc_profile=b"profile")
    original = Image.open(source)

    save(compose(original, []), tmp_path / "out.png", like=original, quality=95)

    result = Image.open(tmp_path / "out.png")
    assert result.info["dpi"] == pytest.approx((144, 144), abs=0.01)
    assert result.info["icc_profile"] == b"profile"


def test_highlighter_edges_over_transparent_pixels_keep_their_colour():
    image = Image.new("RGBA", (400, 200), (0, 0, 0, 0))
    stroke = Stroke(si.Pen.HIGHLIGHTER_2, (255, 237, 117), [(*to_rm(px, 100.25, 400), 40) for px in range(20, 381, 10)])

    column = [compose(image, [stroke]).getpixel((200, y)) for y in range(80, 121)]

    edges = [pixel for pixel in column if 0 < pixel[3] < 255]
    assert edges
    for *rgb, _ in edges:
        assert rgb == pytest.approx([255, 237, 117], abs=2)


def test_a_jpeg_screenshot_is_saved_without_visible_loss(tmp_path):
    drawn = Image.new("RGB", (400, 200), "white")
    for x in range(0, 400, 7):
        ImageDraw.Draw(drawn).text((x, x * 3 % 180), "Ab", fill=(x * 5 % 256, 0, 255 - x % 256))
    drawn.save(tmp_path / "shot.jpg", quality=95, subsampling=0)
    original = Image.open(tmp_path / "shot.jpg")

    save(compose(original, []), tmp_path / "saved.jpg", like=original, quality=Config().jpeg_quality)

    difference = ImageChops.difference(original, Image.open(tmp_path / "saved.jpg"))
    assert max(ImageStat.Stat(difference).mean) < 0.5
