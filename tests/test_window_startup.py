"""Windows startup conditions, without Tk windows or discovery."""
from types import SimpleNamespace
import sys

import pytest

from kefplayer.gui import __main__ as gui
from kefplayer.gui import appearance, inbox


@pytest.fixture
def windows(tmp_path, monkeypatch):
    monkeypatch.setattr(gui, "sys", SimpleNamespace(platform="win32", stderr=sys.stderr))
    monkeypatch.setattr(appearance, "preference", lambda: tmp_path / "theme.txt")
    calls = []
    monkeypatch.setattr(gui, "_window", lambda args, box: calls.append((args, box)) or 0)
    return calls


@pytest.mark.parametrize("error", [ValueError, PermissionError])
def test_unavailable_handoff_keeps_window(windows, monkeypatch, error):
    def reject(_):
        raise error("unavailable")

    monkeypatch.setattr(inbox, "Inbox", reject)
    assert gui.main([]) == 0
    assert len(windows) == 1
    args, box = windows[0]
    assert box is None and "Explorer" in args.handoff_note


def test_already_open_visible_no_second_window(windows, monkeypatch):
    from tkinter import messagebox

    notices = []
    closed = []
    secondary = SimpleNamespace(primary=False, close=lambda: closed.append(True))
    monkeypatch.setattr(inbox, "Inbox", lambda _: secondary)
    monkeypatch.setattr(messagebox, "showinfo", lambda title, text: notices.append(text))
    assert gui.main([]) == 0
    assert not windows and closed == [True]
    assert notices == ["RoomEQ-Player ist schon offen."]


def test_queue_silent_when_running(windows, monkeypatch):
    from tkinter import messagebox

    files = []
    secondary = SimpleNamespace(primary=False, close=lambda: None, send=files.append)
    monkeypatch.setattr(inbox, "Inbox", lambda _: secondary)
    monkeypatch.setattr(inbox, "song", lambda x: x)
    monkeypatch.setattr(messagebox, "showinfo", lambda *args: pytest.fail("unexpected dialog"))
    assert gui.main(["--queue", "eins.flac"]) == 0
    assert not windows and files == ["eins.flac"]
