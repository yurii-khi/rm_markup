from datetime import datetime, timedelta

from .store import Item

HOLD = timedelta(seconds=10)
HOT = timedelta(minutes=2)
RECENT = timedelta(minutes=20)


def observe(item: Item, modified: datetime, now: datetime) -> None:
    if modified != item.seen:
        item.seen, item.seen_at = modified, now


def is_done(item: Item, now: datetime) -> bool:
    """The tablet syncs a document only when it is closed; the hold absorbs the burst around a close."""
    return item.seen != item.baseline and now - item.seen_at >= HOLD


def is_active(item: Item, now: datetime) -> bool:
    """Markup usually follows soon after a screenshot arrives or a round is baked."""
    return item.seen != item.baseline or now - item.seen_at < RECENT


def needs_check(item: Item, listed: datetime, now: datetime) -> bool:
    """The listing has minute resolution: a change within the minute of the last one shows only in a stat."""
    return (
        item.seen != item.baseline
        or listed != item.seen.replace(second=0, microsecond=0)
        or now - item.seen < HOT
    )
