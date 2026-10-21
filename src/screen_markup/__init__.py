import argparse
from pathlib import Path

from PIL import Image

from .compose import compose, save
from .page import write_pdf
from .strokes import read_rmdoc
from .targets import target_image


def main() -> None:
    parser = argparse.ArgumentParser(prog="screen-markup")
    commands = parser.add_subparsers(dest="command", required=True)
    draw = commands.add_parser("compose", help="draw a downloaded document's strokes onto its image")
    draw.add_argument("rmdoc", type=Path)
    draw.add_argument("image", type=Path)
    draw.add_argument("output", type=Path)
    targets = commands.add_parser("targets", help="write an alignment target image and its PDF")
    targets.add_argument("width", type=int)
    targets.add_argument("height", type=int)
    targets.add_argument("output", type=Path, help="the .png; the .pdf goes beside it")
    args = parser.parse_args()

    if args.command == "compose":
        image = Image.open(args.image)
        save(compose(image, read_rmdoc(args.rmdoc)), args.output, like=image)
    else:
        image = target_image(args.width, args.height)
        image.save(args.output)
        write_pdf(image, args.output.with_suffix(".pdf"))
