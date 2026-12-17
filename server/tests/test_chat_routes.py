import inspect
import threading
import time

import laspy
import numpy as np
import pytest
from fastapi.testclient import TestClient

import app.routes as routes
from app.main import app
from app.meta import SegmentStats, TileMeta
from app.render import render_laz
from app.store import JOBS, create_job


def _fake_meta():
    seg = SegmentStats(segment_id=1, segment_class=68, n_points=8,
                       height_median=12.0, height_max=15.0, chm_median=7.5,
                       chm_max=10.5, intensity_median=200.0,
                       rgb_mean=(120, 90, 60))
    seg2 = SegmentStats(segment_id=2, segment_class=5, n_points=4,
                        height_median=9.0, height_max=11.0, chm_median=4.5,
                        chm_max=6.5, intensity_median=100.0,
                        rgb_mean=(10, 20, 30))
    return TileMeta(extent_m=(3.0, 3.0), point_count=16,
                    dtm_min=5.0, dtm_median=5.0, dtm_max=6.0,
                    dsm_max=15.0, chm_max=10.0, chm_median=5.0,
                    segment_count=2, class_counts={68: 8, 5: 4},
                    segments=(seg, seg2))


class FakeBlip:
    def __init__(self, events):
        self.events = events
        self.calls = []

    def caption(self, image, mask=None):
        self.events.append("caption")
        self.calls.append((image, mask))
        return "a fake caption"


class FakeFlan:
    def __init__(self, events):
        self.events = events
        self.calls = []

    def answer(self, prompt, caption=None):
        self.events.append("answer")
        self.calls.append((prompt, caption))
        return "2 segments."


class FakeRuntime:
    def __init__(self):
        self.events = []
        self.lock = threading.RLock()
        self._sam_active = False
        self.blip = FakeBlip(self.events)
        self.flan = FakeFlan(self.events)

    @property
    def sam_active(self):
        return self._sam_active

    def ensure_blip(self):
        self.events.append("ensure_blip")
        return self.blip

    def release_blip(self):
        self.events.append("release_blip")

    def ensure_flan(self):
        self.events.append("ensure_flan")
        return self.flan

    def release_flan(self):
        self.events.append("release_flan")


def _write_segmented(path):
    xs, ys, zs, segs, cls = [], [], [], [], []
    for i in range(16):
        xs.append(float(i % 4))
        ys.append(float(i // 4))
        zs.append(5.0 + (i % 3))
        segs.append(1 if i < 8 else (2 if i < 12 else 0))
        cls.append(2 if i >= 12 else 5)
    header = laspy.LasHeader(point_format=7, version="1.4")
    las = laspy.LasData(header)
    las.x = np.array(xs)
    las.y = np.array(ys)
    las.z = np.array(zs)
    las.classification = np.array(cls, dtype=np.uint8)
    las.add_extra_dim(laspy.ExtraBytesParams(name="segment_id", type=np.int32))
    las.segment_id = np.array(segs, dtype=np.int32)
    las.add_extra_dim(laspy.ExtraBytesParams(name="segment_class", type=np.uint8))
    las.segment_class = np.full(16, 5, dtype=np.uint8)
    path.parent.mkdir(parents=True, exist_ok=True)
    las.write(str(path))


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def fake_runtime(monkeypatch):
    rt = FakeRuntime()
    monkeypatch.setattr(routes, "runtime", rt)
    monkeypatch.setattr(routes, "extract_tile_meta", lambda path: _fake_meta())
    cache = getattr(routes, "_meta_cache", None)
    if isinstance(cache, dict):
        cache.clear()
    return rt


@pytest.fixture
def done_job(tmp_path):
    job = create_job("tile.las", 100)
    job.done = True
    job.stage = "done"
    job.progress = 100
    _write_segmented(job.dir / "segmented.las")
    # Real render_laz output at the shared resolution, as the pipeline writes.
    render_laz(job.dir / "segmented.las", job.dir / "render.png")
    yield job
    JOBS.pop(job.id, None)


@pytest.fixture
def pending_job(tmp_path):
    job = create_job("tile.las", 100)
    yield job
    JOBS.pop(job.id, None)


def _ask(client, job_id, **extra):
    body = {"question": "How many segments are there?"}
    body.update(extra)
    return client.post(f"/jobs/{job_id}/ask", json=body)


def test_warm_404_unknown_job(client, fake_runtime):
    assert client.post("/jobs/nope/chat/warm").status_code == 404


def test_warm_409_before_done(client, pending_job, fake_runtime):
    resp = client.post(f"/jobs/{pending_job.id}/chat/warm")
    assert resp.status_code == 409
    assert fake_runtime.events == []


def test_warm_409_when_sam_busy(client, done_job, fake_runtime):
    fake_runtime._sam_active = True
    resp = client.post(f"/jobs/{done_job.id}/chat/warm")
    assert resp.status_code == 409
    assert fake_runtime.events == []


def test_warm_ready(client, done_job, fake_runtime):
    resp = client.post(f"/jobs/{done_job.id}/chat/warm")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ready"}
    assert fake_runtime.events == ["ensure_flan"]


def test_ask_404_unknown_job(client, fake_runtime):
    assert _ask(client, "nope").status_code == 404


def test_ask_409_before_done(client, pending_job, fake_runtime):
    resp = _ask(client, pending_job.id)
    assert resp.status_code == 409
    assert fake_runtime.events == []


def test_ask_409_when_sam_busy(client, done_job, fake_runtime):
    fake_runtime._sam_active = True
    resp = _ask(client, done_job.id)
    assert resp.status_code == 409
    assert fake_runtime.events == []


def test_chat_handlers_are_sync_defs():
    # Plain def => FastAPI runs handlers in its threadpool, off the event loop.
    assert not inspect.iscoroutinefunction(routes.chat_warm)
    assert not inspect.iscoroutinefunction(routes.ask)


def test_ask_422_question_too_long(client, done_job, fake_runtime):
    resp = client.post(f"/jobs/{done_job.id}/ask", json={"question": "a" * 2001})
    assert resp.status_code == 422
    assert fake_runtime.events == []
    # Boundary: exactly 2000 chars is accepted.
    resp_ok = client.post(f"/jobs/{done_job.id}/ask", json={"question": "a" * 2000})
    assert resp_ok.status_code == 200


def test_tile_meta_cache_access_under_runtime_lock(client, done_job, fake_runtime, monkeypatch):
    called = threading.Event()

    def extractor(path):
        called.set()
        return _fake_meta()

    monkeypatch.setattr(routes, "extract_tile_meta", extractor)
    routes._meta_cache.clear()
    result = {}
    fake_runtime.lock.acquire()
    try:
        thread = threading.Thread(
            target=lambda: result.setdefault("meta", routes._tile_meta(done_job)))
        thread.start()
        time.sleep(0.3)
        assert not called.is_set()
    finally:
        fake_runtime.lock.release()
    thread.join(timeout=5)
    assert called.is_set()
    assert result["meta"] is routes._tile_meta(done_job)


def test_ask_422_empty_question(client, done_job, fake_runtime):
    resp = client.post(f"/jobs/{done_job.id}/ask", json={"question": "   "})
    assert resp.status_code == 422
    assert fake_runtime.events == []


def test_ask_422_unknown_segment(client, done_job, fake_runtime):
    resp = _ask(client, done_job.id, segment_id=99)
    assert resp.status_code == 422
    assert fake_runtime.events == []


def test_fact_question_never_loads_blip(client, done_job, fake_runtime):
    resp = _ask(client, done_job.id)
    assert resp.status_code == 200
    body = resp.json()
    assert body["answer"] == "2 segments."
    assert body["segment_id"] is None
    assert body["caption"] is None
    assert fake_runtime.events == ["ensure_flan", "answer"]
    prompt, caption = fake_runtime.flan.calls[0]
    assert caption is None
    assert "SAM mask segments: 2 fragments" in prompt


def test_ask_with_known_segment(client, done_job, fake_runtime):
    resp = _ask(client, done_job.id, segment_id=2)
    assert resp.status_code == 200
    assert resp.json()["segment_id"] == 2
    prompt, _ = fake_runtime.flan.calls[0]
    assert "Segment 2:" in prompt
    assert "Segment 1:" not in prompt


def test_caption_true_loads_blip_before_flan(client, done_job, fake_runtime):
    resp = _ask(client, done_job.id, caption=True,
                question="What is in this tile?")
    assert resp.status_code == 200
    body = resp.json()
    assert body["caption"] == "a fake caption"
    assert fake_runtime.events == ["ensure_blip", "caption", "release_blip",
                                   "ensure_flan", "answer"]
    _, caption = fake_runtime.flan.calls[0]
    assert caption == "a fake caption"


def test_caption_intent_keyword_loads_blip(client, done_job, fake_runtime):
    resp = _ask(client, done_job.id, question="Describe this tile")
    assert resp.status_code == 200
    assert resp.json()["caption"] == "a fake caption"
    assert "ensure_blip" in fake_runtime.events


class RacingRuntime(FakeRuntime):
    """sam_active flips True after the first (pre-lock) check."""

    def __init__(self):
        super().__init__()
        self._checks = 0

    @property
    def sam_active(self):
        self._checks += 1
        return self._checks > 1


def test_warm_409_when_sam_loads_after_prelock_check(client, done_job, monkeypatch):
    monkeypatch.setattr(routes, "runtime", RacingRuntime())
    resp = client.post(f"/jobs/{done_job.id}/chat/warm")
    assert resp.status_code == 409


def test_ask_409_when_sam_loads_after_prelock_check(client, done_job, monkeypatch):
    rt = RacingRuntime()
    monkeypatch.setattr(routes, "runtime", rt)
    monkeypatch.setattr(routes, "extract_tile_meta", lambda path: _fake_meta())
    resp = _ask(client, done_job.id)
    assert resp.status_code == 409
    assert rt.events == []


def test_caption_prep_failure_still_releases_blip(client, done_job, fake_runtime, monkeypatch):
    def boom(job, image, segment_id):
        raise RuntimeError("mask boom")

    monkeypatch.setattr(routes, "_segment_mask", boom)
    with pytest.raises(RuntimeError, match="mask boom"):
        _ask(client, done_job.id, caption=True, segment_id=1,
             question="Describe this segment")
    assert fake_runtime.events == ["ensure_blip", "release_blip"]


def _write_segmented_rect(path):
    # 30x10 m extent; segment 1 only in the north-east (high x, high y).
    seg_points = [(25.0, 8.0), (30.0, 8.0), (25.0, 10.0), (30.0, 10.0), (28.0, 9.0)]
    ground_points = [(0.0, 0.0), (30.0, 0.0), (0.0, 10.0), (0.0, 5.0), (15.0, 0.0)]
    points = seg_points + ground_points
    segs = [1] * len(seg_points) + [0] * len(ground_points)
    header = laspy.LasHeader(point_format=7, version="1.4")
    las = laspy.LasData(header)
    las.x = np.array([p[0] for p in points])
    las.y = np.array([p[1] for p in points])
    las.z = np.full(len(points), 10.0)
    las.classification = np.array([5] * len(seg_points) + [2] * len(ground_points),
                                   dtype=np.uint8)
    las.add_extra_dim(laspy.ExtraBytesParams(name="segment_id", type=np.int32))
    las.segment_id = np.array(segs, dtype=np.int32)
    las.add_extra_dim(laspy.ExtraBytesParams(name="segment_class", type=np.uint8))
    las.segment_class = np.full(len(points), 5, dtype=np.uint8)
    path.parent.mkdir(parents=True, exist_ok=True)
    las.write(str(path))


def test_caption_mask_lands_on_segment_in_nonsquare_render(client, fake_runtime):
    job = create_job("rect.las", 100)
    job.done = True
    try:
        seg_path = job.dir / "segmented.las"
        _write_segmented_rect(seg_path)
        image, _extent = render_laz(seg_path, job.dir / "render.png", resolution=0.1)
        assert image.shape == (101, 301, 3)
        resp = _ask(client, job.id, caption=True, segment_id=1,
                    question="Describe this segment")
        assert resp.status_code == 200
        blip_image, mask = fake_runtime.blip.calls[0]
        assert blip_image.shape == image.shape
        assert mask.shape == blip_image.shape[:2]
        # render_laz/polygon geometry: row=(y-ymin)/res, col=(x-xmin)/res.
        # Segment occupies x>=25, y>=8 -> cols>=250, rows>=80 only.
        assert not mask[:80, :].any()
        assert not mask[:, :250].any()
        assert mask[80:, 250:].any()
    finally:
        JOBS.pop(job.id, None)


def test_caption_with_segment_passes_mask(client, done_job, fake_runtime):
    resp = _ask(client, done_job.id, caption=True, segment_id=1,
                question="Describe this segment")
    assert resp.status_code == 200
    image, mask = fake_runtime.blip.calls[0]
    assert mask is not None
    assert mask.shape == image.shape[:2]
    assert mask.any()
