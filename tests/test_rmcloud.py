import zipfile
from datetime import datetime

import pytest

from screen_markup import rmcloud


def test_replace_uploads_the_baked_page_without_its_strokes(tmp_path, monkeypatch):
    rmdoc = tmp_path / "shot.rmdoc"
    with zipfile.ZipFile(rmdoc, "w") as archive:
        archive.writestr("id.content", "{}")
        archive.writestr("id.pdf", b"drawn on")
        archive.writestr("id/page.rm", b"strokes")
    baked = tmp_path / "baked.pdf"
    baked.write_bytes(b"baked")
    uploads = {}

    def run(*args, cwd=None):
        uploaded = args[-2]
        with zipfile.ZipFile(uploaded) as archive:
            uploads[uploaded] = {name: archive.read(name) for name in archive.namelist()}
        uploads["args"] = args

    monkeypatch.setattr(rmcloud, "_run", run)
    rmcloud.replace(rmdoc, baked)

    assert uploads["args"][:2] == ("put", "--force")
    assert uploads["args"][-1] == "/screenshots"
    (contents,) = [value for key, value in uploads.items() if key != "args"]
    assert contents == {"id.content": b"{}", "id.pdf": b"baked"}
    assert uploads["args"][2].endswith("/shot.rmdoc")


def test_the_listing_reads_local_minutes_and_skips_folders():
    output = "Oct 21 2026  19:48  2026-10-21_19.48.02\nDec  7 2025  08:16  Done/\n"

    assert rmcloud.parse_listing(output) == {"2026-10-21_19.48.02": datetime(2026, 10, 21, 19, 48).astimezone()}
    assert rmcloud.parse_listing("") == {}


def test_an_unrecognised_listing_line_is_an_error_not_an_empty_folder():
    with pytest.raises(rmcloud.RmapiError):
        rmcloud.parse_listing("Oct 21 2026  19:48  shot\n2026-10-21 19:48 shot two\n")
