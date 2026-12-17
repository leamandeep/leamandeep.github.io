"""Decoder-only INT8 scope guard (encoder INT8 measured to break fact accuracy)."""
import torch

from app.chat import quantize_decoder_int8


class _FakeT5(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder = torch.nn.Linear(4, 4)
        self.decoder = torch.nn.Sequential(torch.nn.Linear(4, 4))
        self.lm_head = torch.nn.Linear(4, 4)


def test_quantize_decoder_only():
    model = _FakeT5()
    out = quantize_decoder_int8(model)
    assert isinstance(out.decoder[0], torch.ao.nn.quantized.dynamic.Linear)
    assert isinstance(out.encoder, torch.nn.Linear)
    assert not isinstance(out.encoder, torch.ao.nn.quantized.dynamic.Linear)
    assert isinstance(out.lm_head, torch.nn.Linear)
    assert not isinstance(out.lm_head, torch.ao.nn.quantized.dynamic.Linear)
