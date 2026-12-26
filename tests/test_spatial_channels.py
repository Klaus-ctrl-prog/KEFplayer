"""Spatial channel declaration, unmarked APO profiles and mono expansion."""

import numpy as np
import pytest
import soundfile as sf

from kefplayer import cli, dsp

TAG = "# Spatial-Analyzer APO v1 channels=LR L=1 R=1"
LEFT = "Channel: L\nFilter 1: ON PK Fc 1000.00 Hz Gain -3.00 dB Q 1.000\n"
RIGHT = "Channel: R\nFilter 1: ON PK Fc 4000.00 Hz Gain -5.00 dB Q 1.000\n"
PRE = "Preamp: -1.00 dB\n"
BOTH = PRE + TAG + "\n" + LEFT + RIGHT


@pytest.mark.parametrize(
    "bad",
    [
        BOTH.replace(LEFT, ""),
        BOTH.replace(RIGHT, ""),
        BOTH.replace("Channel: R\n", ""),
        BOTH.replace("Channel: L\n", ""),
        BOTH.replace("ON PK", "OFF PK", 1),
        BOTH.replace("R=1", "R=2"),
        BOTH.replace("channels=LR", "channels=R"),
        BOTH.replace("v1", "v2"),
        BOTH.replace(" L=1", ""),
        BOTH.replace("Analyzer", "Analyser"),
        BOTH.replace(TAG, TAG + "\n" + TAG),
        BOTH.replace("Channel: R", "Channel: R\nChannel: R"),
        BOTH.replace("Channel: R", "Channel: ALL"),
        BOTH.replace(LEFT + RIGHT, RIGHT + LEFT),
        BOTH.replace(PRE, ""),
        BOTH + "Delay: 5 ms\n",
    ],
)
def test_invalid_declaration_or_profile_rejected(bad):
    with pytest.raises(ValueError, match="Spatial"):
        dsp.parse_apo(bad)


def test_legacy_and_declared_one_sided():
    assert not dsp.parse_apo(PRE + LEFT + RIGHT).notes
    assert any("nur Kanal L" in s for s in dsp.parse_apo(PRE + LEFT).notes)
    assert any("nur Kanal R" in s for s in dsp.parse_apo(RIGHT).notes)
    assert not dsp.parse_apo(PRE + LEFT.replace("Channel: L\n", "")).notes
    one = PRE + "# Spatial-Analyzer APO v1 channels=R L=0 R=1\n" + RIGHT
    assert set(dsp.parse_apo(one).channels) == {1}
    assert not dsp.parse_apo(one).notes
    assert not dsp.parse_apo(BOTH.replace("\n", "\r\n")).notes


def test_mono_and_stereo_batch(tmp_path, capsys):
    stereo, mono = tmp_path / "stereo.wav", tmp_path / "mono.wav"
    profile, folder = tmp_path / "eq.txt", tmp_path / "out"
    profile.write_text(BOTH, encoding="utf8")
    x = np.zeros(4800)
    x[500] = 0.25
    sf.write(mono, x, 48000)
    sf.write(stereo, np.column_stack((x, x)), 48000)
    opts = ["--profile", str(profile), "--format", "wav", "--bits", "32", "--out", str(folder)]
    assert cli.main(["process", str(stereo), str(mono), *opts]) == 0
    assert "Mono" in capsys.readouterr().err
    y, fs = sf.read(folder / mono.name)
    assert fs == 48000 and y.shape == (len(x), 2)
    assert np.array_equal(y, sf.read(folder / stereo.name)[0])
    assert np.all(np.isfinite(y)) and np.max(abs(y)) < 1
    assert not np.any(y[:500]) and not np.any(y[-500:])
    response = 20 * np.log10(abs(np.fft.rfft(y, axis=0)) / 0.25)
    assert response[100, 0] == pytest.approx(-4, abs=0.001)
    assert response[400, 1] == pytest.approx(-6, abs=0.001)
    profile.write_text(BOTH.replace(RIGHT, ""), encoding="utf8")
    bad = tmp_path / "bad"
    assert cli.main(["process", str(stereo), *opts[:-1], str(bad)]) == 2
    assert not list(bad.glob("*.wav"))


@pytest.mark.parametrize("fs", [44100, 48000])
def test_mono_delay_gain_and_headroom(fs):
    p = dsp.Profile(channels={
        0: dsp.ChannelSpec(gain_db=-2, delay_ms=1),
        1: dsp.ChannelSpec(gain_db=5, delay_ms=3),
    })
    x = np.zeros((fs, 1))
    x[400] = 0.875
    out, info = dsp.apply_profile(x, fs, p)
    assert out.shape == (fs + round(.003 * fs), 2)
    pre = p.auto_preamp_db(2, fs)
    assert info["preamp_db"] == pre <= -5
    for ch, gain in enumerate((-2, 5)):
        n = 400 + round((1, 3)[ch] * fs / 1000)
        assert np.flatnonzero(out[:, ch]).tolist() == [n]
        assert out[n, ch] == pytest.approx(.875 * 10 ** ((gain + pre) / 20))
    assert abs(out).max() < 1
    assert any("Mono" in w for w in info["warnings"])


def test_unused_channel_definition_keeps_mono():
    p = dsp.Profile(channels={1: dsp.ChannelSpec()})
    x = np.arange(50, dtype=float)[:, None] / 50
    out, info = dsp.apply_profile(x, 48000, p)
    np.testing.assert_array_equal(x, out)
    assert not info["warnings"]
