"""Offline-Gegenproben an der Grenze zwischen Decoder, DSP und Player."""
import json

import numpy as np
import pytest
import soundfile as sf

from kefplayer import audio, cli, dsp, player


@pytest.mark.parametrize("value", [np.nan, np.inf, -np.inf])
@pytest.mark.parametrize("target", ["original", "FLAC", "WAV"])
def test_invalid_float_never_prepared(tmp_path, target, value):
    src = tmp_path / "bad.wav"
    samples = np.full((1000, 2), 0.125)
    samples[725, 0] = value
    sf.write(src, samples, 48000, subtype="FLOAT")
    options = {}
    if target != "original":
        options = dict(profile=dsp.Profile(filters=[dsp.Filter("peq", 1000, -3, 2)]),
                       fmt=target, bits=32 if target == "WAV" else 24)
    p = player.Player(None, None, **options)
    p._cache = tmp_path / "cache"
    with pytest.raises(audio.AudioProcessError, match="endlich") as e:
        p._prepare(1, player.read_track(src))
    assert e.value.category == "source_format"
    assert not list(p._cache.glob("*"))


def test_process_cli_reports_invalid_samples_without_publishing(tmp_path, capsys):
    src = tmp_path / "bad.wav"
    out = tmp_path / "out"
    sf.write(src, np.array([0.1, np.nan]), 48000, subtype="FLOAT")
    assert cli.main(["process", str(src), "--out", str(out)]) == 2
    assert "endlich" in capsys.readouterr().err
    assert not list(out.glob("*"))


def test_float32_overflow_preserves_previous_destination(tmp_path):
    src = tmp_path / "huge.wav"
    sf.write(src, np.array([1e80]), 48000, subtype="DOUBLE")
    out = tmp_path / "out"
    out.mkdir()
    dst = out / src.name
    dst.write_bytes(b"previous")
    with pytest.raises(ValueError, match="FLOAT"):
        audio.process_file(src, out, dsp.Profile(), fmt="WAV")
    assert dst.read_bytes() == b"previous"


@pytest.mark.parametrize("fmt,bits", [("WAV", 16), ("FLAC", 24), ("WAV", 32)])
def test_neutral_overrange_scales_both_channels_once(tmp_path, fmt, bits, capsys):
    src = tmp_path / "float.wav"
    x = np.array([[1.25, 0.125], [-1.125, 0.5], [0.25, -0.625]])
    sf.write(src, x, 48000, subtype="FLOAT")
    rep = audio.process_file(src, tmp_path / "out", dsp.Profile(), fmt=fmt, bits=bits, dither=False)
    y, fs = sf.read(rep["dst"])
    step = 2.0 ** (1 - bits)
    assert fs == 48000
    np.testing.assert_allclose(y, x * ((1 - step) / 1.25), rtol=0, atol=step / 2 + 1e-15)
    assert rep["guard_gain_db"] < 0 and rep["peak_out_dbfs"] <= 0
    assert any("Clipping-Schutz" in w for w in rep["warnings"])
    json.dumps(rep, allow_nan=False)
    cli._print_event({"event": "track_processed", **rep})
    assert "Clipping-Schutz" in capsys.readouterr().out


@pytest.mark.parametrize("bits", [16, 24, 32])
def test_minus_one_is_representable_and_bit_exact(tmp_path, bits):
    src = tmp_path / "rail.wav"
    x = np.array([-1.0, 1 - 2.0 ** (1 - bits), 0.5])
    sf.write(src, x, 48000, subtype=f"PCM_{bits}")
    rep = audio.process_file(src, tmp_path / "out", dsp.Profile(), fmt="WAV")
    assert rep["guard_gain_db"] == 0
    np.testing.assert_array_equal(sf.read(rep["dst"])[0], x)


def test_apo_fraction_and_g4():
    p = dsp.parse_apo("Preamp: -.5 dB\nFilter 1: ON PK Fc 63,5 Hz Gain -.5 dB Q 2")
    assert (p.preamp_db, p.filters[0].fc, p.filters[0].gain_db) == (-0.5, 63.5, -0.5)
    assert (
        dsp.parse_apo("Preamp: 0 dB\nFilter 1: ON PK Fc 1000 Hz Gain -10 dB Q 4").filters[0].fc
        == 1000
    )


@pytest.mark.parametrize(
    "text",
    [
        "Delay: -.5 ms",
        "Delay: 1e1 ms",
        "Preamp: -1 dbx",
        "Preamp: 3 dB\nPreamp: -1 dB",
        "Channel: L\nPreamp: -6 dB",
        "Channel: ALL X",
        "Filter 1: ON PK Fc 1,000 Hz Gain -5 dB Q 2",
        "Filter 1: ON PK Fc 1e3 Hz Gain -5 dB Q 2",
        "Filter 1: ON PK Fc 63 Hz Q 2",
        "Filter 1: ON PK Fc 63 Hz Gain -1 dB Q 2junk",
        "Filter 1: ON PK Fc 63 Hz Gain -1 dB Q 2 Q 3",
    ],
)
def test_no_partial_or_ambiguous_numbers(text):
    with pytest.raises(ValueError, match="Zeile"):
        dsp.parse_apo(text)
