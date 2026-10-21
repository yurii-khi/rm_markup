import fcntl
import logging
import queue
import subprocess
import time
from datetime import datetime
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from .pipeline import Pipeline
from .store import Store

log = logging.getLogger(__name__)

STATE = Path.home() / "Library/Application Support/screen_markup"


def screenshots_folder() -> Path:
    result = subprocess.run(
        ["defaults", "read", "com.apple.screencapture", "location"], capture_output=True, text=True
    )
    return Path(result.stdout.strip() or "~/Desktop").expanduser()


class _Arrivals(FileSystemEventHandler):
    def __init__(self, arrivals: queue.Queue):
        self.arrivals = arrivals

    def on_created(self, event):
        self.arrivals.put(Path(event.src_path))

    def on_moved(self, event):
        self.arrivals.put(Path(event.dest_path))


def run(folder: Path) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    lock = open(STATE / "lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("screen-markup is already running")

    store = Store(STATE / "state.sqlite")
    store.install(datetime.now().astimezone())
    pipeline = Pipeline(folder, store, STATE / "staging")
    arrivals = queue.Queue()
    observer = Observer()
    observer.schedule(_Arrivals(arrivals), str(folder))
    observer.start()
    log.info("watching %s", folder)
    pipeline.scan()
    while True:
        now = datetime.now().astimezone()
        try:
            while not arrivals.empty():
                pipeline.offer(arrivals.get())
            pipeline.tick(now)
        except Exception:
            log.exception("tick failed")
        time.sleep(1)
