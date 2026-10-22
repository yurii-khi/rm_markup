import json
import zipfile
from pathlib import Path

import pytest

from pages import with_hidden_layer, with_typed_text, with_unknown_block
from screen_markup.strokes import Unbakeable, read_page, read_rmdoc

PAGE = (Path(__file__).parent / "fixtures/portrait-targets.rm").read_bytes()


def rmdoc(tmp_path: Path, pages: list[dict], layers: dict[str, bytes], content: dict | None = None) -> Path:
    path = tmp_path / "shot.rmdoc"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("doc.content", json.dumps(content or {"cPages": {"pages": pages}}))
        for name, data in layers.items():
            archive.writestr(name, data)
    return path


def test_ink_in_a_block_this_version_cannot_read_refuses_the_page():
    with pytest.raises(Unbakeable, match="cannot read"):
        read_page(with_unknown_block(PAGE))


def test_typed_text_refuses_the_page():
    with pytest.raises(Unbakeable, match="typed text"):
        read_page(with_typed_text(PAGE))


def test_ink_on_a_hidden_layer_refuses_the_page():
    with pytest.raises(Unbakeable, match="hidden layer"):
        read_page(with_hidden_layer(PAGE))


def test_the_only_page_is_read_whatever_its_layout_fields(tmp_path):
    assert read_rmdoc(rmdoc(tmp_path, [{"id": "p1"}], {"doc/p1.rm": PAGE})) == read_page(PAGE)


def test_strokes_on_a_page_the_content_does_not_name_refuse_the_document(tmp_path):
    with pytest.raises(Unbakeable, match="cannot find"):
        read_rmdoc(rmdoc(tmp_path, [{"id": "p1", "redir": {"value": 0}}], {"doc/other.rm": PAGE}))


def test_a_document_in_the_older_content_format_is_read(tmp_path):
    content = {"formatVersion": 1, "pages": ["p1"], "redirectionPageMap": [0]}

    assert read_rmdoc(rmdoc(tmp_path, [], {"doc/p1.rm": PAGE}, content)) == read_page(PAGE)
