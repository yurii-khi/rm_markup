import os
import stat
import subprocess

import pytest

from screen_markup.files import _added_time, _set_added_time, _Timespec, is_screenshot, replace_keeping_metadata


@pytest.mark.parametrize(
    "name, expected",
    [
        ("2026-10-21_15.17.22.png", True),
        ("16. 10. 2026. at 20:12.PNG", True),
        ("photo.jpeg", True),
        ("capture.mov", False),
        (".2026-10-21_15.17.22.png", False),
        (".2026-10-21_15.17.22.png.icloud", False),
        ("notes.txt", False),
    ],
)
def test_only_visible_top_level_images_count(tmp_path, name, expected):
    (tmp_path / name).write_bytes(b"x")

    assert is_screenshot(tmp_path / name, tmp_path) is expected


def test_folders_and_their_contents_are_skipped(tmp_path):
    (tmp_path / "album.png").mkdir()
    (tmp_path / "album.png" / "inner.png").write_bytes(b"x")

    assert not is_screenshot(tmp_path / "album.png", tmp_path)
    assert not is_screenshot(tmp_path / "album.png" / "inner.png", tmp_path)


def test_a_replaced_file_keeps_its_permissions_tags_and_dates(tmp_path):
    path, new = tmp_path / "shot.png", tmp_path / "staging" / "shot.png"
    path.write_bytes(b"old")
    path.chmod(0o600)
    subprocess.run(["xattr", "-w", "com.apple.metadata:kMDItemIsScreenCapture", "1", path], check=True)
    os.utime(path, (1_700_000_000, 1_700_000_000))
    _set_added_time(path, _Timespec(1_700_000_100, 0))
    new.parent.mkdir()
    new.write_bytes(b"new")

    replace_keeping_metadata(new, path)

    after = path.stat()
    assert path.read_bytes() == b"new"
    assert not new.exists()
    assert stat.S_IMODE(after.st_mode) == 0o600
    assert after.st_birthtime == after.st_mtime == 1_700_000_000
    assert _added_time(path).sec == 1_700_000_100
    tags = subprocess.run(["xattr", "-p", "com.apple.metadata:kMDItemIsScreenCapture", path], capture_output=True, text=True)
    assert tags.stdout.strip() == "1"


@pytest.mark.parametrize("staged", ["missing", "empty"])
def test_a_missing_or_empty_file_never_replaces_a_screenshot(tmp_path, staged):
    path, new = tmp_path / "shot.png", tmp_path / "new.png"
    path.write_bytes(b"screenshot")
    if staged == "empty":
        new.write_bytes(b"")

    with pytest.raises((FileNotFoundError, ValueError)):
        replace_keeping_metadata(new, path)

    assert path.read_bytes() == b"screenshot"
