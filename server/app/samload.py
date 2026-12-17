"""SAM ViT-B loader used as the runtime's default SAM loader.

Callable with no required arguments (``runtime._default_sam_loader`` calls
it bare): device comes from ``settings.sam_device`` (``"auto"`` -> CUDA when
available, else CPU). On CPU the image encoder is dynamically INT8
quantized. When the configured path is missing, the checkpoint is downloaded
from Meta's official CDN; ``SAM_HF_REPO`` overrides with a Hub repo id.
"""

from __future__ import annotations

import os
from pathlib import Path

from .config import settings

# facebook/sam-vit-base on the Hub holds transformers-format weights
# (model.safetensors), NOT the segment-anything .pth — verified 404 live.
# The official segment-anything checkpoint lives at Meta's CDN instead.
SAM_OFFICIAL_URL = "https://dl.fbaipublicfiles.com/segment_anything/sam_vit_b_01ec64.pth"


def _download_official(path: Path) -> Path:
    import shutil
    import urllib.request

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    with urllib.request.urlopen(SAM_OFFICIAL_URL, timeout=300) as response, open(tmp, "wb") as out:
        shutil.copyfileobj(response, out, length=1024 * 1024)
    tmp.replace(path)
    return path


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
    # An explicit SAM_CHECKPOINT env is operator-supplied: trust it as-is.
    if path.exists() and ("vit_b" in path.name or os.environ.get("SAM_CHECKPOINT")):
        return path
    override_repo = os.environ.get("SAM_HF_REPO")
    if override_repo:
        from huggingface_hub import hf_hub_download

        downloaded = hf_hub_download(repo_id=override_repo, filename=path.name)
        return Path(downloaded)
    target = path if "vit_b" in path.name else path.parent / DEFAULT_SAM_FILENAME
    return _download_official(target)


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
