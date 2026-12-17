from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _positive(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name, ""))
    except ValueError:
        return default
    return value if value > 0 else default


DEFAULT_ORIGINS = "http://localhost:4321,http://127.0.0.1:4321"


def _origins() -> list[str]:
    raw = os.environ.get("ALLOWED_ORIGINS", DEFAULT_ORIGINS)
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def _data_dir() -> Path:
    raw = Path(os.environ.get("DATA_DIR") or "./data")
    return (raw if raw.is_absolute() else BASE_DIR / raw).resolve()


def _sam_checkpoint() -> Path:
    raw = Path(
        os.environ.get("SAM_CHECKPOINT") or BASE_DIR / "weights" / "sam_vit_h.pth"
    )
    return (raw if raw.is_absolute() else BASE_DIR / raw).resolve()


@dataclass(frozen=True)
class Settings:
    port: int
    max_upload_mb: float
    chunk_mb: float
    data_dir: Path
    allowed_origins: list[str]
    view_max_points: int
    max_points: int
    max_raster_px: int
    sam_checkpoint: Path
    sam_device: str
    model_device: str
    text_model: str
    caption_model: str

    @property
    def max_bytes(self) -> int:
        return int(self.max_upload_mb * 1024 * 1024)

    @property
    def chunk_bytes(self) -> int:
        return int(self.chunk_mb * 1024 * 1024)


settings = Settings(
    port=int(_positive("PORT", 7860)),
    max_upload_mb=_positive("MAX_UPLOAD_MB", 1000),
    chunk_mb=_positive("CHUNK_MB", 8),
    data_dir=_data_dir(),
    allowed_origins=_origins(),
    view_max_points=int(_positive("VIEW_MAX_POINTS", 250000)),
    max_points=int(_positive("MAX_POINTS", 2_000_000)),
    max_raster_px=int(_positive("MAX_RASTER_PX", 2048)),
    sam_checkpoint=_sam_checkpoint(),
    sam_device=os.environ.get("SAM_DEVICE") or "auto",
    model_device=os.environ.get("MODEL_DEVICE") or "auto",
    text_model=os.environ.get("TEXT_MODEL") or "google/flan-t5-base",
    caption_model=os.environ.get("CAPTION_MODEL")
    or "Salesforce/blip-image-captioning-base",
)
