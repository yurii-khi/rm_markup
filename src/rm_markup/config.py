import json
import logging
import os
import sys
from dataclasses import dataclass, fields
from pathlib import Path

log = logging.getLogger(__name__)


def app_dir() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/rm_markup"
    raise NotImplementedError(f"rm_markup does not support {sys.platform} yet")


PATH = app_dir() / "config.json"


class Invalid(ValueError):
    pass


@dataclass(frozen=True)
class Pen:
    tool: str = "Finelinerv2"
    color: str = "Red"
    size: str = "3"


@dataclass(frozen=True)
class Config:
    prefix: str | None = None
    folder: Path | None = None
    rmapi: Path = Path.home() / ".local/bin/rmapi"
    pen: Pen = Pen()
    label: str = "local.rm-markup"
    tablet_folder: str = "screenshots"
    jpeg_quality: int = 95
    notify_when_marked_up: bool = True
    start_at_login: bool = True


def load() -> Config:
    try:
        return _parse(_read())
    except FileNotFoundError:
        return Config()


def update(updates: dict) -> Config:
    try:
        raw = _read()
    except FileNotFoundError:
        raw = {}
    raw.update(updates)
    config = _parse(raw)
    PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = PATH.with_name(f".{PATH.name}.tmp")
    temporary.write_text(json.dumps(raw, indent=2) + "\n")
    os.replace(temporary, PATH)
    return config


def _read() -> dict:
    try:
        raw = json.loads(PATH.read_text())
    except FileNotFoundError:
        raise
    except (OSError, ValueError) as error:
        raise Invalid(f"{PATH}: {error}") from error
    if not isinstance(raw, dict):
        raise Invalid(f"{PATH}: expected a JSON object")
    return raw


def _parse(raw: dict) -> Config:
    values = {}
    for key, value in _known(raw, Config).items():
        try:
            values[key] = PARSERS[key](value)
        except Invalid as error:
            raise Invalid(f"{PATH}: {key} must be {error}") from None
    return Config(**values)


def _known(raw: dict, kind: type) -> dict:
    names = {field.name for field in fields(kind)}
    for key in raw.keys() - names:
        log.warning("ignoring the unknown setting %r", key)
    return {key: value for key, value in raw.items() if key in names}


def _text(value) -> str:
    if not isinstance(value, str) or not value.strip():
        raise Invalid("a non-empty string")
    return value


def _path(value) -> Path:
    try:
        return Path(_text(value)).expanduser()
    except RuntimeError:
        raise Invalid("a path whose ~ names a user of this Mac") from None


def _folder_name(value) -> str:
    if "/" in _text(value) or value in {".", ".."} or value != value.strip():
        raise Invalid("a folder name without '/' or surrounding spaces, other than . and ..")
    return value


def _quality(value) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 100:
        raise Invalid("a whole number from 1 to 100")
    return value


def _switch(value) -> bool:
    if not isinstance(value, bool):
        raise Invalid("true or false")
    return value


def _pen(value) -> Pen:
    if not isinstance(value, dict):
        raise Invalid("an object with tool, color and size")
    pen = {}
    for key, text in _known(value, Pen).items():
        try:
            pen[key] = _text(text)
        except Invalid:
            raise Invalid(f"an object whose {key} is a non-empty string") from None
    return Pen(**pen)


PARSERS = {
    "prefix": _text,
    "folder": _path,
    "rmapi": _path,
    "pen": _pen,
    "label": _text,
    "tablet_folder": _folder_name,
    "jpeg_quality": _quality,
    "notify_when_marked_up": _switch,
    "start_at_login": _switch,
}
