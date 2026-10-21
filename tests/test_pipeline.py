import io
import json
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from PIL import Image, ImageChops

from screen_markup import files, pipeline as pipeline_module, rmcloud
from screen_markup.compose import compose
from screen_markup.pipeline import POLL_WHILE_ACTIVE, Pipeline
from screen_markup.store import Store
from screen_markup.strokes import read_page
from screen_markup.tracking import HOLD

STROKES = (Path(__file__).parent / "fixtures/portrait-targets.rm").read_bytes()
LONG_AGO = datetime(2000, 1, 1, tzinfo=timezone.utc)
T0 = datetime(2026, 10, 21, 10, 0, 5, tzinfo=timezone.utc)


class FakeCloud:
    def __init__(self):
        self.docs: dict[str, dict] = {}
        self.clock = T0
        self.puts = self.gets = self.listings = 0
        self.offline = self.put_lands_then_fails = self.replace_fails = False
        self.stat_failures = 0

    def _check(self):
        if self.offline:
            raise rmcloud.RmapiError("offline")

    def listing(self):
        self._check()
        self.listings += 1
        return {name: doc["modified"].replace(second=0) for name, doc in self.docs.items()}

    def modified(self, name):
        self._check()
        if self.stat_failures:
            self.stat_failures -= 1
            raise rmcloud.RmapiError("stat failed")
        return self.docs[name]["modified"]

    def put(self, pdf):
        self._check()
        self.puts += 1
        self.docs[pdf.stem] = {"modified": self.clock, "strokes": None, "pages": 1, "pdf": pdf.read_bytes()}
        if self.put_lands_then_fails:
            raise rmcloud.RmapiError("timed out")

    def get(self, name, into):
        self._check()
        self.gets += 1
        doc = self.docs[name]
        rmdoc = into / f"{name}.rmdoc"
        pages = [{"id": "page", "redir": {"value": 0}}] + [{"id": f"added{n}"} for n in range(1, doc["pages"])]
        with zipfile.ZipFile(rmdoc, "w") as archive:
            archive.writestr("doc.content", json.dumps({"cPages": {"pages": pages}}))
            archive.writestr("doc.pdf", doc["pdf"])
            if doc["strokes"]:
                archive.writestr("doc/page.rm", doc["strokes"])
        return rmdoc

    def replace(self, rmdoc, pdf):
        self._check()
        if self.replace_fails:
            raise rmcloud.RmapiError("replace failed")
        self.docs[rmdoc.stem].update(modified=self.clock, strokes=None, pdf=pdf.read_bytes())

    def draw(self, name, at, strokes=STROKES, pages=1):
        self.docs[name].update(modified=at, strokes=strokes, pages=pages)


@pytest.fixture
def folder(tmp_path):
    screenshots = tmp_path / "screenshots"
    screenshots.mkdir()
    return screenshots


@pytest.fixture
def store(tmp_path):
    store = Store(tmp_path / "state.sqlite")
    store.install(LONG_AGO)
    return store


@pytest.fixture
def cloud():
    return FakeCloud()


@pytest.fixture
def pipeline(folder, store, cloud, tmp_path):
    return Pipeline(folder, store, tmp_path / "staging", cloud)


def screenshot(folder: Path, name: str) -> Path:
    path = folder / f"{name}.png"
    Image.new("RGBA", (1179, 2556), (255, 255, 255, 255)).save(path, dpi=(144, 144))
    return path


def run(pipeline: Pipeline, start: datetime, seconds: int) -> datetime:
    now = start
    for _ in range(seconds):
        now += timedelta(seconds=1)
        pipeline.cloud.clock = now
        pipeline.tick(now)
    return now


def sent(pipeline: Pipeline, folder: Path, name: str = "shot") -> tuple[Path, datetime]:
    path = screenshot(folder, name)
    pipeline.offer(path)
    return path, run(pipeline, T0, 3)


def composed_once(original: bytes) -> Image.Image:
    return compose(Image.open(io.BytesIO(original)), read_page(STROKES))


def same_pixels(path: Path, expected: Image.Image) -> bool:
    return ImageChops.difference(Image.open(path), expected).getbbox(alpha_only=False) is None


def test_a_new_screenshot_is_sent_once_even_across_a_restart(folder, store, cloud, pipeline, tmp_path):
    path, now = sent(pipeline, folder)
    pipeline.offer(path)

    restarted = Pipeline(folder, store, tmp_path / "staging", cloud)
    restarted.scan()
    run(restarted, now, 3)

    assert list(cloud.docs) == ["shot"]
    assert cloud.puts == 1


def test_a_burst_becomes_one_document_each(folder, cloud, pipeline):
    for number in range(5):
        pipeline.offer(screenshot(folder, f"shot {number}"))

    run(pipeline, T0, 3)

    assert sorted(cloud.docs) == [f"shot {number}" for number in range(5)]


def test_screenshots_from_before_the_first_run_stay_put_and_later_ones_go(tmp_path, folder, cloud):
    screenshot(folder, "old")
    store = Store(tmp_path / "fresh.sqlite")
    store.install(datetime.now(timezone.utc) + timedelta(seconds=1))
    pipeline = Pipeline(folder, store, tmp_path / "staging", cloud)
    pipeline.scan()
    run(pipeline, T0, 3)

    assert cloud.docs == {}

    store = Store(tmp_path / "later.sqlite")
    store.install(datetime.now(timezone.utc) - timedelta(seconds=1))
    pipeline = Pipeline(folder, store, tmp_path / "staging", cloud)
    pipeline.offer(screenshot(folder, "new"))
    run(pipeline, T0, 3)

    assert list(cloud.docs) == ["new"]


def test_a_finished_markup_replaces_the_screenshot_and_the_tablet_copy(folder, cloud, pipeline):
    path, now = sent(pipeline, folder)
    before = path.read_bytes()

    cloud.draw("shot", now + timedelta(seconds=30))
    run(pipeline, now + timedelta(seconds=30), (POLL_WHILE_ACTIVE + HOLD).seconds + 2)

    assert same_pixels(path, composed_once(before))
    assert Image.open(path).info["dpi"] == pytest.approx((144, 144), abs=0.01)
    assert cloud.docs["shot"]["strokes"] is None
    assert cloud.puts == 1
    assert sorted(p.name for p in folder.iterdir()) == ["shot.png"]


def test_markup_waits_for_the_change_to_hold(folder, cloud, pipeline):
    path, now = sent(pipeline, folder)
    before = path.read_bytes()

    cloud.draw("shot", now + timedelta(seconds=30))
    run(pipeline, now + timedelta(seconds=30), HOLD.seconds - 1)

    assert path.read_bytes() == before


def test_closing_without_drawing_writes_nothing(folder, cloud, pipeline):
    path, now = sent(pipeline, folder)
    before = path.read_bytes()

    cloud.draw("shot", now + timedelta(minutes=2), strokes=None)
    run(pipeline, now + timedelta(minutes=3), 60)

    assert path.read_bytes() == before


def test_a_second_round_draws_on_top_of_the_first(folder, cloud, pipeline):
    path, now = sent(pipeline, folder)
    cloud.draw("shot", now + timedelta(minutes=1))
    now = run(pipeline, now + timedelta(minutes=2), 60)
    first = path.read_bytes()

    cloud.draw("shot", now + timedelta(minutes=10))
    run(pipeline, now + timedelta(minutes=11), 60)

    assert same_pixels(path, composed_once(first))


def test_a_document_deleted_on_the_tablet_is_never_sent_again(folder, store, cloud, pipeline, tmp_path):
    path, now = sent(pipeline, folder)

    del cloud.docs["shot"]
    now = run(pipeline, now + timedelta(minutes=2), 1)
    restarted = Pipeline(folder, store, tmp_path / "staging", cloud)
    restarted.scan()
    restarted.offer(path)
    run(restarted, now, 3)

    assert cloud.docs == {}
    assert store.get(str(path)).gone


def test_a_renamed_screenshot_stays_the_same_document(folder, store, cloud, pipeline):
    path, now = sent(pipeline, folder)
    before = path.read_bytes()
    renamed = path.rename(folder / "renamed.png")

    pipeline.offer(renamed)
    now = run(pipeline, now, 3)
    cloud.draw("shot", now + timedelta(minutes=1))
    run(pipeline, now + timedelta(minutes=2), 60)

    assert cloud.puts == 1
    assert [item.path for item in store.items()] == [str(renamed)]
    assert same_pixels(renamed, composed_once(before))


def test_a_failed_stat_after_upload_is_retried_without_stalling(folder, store, cloud, pipeline):
    pipeline.offer(screenshot(folder, "shot"))
    cloud.stat_failures = 1

    run(pipeline, T0, 2 * 60 + 5)

    (item,) = store.items()
    assert item.baseline is not None
    assert cloud.puts == 1


def test_an_upload_that_landed_despite_an_error_is_adopted(folder, store, cloud, pipeline):
    pipeline.offer(screenshot(folder, "shot"))
    cloud.put_lands_then_fails = True
    now = run(pipeline, T0, 3)
    cloud.put_lands_then_fails = False

    run(pipeline, now, 2 * 60)

    assert list(cloud.docs) == ["shot"]
    assert cloud.puts == 1
    assert store.items()[0].baseline is not None


def test_a_cloud_outage_keeps_the_screenshot_for_a_retry(folder, store, cloud, pipeline):
    pipeline.offer(screenshot(folder, "shot"))
    cloud.offline = True
    now = run(pipeline, T0, 3)

    assert cloud.docs == {}
    assert store.items()[0].retry_at is not None

    cloud.offline = False
    run(pipeline, now, 60)

    assert list(cloud.docs) == ["shot"]


def test_a_failed_tablet_replace_leaves_the_screenshot_untouched(folder, cloud, pipeline):
    path, now = sent(pipeline, folder)
    before = path.read_bytes()
    cloud.draw("shot", now + timedelta(seconds=30))
    cloud.replace_fails = True

    now = run(pipeline, now + timedelta(seconds=30), 60)

    assert path.read_bytes() == before

    cloud.replace_fails = False
    run(pipeline, now, 5 * 60)

    assert same_pixels(path, composed_once(before))


def test_a_failed_swap_is_retried_alone(folder, store, cloud, pipeline, monkeypatch):
    path, now = sent(pipeline, folder)
    before = path.read_bytes()
    cloud.draw("shot", now + timedelta(seconds=30))
    swap = pipeline_module.replace_keeping_metadata

    def fail_once(new, target):
        monkeypatch.setattr(pipeline_module, "replace_keeping_metadata", swap)
        raise OSError("disk full")

    monkeypatch.setattr(pipeline_module, "replace_keeping_metadata", fail_once)
    now = run(pipeline, now + timedelta(seconds=30), 30)

    assert path.read_bytes() == before
    assert cloud.docs["shot"]["strokes"] is None
    gets = cloud.gets

    run(pipeline, now, 5 * 60)

    assert same_pixels(path, composed_once(before))
    assert cloud.gets == gets
    assert store.items()[0].staged is None


def test_a_document_with_added_pages_is_not_baked(folder, cloud, pipeline):
    path, now = sent(pipeline, folder)
    before = path.read_bytes()

    cloud.draw("shot", now + timedelta(seconds=30), pages=2)
    run(pipeline, now + timedelta(seconds=30), 5 * 60)

    assert path.read_bytes() == before
    assert cloud.docs["shot"]["strokes"] == STROKES


def test_a_swap_that_failed_after_the_rename_is_not_repeated(folder, store, cloud, pipeline, monkeypatch):
    path, now = sent(pipeline, folder)
    before = path.read_bytes()
    cloud.draw("shot", now + timedelta(seconds=30))
    set_added_time = files._set_added_time

    def fail_once(target, added):
        monkeypatch.setattr(files, "_set_added_time", set_added_time)
        raise OSError("not permitted")

    monkeypatch.setattr(files, "_set_added_time", fail_once)
    run(pipeline, now + timedelta(seconds=30), 5 * 60)

    assert same_pixels(path, composed_once(before))
    assert store.items()[0].staged is None


def test_identical_screenshots_keep_their_own_staged_files(folder, store, cloud, pipeline, monkeypatch):
    first, now = sent(pipeline, folder, "first")
    second = screenshot(folder, "second")
    pipeline.offer(second)
    now = run(pipeline, now, 3)
    before = first.read_bytes()
    swap = pipeline_module.replace_keeping_metadata
    failed = []

    def fail_first(new, target):
        if target == first and not failed:
            failed.append(target)
            raise OSError("disk full")
        swap(new, target)

    monkeypatch.setattr(pipeline_module, "replace_keeping_metadata", fail_first)
    cloud.draw("first", now + timedelta(seconds=30))
    cloud.draw("second", now + timedelta(seconds=30))
    run(pipeline, now + timedelta(seconds=30), 5 * 60)

    assert same_pixels(first, composed_once(before))
    assert same_pixels(second, composed_once(before))


def test_a_staged_file_already_swapped_in_is_left_alone(folder, store, cloud, pipeline):
    path, now = sent(pipeline, folder)
    item = store.items()[0]
    item.staged = str(pipeline.staging / "shot.png")
    store.save(item)
    before = path.read_bytes()

    run(pipeline, now + timedelta(minutes=2), 15)

    assert path.read_bytes() == before
    assert store.items()[0].staged is None


def test_a_stuck_document_does_not_keep_polling_fast(folder, store, cloud, pipeline):
    path, now = sent(pipeline, folder)
    cloud.draw("shot", now + timedelta(minutes=2), pages=2)
    now = run(pipeline, now + timedelta(minutes=2), 30 * 60)
    assert store.items()[0].failures
    listings = cloud.listings

    run(pipeline, now, 10 * 60)

    assert cloud.listings - listings <= 12
