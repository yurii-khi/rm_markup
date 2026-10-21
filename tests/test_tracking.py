from datetime import datetime, timedelta, timezone

from screen_markup.store import Item
from screen_markup.tracking import HOLD, RECENT, is_active, is_done, needs_check, observe

T0 = datetime(2026, 10, 21, 10, 0, 5, tzinfo=timezone.utc)


def uploaded() -> Item:
    return Item("a.png", "a", baseline=T0, seen=T0, seen_at=T0)


def test_a_change_is_done_once_it_has_held_still():
    item = uploaded()
    observe(item, T0 + timedelta(minutes=3), T0 + timedelta(minutes=4))

    assert not is_done(item, T0 + timedelta(minutes=4) + HOLD - timedelta(seconds=1))
    assert is_done(item, T0 + timedelta(minutes=4) + HOLD)


def test_a_further_change_restarts_the_hold():
    item = uploaded()
    observe(item, T0 + timedelta(minutes=3), T0 + timedelta(minutes=4))
    observe(item, T0 + timedelta(minutes=5), T0 + timedelta(minutes=5, seconds=30))

    assert not is_done(item, T0 + timedelta(minutes=5, seconds=30) + HOLD - timedelta(seconds=1))


def test_an_unchanged_document_is_never_done():
    assert not is_done(uploaded(), T0 + timedelta(days=3))


def test_idle_documents_are_checked_only_when_their_listed_minute_moves():
    item = uploaded()
    later = T0 + timedelta(hours=1)
    minute = T0.replace(second=0)

    assert not needs_check(item, minute, later)
    assert needs_check(item, minute + timedelta(minutes=7), later)


def test_a_recent_change_is_checked_even_within_its_minute():
    assert needs_check(uploaded(), T0.replace(second=0), T0 + timedelta(seconds=40))


def test_a_document_is_watched_closely_for_a_while_after_it_arrives():
    item = uploaded()

    assert is_active(item, T0 + RECENT - timedelta(seconds=1))
    assert not is_active(item, T0 + RECENT)
