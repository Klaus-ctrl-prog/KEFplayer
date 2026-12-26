"""Only synthetic sources. All output stays inside pytest's temporary directory."""
import hashlib
import json

import numpy as np
import pytest

from kefplayer import audio, cli, compare, dsp


@pytest.mark.parametrize("fs", [44100, 48000, 96000])
def test_reference(fs):
    x = 0.1 * np.sin(2 * np.pi * 1000 * np.arange(fs) / fs)[:, None]
    assert compare.integrated(x, fs) == pytest.approx(-23, abs=.05)
    assert compare.integrated(np.tile(x, (1, 2)), fs) == pytest.approx(-20, abs=.05)


@pytest.mark.parametrize("order", [0, 1])
def test_compare_command(tmp_path, tone_factory, monkeypatch, capsys, order):
    source = tone_factory("generated", seconds=2)
    original = source.read_bytes()
    prof = tmp_path / "demo.json"
    prof.write_text('{"preamp_db": -6}', encoding="utf8")
    out = tmp_path / "new"
    monkeypatch.setattr(compare.secrets, "randbelow", lambda n: order)
    args = ["compare", str(source), "--profile", str(prof), "--out", str(out),
            "--start", "0.25", "--seconds", "1"]
    assert cli.main(args) == 0
    msg = capsys.readouterr().out
    assert "A.wav" in msg and "B.wav" in msg and "-6" not in msg
    report = json.loads((out / "Zuordnung.json").read_bytes())
    assert report["files"]["A.wav"]["profile"] is bool(order)
    assert report["difference_lu"] <= .1
    assert report["start_frame"] == 11025 and report["frames"] == 44100
    for name, v in report["files"].items():
        assert v["total_db"] == pytest.approx(0 if v["profile"] else -6, abs=.001)
        assert v["estimated_dbtp"] <= -1
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == v["sha256"]
        assert audio.probe(out / name).subtype == "PCM_24"
    assert source.read_bytes() == original
    assert cli.main(args) == 2
    assert json.loads((out / "Zuordnung.json").read_bytes()) == report


def test_one_sided_mono_and_gain(tmp_path, tone_factory):
    source = tone_factory("mono", fs=48000, channels=1, amp=.98)
    out = tmp_path / "pair"
    eq = dsp.ChannelSpec(filters=[dsp.Filter("PK", 1000, 3)], delay_ms=.5)
    compare.export_pair(source, out, dsp.Profile(channels={1: eq}, preamp_db=3))
    log = json.loads((out / "Zuordnung.json").read_bytes())
    assert log["channels"] == 2 and log["frames"] == 48024
    assert log["delay_samples"] == [0, 24]
    for name, row in log["files"].items():
        assert row["total_db"] <= 0 and row["estimated_dbtp"] <= -1
        assert row["common_db"] < 0
        y, fs, _ = audio.read_audio(out / name)
        assert fs == 48000 and y.shape == (48024, 2)
        assert np.array_equal(y[:, 0], y[:, 1]) != row["profile"]


@pytest.mark.parametrize("value", [np.zeros((48000, 1)), np.ones((19199, 1)),
                                   np.full((48000, 1), np.nan), np.ones((48000, 3))])
def test_invalid_input(value):
    with pytest.raises(ValueError):
        compare.integrated(value, 48000)


def test_failure_does_not_leave_half_a_pair(tmp_path, monkeypatch, tone_factory):
    source = tone_factory("test")
    out = tmp_path / "pair"
    original = compare._write_checked

    def fail(path, data, rate):
        if path.name == "B.wav":
            raise OSError("full")
        return original(path, data, rate)

    monkeypatch.setattr(compare, "_write_checked", fail)
    with pytest.raises(OSError):
        compare.export_pair(source, out, dsp.Profile())
    assert not out.exists()
    assert list(tmp_path.iterdir()) == [source]
