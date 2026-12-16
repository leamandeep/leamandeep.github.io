"""RGB top-view rasterization for the vision encoder."""

from pathlib import Path

import laspy
import numpy as np
from PIL import Image

from .meta import rgb_to_8bit

RENDER_MAX_PX = 2048
RENDER_BASE_RESOLUTION = 0.1


def render_resolution(extent_m: tuple[float, float],
                      max_px: int = RENDER_MAX_PX) -> float:
    """Resolution shared by the pipeline render and the caption mask.

    Coarsened from the 0.1 m base so the longest axis fits ``max_px``.
    Both ``render_laz`` (pipeline ``render.png``) and
    ``polygon.segment_mask_from_laz`` (ask route) must use this one
    resolution for an extent, or the mask will not align with the image.
    """
    longest = max(extent_m)
    if longest <= 0:
        return RENDER_BASE_RESOLUTION
    return max(RENDER_BASE_RESOLUTION, longest / max_px)


def render_top_view(xyz: np.ndarray, rgb: np.ndarray, resolution: float = 0.1) -> np.ndarray:
    """Rasterize points to an RGB image, highest point wins each pixel."""
    xyz = np.asarray(xyz, dtype=float)
    if resolution <= 0:
        raise ValueError("resolution must be positive")
    if len(xyz) == 0:
        raise ValueError("empty point cloud")
    rgb = rgb_to_8bit(rgb)

    xmin, ymin = xyz[:, 0].min(), xyz[:, 1].min()
    width = int(np.ceil((xyz[:, 0].max() - xmin) / resolution)) + 1
    height = int(np.ceil((xyz[:, 1].max() - ymin) / resolution)) + 1
    col = np.clip(((xyz[:, 0] - xmin) / resolution).astype(np.int64), 0, width - 1)
    row = np.clip(((xyz[:, 1] - ymin) / resolution).astype(np.int64), 0, height - 1)
    flat = row * width + col

    order = np.lexsort((xyz[:, 2], flat))
    winners = order[np.r_[flat[order][1:] != flat[order][:-1], True]]

    image = np.zeros((height, width, 3), dtype=np.uint8)
    image[row[winners], col[winners]] = rgb[winners]
    return image


def save_png(image: np.ndarray, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(image).save(path)
    return path


def render_laz(laz_path: Path, out_path: Path, resolution: float | None = None):
    """Render a LAZ to PNG; returns the image and its extent in metres.

    Geometry is row=(y-ymin)/resolution, col=(x-xmin)/resolution -- the
    same geometry ``polygon.segment_mask_from_laz`` assumes. When
    ``resolution`` is None it is derived via :func:`render_resolution`.
    """
    las = laspy.read(str(laz_path))
    xyz = np.asarray(las.xyz, dtype=float)
    rgb = rgb_to_8bit(np.column_stack([las.red, las.green, las.blue]))
    extent = (float(xyz[:, 0].max() - xyz[:, 0].min()), float(xyz[:, 1].max() - xyz[:, 1].min()))
    if resolution is None:
        resolution = render_resolution(extent)
    image = render_top_view(xyz, rgb, resolution=resolution)
    save_png(image, out_path)
    return image, extent
