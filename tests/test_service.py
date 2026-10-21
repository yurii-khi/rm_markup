import pytest

from screen_markup import service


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
    (folder / "vanishing.png").write_bytes(b"png")
    monkeypatch.setattr(service, "STATE", tmp_path / "state")
    monkeypatch.setattr(service, "Observer", NoObserver)
    monkeypatch.setattr(service, "_wait_for_access", lambda folder: None, raising=False)
    monkeypatch.setattr(service.Pipeline, "offer", vanished)
    monkeypatch.setattr(service.time, "sleep", stop)

    with pytest.raises(Stopped):
        service.run(folder)
