"""Lightweight demo pipeline for small LAS/LAZ tiles.

Stages: preview -> ground -> raster -> segment -> meta.

This is a CPU-friendly stand-in for the full SAM/VLM pipeline: it samples the
cloud, estimates ground height per coarse cell, builds a canopy height grid,
labels connected canopy regions, and writes viewer-ready `.bin`/`.json` views.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from .config import settings

CANOPY_MIN_HEIGHT = 2.0
GROUND_CELL = 2.0
RESOLUTION = 0.5
MIN_SEGMENT_CELLS = 4
VOXEL_LADDER = (0.3, 0.5, 0.75, 1.0, 1.5, 2.0)
CHUNK_POINTS = 1_000_000

Progress = Callable[[str, int, str], None]


@dataclass
class VoxelCloud:
    xyz: np.ndarray
    rgb: np.ndarray
    classes: np.ndarray
    voxel_size: float
    total_points: int
    scales: np.ndarray
    offsets: np.ndarray


def read_voxel_cloud(
    path: Path, max_points: int, chunk_points: int = CHUNK_POINTS
) -> VoxelCloud:
    """Stream a LAS/LAZ file chunk by chunk, keeping the highest point
    (max z) per 3D voxel (x, y, z keyed at ``voxel_size``; reference
    ``voxel_indices`` rule). Re-streams at the next ladder size while the
    winner count exceeds ``max_points``; stops at the ladder end regardless.
    """
    import laspy

    path = Path(path)
    scales = np.zeros(3, dtype=np.float64)
    offsets = np.zeros(3, dtype=np.float64)
    total_points = 0
    winners: dict[tuple[int, int, int], tuple[np.ndarray, np.ndarray, int]] = {}
    voxel_size = VOXEL_LADDER[-1]

    for voxel_size in VOXEL_LADDER:
        winners = {}
        total_points = 0
        with laspy.open(str(path)) as reader:
            header = reader.header
            scales = np.asarray(header.scales, dtype=np.float64)
            offsets = np.asarray(header.offsets, dtype=np.float64)
            mins = np.asarray(header.mins, dtype=np.float64)
            for chunk in reader.chunk_iterator(chunk_points):
                xyz = np.column_stack(
                    [
                        np.asarray(chunk.x, dtype=np.float64),
                        np.asarray(chunk.y, dtype=np.float64),
                        np.asarray(chunk.z, dtype=np.float64),
                    ]
                )
                n = len(xyz)
                if n == 0:
                    continue
                total_points += n
                classes = np.asarray(chunk.classification)
                names = chunk.array.dtype.names or ()
                if "red" in names:
                    rgb = np.column_stack(
                        [
                            np.asarray(chunk.red),
                            np.asarray(chunk.green),
                            np.asarray(chunk.blue),
                        ]
                    )
                else:
                    rgb = np.zeros((n, 3), dtype=np.uint16)

                # Winner per 3D voxel within this chunk (max z, as in the
                # reference voxel_indices), then merge across chunks.
                # Packed codes are built from chunk-relative indices so a
                # stale header min (negative q) cannot collide codes; the
                # cross-chunk dict is keyed by the raw q tuple.
                q = [
                    np.floor((xyz[:, k] - mins[k]) / voxel_size).astype(np.int64)
                    for k in range(3)
                ]
                qo = [q[k] - q[k].min() for k in range(3)]
                base = np.array([qo[k].max() + 1 for k in range(3)], dtype=np.int64)
                code = (qo[0] * base[1] + qo[1]) * base[2] + qo[2]
                order = np.lexsort((xyz[:, 2], code))
                codes = code[order]
                keep = np.r_[codes[1:] != codes[:-1], True]
                for idx in order[keep].tolist():
                    key = (int(q[0][idx]), int(q[1][idx]), int(q[2][idx]))
                    current = winners.get(key)
                    if current is None or xyz[idx, 2] > current[0][2]:
                        winners[key] = (
                            xyz[idx].astype(np.float32),
                            rgb[idx].copy(),
                            int(classes[idx]),
                        )
        if len(winners) <= max_points:
            break

    if winners:
        rows = list(winners.values())
        xyz_out = np.array([r[0] for r in rows], dtype=np.float32)
        rgb_out = np.array([r[1] for r in rows])
        classes_out = np.array([r[2] for r in rows], dtype=np.uint8)
    else:
        xyz_out = np.empty((0, 3), dtype=np.float32)
        rgb_out = np.empty((0, 3), dtype=np.uint16)
        classes_out = np.empty((0,), dtype=np.uint8)
    return VoxelCloud(
        xyz=xyz_out,
        rgb=rgb_out,
        classes=classes_out,
        voxel_size=float(voxel_size),
        total_points=int(total_points),
        scales=scales,
        offsets=offsets,
    )


def _export_view(
    xyz: np.ndarray,
    height: np.ndarray,
    cls: np.ndarray,
    extra: dict[str, np.ndarray],
    out_dir: Path,
    stem: str,
    source: str,
) -> dict:
    """Write ``<stem>.bin`` + ``<stem>.json`` in the viewer's record layout.

    x, y, z float32 relative to center; h uint8 height scaled 0..255; cls uint8
    classification; then one int32 per field in ``extra``.
    """
    xyz = np.asarray(xyz, dtype=np.float64)
    n = len(xyz)
    center = (xyz.min(axis=0) + xyz.max(axis=0)) / 2.0
    rel = xyz - center
    height = np.asarray(height, dtype=np.float64).reshape(-1)
    h_max = float(height.max()) if n else 0.0
    h8 = (np.clip(height / max(h_max, 1e-6), 0, 1) * 255).astype(np.uint8)
    cls = np.asarray(cls, dtype=np.uint8).reshape(-1)

    fields = list(extra)
    dtype = np.dtype(
        [("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("h", "u1"), ("cls", "u1")]
        + [(name, "<i4") for name in fields]
    )
    rec = np.empty(n, dtype=dtype)
    rec["x"], rec["y"], rec["z"] = (
        rel[:, 0].astype("<f4"),
        rel[:, 1].astype("<f4"),
        rel[:, 2].astype("<f4"),
    )
    rec["h"], rec["cls"] = h8, cls
    for name in fields:
        rec[name] = np.asarray(extra[name], dtype="<i4").reshape(-1)

    rec.tofile(out_dir / f"{stem}.bin")

    classes = {
        str(int(code)): int((cls == code).sum())
        for code in np.unique(cls)
    }
    field_counts = {
        name: int(np.unique(np.asarray(extra[name])[np.asarray(extra[name]) > 0]).size)
        for name in fields
    }
    meta = {
        "count": int(n),
        "center": center.tolist(),
        "size": (rel.max(axis=0) - rel.min(axis=0)).tolist(),
        "height_max": h_max,
        "classes": classes,
        "fields": fields,
        "field_counts": field_counts,
        "source": source,
    }
    (out_dir / f"{stem}.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def _components(mask: np.ndarray) -> np.ndarray:
    """4-neighbour connected components on a boolean grid. Pure Python flood."""
    labels = np.zeros(mask.shape, dtype=np.int32)
    rows, cols = mask.shape
    current = 0
    ys, xs = np.nonzero(mask)
    for y0, x0 in zip(ys.tolist(), xs.tolist()):
        if labels[y0, x0]:
            continue
        current += 1
        labels[y0, x0] = current
        stack = [(y0, x0)]
        while stack:
            y, x = stack.pop()
            if y > 0 and mask[y - 1, x] and not labels[y - 1, x]:
                labels[y - 1, x] = current
                stack.append((y - 1, x))
            if y + 1 < rows and mask[y + 1, x] and not labels[y + 1, x]:
                labels[y + 1, x] = current
                stack.append((y + 1, x))
            if x > 0 and mask[y, x - 1] and not labels[y, x - 1]:
                labels[y, x - 1] = current
                stack.append((y, x - 1))
            if x + 1 < cols and mask[y, x + 1] and not labels[y, x + 1]:
                labels[y, x + 1] = current
                stack.append((y, x + 1))
    return labels


def run_pipeline(input_path: Path, job_dir: Path, progress: Progress) -> dict:
    import laspy

    job_dir.mkdir(parents=True, exist_ok=True)

    progress("preview", 5, "reading file")
    las = laspy.read(str(input_path))
    xyz_all = np.column_stack(
        [np.asarray(las.x), np.asarray(las.y), np.asarray(las.z)]
    ).astype(np.float64)
    classes_all = np.asarray(las.classification, dtype=np.uint8)
    del las

    total = len(xyz_all)
    if total == 0:
        raise ValueError("LAS file contains no points")

    stride = max(1, -(-total // settings.view_max_points))
    xyz = xyz_all[::stride]
    cls = classes_all[::stride]
    del xyz_all, classes_all
    n = len(xyz)
    source = str(input_path)

    # --- preview: raw points colored by absolute elevation -------------------
    progress("preview", 10, f"sampled {n} of {total} points")
    export_source = f"{input_path.name} ({total} pts, showing {n})"
    _export_view(xyz, xyz[:, 2] - xyz[:, 2].min(), cls, {}, job_dir, "preview", export_source)
    progress("preview", 15, f"preview ready ({n} points)")

    # --- ground: coarse cell minimum as ground estimate ----------------------
    progress("ground", 20, "estimating ground height")
    minx, miny = xyz[:, 0].min(), xyz[:, 1].min()
    gx = np.floor((xyz[:, 0] - minx) / GROUND_CELL).astype(np.int64)
    gy = np.floor((xyz[:, 1] - miny) / GROUND_CELL).astype(np.int64)
    ground = np.full((int(gx.max()) + 1, int(gy.max()) + 1), np.inf)
    np.minimum.at(ground, (gx, gy), xyz[:, 2])
    ground_z = ground[gx, gy]
    zmin = xyz[:, 2].min()
    ground_z[~np.isfinite(ground_z)] = zmin
    height_agl = np.clip(xyz[:, 2] - ground_z, 0, None)
    _export_view(xyz, height_agl, cls, {}, job_dir, "ground", source)
    progress("ground", 35, f"ground estimated ({GROUND_CELL:g} m cells)")

    # --- raster: canopy height model on a fine grid ---------------------------
    progress("raster", 40, "building canopy height grid")
    rx = np.floor((xyz[:, 0] - minx) / RESOLUTION).astype(np.int64)
    ry = np.floor((xyz[:, 1] - miny) / RESOLUTION).astype(np.int64)
    chm = np.zeros((int(rx.max()) + 1, int(ry.max()) + 1), dtype=np.float32)
    np.maximum.at(chm, (rx, ry), height_agl.astype(np.float32))
    progress("raster", 50, f"raster {chm.shape[1]}x{chm.shape[0]} @ {RESOLUTION:g} m")

    # --- segment: connected canopy regions ------------------------------------
    progress("segment", 60, "labeling canopy regions")
    canopy = chm > CANOPY_MIN_HEIGHT
    labels = _components(canopy)
    if labels.max() > 0:
        sizes = np.bincount(labels.ravel())
        small = sizes < MIN_SEGMENT_CELLS
        small[0] = False
        if small.any():
            labels[small] = 0
    seg = labels[rx, ry].astype(np.int32)
    seg[height_agl <= CANOPY_MIN_HEIGHT] = 0

    segment_classes = np.zeros(n, dtype=np.int32)
    unique_segments = np.unique(seg[seg > 0])
    for sid in unique_segments:
        sel = seg == sid
        counts = np.bincount(cls[sel], minlength=256)
        segment_classes[sel] = int(counts.argmax())

    _export_view(
        xyz,
        height_agl,
        cls,
        {"segment_id": seg, "segment_class": segment_classes},
        job_dir,
        "segment",
        source,
    )
    segment_count = int(len(unique_segments))
    progress("segment", 85, f"{segment_count} canopy segments")

    # --- meta ------------------------------------------------------------------
    progress("meta", 90, "tile metadata")
    summary = {
        "points_total": int(total),
        "points_view": int(n),
        "sampled_every": int(stride),
        "segments": segment_count,
        "canopy_max": float(height_agl.max()),
        "raster_shape": [int(chm.shape[0]), int(chm.shape[1])],
        "resolution": RESOLUTION,
    }
    (job_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    progress("meta", 100, "ready")
    return summary
