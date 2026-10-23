import json
import os
import zipfile
from datetime import datetime
from pathlib import Path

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


def test_rmapi_asking_for_a_pairing_code_fails_at_once_instead_of_waiting(tmp_path, monkeypatch):
    asks = tmp_path / "rmapi"
    asks.write_text("#!/bin/sh\nread -r code && exit 0\nexit 1\n")
    asks.chmod(0o755)
    monkeypatch.setattr(rmcloud, "RMAPI", str(asks))
    monkeypatch.setattr(rmcloud, "TIMEOUT_SECONDS", 3)
    keyboard, typing = os.pipe()
    terminal = os.dup(0)
    os.dup2(keyboard, 0)
    try:
        with pytest.raises(rmcloud.RmapiError, match="ls failed"):
            rmcloud.listing()
    finally:
        os.dup2(terminal, 0)
        for fd in (keyboard, typing, terminal):
            os.close(fd)


def test_a_new_document_opens_with_the_red_fine_liner(tmp_path, monkeypatch):
    pdf = tmp_path / "shot.pdf"
    pdf.write_bytes(b"page")
    uploads = {}

    def run(*args, cwd=None):
        with zipfile.ZipFile(args[1]) as archive:
            uploads.update({Path(name).suffix: archive.read(name) for name in archive.namelist()})
        uploads["args"] = args

    monkeypatch.setattr(rmcloud, "_run", run)
    rmcloud.put(pdf)

    assert uploads["args"] == ("put", str(tmp_path / "shot.rmdoc"), "/screenshots")
    assert uploads[".pdf"] == b"page"
    pen = json.loads(uploads[".content"])["extraMetadata"]
    assert (pen["LastTool"], pen["LastFinelinerv2Color"], pen["LastFinelinerv2Size"]) == ("Finelinerv2", "Red", "3")
