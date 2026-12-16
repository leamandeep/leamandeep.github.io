"""RGB top-view rasterization for the vision encoder."""

from pathlib import Path

import laspy
import numpy as np
from PIL import Image

from .meta import rgb_to_8bit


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


def render_laz(laz_path: Path, out_path: Path, resolution: float = 0.1):
    """Render a LAZ to PNG; returns the image and its extent in metres."""
    las = laspy.read(str(laz_path))
    xyz = np.asarray(las.xyz, dtype=float)
    rgb = rgb_to_8bit(np.column_stack([las.red, las.green, las.blue]))
    image = render_top_view(xyz, rgb, resolution=resolution)
    save_png(image, out_path)
    extent = (float(xyz[:, 0].max() - xyz[:, 0].min()), float(xyz[:, 1].max() - xyz[:, 1].min()))
    return image, extent
