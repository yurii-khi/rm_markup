import ctypes

import pytest

from screen_markup import service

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
    monkeypatch.setattr(service, "Observer", NoObserver)
    monkeypatch.setattr(service, "_wait_for_access", lambda folder: None)
    monkeypatch.setattr(service.Pipeline, "offer", vanished)
    monkeypatch.setattr(service.time, "sleep", stop)

    with pytest.raises(Stopped):
        service.run(folder, "mac1")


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
    monkeypatch.setattr(service, "_wait_for_access", stop)
    try:
        with pytest.raises(Stopped):
            service.run(tmp_path, "mac1")
        assert system.getiopolicy_np(*policy) == IOPOL_MATERIALIZE_DATALESS_FILES_ON
    finally:
        system.setiopolicy_np(*policy, previous)
