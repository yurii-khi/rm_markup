import io
import json
import logging
import zipfile
from dataclasses import dataclass
from pathlib import Path

from rmscene import read_blocks, scene_items as si
from rmscene.scene_stream import UnreadableBlock, build_tree
from rmscene.scene_tree import SceneTree

log = logging.getLogger(__name__)

PALETTE = {
    si.PenColor.BLACK: (0, 0, 0),
    si.PenColor.GRAY: (125, 125, 125),
    si.PenColor.WHITE: (255, 255, 255),
    si.PenColor.YELLOW: (251, 247, 25),
    si.PenColor.GREEN: (0, 180, 74),
    si.PenColor.PINK: (239, 67, 147),
    si.PenColor.BLUE: (0, 98, 204),
    si.PenColor.RED: (217, 7, 7),
    si.PenColor.GRAY_OVERLAP: (125, 125, 125),
    si.PenColor.HIGHLIGHT: (255, 237, 117),
    si.PenColor.GREEN_2: (145, 218, 113),
    si.PenColor.CYAN: (116, 210, 232),
    si.PenColor.MAGENTA: (192, 127, 210),
    si.PenColor.YELLOW_2: (247, 232, 81),
}

ERASERS = {si.Pen.ERASER, si.Pen.ERASER_AREA}


class ExtraPages(RuntimeError):
    pass


@dataclass(frozen=True)
class Stroke:
    pen: si.Pen
    rgb: tuple[int, int, int]
    points: list[tuple[float, float, float]]
    """x, y and width, all in reMarkable units."""


def read_rmdoc(rmdoc: Path) -> list[Stroke]:
    with zipfile.ZipFile(rmdoc) as archive:
        names = archive.namelist()
        content = json.loads(archive.read(next(name for name in names if name.endswith(".content"))))
        pages = [page for page in content.get("cPages", {}).get("pages", []) if "deleted" not in page]
        if len(pages) > 1:
            raise ExtraPages(f"{rmdoc.stem} has {len(pages)} pages; remove the added ones to bake it")
        screenshot = {page["id"] for page in pages if page.get("redir", {}).get("value") == 0}
        strokes = [name for name in names if Path(name).stem in screenshot and name.endswith(".rm")]
        return read_page(archive.read(strokes[0])) if strokes else []


def read_page(data: bytes) -> list[Stroke]:
    blocks = list(read_blocks(io.BytesIO(data)))
    unreadable = sum(isinstance(block, UnreadableBlock) for block in blocks)
    if unreadable:
        log.warning("%d unreadable blocks skipped; strokes may be missing", unreadable)
    tree = SceneTree()
    build_tree(tree, blocks)
    return list(_strokes(tree.root))


def _strokes(group: si.Group):
    if group.visible.value is False:
        return
    for item in group.children.values():
        if isinstance(item, si.Group):
            yield from _strokes(item)
        elif isinstance(item, si.Line) and item.points and item.tool not in ERASERS:
            yield Stroke(
                pen=item.tool,
                rgb=item.color_rgba[:3] if item.color_rgba else PALETTE[item.color],
                points=[(p.x, p.y, p.width / 4) for p in item.points],
            )
