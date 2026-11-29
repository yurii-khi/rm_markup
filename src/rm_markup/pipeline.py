import hashlib
import logging
import re
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image

from . import notify, rmcloud
from .compose import compose, save
from .config import Config
from .files import has_prefix, is_icloud_placeholder, is_screenshot, replace_keeping_metadata
from .page import write_pdf
from .store import Item, Store
from .strokes import Unbakeable, read_rmdoc
from .tracking import is_active, is_done, needs_check, observe

log = logging.getLogger(__name__)

POLL = timedelta(seconds=60)
POLL_WHILE_ACTIVE = timedelta(seconds=10)
LONGEST_RETRY_MINUTES = 30
STUCK_AFTER = 5
SIGN_IN_REMINDER = timedelta(hours=6)
SIGN_IN_FAILURE = re.compile(r"token|auth|unauthori[sz]ed|regist", re.IGNORECASE)


class Pipeline:
    def __init__(self, folder: Path, store: Store, staging: Path, config: Config, cloud, alert=notify.send):
        self.folder = folder
        self.config = config
        self.store = store
        self.staging = staging
        self.cloud = cloud
        self.alert = alert
        self._sizes: dict[Path, int] = {}
        self._unlisted: set[str] = set()
        self._alerted: dict[str, datetime] = {}
        self._next_poll = datetime.min.replace(tzinfo=timezone.utc)

    def offer(self, path: Path) -> None:
        if path in self._sizes or self.store.get(str(path)) or not is_screenshot(path, self.folder):
            return
        if datetime.fromtimestamp(path.stat().st_birthtime).astimezone() < self.store.installed_at:
            return
        self._sizes[path] = -1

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
                try:
                    self._arrive(path)
                except OSError as error:
                    log.warning("cannot read %s yet, retrying: %s", path.name, error)
                    continue
                del self._sizes[path]
            elif current:
                self._sizes[path] = current
            else:
                del self._sizes[path]

    def _arrive(self, path: Path) -> None:
        missing = [item for item in self.store.items() if not item.gone and not Path(item.path).exists()]
        if not has_prefix(path, self.config.prefix) and (not missing or is_icloud_placeholder(path)):
            return
        digest = _digest(path)
        renamed = next((item for item in missing if item.digest == digest), None)
        if renamed:
            log.info("%s was renamed to %s", Path(renamed.path).name, path.name)
            previous, renamed.path = renamed.path, str(path)
            self.store.save(renamed, previous_path=previous)
        elif has_prefix(path, self.config.prefix):
            self.store.save(Item(str(path), digest))
            log.info("new screenshot %s", path.name)

    def _poll(self, now: datetime) -> None:
        try:
            listed = self.cloud.listing()
        except rmcloud.RmapiError as error:
            log.warning("listing failed, retrying next poll: %s", error)
            self._cloud_failed(error, now)
            self._next_poll = now + POLL
            return
        items = [item for item in self.store.items() if item.baseline and not item.gone]
        for item in items:
            if _due(item, now):
                self._attempt(item, now, lambda item, now: self._poll_one(item, listed, now))
        active = any(is_active(item, now) for item in items if _due(item, now))
        self._next_poll = now + (POLL_WHILE_ACTIVE if active else POLL)

    def _poll_one(self, item: Item, listed: dict[str, datetime], now: datetime) -> None:
        if item.staged:
            self._resume(item, listed, now)
        elif item.name not in listed:
            if item.path in self._unlisted:
                log.info("%s is gone from the tablet; no longer tracked", item.name)
                item.gone = True
            self._unlisted.add(item.path)
        else:
            self._unlisted.discard(item.path)
            if needs_check(item, listed[item.name], now):
                observe(item, self.cloud.modified(item.name), now)
                if is_done(item, now):
                    self._bake(item, now)

    def _attempt(self, item: Item, now: datetime, step) -> None:
        try:
            step(item, now)
        except Exception as error:
            item.failures += 1
            item.retry_at = now + timedelta(minutes=min(2 ** (item.failures - 1), LONGEST_RETRY_MINUTES))
            log.warning("%s failed (%s), retrying at %s", Path(item.path).name, error, item.retry_at)
            if isinstance(error, Unbakeable):
                self._alert_once(f"unbakeable:{item.path}", now, f"{item.name} {error}")
            elif isinstance(error, rmcloud.RmapiError):
                self._cloud_failed(error, now)
            if item.failures >= STUCK_AFTER and not isinstance(error, Unbakeable):
                self._alert_once(f"stuck:{item.path}", now, f"{Path(item.path).name} keeps failing: {error}")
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
        path = Path(item.path)
        original = Image.open(path)
        with tempfile.TemporaryDirectory() as work:
            rmdoc = self.cloud.get(item.name, Path(work))
            strokes = read_rmdoc(rmdoc)
            if not strokes:
                item.baseline = item.seen
                return
            if self.cloud.modified(item.name) != item.seen:
                return
            marked = compose(original, strokes)
            self.staging.mkdir(parents=True, exist_ok=True)
            staged = self.staging / path.name
            save(marked, staged, like=original, quality=self.config.jpeg_quality)
            write_pdf(marked, _staged_pdf(staged))
            item.staged = str(staged)
            self.store.save(item)
            self.cloud.replace(rmdoc, _staged_pdf(staged))
        item.baseline = item.seen = self.cloud.modified(item.name)
        item.seen_at = now
        self._swap(item, now)

    def _resume(self, item: Item, listed: dict[str, datetime], now: datetime) -> None:
        """A bake cut short after staging: the tablet copy tells whether its replace landed."""
        staged = Path(item.staged)
        if item.name in listed and staged.exists():
            with tempfile.TemporaryDirectory() as work:
                pdf, drawn_since = _tablet_copy(self.cloud.get(item.name, Path(work)))
            if pdf != _staged_pdf(staged).read_bytes():
                log.info("%s still holds its strokes; baking it again", item.name)
                item.staged = None
                self._bake(item, now)
                return
            item.seen, item.seen_at = self.cloud.modified(item.name), now
            if not drawn_since:
                item.baseline = item.seen
        self._swap(item, now)

    def _swap(self, item: Item, now: datetime) -> None:
        path, staged = Path(item.path), Path(item.staged)
        if staged.exists():
            replace_keeping_metadata(staged, path)
        elif _digest(path) == item.digest:
            item.staged = None
            log.warning("the marked-up %s was lost before it was swapped in", staged.name)
            self._alert_once(f"lost:{item.path}", now, f"{staged.name}: the markup is only on the tablet now")
            return
        _staged_pdf(staged).unlink(missing_ok=True)
        item.staged, item.digest = None, _digest(path)
        log.info("marked up %s", path.name)
        if self.config.notify_when_marked_up:
            self.alert(f"{path.name} is marked up", open_path=path)

    def _cloud_failed(self, error: Exception, now: datetime) -> None:
        if SIGN_IN_FAILURE.search(str(error)):
            self._alert_once("sign-in", now, "reMarkable sign-in failed; pair rmapi again", every=SIGN_IN_REMINDER)

    def _alert_once(self, key: str, now: datetime, message: str, every: timedelta | None = None) -> None:
        last = self._alerted.get(key)
        if last is None or (every and now - last >= every):
            self._alerted[key] = now
            self.alert(message)


def _due(item: Item, now: datetime) -> bool:
    return item.retry_at is None or now >= item.retry_at


def _staged_pdf(staged: Path) -> Path:
    return staged.with_name(f"{staged.name}.pdf")


def _tablet_copy(rmdoc: Path) -> tuple[bytes, bool]:
    with zipfile.ZipFile(rmdoc) as archive:
        names = archive.namelist()
        pdf = archive.read(next(name for name in names if name.endswith(".pdf")))
        return pdf, any(name.endswith(".rm") for name in names)


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _unique(stem: str, taken: set) -> str:
    name, number = stem, 2
    while name in taken:
        name, number = f"{stem} ({number})", number + 1
    return name
