"""SAM ViT-B loader used as the runtime's default SAM loader.

Callable with no required arguments (``runtime._default_sam_loader`` calls
it bare): device comes from ``settings.sam_device`` (``"auto"`` -> CUDA when
available, else CPU). On CPU the image encoder is dynamically INT8
quantized. The checkpoint is downloaded via ``huggingface_hub`` when the
configured path is missing; ``SAM_HF_REPO`` overrides the repo id.
"""

from __future__ import annotations

import os
from pathlib import Path

from .config import settings

DEFAULT_SAM_HF_REPO = "facebook/sam-vit-base"


def _resolve_device(requested: str | None) -> str:
    device = (requested or settings.sam_device or "auto").strip().lower()
    if device == "auto":
        import torch

        return "cuda" if torch.cuda.is_available() else "cpu"
    return device


DEFAULT_SAM_FILENAME = "sam_vit_b_01ec64.pth"


def _ensure_checkpoint(path: Path) -> Path:
    # Only an existing file whose name indicates ViT-B weights may be used
    # directly; a leftover ViT-H checkpoint must not enter the vit_b registry.
    if path.exists() and "vit_b" in path.name:
        return path
    from huggingface_hub import hf_hub_download

    override_repo = os.environ.get("SAM_HF_REPO")
    if override_repo:
        repo_id = override_repo
        filename = path.name
    else:
        repo_id = DEFAULT_SAM_HF_REPO
        filename = DEFAULT_SAM_FILENAME
    path.parent.mkdir(parents=True, exist_ok=True)
    downloaded = hf_hub_download(repo_id=repo_id, filename=filename)
    return Path(downloaded)


def load_sam_generator(device: str | None = None):
    """Load a ViT-B SAM automatic mask generator. No required args."""
    import torch
    from segment_anything import SamAutomaticMaskGenerator, sam_model_registry

    resolved = _resolve_device(device)
    checkpoint = _ensure_checkpoint(Path(settings.sam_checkpoint))
    sam = sam_model_registry["vit_b"](checkpoint=str(checkpoint)).to(resolved)
    if resolved == "cpu":
        sam.image_encoder = torch.quantization.quantize_dynamic(
            sam.image_encoder, {torch.nn.Linear}, dtype=torch.qint8
        )
    return SamAutomaticMaskGenerator(
        sam,
        points_per_side=64,
        points_per_batch=64,
        crop_n_layers=1,
        crop_n_points_downscale_factor=2,
        min_mask_region_area=100,
    )
