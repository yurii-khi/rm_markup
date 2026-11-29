import io
import json
import zipfile
from dataclasses import dataclass
from pathlib import Path

from rmscene import read_blocks, scene_items as si
from rmscene.scene_stream import UnreadableBlock, build_tree
from rmscene.scene_tree import SceneTree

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


class Unbakeable(RuntimeError):
    """The page holds something this tool cannot draw; baking it would erase that from the tablet."""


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
        pages = _page_ids(content)
        if len(pages) > 1:
            raise Unbakeable("has added pages; remove them to bake it")
        layers = [name for name in names if name.endswith(".rm")]
        page = [name for name in layers if pages and Path(name).stem == pages[0]]
        if layers and not page:
            raise Unbakeable("has strokes on a page this version cannot find")
        return read_page(archive.read(page[0])) if page else []


def _page_ids(content: dict) -> list[str]:
    """Format 2 lists pages under cPages; format 1, still written for some documents, as plain ids."""
    if "cPages" in content:
        return [page["id"] for page in content["cPages"]["pages"] if "deleted" not in page]
    return content.get("pages", [])


def read_page(data: bytes) -> list[Stroke]:
    blocks = list(read_blocks(io.BytesIO(data)))
    if any(isinstance(block, UnreadableBlock) for block in blocks):
        raise Unbakeable("has ink this version cannot read")
    tree = SceneTree()
    build_tree(tree, blocks)
    if tree.root_text and any(isinstance(text, str) and text.strip() for text in tree.root_text.items.values()):
        raise Unbakeable("has typed text; only handwriting can be baked")
    return list(_strokes(tree.root))


def _strokes(group: si.Group):
    if group.visible.value is False:
        if any(item is not None for item in group.children.values()):
            raise Unbakeable("has ink on a hidden layer; show it to bake it")
        return
    for item in group.children.values():
        if isinstance(item, si.Group):
            yield from _strokes(item)
        elif isinstance(item, si.Line):
            if item.points and item.tool not in ERASERS:
                yield Stroke(
                    pen=item.tool,
                    rgb=item.color_rgba[:3] if item.color_rgba else PALETTE[item.color],
                    points=[(p.x, p.y, p.width / 4) for p in item.points],
                )
        elif item is not None:
            raise Unbakeable(f"has {type(item).__name__} items; only handwriting can be baked")
