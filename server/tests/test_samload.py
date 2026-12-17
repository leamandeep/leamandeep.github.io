import types
import sys

import pytest

import app.samload as samload
from app.samload import _ensure_checkpoint


@pytest.fixture
def fake_hub(monkeypatch):
    calls = []

    def hf_hub_download(repo_id, filename):
        calls.append({"repo_id": repo_id, "filename": filename})
        return str(filename) + ".downloaded"

    module = types.ModuleType("huggingface_hub")
    module.hf_hub_download = hf_hub_download
    monkeypatch.setitem(sys.modules, "huggingface_hub", module)
    monkeypatch.delenv("SAM_HF_REPO", raising=False)
    return calls


@pytest.fixture
def fake_official(monkeypatch):
    calls = []

    def _download_official(path):
        calls.append(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"vit-b weights")
        return path

    monkeypatch.setattr(samload, "_download_official", _download_official)
    return calls


def test_default_downloads_official_checkpoint(tmp_path, fake_hub, fake_official):
    result = _ensure_checkpoint(tmp_path / "sam_vit_b.pth")
    assert fake_hub == []
    assert [p.name for p in fake_official] == ["sam_vit_b.pth"]
    assert result == fake_official[0]


def test_override_repo_honors_configured_basename_verbatim(tmp_path, fake_hub, fake_official, monkeypatch):
    monkeypatch.setenv("SAM_HF_REPO", "custom/repo")
    _ensure_checkpoint(tmp_path / "my-ckpt.pth")
    assert fake_hub == [{"repo_id": "custom/repo", "filename": "my-ckpt.pth"}]
    assert fake_official == []


def test_existing_vit_h_file_does_not_short_circuit(tmp_path, fake_hub, fake_official, monkeypatch):
    monkeypatch.delenv("SAM_CHECKPOINT", raising=False)
    existing = tmp_path / "sam_vit_h.pth"
    existing.write_bytes(b"vit-h weights")
    result = _ensure_checkpoint(existing)
    assert fake_hub == []
    assert [p.name for p in fake_official] == ["sam_vit_b_01ec64.pth"]
    assert result != existing


def test_explicit_sam_checkpoint_env_trusted_even_without_vit_b_name(tmp_path, fake_hub, fake_official, monkeypatch):
    existing = tmp_path / "custom.pth"
    existing.write_bytes(b"operator weights")
    monkeypatch.setenv("SAM_CHECKPOINT", str(existing))
    assert _ensure_checkpoint(existing) == existing
    assert fake_hub == []
    assert fake_official == []


def test_existing_vit_b_file_short_circuits(tmp_path, fake_hub, fake_official):
    existing = tmp_path / "sam_vit_b_01ec64.pth"
    existing.write_bytes(b"vit-b weights")
    assert _ensure_checkpoint(existing) == existing
    assert fake_hub == []
    assert fake_official == []
