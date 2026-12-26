"""Refusing a hard link must not disable safe creation on FAT-like volumes."""
import errno
import os
from unittest.mock import Mock

import pytest

from kefplayer import audio as files, dsp


def test_export_without_links(tmp_path, monkeypatch, tone_factory):
    fake = Mock(wraps=os, name="posix")
    fake.name = "posix"
    fake.link.side_effect = OSError(errno.EOPNOTSUPP, "hard links unavailable")
    monkeypatch.setattr(files, "os", fake)
    if os.name == "nt":
        # Windows rename enforces the same no-replacement contract as the POSIX flags.
        monkeypatch.setattr(files, "_rename_exclusive", os.rename, raising=False)
    source = tone_factory("test", seconds=0.02)
    folder = tmp_path / "out"
    files.process_file(source, folder, dsp.Profile(), overwrite=False)
    assert (folder / "test.flac").read_bytes().startswith(b"fLaC")
    fake.link.assert_called_once()
    fake.replace.assert_not_called()


@pytest.mark.parametrize("denied", [errno.EPERM, errno.EACCES, errno.ENOTSUP, errno.ENOSYS])
def test_fallback_rejects_late_writer(tmp_path, monkeypatch, denied):
    src, dst = tmp_path / "temp", tmp_path / "ziel-ä"
    src.write_bytes(b"own")

    def denied_link(source, target):
        with dst.open("xb") as f:
            f.write(b"other")
        raise OSError(denied, "no hard links")

    fake = Mock(wraps=os)
    fake.name = "posix"
    fake.link.side_effect = denied_link
    monkeypatch.setattr(files, "os", fake)
    if os.name == "nt":
        monkeypatch.setattr(files, "_rename_exclusive", os.rename)
    with pytest.raises(FileExistsError):
        files.publish_new_file(src, dst)
    assert dst.read_bytes() == b"other"
    assert src.read_bytes() == b"own"
    fake.replace.assert_not_called()


@pytest.mark.parametrize("code", [errno.EIO, errno.EEXIST, errno.ENOSPC, errno.EROFS])
def test_other_failures_do_not_retry(monkeypatch, tmp_path, code):
    fake = Mock(wraps=os)
    fake.name = "posix"
    fake.link.side_effect = OSError(code, "io")
    monkeypatch.setattr(files, "os", fake)
    alternative = Mock()
    monkeypatch.setattr(files, "_rename_exclusive", alternative)
    with pytest.raises(OSError) as error:
        files.publish_new_file(tmp_path / "source", tmp_path / "target")
    assert error.value.errno == code
    alternative.assert_not_called()


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_native_exclusive_flags_and_errno(tmp_path, monkeypatch, platform):
    import ctypes
    import sys

    src = tmp_path / "a"
    dst = tmp_path / "ö"
    left, right = os.fsencode(src), os.fsencode(dst)
    lib = Mock()
    native = lib.renameat2 if platform == "linux" else lib.renamex_np
    args = (-100, left, -100, right, 1) if platform == "linux" else (left, right, 4)
    native.side_effect = [0, -1, -1]
    with monkeypatch.context() as m:
        m.setattr(sys, "platform", platform)
        m.setattr(ctypes, "CDLL", Mock(return_value=lib))
        m.setattr(ctypes, "get_errno", Mock(side_effect=[errno.EEXIST, errno.ENOSPC]))
        files._rename_exclusive(src, dst)
        native.assert_called_once_with(*args)
        with pytest.raises(FileExistsError):
            files._rename_exclusive(src, dst)
        with pytest.raises(OSError) as error:
            files._rename_exclusive(src, dst)
        assert error.value.errno == errno.ENOSPC
        m.setattr(ctypes, "CDLL", Mock(return_value=object()))
        with pytest.raises(OSError) as error:
            files._rename_exclusive(src, dst)
        assert error.value.errno == errno.ENOTSUP


def test_no_truncated_filename(tmp_path):
    with pytest.raises(ValueError):
        files._rename_exclusive("x\0suffix", tmp_path / "target")
