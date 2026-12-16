from app.segment_lidar import SamLidar, TopView


def test_vendor_public_api():
    assert SamLidar is not None and TopView is not None
    assert hasattr(SamLidar, "csf") and hasattr(SamLidar, "segment")
    assert hasattr(TopView, "cloud_to_image")
