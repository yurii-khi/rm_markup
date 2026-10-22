import argparse
from pathlib import Path

from PIL import Image

from . import agent
from .compose import compose, save
from .page import write_pdf
from .service import configure_logging, run, screenshots_folder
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
    watch = commands.add_parser("run", help="send new screenshots to the tablet and bake the markup back")
    watch.add_argument("--folder", type=Path, help="defaults to the macOS screenshot location")
    watch.add_argument("--prefix", required=True, help="handle only screenshots whose name starts with this")
    setup = commands.add_parser("install", help="install the tool and start it at every login")
    setup.add_argument("--prefix", required=True, help="this Mac's screenshot name, unique per Mac")
    setup.add_argument("--label", default=agent.DEFAULT_LABEL, help="the LaunchAgent's reverse-DNS label")
    commands.add_parser("uninstall", help="stop it and remove it; screenshots and state stay")
    commands.add_parser("status", help="show whether it runs and what it is doing")
    args = parser.parse_args()

    if args.command == "run":
        configure_logging()
        run((args.folder or screenshots_folder()).resolve(), args.prefix)
    elif args.command == "install":
        agent.install(args.label, args.prefix)
    elif args.command == "uninstall":
        agent.uninstall()
    elif args.command == "status":
        agent.status()
    elif args.command == "compose":
        image = Image.open(args.image)
        save(compose(image, read_rmdoc(args.rmdoc)), args.output, like=image)
    elif args.command == "targets":
        image = target_image(args.width, args.height)
        image.save(args.output)
        write_pdf(image, args.output.with_suffix(".pdf"))
