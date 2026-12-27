"""Synthetic excerpts and prearranged answers. No physical output."""

import io
import json
from dataclasses import replace

import numpy as np
import pytest
import soundfile as sf

from kefplayer import compare, dsp, hearing, true_peak


def filtered():
    return dsp.Profile(filters=[dsp.Filter("PK", 440, -6)])


@pytest.fixture
def pair(tone_factory):
    return hearing.prepare(tone_factory("demo"), filtered())


@pytest.mark.parametrize("rate", [44100, 48000, 96000])
def test_verified_final_bytes(tone_factory, rate):
    source = tone_factory("source", fs=rate, amp=0.95, seconds=1.1)
    original = source.read_bytes()
    pair = hearing.prepare(source, filtered())
    assert pair.current(source, filtered()) and pair.a.eq != pair.b.eq
    assert not pair.current(source, dsp.Profile())
    levels = []
    for clip in (pair.a, pair.b):
        f = io.BytesIO(clip.data)
        assert sf.info(f).subtype == "PCM_24"
        f.seek(0)
        samples, fs = sf.read(f, always_2d=True)
        assert fs == rate and len(samples) == round(pair.duration * fs)
        assert np.all(samples[[0, -1]] == 0)
        assert clip.gain_db <= 0 and dsp.lin_to_db(true_peak.estimate(samples)) <= -1
        levels.append(compare.integrated(samples, fs))
    assert abs(levels[0] - levels[1]) == pair.difference <= 0.01
    assert source.read_bytes() == original
    source.write_bytes(original + b"changed")
    assert not pair.current(source, filtered())


def test_silent_short_and_neutral(tone_factory, tmp_path):
    source = tmp_path / "silent.flac"
    sf.write(source, np.zeros(48000), 48000)
    with pytest.raises(ValueError, match="hörbarer"):
        hearing.prepare(source, filtered())
    with pytest.raises(ValueError, match="Sekunde"):
        hearing.prepare(tone_factory("short", seconds=0.3), filtered())
    with pytest.raises(ValueError, match="Profil"):
        hearing.prepare(tone_factory("normal"), dsp.Profile())


def test_reject_failed_measurement_after_write(tone_factory, monkeypatch):
    real = compare._write_checked

    def change(path, samples, rate):
        r = real(path, samples, rate)
        if path.name == "B.wav":
            r["lufs_after"] += 0.02
        return r

    monkeypatch.setattr(compare, "_write_checked", change)
    with pytest.raises(ValueError, match="0,01 LU"):
        hearing.prepare(tone_factory("tone"), filtered())


def test_reject_bad_pair(pair):
    replace(pair, b=replace(pair.b, lufs=pair.a.lufs + 0.0099)).validate()
    for changes in (
        dict(lufs=pair.a.lufs + 0.0101),
        dict(lufs=np.nan),
        dict(gain_db=0.001),
        dict(peak_dbtp=-0.999),
        dict(data=b"missing"),
        dict(eq=pair.a.eq),
    ):
        with pytest.raises(ValueError):
            replace(pair, b=replace(pair.b, **changes)).validate()


def test_no_without_complete_playback(pair, tmp_path):
    s = hearing.Listening.create(pair, tmp_path)
    s.blind(True)
    s.paused = True
    with pytest.raises(ValueError):
        s.choose("A", object())
    s.paused = False
    with pytest.raises(ValueError):
        s.answer("B")
    with pytest.raises(ValueError):
        s.reveal("gleich")
    s.choose("A", object())
    with pytest.raises(ValueError):
        s.finished("X")
    assert s.invalid and s.hits is None


def test_bind_one_device_and_identical_control(pair, tmp_path):
    same = replace(pair, b=replace(pair.a, eq=not pair.a.eq))
    s = hearing.Listening.create(same, tmp_path)
    with pytest.raises(ValueError, match="identisch"):
        s.blind(True)
    assert s.choose("ohne", object()).eq is False
    with pytest.raises(ValueError, match="Empfänger"):
        s.choose("mit", object())
    assert s.invalid


@pytest.mark.parametrize("delete", [True, False])
def test_log_missing_or_modified(pair, tmp_path, delete):
    s = hearing.Listening.create(pair, tmp_path)
    if delete:
        s.journal.unlink()
    else:
        s.journal.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Protokoll"):
        s.blind()
    assert s.invalid and s.hits is None


@pytest.mark.parametrize("score", [8, 11, 12, 16])
def test_random_and_recognized(pair, tmp_path, monkeypatch, score):
    # Known assignment for the test only. Guessing A on a balanced schedule gives 8.
    keys = "AB" * 8
    sequence = iter(keys)
    monkeypatch.setattr(hearing.secrets, "choice", lambda _: next(sequence))
    s = hearing.Listening.create(pair, tmp_path)
    device = object()
    s.blind(True)
    for i, key in enumerate(keys):
        with pytest.raises(ValueError):
            s.answer("A")
        for label in "ABX" if i == 0 else "X":
            clip = s.choose(label, device)
            expected = key if label == "X" else label
            assert clip is (pair.a if expected == "A" else pair.b)
            s.finished(label)
        answer = "A" if score == 8 else key if i < score else ("A" if key == "B" else "B")
        s.answer(answer)
        assert s.heard == {"A", "B"} and s.hits is None
    with pytest.raises(ValueError):
        s.reveal()
    for row in s.journal.read_text("utf8").splitlines():
        entry = json.loads(row)
        assert entry["difference_lu"] <= 0.01
        assert not {"eq", "hits", "solutions", "sha256", "gain_db", "source"} & entry.keys()
    s.reveal("gleich")
    assert s.hits == score and s.preference == "gleich"
    assert json.loads(s.journal.read_text("utf8").splitlines()[-1])["hits"] == score
    with pytest.raises(ValueError):
        s.answer("A")


@pytest.mark.parametrize("section,start", [("begin", 0), ("middle", 7), ("end", 14), ("auto", 7)])
def test_cap_and_rematch(tone_factory, section, start, tmp_path):
    source = tone_factory("long", seconds=24, fs=44100)
    prof = filtered()
    prof.channels[0] = dsp.ChannelSpec(delay_ms=50)
    full = hearing.prepare(source, prof, section)
    assert full.duration == 20
    with pytest.raises(ValueError, match="zehn"):
        hearing.Listening.create(full, tmp_path).blind(True)
    short = hearing.prepare(source, prof, section, abx=True)
    assert short.duration == 10 and short.start == start
    assert full.start <= short.start <= full.start + 10
    levels = []
    for clip in (short.a, short.b):
        y, rate = sf.read(io.BytesIO(clip.data), always_2d=True)
        assert len(y) == rate * 10
        assert np.all(y[[0, -1]] == 0)
        levels.append(compare.integrated(y, rate))
    assert abs(levels[0] - levels[1]) == short.difference <= 0.01


def test_wait_for_references_and_repeat(pair, tmp_path):
    s = hearing.Listening.create(pair, tmp_path)
    renderer = object()
    s.blind(True)
    for label in "BA":
        with pytest.raises(ValueError, match="A und B"):
            s.choose("X", renderer)
        s.choose(label, renderer)
        s.finished(label)
    for i in range(2):
        expected = s._keys[i]
        for label in "XABX":
            clip = s.choose(label, renderer)
            if label == "X":
                assert clip is (pair.a if expected == "A" else pair.b)
            s.finished(label)
        s.answer("B")
        assert s.heard == {"A", "B"} and s.hits is None
