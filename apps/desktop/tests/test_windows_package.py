from zipfile import ZipFile

import pytest

from scripts.package_windows_check import FILES, ROOT, package


def test_bundle(tmp_path):
    out = tmp_path / "check.zip"
    source = ROOT / "apps/desktop"
    package(source, out)
    with ZipFile(out) as archive:
        assert set(archive.namelist()) == {
            "account.py",
            "api_client.py",
            "main.py",
            "staging.py",
            "workers.py",
            "studio.qss",
            "requirements.txt",
            "check-windows.cmd",
        }
        assert archive.testzip() is None
        for name in FILES:
            assert archive.read(name) == (source / name).read_bytes()
        command = archive.read("check-windows.cmd")
        assert b"QT_QPA_PLATFORM=windows" in command
        assert b"staging.py --check" in command


def test_refuse_symlink(tmp_path):
    for name in FILES:
        (tmp_path / name).touch()
    secret = tmp_path / ".env"
    secret.touch()
    (tmp_path / "main.py").unlink()
    try:
        (tmp_path / "main.py").symlink_to(secret)
    except OSError:
        pytest.skip("Symlink creation unavailable")
    with pytest.raises(ValueError):
        package(tmp_path, tmp_path / "check.zip")
