import io
import struct

from rmscene import read_blocks, write_blocks
from rmscene.scene_stream import RootTextBlock, TreeNodeBlock, simple_text_document
from rmscene.tagged_block_common import LwwValue

HEADER = 43
LINE_BLOCK = 0x05


def with_unknown_block(page: bytes) -> bytes:
    """Retags the first stroke as a block type a newer firmware might write."""
    data, position = bytearray(page), HEADER
    while data[position + 7] != LINE_BLOCK:
        position += 8 + struct.unpack_from("<I", data, position)[0]
    data[position + 7] = 0x7E
    return bytes(data)


def with_typed_text(page: bytes, text: str = "typed") -> bytes:
    typed = [block for block in simple_text_document(text) if isinstance(block, RootTextBlock)]
    out = io.BytesIO()
    write_blocks(out, [*read_blocks(io.BytesIO(page)), *typed])
    return out.getvalue()


def with_hidden_layer(page: bytes) -> bytes:
    blocks = list(read_blocks(io.BytesIO(page)))
    for block in blocks:
        if isinstance(block, TreeNodeBlock) and block.group.label.value:
            block.group.visible = LwwValue(block.group.visible.timestamp, False)
    out = io.BytesIO()
    write_blocks(out, blocks)
    return out.getvalue()
