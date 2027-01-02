"""Inter-process handoff without opening a window, sound device or socket."""
import subprocess
import sys

import numpy as np
import pytest
import soundfile as sf

from kefplayer.gui.inbox import Inbox, song
from kefplayer.gui.offline_test import radio_check


def write(folder, name="Titel & Stück.flac"):
    p = folder / name
    sf.write(p, np.zeros((480, 2)), 48000)
    return p


def test_other_process_submits_only_flac(tmp_path):
    songfile = write(tmp_path)
    folder = tmp_path / "inbox"
    primary = Inbox(folder)
    try:
        assert primary.primary
        code = """
from pathlib import Path
import sys
from kefplayer.gui.inbox import Inbox
box = Inbox(Path(sys.argv[1]))
assert not box.primary
box.send(Path(sys.argv[2]))
box.close()
"""
        subprocess.run([sys.executable, "-B", "-c", code, str(folder), str(songfile)],
                       check=True, timeout=20)
        got = []
        primary.poll(got.extend, pytest.fail)
        primary.poll(got.extend, pytest.fail)
        assert got == [songfile]
    finally:
        primary.close()


def test_five_files_and_stale_messages(tmp_path):
    songs = [write(tmp_path, f"Ton-{n}.flac") for n in range(5)]
    a = Inbox(tmp_path)
    try:
        for item in songs:
            b = Inbox(tmp_path)
            try:
                b.send(item)
            finally:
                b.close()
        got = []
        a.poll(got.extend, pytest.fail)
        assert got == songs
        b = Inbox(tmp_path)
        b.send(songs[0])
        b.close()
    finally:
        a.close()
    new = Inbox(tmp_path)
    try:
        assert new.primary
        new.poll(got.extend, pytest.fail)
        assert got == songs
    finally:
        new.close()


def test_no_commands_or_directories(tmp_path):
    a = Inbox(tmp_path)
    try:
        p = write(tmp_path)
        fake = tmp_path / "fake.flac"
        fake.write_text("play")
        for item in [str(fake), "play", "http://example.invalid/x.flac", str(tmp_path),
                     "change\n" + str(p), str(tmp_path / ".." / p.name)]:
            with pytest.raises((ValueError, OSError)):
                song(item)
        for n, value in enumerate((b"play", b"stop", b"x" * 32769, b"\xff")):
            (tmp_path / f"{a.token}-{n}.flacpath").write_bytes(value)
        got, errors = [], []
        a.poll(got.extend, errors.append)
        assert not got and len(errors) == 4
    finally:
        a.close()


def test_package_radio_probe():
    radio_check()
