import ctypes
from pathlib import Path

import pytest

from rm_markup import service
from rm_markup.store import Item, Store

IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES = 3
IOPOL_SCOPE_PROCESS = 0
IOPOL_MATERIALIZE_DATALESS_FILES_OFF = 1
IOPOL_MATERIALIZE_DATALESS_FILES_ON = 2
system = ctypes.CDLL("/usr/lib/libSystem.dylib")


class Stopped(Exception):
    pass


def vanished(pipeline, path):
    raise FileNotFoundError(path)


def stop(seconds):
    raise Stopped


class NoObserver:
    def schedule(self, *args):
        pass

    def start(self):
        pass


def test_a_screenshot_vanishing_during_the_startup_scan_does_not_stop_the_service(tmp_path, monkeypatch):
    folder = tmp_path / "screenshots"
    folder.mkdir()
    (folder / "mac1 vanishing.png").write_bytes(b"png")
    monkeypatch.setattr(service, "STATE", tmp_path / "state")
    monkeypatch.setattr(service.settings, "PATH", tmp_path / "config.json")
    monkeypatch.setattr(service, "Observer", NoObserver)
    monkeypatch.setattr(service, "_wait_for_access", lambda folder: None)
    monkeypatch.setattr(service.Pipeline, "offer", vanished)
    monkeypatch.setattr(service.time, "sleep", stop)

    with pytest.raises(Stopped):
        service.run(prefix="mac1", folder=folder)


def test_a_missing_screenshot_folder_is_waited_for_and_announced(tmp_path, monkeypatch):
    notices = []
    monkeypatch.setattr(service.notify, "send", lambda message, open_path=None: notices.append(message))
    monkeypatch.setattr(service.time, "sleep", stop)

    with pytest.raises(Stopped):
        service._wait_for_access(tmp_path / "missing")

    assert notices == [f"Cannot read the screenshots folder {tmp_path / 'missing'}"]


def test_the_service_downloads_icloud_placeholders_it_reads(tmp_path, monkeypatch):
    policy = (IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES, IOPOL_SCOPE_PROCESS)
    previous = system.getiopolicy_np(*policy)
    system.setiopolicy_np(*policy, IOPOL_MATERIALIZE_DATALESS_FILES_OFF)
    monkeypatch.setattr(service.settings, "PATH", tmp_path / "config.json")
    monkeypatch.setattr(service, "_wait_for_access", stop)
    try:
        with pytest.raises(Stopped):
            service.run(prefix="mac1", folder=tmp_path)
        assert system.getiopolicy_np(*policy) == IOPOL_MATERIALIZE_DATALESS_FILES_ON
    finally:
        system.setiopolicy_np(*policy, previous)


def test_flags_override_the_settings_file_and_absent_flags_leave_it(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text('{"prefix": "file", "folder": "/shots"}')
    monkeypatch.setattr(service.settings, "PATH", path)

    loaded = service._wait_for_config({"prefix": "flag", "folder": None})

    assert (loaded.prefix, loaded.folder) == ("flag", Path("/shots"))


@pytest.mark.parametrize("broken", ["{", "{}"])
def test_an_invalid_settings_file_is_announced_once_and_read_again_until_fixed(tmp_path, monkeypatch, broken):
    path = tmp_path / "config.json"
    path.write_text(broken)
    monkeypatch.setattr(service.settings, "PATH", path)
    notices, waits = [], []
    monkeypatch.setattr(service.notify, "send", lambda message, open_path=None: notices.append(message))

    def wait(seconds):
        waits.append(seconds)
        if len(waits) == 3:
            path.write_text('{"prefix": "mac1"}')

    monkeypatch.setattr(service.time, "sleep", wait)

    assert service._wait_for_config({}).prefix == "mac1"
    assert len(waits) == 3 and len(notices) == 1


def test_a_new_tablet_folder_is_announced_when_documents_are_tracked(tmp_path, monkeypatch):
    notices = []
    monkeypatch.setattr(service.notify, "send", lambda message, open_path=None: notices.append(message))
    store = Store(tmp_path / "state.sqlite")
    store.save(Item(str(tmp_path / "shot.png"), "digest"))

    service._check_tablet_folder(store, "screenshots")
    service._check_tablet_folder(store, "screenshots")
    service._check_tablet_folder(store, "marked")

    assert notices == ["Documents in the tablet's screenshots folder are no longer tracked"]
    assert store.meta("tablet_folder") == "marked"


def test_a_tablet_folder_changed_before_the_first_run_that_records_it_is_announced(tmp_path, monkeypatch):
    notices = []
    monkeypatch.setattr(service.notify, "send", lambda message, open_path=None: notices.append(message))
    store = Store(tmp_path / "state.sqlite")
    store.save(Item(str(tmp_path / "shot.png"), "digest"))

    service._check_tablet_folder(store, "marked")

    assert notices == ["Documents in the tablet's screenshots folder are no longer tracked"]


def test_a_path_naming_an_unknown_home_is_announced_not_a_crash(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text('{"prefix": "mac1", "folder": "~nosuchuser42/Shots"}')
    monkeypatch.setattr(service.settings, "PATH", path)
    notices = []
    monkeypatch.setattr(service.notify, "send", lambda message, open_path=None: notices.append(message))
    monkeypatch.setattr(service.time, "sleep", lambda seconds: path.write_text('{"prefix": "mac1"}'))

    assert service._wait_for_config({}).folder is None
    assert len(notices) == 1 and "folder must be" in notices[0]
