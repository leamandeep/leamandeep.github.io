"""Tile and segment statistics from a segmented LAZ."""

import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import laspy
import numpy as np

CSV_HEADER = (
    "segment_id",
    "segment_class",
    "n_points",
    "height_median",
    "height_max",
    "chm_median",
    "intensity_median",
    "r_mean",
    "g_mean",
    "b_mean",
)


@dataclass(frozen=True)
class SegmentStats:
    segment_id: int
    segment_class: int
    n_points: int
    height_median: float
    height_max: float
    chm_median: float
    chm_max: float
    intensity_median: float
    rgb_mean: tuple[int, int, int]


@dataclass(frozen=True)
class TileMeta:
    extent_m: tuple[float, float]
    point_count: int
    dtm_min: float
    dtm_median: float
    dtm_max: float
    dsm_max: float
    chm_max: float
    chm_median: float
    segment_count: int
    class_counts: dict[int, int]
    segments: tuple[SegmentStats, ...]
    building_segment_count: int = 0
    building_point_count: int = 0
    building_height_mean: float = 0.0
    building_height_max: float = 0.0
    building_object_count: int = 0
    vegetation_patch_count: int = 0


def rgb_to_8bit(rgb: np.ndarray) -> np.ndarray:
    """Normalize colors to 0-255, per point, whatever the stored bit depth."""
    rgb = np.asarray(rgb).astype(np.int64)
    if rgb.size:
        wide = np.any(rgb > 255, axis=1)
        rgb[wide] = np.rint(rgb[wide] / 257.0)
    return np.clip(rgb, 0, 255).astype(np.uint8)


def _rgb8(las) -> np.ndarray:
    """Colors from a LAS header, normalized to 0-255."""
    return rgb_to_8bit(np.column_stack([las.red, las.green, las.blue]))


def _region_count(xy: np.ndarray, resolution: float = 0.5,
                  min_area_m2: float = 25.0) -> int:
    """Connected regions on a raster grid, keeping only area >= min_area_m2.

    Counts objects (buildings, canopy patches), unlike SAM mask fragments.
    8-connectivity on cell indices; pure set BFS, no scipy dependency.
    """
    if len(xy) == 0:
        return 0
    cells = set(map(tuple, np.floor((xy - xy.min(axis=0)) / resolution).astype(int).tolist()))
    count = 0
    neigh = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
    while cells:
        stack = [cells.pop()]
        size = 1
        while stack:
            r, c = stack.pop()
            for dr, dc in neigh:
                nb = (r + dr, c + dc)
                if nb in cells:
                    cells.remove(nb)
                    stack.append(nb)
                    size += 1
        if size * resolution * resolution >= min_area_m2:
            count += 1
    return count


def extract_tile_meta(laz_path: Path) -> TileMeta:
    las = laspy.read(str(laz_path))
    z = np.asarray(las.z, dtype=float)
    intensity = np.asarray(las.intensity, dtype=float)
    rgb = _rgb8(las)
    segment_id = np.asarray(las.segment_id, dtype=np.int64)
    segment_class = np.asarray(las.segment_class, dtype=np.int64)
    classification = np.asarray(las.classification, dtype=np.int64)
    xyz = np.asarray(las.xyz, dtype=float)

    if (classification == 2).any():
        ground = classification == 2
    else:
        ground = segment_id <= 0
    if not ground.any():
        raise ValueError("no ground points (segment_id <= 0) found")
    if (~ground).sum() == 0:
        canopy = np.empty(0, dtype=float)
    else:
        canopy = z[~ground]

    ground_z = z[ground]
    dtm_min = float(ground_z.min())
    dtm_median = float(np.median(ground_z))
    dtm_max = float(ground_z.max())
    chm_median = float(np.median(canopy) - dtm_median) if canopy.size else 0.0
    chm_max = float(canopy.max() - dtm_median) if canopy.size else 0.0

    assigned = segment_id > 0
    segments = []
    for sid in np.unique(segment_id[assigned]):
        mask = segment_id == sid
        seg_z = z[mask]
        seg_chm = float(np.median(seg_z) - dtm_median)
        segments.append(
            SegmentStats(
                segment_id=int(sid),
                segment_class=int(np.bincount(segment_class[mask]).argmax()),
                n_points=int(mask.sum()),
                height_median=float(np.median(seg_z)),
                height_max=float(seg_z.max()),
                chm_median=seg_chm,
                chm_max=float(seg_z.max() - dtm_median),
                intensity_median=float(np.median(intensity[mask])),
                rgb_mean=tuple(int(v) for v in np.rint(rgb[mask].mean(axis=0))),
            )
        )
    segments.sort(key=lambda s: s.n_points, reverse=True)

    class_counts = {
        int(code): int(count)
        for code, count in zip(*np.unique(segment_class[assigned], return_counts=True))
    }

    buildings = classification == 6
    building_point_count = int(buildings.sum())
    building_object_count = _region_count(xyz[buildings, :2]) if building_point_count else 0
    vegetation_patch_count = _region_count(xyz[classification == 5, :2])
    if building_point_count:
        building_z = z[buildings]
        building_segment_count = int(len(np.unique(segment_id[buildings & (segment_id > 0)])))
        building_height_mean = float(np.mean(building_z) - dtm_median)
        building_height_max = float(building_z.max() - dtm_median)
    else:
        building_segment_count = 0
        building_height_mean = 0.0
        building_height_max = 0.0

    return TileMeta(
        extent_m=(float(xyz[:, 0].max() - xyz[:, 0].min()), float(xyz[:, 1].max() - xyz[:, 1].min())),
        point_count=int(len(z)),
        dtm_min=dtm_min,
        dtm_median=dtm_median,
        dtm_max=dtm_max,
        dsm_max=float(z.max()),
        chm_max=chm_max,
        chm_median=chm_median,
        segment_count=len(segments),
        class_counts=class_counts,
        segments=tuple(segments),
        building_segment_count=building_segment_count,
        building_point_count=building_point_count,
        building_height_mean=building_height_mean,
        building_height_max=building_height_max,
        building_object_count=building_object_count,
        vegetation_patch_count=vegetation_patch_count,
    )


def save_tile_meta(meta: TileMeta, out_dir: Path, stem: str) -> tuple[Path, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{stem}.json"
    csv_path = out_dir / f"{stem}.segments.csv"

    data = asdict(meta)
    data["segments"] = [asdict(seg) for seg in meta.segments]
    json_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(CSV_HEADER)
        for seg in meta.segments:
            writer.writerow(
                [
                    seg.segment_id,
                    seg.segment_class,
                    seg.n_points,
                    round(seg.height_median, 3),
                    round(seg.height_max, 3),
                    round(seg.chm_median, 3),
                    round(seg.intensity_median, 3),
                    *seg.rgb_mean,
                ]
            )
    return json_path, csv_path
