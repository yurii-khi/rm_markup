import ctypes
import os
import re
from pathlib import Path

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}
COPYFILE_ACL_STAT_XATTR = 1 | 2 | 4
ATTR_CMN_ADDEDTIME = 0x10000000
SF_DATALESS = 0x40000000
IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES = 3
IOPOL_SCOPE_PROCESS = 0
IOPOL_MATERIALIZE_DATALESS_FILES_ON = 2
_system = ctypes.CDLL("/usr/lib/libSystem.dylib", use_errno=True)


class _AttrList(ctypes.Structure):
    _fields_ = [
        ("bitmapcount", ctypes.c_ushort),
        ("reserved", ctypes.c_uint16),
        ("commonattr", ctypes.c_uint32),
        ("volattr", ctypes.c_uint32),
        ("dirattr", ctypes.c_uint32),
        ("fileattr", ctypes.c_uint32),
        ("forkattr", ctypes.c_uint32),
    ]


class _Timespec(ctypes.Structure):
    _fields_ = [("sec", ctypes.c_long), ("nsec", ctypes.c_long)]


def is_screenshot(path: Path, folder: Path) -> bool:
    return (
        path.parent == folder
        and not path.name.startswith(".")
        and path.suffix.lower() in IMAGE_SUFFIXES
        and path.is_file()
    )


def is_icloud_placeholder(path: Path) -> bool:
    return bool(path.stat().st_flags & SF_DATALESS)


def has_prefix(path: Path, prefix: str) -> bool:
    return re.match(rf"{re.escape(prefix)}(?![A-Za-z0-9])", path.name) is not None


def replace_keeping_metadata(new: Path, path: Path) -> None:
    """Swaps in new content atomically without changing how Finder lists or sorts the file."""
    if new.stat().st_size == 0:
        raise ValueError(f"refusing to replace {path.name} with an empty file")
    before = path.stat()
    added = _added_time(path)
    _check(_system.copyfile(bytes(path), bytes(new), None, COPYFILE_ACL_STAT_XATTR), new)
    os.replace(new, path)
    os.utime(path, (before.st_birthtime, before.st_birthtime))  # an mtime before the birth time moves it back
    os.utime(path, (before.st_atime, before.st_mtime))
    _set_added_time(path, added)


def download_icloud_placeholders_on_read() -> None:
    """A launchd process otherwise gets EDEADLK reading a file iCloud holds only as a placeholder."""
    _check(
        _system.setiopolicy_np(
            IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES, IOPOL_SCOPE_PROCESS, IOPOL_MATERIALIZE_DATALESS_FILES_ON
        ),
        Path("."),
    )


def _added_time(path: Path) -> _Timespec:
    attributes = _AttrList(5, 0, ATTR_CMN_ADDEDTIME)
    buffer = ctypes.create_string_buffer(4 + ctypes.sizeof(_Timespec))
    _check(_system.getattrlist(bytes(path), ctypes.byref(attributes), buffer, len(buffer), 0), path)
    return _Timespec.from_buffer_copy(buffer.raw[4:])


def _set_added_time(path: Path, added: _Timespec) -> None:
    attributes = _AttrList(5, 0, ATTR_CMN_ADDEDTIME)
    _check(_system.setattrlist(bytes(path), ctypes.byref(attributes), ctypes.byref(added), ctypes.sizeof(added), 0), path)


def _check(result: int, path: Path) -> None:
    if result != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(path))
