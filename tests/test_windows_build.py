"""Gegenproben für den Paketbau ohne Downloads oder PyInstaller-Lauf."""

import pytest

pytest.importorskip("tomllib")
from tools.windows import build_windows as build  # noqa: E402


def test_wrong_wheel_digest(tmp_path):
    (tmp_path / "altgraph-0.17.5-py2.py3-none-any.whl").write_bytes(b"invalid")
    with pytest.raises(ValueError, match="matching wheel for altgraph"):
        build.wheels(tmp_path)


@pytest.mark.parametrize("path", ["_internal/privat.json", "_internal/logs/status.txt",
                                  "Wohnzimmer.txt", "_internal/Entwicklung/extra.txt"])
def test_unexpected_files_stop_packaging(tmp_path, path):
    dist = tmp_path / "dist"
    target = tmp_path / "Paket"
    extra = dist / path
    extra.parent.mkdir(parents=True)
    extra.write_bytes(b"test")
    with pytest.raises(ValueError, match="Unexpected build"):
        build.package(dist, target, {})
    assert not target.exists()
