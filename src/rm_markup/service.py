import fcntl
import logging
import os
import queue
import subprocess
import sys
import threading
import time
from dataclasses import replace
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from . import config as settings, notify
from .config import Config
from .files import download_icloud_placeholders_on_read
from .pipeline import Pipeline
from .rmcloud import Cloud
from .store import Store

log = logging.getLogger(__name__)

STATE = settings.app_dir()
LOG = Path.home() / "Library/Logs/rm-markup.log"
RETRY_SECONDS = 60
PROMPT_NOTICE_SECONDS = 10


def screenshots_folder() -> Path:
    result = subprocess.run(
        ["defaults", "read", "com.apple.screencapture", "location"], capture_output=True, text=True
    )
    return Path(result.stdout.strip() or "~/Desktop").expanduser()


def configure_logging() -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    handlers = [RotatingFileHandler(LOG, maxBytes=1_000_000, backupCount=3)]
    if sys.stderr.isatty():
        handlers.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers)


class _Arrivals(FileSystemEventHandler):
    def __init__(self, arrivals: queue.Queue):
        self.arrivals = arrivals

    def on_created(self, event):
        self.arrivals.put(Path(event.src_path))

    def on_moved(self, event):
        self.arrivals.put(Path(event.dest_path))


def run(prefix: str | None = None, folder: Path | None = None) -> None:
    download_icloud_placeholders_on_read()
    config = _wait_for_config({"prefix": prefix, "folder": folder})
    folder = (config.folder or screenshots_folder()).resolve()
    _wait_for_access(folder)
    lock = _single_instance()
    store = Store(STATE / "state.sqlite")
    store.install(datetime.now().astimezone())
    _check_tablet_folder(store, config.tablet_folder)
    pipeline = Pipeline(folder, store, STATE / "staging", config, Cloud(config))
    arrivals = queue.Queue()
    observer = Observer()
    observer.schedule(_Arrivals(arrivals), str(folder))
    observer.start()
    log.info("watching %s for screenshots named %s", folder, config.prefix)
    for path in folder.iterdir():
        arrivals.put(path)
    while True:
        now = datetime.now().astimezone()
        try:
            while not arrivals.empty():
                pipeline.offer(arrivals.get())
            pipeline.tick(now)
        except Exception:
            log.exception("tick failed")
        time.sleep(1)


def _wait_for_config(overrides: dict) -> Config:
    """A launchd job that exits on a bad file would only be relaunched with the same file."""
    announced = False
    while True:
        try:
            config = replace(settings.load(), **{key: value for key, value in overrides.items() if value is not None})
            if config.prefix is None:
                raise settings.Invalid("no prefix is set: run rm-markup install --prefix <name>")
            return config
        except settings.Invalid as error:
            log.error("%s", error)
            if not announced:
                notify.send(f"Settings need fixing: {error}")
                announced = True
        time.sleep(RETRY_SECONDS)


def _check_tablet_folder(store: Store, folder: str) -> None:
    previous = store.meta("tablet_folder") or Config().tablet_folder
    if previous != folder and any(not item.gone for item in store.items()):
        log.warning("the tablet folder is now %s; documents tracked in %s drop out of tracking", folder, previous)
        notify.send(f"Documents in the tablet's {previous} folder are no longer tracked")
    store.set_meta("tablet_folder", folder)


def _single_instance():
    """A second copy waits instead of exiting, so launchd's restart throttle never kicks in."""
    STATE.mkdir(parents=True, exist_ok=True)
    lock = open(STATE / "lock", "w")
    waiting = False
    while True:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return lock
        except BlockingIOError:
            if not waiting:
                log.info("another rm-markup is running; waiting for it to stop")
                waiting = True
            time.sleep(RETRY_SECONDS)


def _wait_for_access(folder: Path) -> None:
    """macOS asks before a background process may read iCloud Drive: the first read blocks on that
    dialog, and a denial makes every read fail."""
    announced = False
    while True:
        try:
            _list_waiting_for_dialog(folder)
            return
        except PermissionError:
            log.error(
                "macOS denies access to %s: allow rm-markup in System Settings → Privacy & Security → "
                "Files and Folders (or Full Disk Access)",
                folder,
            )
            notice = "macOS blocks access to the screenshots folder; allow it in Privacy & Security"
        except OSError as error:
            log.error("cannot read the screenshots folder: %s", error)
            notice = f"Cannot read the screenshots folder {folder}"
        if not announced:
            notify.send(notice)
            announced = True
        time.sleep(RETRY_SECONDS)


def _list_waiting_for_dialog(folder: Path) -> None:
    outcome: list = []
    reader = threading.Thread(target=lambda: outcome.append(_try(os.listdir, folder)), daemon=True)
    reader.start()
    reader.join(PROMPT_NOTICE_SECONDS)
    if reader.is_alive():
        log.warning("waiting for macOS to allow access to %s: answer the dialog on screen", folder)
        notify.send("Allow rm-markup to read the screenshots folder in the macOS dialog")
        reader.join()
    if isinstance(outcome[0], Exception):
        raise outcome[0]


def _try(function, *args):
    try:
        return function(*args)
    except Exception as error:
        return error
