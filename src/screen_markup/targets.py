from PIL import Image, ImageDraw, ImageFont


def target_centres(width: int, height: int) -> list[tuple[float, float]]:
    inset = 0.1 * min(width, height)
    return [
        (inset, inset),
        (width - inset, inset),
        (inset, height - inset),
        (width - inset, height - inset),
        (width / 2, height / 2),
    ]


def target_image(width: int, height: int) -> Image.Image:
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    short = min(width, height)
    line = max(2, round(short / 300))
    radius = 0.05 * short
    font = ImageFont.load_default(size=round(short / 25))

    draw.rectangle((0, 0, width - 1, height - 1), outline="black", width=line)
    for number, (x, y) in enumerate(target_centres(width, height), start=1):
        for r in (radius, radius / 2):
            draw.ellipse((x - r, y - r, x + r, y + r), outline="black", width=line)
        draw.line((x - 1.5 * radius, y, x + 1.5 * radius, y), fill="black", width=line)
        draw.line((x, y - 1.5 * radius, x, y + 1.5 * radius), fill="black", width=line)
        draw.text((x + radius * 1.1, y + radius * 1.1), str(number), fill="black", font=font)
    return image
