"""Regression test for #69: installing the pinned binary works when the system temp directory and
$HERMES_ROOT are on different filesystems (os.replace cannot cross them)."""

import errno
import os
import tempfile
from pathlib import Path

import pytest
from conftest import CACHE, ROOT

from annotary_hermes import install


def test_install_binary_cross_device_replace(monkeypatch):
    monkeypatch.delenv("TMPDIR", raising=False)
    monkeypatch.setattr(tempfile, "tempdir", None)
    monkeypatch.delenv(install.DEV_BINARY_ENV, raising=False)
    with tempfile.TemporaryDirectory(dir=ROOT) as local_tmp:
        tmp_dev = os.stat(tempfile.gettempdir()).st_dev
        root_dev = os.stat(local_tmp).st_dev
        if tmp_dev == root_dev:
            pytest.skip(f"needs two filesystems, both on dev {tmp_dev} (the next test simulates it)")
        root = Path(local_tmp) / "hermes"
        root.mkdir()
        res = install.install_binary(root=root, cache_dir=CACHE)
        assert res["ok"] is True


def test_install_binary_stages_on_the_destination_filesystem(tmp_path, monkeypatch):
    """The same failure on one filesystem: os.replace refuses any source outside the bin folder."""
    monkeypatch.delenv(install.DEV_BINARY_ENV, raising=False)
    root = tmp_path / "hermes"
    root.mkdir()
    real_replace = os.replace

    def same_fs_only(src, dst):
        if not Path(src).resolve().is_relative_to(Path(dst).resolve().parent):
            raise OSError(errno.EXDEV, "Invalid cross-device link", str(src))
        return real_replace(src, dst)

    monkeypatch.setattr(install.os, "replace", same_fs_only)
    res = install.install_binary(root=root, cache_dir=CACHE)
    assert res["ok"] is True
    assert sorted(p.name for p in install.bin_dir(root).iterdir()) == ["SHA256", "annotary"]
