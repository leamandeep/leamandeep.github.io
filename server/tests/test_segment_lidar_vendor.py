import importlib

from app.segment_lidar import SamLidar, TopView


def test_vendor_public_api():
    assert SamLidar is not None and TopView is not None
    assert hasattr(SamLidar, "csf") and hasattr(SamLidar, "segment")
    assert hasattr(TopView, "cloud_to_image")


def test_relative_sam_checkpoint_resolves_under_base_dir(monkeypatch):
    import app.config as config

    monkeypatch.setenv("SAM_CHECKPOINT", "./weights/custom.pth")
    reloaded = importlib.reload(config)
    try:
        assert reloaded.settings.sam_checkpoint == (
            reloaded.BASE_DIR / "weights" / "custom.pth"
        )
    finally:
        monkeypatch.delenv("SAM_CHECKPOINT", raising=False)
        importlib.reload(config)
