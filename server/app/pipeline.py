"""Real pipeline: voxel preview -> CSF ground -> top-view raster -> SAM
ViT-B instances -> segmented LAS + viewer views.

Stages, in order: preview, ground, raster, segment, meta. The cloud is
read with the streaming voxel reader (never a whole-file ``laspy.read``),
ground-filtered with CSF via the vendored ``SamLidar``, segmented by the
runtime-held SAM generator, and written back as a segmented LAS with
``segment_id`` / ``segment_class`` extra dimensions.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from .config import settings
from .meta import extract_tile_meta, save_tile_meta
from .render import render_laz, render_resolution
from .runtime import runtime
from .samload import load_sam_generator
from .segment_lidar import SamLidar, TopView

__all__ = [
    "VOXEL_LADDER",
    "VoxelCloud",
    "load_sam_generator",
    "read_voxel_cloud",
    "run_pipeline",
]

RESOLUTION = 0.3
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


def _effective_resolution(xyz: np.ndarray) -> float:
    """Base raster resolution, coarsened so neither axis exceeds the cap."""
    extent = xyz.max(axis=0) - xyz.min(axis=0)
    res = RESOLUTION
    for axis_extent in extent[:2]:
        if axis_extent > 0:
            res = max(res, float(axis_extent) / settings.max_raster_px)
    return float(res)


def run_pipeline(input_path: Path, job_dir: Path, progress: Progress) -> dict:
    import laspy
    import rasterio
    from rasterio.transform import from_origin

    job_dir.mkdir(parents=True, exist_ok=True)
    source = str(input_path)

    # --- preview: streaming voxel read, elevation view shown immediately --
    progress("preview", 5, "reading file")
    cloud_data = read_voxel_cloud(input_path, settings.max_points)
    xyz = np.asarray(cloud_data.xyz, dtype=np.float64)
    rgb = np.asarray(cloud_data.rgb)
    classes = np.asarray(cloud_data.classes, dtype=np.uint8)
    total = cloud_data.total_points
    if total == 0 or len(xyz) == 0:
        raise ValueError("LAS file contains no points")
    progress("preview", 10, f"read {total} points, {len(xyz)} in voxels")
    _export_view(xyz, xyz[:, 2] - xyz[:, 2].min(), classes, {}, job_dir,
                 "preview", source)
    progress("preview", 15, f"preview ready ({len(xyz)} points)")

    color_scale = 65535.0 if rgb.size and rgb.max() > 255 else 255.0
    points = np.column_stack((xyz, rgb.astype(np.float64) / color_scale))

    raster_resolution = _effective_resolution(xyz)

    # --- ground: CSF filter, true height above ground -----------------------
    progress("ground", 20, "ground filtering (CSF)")
    lidar = SamLidar(resolution=raster_resolution)
    cloud, non_ground, ground = lidar.csf(points)
    non_ground = np.asarray(non_ground, dtype=np.int64)
    ground = np.asarray(ground, dtype=np.int64)
    ground_z = xyz[ground, 2] if len(ground) else np.empty(0)
    dtm_median = float(np.median(ground_z)) if len(ground_z) else float(xyz[:, 2].min())
    height_agl = np.clip(xyz[:, 2] - dtm_median, 0, None)
    _export_view(xyz, height_agl, classes, {}, job_dir, "ground", source)
    progress("ground", 35, f"ground: {len(ground)}, above ground: {len(non_ground)}")

    # --- raster: top-view image of the non-ground cloud ---------------------
    progress("raster", 40, "top-view raster")
    view = TopView()
    raster_cloud = cloud if len(cloud) else points
    image = view.cloud_to_image(raster_cloud, raster_resolution)
    transform = from_origin(float(raster_cloud[:, 0].min()),
                            float(raster_cloud[:, 1].max()),
                            raster_resolution, raster_resolution)
    raster_path = job_dir / "raster.tif"
    labels_path = job_dir / "labels.tif"
    with rasterio.open(raster_path, "w", driver="GTiff", width=image.shape[1],
                       height=image.shape[0], count=3, dtype="uint8",
                       transform=transform) as dst:
        dst.write(np.moveaxis(image, -1, 0))
    progress("raster", 50, f"raster {image.shape[1]}x{image.shape[0]}")

    # --- segment: SAM automatic masks, degenerate-filtered, painted ---------
    progress("segment", 55, "SAM instance segmentation")
    generator = None
    with runtime.lock:
        try:
            generator = runtime.ensure_sam()
            masks = generator.generate(image)
        finally:
            runtime.release_sam()
            # Drop the local reference at release: otherwise the generator (and
            # its ViT-B weights) stay resident through the LAS write below.
            del generator
    progress("segment", 70, "painting masks")
    area_limit = 0.5 * image.shape[0] * image.shape[1]
    kept = []
    for mask in masks or []:
        segmentation = np.asarray(mask["segmentation"]).astype(bool)
        if segmentation.shape != image.shape[:2]:
            continue
        area = int(segmentation.sum())
        if 0 < area < area_limit and float(mask.get("predicted_iou", 1.0)) <= 1.0:
            kept.append((area, segmentation))
    labels = np.zeros(image.shape[:2], dtype=np.int32)
    # Large masks painted first so smaller masks win overlaps.
    for index, (_, segmentation) in enumerate(sorted(kept, key=lambda m: -m[0])):
        labels[segmentation] = index + 1
    with rasterio.open(labels_path, "w", driver="GTiff", width=labels.shape[1],
                       height=labels.shape[0], count=1, dtype="int32",
                       transform=transform) as dst:
        dst.write(labels, 1)

    # --- back to 3D: segmented LAS + segmented view ---------------------------
    if len(cloud):
        ids, _, _ = lidar.segment(
            cloud, view=view, image_path=str(raster_path),
            labels_path=str(labels_path), image_exists=True, label_exists=True)
        seg = np.full(len(points), -1, dtype=np.int32)
        seg[non_ground] = np.asarray(ids, dtype=np.int32)
    else:
        seg = np.full(len(points), -1, dtype=np.int32)
    codes = np.zeros(len(points), dtype=np.uint8)
    for sid in np.unique(seg):
        if sid > 0:
            codes[seg == sid] = np.argmax(
                np.bincount(classes[seg == sid], minlength=256))
    segment_count = int(len(np.unique(seg[seg > 0])))

    header = laspy.LasHeader(point_format=7, version="1.4")
    header.scales = cloud_data.scales
    header.offsets = cloud_data.offsets
    final = laspy.LasData(header)
    final.xyz = xyz
    colors = np.clip(np.rint(points[:, 3:6] * color_scale), 0, 65535).astype(np.uint16)
    final.red, final.green, final.blue = colors.T
    final.classification = classes
    final.add_extra_dim(laspy.ExtraBytesParams(name="segment_id", type=np.int32))
    final.segment_id = seg
    final.add_extra_dim(laspy.ExtraBytesParams(name="segment_class", type=np.uint8))
    final.segment_class = codes
    segmented_path = job_dir / "segmented.las"
    tmp = job_dir / "segmented.tmp.las"
    final.write(str(tmp))
    os.replace(tmp, segmented_path)

    _export_view(xyz, height_agl, classes,
                 {"segment_id": seg, "segment_class": codes},
                 job_dir, "segment", str(segmented_path))
    progress("segment", 85, f"{segment_count} segments")

    # --- meta: tile facts from the segmented LAZ + top-view render ----------
    # Meta failure propagates: store._run_job records it as the job error.
    progress("meta", 90, "tile summary")
    # render.png comes from render_laz (not the SAM TopView raster above):
    # its row=(y-ymin)/res geometry is the one polygon masks assume, and
    # the shared render_resolution keeps mask and image aligned.
    extent_m = (float(xyz[:, 0].max() - xyz[:, 0].min()),
                float(xyz[:, 1].max() - xyz[:, 1].min()))
    render_laz(segmented_path, job_dir / "render.png",
               resolution=render_resolution(extent_m))
    meta = extract_tile_meta(segmented_path)
    save_tile_meta(meta, job_dir / "meta", segmented_path.stem)
    summary = {
        "points_total": int(total),
        "points_view": int(len(xyz)),
        "voxel_size": float(cloud_data.voxel_size),
        "raster_resolution": float(raster_resolution),
        "segments": segment_count,
        "segment_count": segment_count,
        "chm_max": float(meta.chm_max),
    }
    (job_dir / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")
    progress("meta", 100, "ready")
    return summary
