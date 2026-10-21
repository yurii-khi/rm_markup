import re
import zlib

from PIL import Image

from screen_markup.page import write_pdf


def test_pdf_page_is_the_image_flattened_onto_white_without_loss(tmp_path):
    image = Image.new("RGBA", (30, 20), (0, 0, 0, 0))
    image.paste((12, 34, 56, 255), (0, 0, 15, 20))
    pdf = tmp_path / "page.pdf"

    write_pdf(image, pdf)

    data = pdf.read_bytes()
    assert b"/MediaBox [0 0 30 20]" in data
    assert b"/Filter /FlateDecode" in data
    stream = re.search(rb"/Subtype /Image.*?stream\n(.*?)\nendstream", data, re.S).group(1)
    pixels = Image.frombytes("RGB", (30, 20), zlib.decompress(stream))
    assert pixels.getpixel((0, 0)) == (12, 34, 56)
    assert pixels.getpixel((29, 19)) == (255, 255, 255)
