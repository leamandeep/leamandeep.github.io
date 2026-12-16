import struct

import laspy
import numpy as np
import pytest

from app.pipeline import VOXEL_LADDER, read_voxel_cloud


def _write_las(path, points, rgb=None, point_format=3):
    """Write synthetic LAS. points are (x, y, z, classification) tuples."""
    header = laspy.LasHeader(point_format=point_format, version="1.2")
    las = laspy.LasData(header)
    n = len(points)
    las.x = np.array([p[0] for p in points], dtype=np.float64)
    las.y = np.array([p[1] for p in points], dtype=np.float64)
    las.z = np.array([p[2] for p in points], dtype=np.float64)
    las.classification = np.array([p[3] for p in points], dtype=np.uint8)
    if rgb is not None:
        las.red = np.array([c[0] for c in rgb], dtype=np.uint16)
        las.green = np.array([c[1] for c in rgb], dtype=np.uint16)
        las.blue = np.array([c[2] for c in rgb], dtype=np.uint16)
    las.write(str(path))
    return path


def make_las(tmp_path, points, rgb=None):
    return _write_las(tmp_path / "cloud.las", points, rgb=rgb)


def make_las_grid(tmp_path, n=100):
    side = int(np.sqrt(n))
    points = [
        ((i % side) * 0.4, (i // side) * 0.4, 1.0, 2) for i in range(n)
    ]
    return _write_las(tmp_path / "grid.las", points)


def test_reader_picks_highest_point_per_voxel(tmp_path):
    # Same 3D voxel at 0.3 m: x/y/z all within one cell from header mins.
    path = make_las(tmp_path, points=[(0.1, 0.1, 1.0, 2), (0.2, 0.2, 1.1, 5)])
    cloud = read_voxel_cloud(path, max_points=10)
    assert cloud.voxel_size == 0.3 and len(cloud.xyz) == 1
    assert cloud.xyz[0, 2] == pytest.approx(1.1) and cloud.classes[0] == 5
    assert cloud.total_points == 2
    assert cloud.xyz.dtype == np.float32
    assert cloud.classes.dtype == np.uint8
    assert cloud.rgb.shape == (1, 3)


def test_reader_keeps_points_in_separate_z_voxels(tmp_path):
    # Same xy cell but z a voxel apart: 3D key keeps both.
    path = make_las(tmp_path, points=[(0.1, 0.1, 1.0, 2), (0.2, 0.2, 5.0, 5)])
    cloud = read_voxel_cloud(path, max_points=10)
    assert cloud.voxel_size == 0.3 and len(cloud.xyz) == 2
    assert sorted(cloud.classes.tolist()) == [2, 5]
    assert cloud.total_points == 2


def test_reader_escalates_voxel_over_cap(tmp_path):
    path = make_las_grid(tmp_path, n=100)
    cloud = read_voxel_cloud(path, max_points=10)
    assert cloud.voxel_size > 0.3 and len(cloud.xyz) <= 10
    assert cloud.voxel_size in VOXEL_LADDER
    assert cloud.total_points == 100


def test_reader_keeps_winner_rgb_raw_values(tmp_path):
    path = make_las(
        tmp_path,
        points=[(0.1, 0.1, 1.0, 2), (0.2, 0.2, 1.1, 5)],
        rgb=[(1000, 2000, 3000), (40000, 50000, 60000)],
    )
    cloud = read_voxel_cloud(path, max_points=10)
    assert cloud.rgb[0].tolist() == [40000, 50000, 60000]


def test_reader_reports_header_scales_and_offsets(tmp_path):
    path = make_las(tmp_path, points=[(1.0, 2.0, 3.0, 2)])
    header = laspy.read(str(path)).header
    cloud = read_voxel_cloud(path, max_points=10)
    np.testing.assert_allclose(cloud.scales, np.asarray(header.scales))
    np.testing.assert_allclose(cloud.offsets, np.asarray(header.offsets))


def test_reader_without_rgb_returns_zero_rgb(tmp_path):
    path = _write_las(
        tmp_path / "plain.las", [(0.1, 0.1, 1.0, 2)], point_format=0
    )
    cloud = read_voxel_cloud(path, max_points=10)
    assert cloud.rgb.shape == (1, 3)
    assert cloud.rgb[0].tolist() == [0, 0, 0]


def test_reader_ladder_end_still_over_cap(tmp_path):
    points = [((i % 10) * 3.0, (i // 10) * 3.0, 1.0, 2) for i in range(100)]
    path = make_las(tmp_path, points=points)
    cloud = read_voxel_cloud(path, max_points=10)
    assert cloud.voxel_size == 2.0
    assert len(cloud.xyz) > 10
    assert cloud.total_points == 100


def test_reader_merges_winners_across_chunks(tmp_path):
    path = make_las(
        tmp_path,
        points=[(0.1, 0.1, 1.0, 2), (0.15, 0.15, 1.1, 5), (0.2, 0.2, 1.05, 3)],
    )
    cloud = read_voxel_cloud(path, max_points=10, chunk_points=1)
    assert cloud.voxel_size == 0.3 and len(cloud.xyz) == 1
    assert cloud.xyz[0, 2] == pytest.approx(1.1) and cloud.classes[0] == 5
    assert cloud.total_points == 3


def test_reader_stale_header_mins_do_not_collide_voxels(tmp_path):
    # Forge header mins (LAS 1.2 doubles at bytes 187/203/219) greater than
    # actual minima, forcing negative voxel indices.
    path = make_las(
        tmp_path, points=[(9.7, 10.3, 10.1, 2), (10.0, 10.0, 10.1, 5)]
    )
    data = bytearray(path.read_bytes())
    for offset in (187, 203, 219):
        data[offset : offset + 8] = struct.pack("<d", 10.0)
    path.write_bytes(bytes(data))
    cloud = read_voxel_cloud(path, max_points=10)
    assert cloud.voxel_size == 0.3 and len(cloud.xyz) == 2
    assert sorted(cloud.classes.tolist()) == [2, 5]
    assert cloud.total_points == 2


def test_reader_empty_file(tmp_path):
    path = _write_las(tmp_path / "empty.las", [])
    cloud = read_voxel_cloud(path, max_points=10)
    assert cloud.voxel_size == VOXEL_LADDER[0]
    assert cloud.total_points == 0
    assert cloud.xyz.shape == (0, 3)
    assert cloud.rgb.shape == (0, 3)
    assert cloud.classes.shape == (0,)
