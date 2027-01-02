"""Explorer simulation only. Never import winreg here."""
from contextlib import nullcontext

import pytest
import numpy as np
import soundfile as sf

from kefplayer.gui.inbox import song as argument

from kefplayer.gui import explorer as x


class Registry:
    HKEY_CURRENT_USER = object()
    REG_SZ = 1

    def __init__(self):
        self.rows = {}

    def OpenKey(self, root, path):
        assert root is self.HKEY_CURRENT_USER
        if path not in self.rows:
            raise FileNotFoundError
        return nullcontext(path)

    def CreateKey(self, root, path):
        assert root is self.HKEY_CURRENT_USER and path in (x.KEY, x.COMMAND)
        self.rows[path] = set()
        return nullcontext(path)

    def SetValueEx(self, key, label, reserved, typ, value):
        self.rows[key].add((label, value, typ))

    def QueryInfoKey(self, key):
        return int(key == x.KEY and x.COMMAND in self.rows), len(self.rows[key]), 0

    def EnumKey(self, key, i):
        assert i == 0 and key == x.KEY
        return "command"

    def EnumValue(self, key, i):
        return list(self.rows[key])[i]

    def DeleteKey(self, root, path):
        assert root is self.HKEY_CURRENT_USER
        del self.rows[path]


EXE = r"C:\Mein Player\RoomEQ Player.exe"


def test_opt_in_and_undo():
    r = Registry()
    assert not x.installed(r, EXE) and not r.rows
    x.change(r, EXE, True)
    assert x.installed(r, EXE)
    assert r.rows[x.COMMAND] == {("", f'"{EXE}" gui --queue "%1"', r.REG_SZ)}
    with pytest.raises(ValueError):
        x.change(r, r"C:\andere.exe", False)
    x.change(r, EXE, False)
    assert not r.rows


def test_unknown_data_is_never_removed():
    r = Registry()
    x.change(r, EXE, True)
    r.rows[x.KEY].add(("Fremd", "Daten", 1))
    for state in (False, True):
        with pytest.raises(ValueError):
            x.change(r, EXE, state)
    assert len(r.rows[x.KEY]) == 2 and x.COMMAND in r.rows


def test_failed_write_rollback():
    r = Registry()
    write = r.SetValueEx

    def fail(key, *args):
        if key == x.COMMAND:
            raise OSError
        write(key, *args)

    r.SetValueEx = fail
    with pytest.raises(OSError):
        x.change(r, EXE, True)
    assert not r.rows


def test_queue_only(tmp_path):
    song = tmp_path / "Musik & Ruhe.FLAC"
    sf.write(song, np.zeros((32, 2)), 48000)
    assert argument(str(song)) == song
    for value in (tmp_path, tmp_path / "nicht.flac", "http://station.invalid"):
        with pytest.raises(ValueError):
            argument(str(value))
    for bad in ("player.exe", r"\\host\server\a.exe", r"C:\%1.exe"):
        with pytest.raises(ValueError):
            x.command(bad)
