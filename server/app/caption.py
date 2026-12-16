"""BLIP captioner (INT8 on CPU), loaded lazily only for caption requests.

Port of the reference ``vlm/infer.py`` masked-caption path: with a pixel
mask, the caption decoder cross-attends only to encoder patch tokens
inside the mask (stock ``generate`` hardcodes an all-ones mask, so the
masked path drives the text decoder directly).
"""

from __future__ import annotations

import numpy as np

from .config import settings
from .polygon import patch_token_mask


def _resolve_device(device: str | None) -> str:
    device = (device or "cpu").strip().lower()
    if device == "auto":
        import torch

        return "cuda" if torch.cuda.is_available() else "cpu"
    return device


class BlipCaptioner:
    """BLIP-base (INT8 on CPU) captioning a top-view render."""

    def __init__(self, processor, model, device: str = "cpu") -> None:
        import torch

        self.processor = processor
        self.model = model
        self.device = device
        self.torch = torch

    @classmethod
    def load(cls, device: str = "cpu", model_id: str | None = None) -> "BlipCaptioner":
        import torch
        from transformers import BlipForConditionalGeneration, BlipProcessor

        resolved = _resolve_device(device)
        model_id = model_id or settings.caption_model
        processor = BlipProcessor.from_pretrained(model_id)
        model = BlipForConditionalGeneration.from_pretrained(model_id)
        if resolved == "cpu":
            model = torch.quantization.quantize_dynamic(
                model, {torch.nn.Linear}, dtype=torch.qint8
            )
        model.to(resolved).eval()
        return cls(processor, model, resolved)

    def caption(self, image: np.ndarray, mask: np.ndarray | None = None) -> str:
        """Caption the image, or only the masked region when mask is given.

        mask is a bool pixel mask at image resolution. It becomes an
        encoder_attention_mask over ViT patch tokens (CLS always kept),
        so the decoder cross-attends only inside the polygon.
        """
        from PIL import Image

        inputs = self.processor(images=Image.fromarray(image), return_tensors="pt")
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        if mask is None:
            with self.torch.inference_mode():
                output = self.model.generate(**inputs, max_new_tokens=30)
            return self.processor.decode(output[0], skip_special_tokens=True).strip()

        pixel_values = inputs["pixel_values"]
        patch_size = self.model.config.vision_config.patch_size
        patch_mask = patch_token_mask(mask, pixel_values.shape[-2],
                                      pixel_values.shape[-1], patch_size)
        with self.torch.inference_mode():
            embeds = self.model.vision_model(pixel_values=pixel_values)[0]
            if len(patch_mask) != embeds.shape[1] - 1:
                raise ValueError(
                    f"patch mask has {len(patch_mask)} tokens, "
                    f"ViT output has {embeds.shape[1] - 1} patches")
            enc_mask = self.torch.cat([
                self.torch.ones((embeds.shape[0], 1), dtype=self.torch.long),
                self.torch.from_numpy(patch_mask.astype("int64")).unsqueeze(0),
            ], dim=1).to(self.device)
            text_cfg = self.model.config.text_config
            output = self.model.text_decoder.generate(
                input_ids=self.torch.tensor([[text_cfg.bos_token_id]],
                                            device=self.device),
                encoder_hidden_states=embeds,
                encoder_attention_mask=enc_mask,
                eos_token_id=text_cfg.sep_token_id,
                pad_token_id=text_cfg.pad_token_id,
                max_new_tokens=30,
            )
        return self.processor.decode(output[0], skip_special_tokens=True).strip()
