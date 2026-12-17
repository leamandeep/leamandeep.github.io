import sys
import threading
import types

from app.runtime import ModelRuntime, runtime


def test_ensure_flan_unloads_sam():
    rt = ModelRuntime(sam_loader=lambda: "SAM", flan_loader=lambda: "FLAN", blip_loader=lambda: "BLIP")
    assert rt.ensure_sam() == "SAM" and rt.sam_active
    assert rt.ensure_flan() == "FLAN"
    assert not rt.sam_active and rt.status()["sam"] is None and rt.status()["flan"] == "loaded"


def test_at_most_one_resident():
    rt = ModelRuntime(sam_loader=lambda: object(), flan_loader=lambda: object(), blip_loader=lambda: object())
    rt.ensure_blip(); rt.ensure_sam()
    assert sum(v is not None for v in rt.status().values()) == 1


def test_initial_status_all_empty():
    rt = ModelRuntime()
    assert rt.status() == {"sam": None, "flan": None, "blip": None}
    assert not rt.sam_active


def test_release_methods_clear_resident():
    rt = ModelRuntime(sam_loader=lambda: "SAM", flan_loader=lambda: "FLAN", blip_loader=lambda: "BLIP")
    rt.ensure_sam()
    rt.release_sam()
    assert not rt.sam_active and rt.status()["sam"] is None

    rt.ensure_flan()
    rt.release_flan()
    assert rt.status()["flan"] is None

    rt.ensure_blip()
    rt.release_blip()
    assert rt.status()["blip"] is None

    # Releasing when nothing resident is a no-op, not an error.
    rt.release_sam(); rt.release_flan(); rt.release_blip()
    assert rt.status() == {"sam": None, "flan": None, "blip": None}


def test_ensure_is_idempotent_loader_called_once():
    calls = []
    rt = ModelRuntime(sam_loader=lambda: calls.append("sam") or "SAM")
    assert rt.ensure_sam() == "SAM"
    assert rt.ensure_sam() == "SAM"
    assert calls == ["sam"]


def test_ensure_blip_unloads_flan():
    rt = ModelRuntime(flan_loader=lambda: "FLAN", blip_loader=lambda: "BLIP")
    rt.ensure_flan()
    assert rt.ensure_blip() == "BLIP"
    assert rt.status() == {"sam": None, "flan": None, "blip": "loaded"}


def test_lock_is_rlock_and_singleton_exists():
    assert isinstance(runtime.lock, type(threading.RLock()))
    assert runtime.sam_active is False
    assert set(runtime.status()) == {"sam", "flan", "blip"}


def test_default_loader_resolved_lazily(monkeypatch):
    fake_chat = types.ModuleType("app.chat")

    class FlanReader:
        @classmethod
        def load(cls, device=None):
            return ("FLAN", device)

    fake_chat.FlanReader = FlanReader
    monkeypatch.setitem(sys.modules, "app.chat", fake_chat)

    rt = ModelRuntime()  # no loaders injected; import must not happen at init
    from app.config import settings

    assert rt.ensure_flan() == ("FLAN", settings.model_device)
    assert rt.status()["flan"] == "loaded"
    assert settings.model_device == "auto"
