import argparse
from pathlib import Path

from PIL import Image

from . import agent, config
from .compose import compose, save
from .page import write_pdf
from .service import configure_logging, run
from .strokes import read_rmdoc
from .targets import target_image


def main() -> None:
    parser = argparse.ArgumentParser(prog="rm-markup")
    commands = parser.add_subparsers(dest="command", required=True)
    draw = commands.add_parser("compose", help="draw a downloaded document's strokes onto its image")
    draw.add_argument("rmdoc", type=Path)
    draw.add_argument("image", type=Path)
    draw.add_argument("output", type=Path)
    targets = commands.add_parser("targets", help="write an alignment target image and its PDF")
    targets.add_argument("width", type=int)
    targets.add_argument("height", type=int)
    targets.add_argument("output", type=Path, help="the .png; the .pdf goes beside it")
    watch = commands.add_parser("run", help="send new screenshots to the tablet and bake the markup back")
    watch.add_argument("--folder", type=Path, help="overrides the settings file for this run")
    watch.add_argument("--prefix", help="overrides the settings file for this run")
    setup = commands.add_parser("install", help="install the tool as a LaunchAgent")
    setup.add_argument("--prefix", help="this Mac's screenshot name, unique per Mac; saved to the settings file")
    setup.add_argument("--label", help="the LaunchAgent's reverse-DNS label; saved to the settings file")
    setup.add_argument("--rmapi", help="the rmapi executable; saved to the settings file")
    commands.add_parser("uninstall", help="stop it and remove it; screenshots and state stay")
    commands.add_parser("status", help="show whether it runs, its settings file and what it is doing")
    args = parser.parse_args()

    try:
        _dispatch(args)
    except config.Invalid as error:
        parser.exit(1, f"rm-markup: {error}\n")


def _dispatch(args: argparse.Namespace) -> None:
    if args.command == "run":
        configure_logging()
        run(prefix=args.prefix, folder=args.folder)
    elif args.command == "install":
        flags = {"prefix": args.prefix, "label": args.label, "rmapi": args.rmapi}
        agent.install(config.update({key: value for key, value in flags.items() if value is not None}))
    elif args.command == "uninstall":
        agent.uninstall()
    elif args.command == "status":
        agent.status()
    elif args.command == "compose":
        image = Image.open(args.image)
        save(compose(image, read_rmdoc(args.rmdoc)), args.output, like=image, quality=config.load().jpeg_quality)
    elif args.command == "targets":
        image = target_image(args.width, args.height)
        image.save(args.output)
        write_pdf(image, args.output.with_suffix(".pdf"))
