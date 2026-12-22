"""Startwege aus dem Windows-Paket ohne Wiedergabe oder Netzwerkanfragen."""

import pytest

from kefplayer import cli
from kefplayer.gui import __main__ as gui
from tools.windows import kefplayer_portable


@pytest.mark.parametrize(
    "args,expected",
    [
        ([], []),
        (["gui"], []),
        (["--no-dpi"], ["--no-dpi"]),
        (["--selftest"], ["--selftest"]),
        (["gui", "--selftest"], ["--selftest"]),
    ],
)
def test_gui_start(monkeypatch, args, expected):
    calls = []

    def start(argv):
        calls.append(argv)
        return 7

    monkeypatch.setattr(gui, "main", start)
    assert kefplayer_portable.main(args) == 7
    assert calls == [expected]


def test_cli_start(monkeypatch):
    calls = []

    def start(argv):
        calls.append(argv)
        return 9

    args = ["response", "--profile", "Test mit Leerzeichen.json"]
    monkeypatch.setattr(cli, "main", start)
    assert kefplayer_portable.main(args) == 9
    assert calls == [args]
