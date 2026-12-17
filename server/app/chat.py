"""Flan-T5 reader: facts prompt (+ optional caption) -> short answer.

Text-only successor of the reference ``vlm/infer.py:LidarVLM.answer``:
BLIP lives in ``app.caption`` and is loaded separately (and lazily).
On CPU the T5 weights are dynamically INT8-quantized at load.
"""

from __future__ import annotations

from .answer import format_answer
from .config import settings


def compose_text(caption: str | None, prompt: str) -> str:
    """Reader input: optional image caption first, then the facts and question."""
    if not caption:
        return prompt.strip()
    return f"Image caption: {caption.strip()}\n{prompt.strip()}"


def trim_to_token_budget(text: str, count_tokens, max_tokens: int) -> str:
    """Drop segment lines, then shrink the question, so the tail always survives.

    Character budgets do not bound tokens: dense text tokenizes far smaller than
    Latin text. This keeps the facts and the question, and never lets the
    tokenizer's right-side truncation eat the question.
    """
    lines = text.splitlines()
    if len(lines) < 2:
        raise ValueError(f"text does not fit in {max_tokens} tokens")
    head, tail = lines[:-2], lines[-2:]
    question = tail[0]

    while len(head) > 1 and count_tokens("\n".join(head + tail)) > max_tokens:
        head.pop()
    while count_tokens("\n".join(head + tail)) > max_tokens:
        words = question.split()
        if len(words) <= 2:
            raise ValueError(f"facts do not fit in {max_tokens} tokens")
        question = " ".join(words[:-1])
        tail = [question, tail[1]]

    return "\n".join(head + tail)


def _resolve_device(device: str | None) -> str:
    device = (device or "cpu").strip().lower()
    if device == "auto":
        import torch

        return "cuda" if torch.cuda.is_available() else "cpu"
    return device


def quantize_decoder_int8(model):
    """Dynamic INT8 on the decoder Linear layers only; encoder + lm_head stay FP32.

    Measured on the fact-set eval (trees tile, 8 scored): quantizing the
    encoder (alone or with the decoder) drops accuracy to 4/8 and quantizing
    the whole model to 3/8, while decoder-only INT8 keeps 8/8 — same as FP32
    Flan-T5-base. Per spec, layers that break accuracy stay FP32.
    """
    import torch

    model.decoder = torch.quantization.quantize_dynamic(
        model.decoder, {torch.nn.Linear}, dtype=torch.qint8
    )
    return model


class FlanReader:
    """Flan-T5-base (INT8 on CPU) answering from a facts prompt."""

    def __init__(self, tokenizer, model, device: str = "cpu") -> None:
        import torch

        self.tokenizer = tokenizer
        self.model = model
        self.device = device
        self.torch = torch

    @classmethod
    def load(cls, device: str = "cpu", model_id: str | None = None) -> "FlanReader":
        import torch
        from transformers import T5ForConditionalGeneration, T5TokenizerFast

        resolved = _resolve_device(device)
        model_id = model_id or settings.text_model
        tokenizer = T5TokenizerFast.from_pretrained(model_id)
        model = T5ForConditionalGeneration.from_pretrained(model_id)
        if resolved == "cpu":
            model = quantize_decoder_int8(model)
        model.to(resolved).eval()
        return cls(tokenizer, model, resolved)

    def answer(self, prompt: str, caption: str | None = None) -> str:
        text = trim_to_token_budget(
            compose_text(caption, prompt),
            lambda candidate: len(self.tokenizer(candidate)["input_ids"]),
            512,
        )
        tokens = self.tokenizer(text, return_tensors="pt")
        tokens = {k: v.to(self.device) for k, v in tokens.items()}
        with self.torch.inference_mode():
            output = self.model.generate(**tokens, max_new_tokens=32)
        raw = self.tokenizer.decode(output[0], skip_special_tokens=True).strip()
        return format_answer(raw)
