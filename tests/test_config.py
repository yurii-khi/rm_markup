import json
import logging
from pathlib import Path

import pytest

from rm_markup import config
from rm_markup.config import Config, Invalid, Pen


@pytest.fixture
def path(tmp_path, monkeypatch):
    path = tmp_path / "settings/config.json"
    monkeypatch.setattr(config, "PATH", path)
    path.parent.mkdir()
    return path


def test_a_missing_file_gives_the_defaults(path):
    assert config.load() == Config()
    assert Config().jpeg_quality == 95 and Config().folder is None and Config().prefix is None


def test_every_key_is_read_and_absent_ones_keep_their_defaults(path):
    path.write_text(
        json.dumps(
            {
                "prefix": "mac1",
                "folder": "~/Shots",
                "rmapi": "/opt/rmapi",
                "pen": {"color": "Blue"},
                "label": "com.example.rm-markup",
                "tablet_folder": "marked",
                "jpeg_quality": 80,
                "notify_when_marked_up": False,
                "start_at_login": False,
            }
        )
    )

    assert config.load() == Config(
        prefix="mac1",
        folder=Path.home() / "Shots",
        rmapi=Path("/opt/rmapi"),
        pen=Pen(color="Blue"),
        label="com.example.rm-markup",
        tablet_folder="marked",
        jpeg_quality=80,
        notify_when_marked_up=False,
        start_at_login=False,
    )


@pytest.mark.parametrize(
    "text, message",
    [
        ("{", "Expecting"),
        ("[]", "expected a JSON object"),
        ('{"prefix": ""}', "prefix must be a non-empty string"),
        ('{"folder": "~nosuchuser42/Shots"}', "folder must be a path whose ~ names a user of this Mac"),
        ('{"tablet_folder": "a/b"}', "tablet_folder must be a folder name without '/'"),
        ('{"tablet_folder": ".."}', "tablet_folder must be a folder name"),
        ('{"tablet_folder": " shots"}', "tablet_folder must be a folder name"),
        ('{"jpeg_quality": true}', "jpeg_quality must be a whole number from 1 to 100"),
        ('{"jpeg_quality": 101}', "jpeg_quality must be a whole number from 1 to 100"),
        ('{"start_at_login": "yes"}', "start_at_login must be true or false"),
        ('{"pen": "red"}', "pen must be an object with tool, color and size"),
        ('{"pen": {"size": 3}}', "pen must be an object whose size is a non-empty string"),
    ],
)
def test_an_invalid_file_names_the_problem(path, text, message):
    path.write_text(text)

    with pytest.raises(Invalid, match=message) as error:
        config.load()
    assert str(path) in str(error.value)


def test_unknown_keys_are_ignored_with_a_warning(path, caplog):
    path.write_text('{"prefix": "mac1", "theme": "dark", "pen": {"color": "Blue", "nib": "fine"}}')

    with caplog.at_level(logging.WARNING):
        loaded = config.load()

    assert loaded == Config(prefix="mac1", pen=Pen(color="Blue"))
    assert "'theme'" in caplog.text and "'nib'" in caplog.text


def test_update_writes_only_the_given_keys_and_keeps_the_rest(path):
    path.write_text('{"label": "com.example.rm-markup", "theme": "dark"}')

    updated = config.update({"prefix": "mac1"})

    assert json.loads(path.read_text()) == {"label": "com.example.rm-markup", "theme": "dark", "prefix": "mac1"}
    assert updated == Config(prefix="mac1", label="com.example.rm-markup")


def test_update_creates_a_missing_file(tmp_path, monkeypatch):
    path = tmp_path / "settings/config.json"
    monkeypatch.setattr(config, "PATH", path)

    config.update({"prefix": "mac1"})

    assert json.loads(path.read_text()) == {"prefix": "mac1"}


@pytest.mark.parametrize("before, updates", [("{", {"prefix": "mac1"}), ('{"prefix": "mac1"}', {"jpeg_quality": 0})])
def test_update_never_writes_an_invalid_file(path, before, updates):
    path.write_text(before)

    with pytest.raises(Invalid):
        config.update(updates)
    assert path.read_text() == before
