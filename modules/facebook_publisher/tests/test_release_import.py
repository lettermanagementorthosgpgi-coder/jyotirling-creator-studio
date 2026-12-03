from zipfile import ZipInfo

from app.release_import import _safe_info


def test_release_package_member_paths_are_safe():
    assert _safe_info(ZipInfo("short_01.mp4"))
    assert not _safe_info(ZipInfo("../outside.mp4"))
    assert not _safe_info(ZipInfo("folder\\\\outside.mp4"))
