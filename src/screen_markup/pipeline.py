import hashlib
import logging
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image

from . import rmcloud
from .compose import compose, save
from .files import is_screenshot, replace_keeping_metadata
from .page import write_pdf
from .store import Item, Store
from .strokes import read_rmdoc
from .tracking import is_active, is_done, needs_check, observe

log = logging.getLogger(__name__)

POLL = timedelta(seconds=60)
POLL_WHILE_ACTIVE = timedelta(seconds=10)
LONGEST_RETRY = timedelta(minutes=30)


class Pipeline:
    def __init__(self, folder: Path, store: Store, staging: Path, cloud=rmcloud):
        self.folder = folder
        self.store = store
        self.staging = staging
        self.cloud = cloud
        self._sizes: dict[Path, int] = {}
        self._next_poll = datetime.min.replace(tzinfo=timezone.utc)

    def offer(self, path: Path) -> None:
        if path in self._sizes or self.store.get(str(path)) or not is_screenshot(path, self.folder):
            return
        if datetime.fromtimestamp(path.stat().st_birthtime).astimezone() < self.store.installed_at:
            return
        self._sizes[path] = -1

    def scan(self) -> None:
        for path in self.folder.iterdir():
            self.offer(path)

    def tick(self, now: datetime) -> None:
        self._settle()
        items = [item for item in self.store.items() if not item.gone]
        for item in items:
            if item.baseline is None and _due(item, now):
                self._attempt(item, now, self._upload)
        if any(item.baseline for item in items) and now >= self._next_poll:
            self._poll(now)

    def _settle(self) -> None:
        """macOS renames a finished screenshot into place, but iCloud may still be filling it in."""
        for path, size in list(self._sizes.items()):
            current = path.stat().st_size if path.exists() else 0
            if current and current == size:
                del self._sizes[path]
                self._arrive(path)
            elif current:
                self._sizes[path] = current
            else:
                del self._sizes[path]

    def _arrive(self, path: Path) -> None:
        digest = _digest(path)
        renamed = next((item for item in self.store.by_digest(digest) if not Path(item.path).exists()), None)
        if renamed:
            log.info("%s was renamed to %s", Path(renamed.path).name, path.name)
            previous, renamed.path, renamed.gone = renamed.path, str(path), False
            self.store.save(renamed, previous_path=previous)
        else:
            self.store.save(Item(str(path), digest))
            log.info("new screenshot %s", path.name)

    def _poll(self, now: datetime) -> None:
        try:
            listed = self.cloud.listing()
        except rmcloud.RmapiError as error:
            log.warning("listing failed, retrying next poll: %s", error)
            self._next_poll = now + POLL
            return
        items = [item for item in self.store.items() if item.baseline and not item.gone]
        for item in items:
            if _due(item, now):
                self._attempt(item, now, lambda item, now: self._poll_one(item, listed, now))
        active = any(is_active(item, now) for item in items if _due(item, now))
        self._next_poll = now + (POLL_WHILE_ACTIVE if active else POLL)

    def _poll_one(self, item: Item, listed: dict[str, datetime], now: datetime) -> None:
        if item.name not in listed:
            log.info("%s is gone from the tablet; no longer tracked", item.name)
            item.gone = True
        elif item.staged:
            self._swap(item)
        elif needs_check(item, listed[item.name], now):
            observe(item, self.cloud.modified(item.name), now)
            if is_done(item, now):
                self._bake(item, now)

    def _attempt(self, item: Item, now: datetime, step) -> None:
        try:
            step(item, now)
        except Exception as error:
            if not Path(item.path).exists():
                log.info("%s is gone from the folder; no longer tracked", Path(item.path).name)
                item.gone = True
            else:
                item.failures += 1
                item.retry_at = now + min(LONGEST_RETRY, timedelta(minutes=2 ** (item.failures - 1)))
                log.warning("%s failed (%s), retrying at %s", Path(item.path).name, error, item.retry_at)
        else:
            item.failures, item.retry_at = 0, None
        self.store.save(item)

    def _upload(self, item: Item, now: datetime) -> None:
        if item.name is None:
            item.name = _unique(Path(item.path).stem, {other.name for other in self.store.items()})
        if not (item.sent_at and self._landed(item)):
            item.sent_at = now
            self.store.save(item)
            with tempfile.TemporaryDirectory() as work:
                pdf = Path(work) / f"{item.name}.pdf"
                write_pdf(Image.open(item.path), pdf)
                self.cloud.put(pdf)
        item.baseline = item.seen = self.cloud.modified(item.name)
        item.seen_at = now
        log.info("sent %s to the tablet", item.name)

    def _landed(self, item: Item) -> bool:
        """A put that timed out or failed may still have reached the cloud."""
        listed = self.cloud.listing().get(item.name)
        return listed is not None and listed >= item.sent_at.replace(second=0, microsecond=0)

    def _bake(self, item: Item, now: datetime) -> None:
        with tempfile.TemporaryDirectory() as work:
            rmdoc = self.cloud.get(item.name, Path(work))
            strokes = read_rmdoc(rmdoc)
            if not strokes:
                item.baseline = item.seen
                return
            if self.cloud.modified(item.name) != item.seen:
                return
            path = Path(item.path)
            original = Image.open(path)
            marked = compose(original, strokes)
            self.staging.mkdir(parents=True, exist_ok=True)
            staged = self.staging / path.name
            save(marked, staged, like=original)
            pdf = Path(work) / f"{item.name}.pdf"
            write_pdf(marked, pdf)
            self.cloud.replace(rmdoc, pdf)
        item.staged = str(staged)
        self.store.save(item)
        item.baseline = item.seen = self.cloud.modified(item.name)
        item.seen_at = now
        self._swap(item)

    def _swap(self, item: Item) -> None:
        """The tablet copy is already baked, so a retry swaps in the staged file and never composes again."""
        path, staged = Path(item.path), Path(item.staged)
        if staged.exists():
            replace_keeping_metadata(staged, path)
            log.info("marked up %s", path.name)
        else:
            log.info("%s was already swapped in", path.name)
        item.staged = None
        item.digest = _digest(path)


def _due(item: Item, now: datetime) -> bool:
    return item.retry_at is None or now >= item.retry_at


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _unique(stem: str, taken: set) -> str:
    name, number = stem, 2
    while name in taken:
        name, number = f"{stem} ({number})", number + 1
    return name
