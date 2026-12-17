import weakref

import laspy
import numpy as np
import pytest

import app.pipeline as pipeline
from app.pipeline import run_pipeline
from app.render import render_laz, render_resolution
from app.runtime import ModelRuntime
from app.segment_lidar import SamLidar


def make_las(path, with_rgb=True, with_classification=True):
    """Synthetic 10x10 grid tile, 0.4 m spacing, elevated canopy points."""
    points = []
    rgb = []
    for i in range(100):
        x = (i % 10) * 0.4
        y = (i // 10) * 0.4
        z = 5.0 + (i % 3) * 1.0
        points.append((x, y, z))
        rgb.append((30000 + i * 100, 20000, 10000))
    header = laspy.LasHeader(point_format=3 if with_rgb else 0, version="1.2")
    las = laspy.LasData(header)
    las.x = np.array([p[0] for p in points])
    las.y = np.array([p[1] for p in points])
    las.z = np.array([p[2] for p in points])
    if with_classification:
        las.classification = np.full(len(points), 5, dtype=np.uint8)
    if with_rgb:
        arr = np.array(rgb, dtype=np.uint16)
        las.red, las.green, las.blue = arr[:, 0], arr[:, 1], arr[:, 2]
    path.parent.mkdir(parents=True, exist_ok=True)
    las.write(str(path))
    return path


class StubSamLidar(SamLidar):
    """CSF stand-in for tiny synthetic clouds: every point is non-ground."""

    def csf(self, points, **kwargs):
        points = np.asarray(points)
        non_ground = np.arange(len(points), dtype=np.int64)
        return points, non_ground, np.empty(0, dtype=np.int64)


class FakeGenerator:
    """SAM stand-in returning two rectangular quadrant masks."""

    def generate(self, image):
        h, w = image.shape[:2]
        masks = []
        for rows, cols in ((slice(0, h // 2), slice(0, w // 2)),
                           (slice(h // 2, h), slice(w // 2, w))):
            seg = np.zeros((h, w), dtype=bool)
            seg[rows, cols] = True
            masks.append({"segmentation": seg, "area": int(seg.sum()),
                          "predicted_iou": 0.9})
        return masks


@pytest.fixture
def fake_sam_runtime(monkeypatch):
    rt = ModelRuntime(sam_loader=lambda: FakeGenerator())
    monkeypatch.setattr(pipeline, "runtime", rt)
    monkeypatch.setattr(pipeline, "SamLidar", StubSamLidar)
    return rt


def test_pipeline_writes_views_and_segmented(tmp_path, fake_sam_runtime):
    src = make_las(tmp_path / "in.las", with_rgb=True, with_classification=True)
    summary = run_pipeline(src, tmp_path / "job", lambda s, p, m: None)
    for stem in ("preview", "ground", "segment"):
        assert (tmp_path / "job" / f"{stem}.bin").exists()
        assert (tmp_path / "job" / f"{stem}.json").exists()
    assert (tmp_path / "job" / "segmented.las").exists()
    assert (tmp_path / "job" / "raster.tif").exists()
    assert (tmp_path / "job" / "labels.tif").exists()
    assert (tmp_path / "job" / "render.png").exists()
    assert (tmp_path / "job" / "summary.json").exists()
    assert summary["segments"] >= 0 and summary["voxel_size"] == 0.3
    assert summary["segment_count"] == summary["segments"]
    assert summary["points_total"] == 100
    assert summary["points_view"] == 100
    assert summary["raster_resolution"] > 0


def test_pipeline_releases_sam_after_segment(tmp_path, fake_sam_runtime):
    run_pipeline(make_las(tmp_path / "in.las"), tmp_path / "job", lambda s, p, m: None)
    assert not fake_sam_runtime.sam_active


def test_pipeline_drops_local_generator_reference_at_release(tmp_path, fake_sam_runtime):
    # Loader keeps no strong reference; only runtime + pipeline local do.
    refs = []

    def loader():
        gen = FakeGenerator()
        refs.append(weakref.ref(gen))
        return gen

    fake_sam_runtime._sam_loader = loader
    alive_at_segment_end = []

    def progress(stage, percent, message):
        if stage == "segment" and percent >= 70:
            alive_at_segment_end.append(refs[0]() is not None)

    run_pipeline(make_las(tmp_path / "in.las"), tmp_path / "job", progress)
    # Local reference must be gone once release_sam() has run (segment >=70),
    # not retained through the LAS write; and fully dead after return.
    assert alive_at_segment_end and not any(alive_at_segment_end)
    assert refs[0]() is None
    assert not fake_sam_runtime.sam_active


def test_segmented_las_has_segment_extra_dims(tmp_path, fake_sam_runtime):
    run_pipeline(make_las(tmp_path / "in.las"), tmp_path / "job", lambda s, p, m: None)
    las = laspy.read(str(tmp_path / "job" / "segmented.las"))
    names = las.point_format.extra_dimension_names
    assert "segment_id" in names and "segment_class" in names
    assert len(np.asarray(las.segment_id)) == 100


def test_pipeline_progress_stages_in_ranges(tmp_path, fake_sam_runtime):
    seen = []
    run_pipeline(make_las(tmp_path / "in.las"), tmp_path / "job",
                 lambda s, p, m: seen.append((s, p)))
    stages = []
    for stage, _ in seen:
        if not stages or stages[-1] != stage:
            stages.append(stage)
    assert stages == ["preview", "ground", "raster", "segment", "meta"]
    assert seen[-1] == ("meta", 100)


def test_pipeline_render_matches_render_laz_geometry(tmp_path, fake_sam_runtime):
    # render.png must be the render_laz image (row=(y-ymin)/res), so the
    # polygon mask built in that same geometry aligns with the caption image.
    # The SAM TopView raster (maxy-y rows, non-ground only) must not be reused.
    run_pipeline(make_las(tmp_path / "in.las"), tmp_path / "job", lambda s, p, m: None)
    segmented = tmp_path / "job" / "segmented.las"
    las = laspy.read(str(segmented))
    xyz = np.asarray(las.xyz, dtype=float)
    extent = (float(xyz[:, 0].max() - xyz[:, 0].min()),
              float(xyz[:, 1].max() - xyz[:, 1].min()))
    expected, _ = render_laz(segmented, tmp_path / "expected.png",
                             resolution=render_resolution(extent))
    from PIL import Image as PILImage
    actual = np.asarray(PILImage.open(tmp_path / "job" / "render.png").convert("RGB"))
    assert actual.shape == expected.shape
    assert np.array_equal(actual, expected)


def test_pipeline_holds_runtime_lock_during_generate(tmp_path, fake_sam_runtime):
    owned = []

    class LockProbingGenerator(FakeGenerator):
        def generate(self, image):
            owned.append(fake_sam_runtime.lock._is_owned())
            return super().generate(image)

    fake_sam_runtime._sam_loader = lambda: LockProbingGenerator()
    run_pipeline(make_las(tmp_path / "in.las"), tmp_path / "job", lambda s, p, m: None)
    assert owned == [True]


def test_pipeline_releases_sam_on_segment_failure(tmp_path, fake_sam_runtime, monkeypatch):
    class Boom:
        def generate(self, image):
            raise RuntimeError("boom")

    fake_sam_runtime._sam_loader = lambda: Boom()
    with pytest.raises(RuntimeError, match="boom"):
        run_pipeline(make_las(tmp_path / "in.las"), tmp_path / "job",
                     lambda s, p, m: None)
    assert not fake_sam_runtime.sam_active
