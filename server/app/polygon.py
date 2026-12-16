"""Segment polygon masks, rasterised to ViT patch tokens.

Phase 1 (no training): a clicked segment becomes a pixel mask in the
rendered top-view image, then a binary mask over ViT patch tokens.
The caption decoder cross-attends only to unmasked tokens.
No selection means the whole-image polygon: mask all ones.
"""

from pathlib import Path

import laspy
import numpy as np
from PIL import Image


def segment_mask_from_laz(laz_path: Path, segment_id: int,
                          resolution: float = 0.1) -> np.ndarray:
    """Pixel mask (H, W) of one segment, in render_laz() image geometry."""
    las = laspy.read(str(laz_path))
    if "segment_id" not in las.point_format.dimension_names:
        raise ValueError(f"{laz_path} has no segment_id dimension")
    xyz = np.asarray(las.xyz, dtype=float)
    segment = np.asarray(las.segment_id)
    sel = segment == segment_id
    if not sel.any():
        raise ValueError(f"segment {segment_id} not found in {laz_path}")

    xmin, ymin = xyz[:, 0].min(), xyz[:, 1].min()
    width = int(np.ceil((xyz[:, 0].max() - xmin) / resolution)) + 1
    height = int(np.ceil((xyz[:, 1].max() - ymin) / resolution)) + 1
    col = np.clip(((xyz[sel, 0] - xmin) / resolution).astype(int), 0, width - 1)
    row = np.clip(((xyz[sel, 1] - ymin) / resolution).astype(int), 0, height - 1)

    mask = np.zeros((height, width), dtype=bool)
    mask[row, col] = True
    return mask


def patch_token_mask(mask: np.ndarray, proc_height: int, proc_width: int,
                     patch_size: int) -> np.ndarray:
    """Downsample a pixel mask to one bool per ViT patch (row-major).

    A patch is kept when any resized mask pixel inside it is set.
    Falls back to the single best-covered patch so the token set is
    never empty.
    """
    resized = Image.fromarray((mask.astype(np.uint8) * 255)).resize(
        (proc_width, proc_height), Image.NEAREST)
    arr = np.asarray(resized, dtype=float) / 255.0
    grid_h, grid_w = proc_height // patch_size, proc_width // patch_size
    arr = arr[:grid_h * patch_size, :grid_w * patch_size]
    coverage = arr.reshape(grid_h, patch_size, grid_w, patch_size).mean(axis=(1, 3))
    keep = coverage > 0
    if not keep.any():
        keep.flat[int(np.argmax(coverage))] = True
    return keep.ravel()
