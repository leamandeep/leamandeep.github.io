import threading

import laspy
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import app.routes as routes
from app.main import app
from app.meta import SegmentStats, TileMeta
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
    Image.fromarray(np.zeros((4, 4, 3), dtype=np.uint8)).save(job.dir / "render.png")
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


def test_caption_with_segment_passes_mask(client, done_job, fake_runtime):
    resp = _ask(client, done_job.id, caption=True, segment_id=1,
                question="Describe this segment")
    assert resp.status_code == 200
    image, mask = fake_runtime.blip.calls[0]
    assert mask is not None
    assert mask.shape == image.shape[:2]
    assert mask.any()
