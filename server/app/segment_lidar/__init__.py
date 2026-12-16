"""Public API for segment-lidar.

Vendored verbatim from segment-lidar 0.3.0 (BSD-3-Clause).
Copyright (c) 2023, University of Liege - Author: Anass Yarroudh
(ayarroudh@uliege.be), Geomatics Unit of ULiege. See the upstream
repository (https://github.com/Yarroudh/segment-lidar) for the full
license text.

Scope in this application: only SamLidar.csf(), SamLidar.segment()
label transfer, and TopView are consumed. The vendored SamLidar model
helpers (SAM 1 / gated SAM 3 via Hugging Face) are intentionally unused.
App SAM inference is segment-anything ViT-B loaded at app level from
settings.sam_checkpoint / settings.sam_device (plan Task 4, samload.py),
not by SamLidar.
"""

from .samlidar import SamLidar
from .view import PinholeView, TopView

__all__ = ["SamLidar", "TopView", "PinholeView"]
