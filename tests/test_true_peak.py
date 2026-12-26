"""Spitzen vor Quantisierung. Keine Lautsprecher und kein echtes Radio nötig."""
from io import BytesIO
from unittest.mock import Mock

import numpy as np
import pytest
import soundfile as sf

from kefplayer import audio, cli, dsp
from kefplayer.player import Player, read_track
from kefplayer.radio_pipeline import RadioPipeline
from kefplayer.wavstream import pack_s24le


def _signal():
    x = np.tile([0.78, 0.78, -0.78, -0.78], 100)
    return np.column_stack([x, -x / 4])


@pytest.mark.parametrize("bits", [16, 24, 32])
@pytest.mark.parametrize("fs", [44100, 48000])
def test_samples_below_limit_need_shared_attenuation(tmp_path, bits, fs):
    source = tmp_path / "in.wav"
    sf.write(source, _signal(), fs, subtype="PCM_24")
    profile = dsp.Profile(preamp_db=-0.01)
    report = audio.process_file(
        source, tmp_path / "out", profile, bits=bits, fmt="WAV", dither=False
    )
    assert report["peak_in_dbfs"] < -2
    assert report["guard_gain_db"] < -1
    tp = report["true_peak"]
    assert tp["before_dbtp"] > 0 and tp["reserve_db"] == 0.70
    assert tp["after_dbtp"] == pytest.approx(dsp.lin_to_db(1 - 2.0 ** (1 - bits)) - .70)
    assert tp["before_dbtp"] + report["guard_gain_db"] == pytest.approx(tp["after_dbtp"])
    got, rate = sf.read(report["dst"])
    assert rate == fs
    x, _ = sf.read(source)
    exp = x * dsp.db_to_lin(profile.preamp_db + report["guard_gain_db"])
    np.testing.assert_allclose(got, exp, rtol=0, atol=2.0 ** -bits)
    assert dsp.lin_to_db(np.max(np.abs(got))) == pytest.approx(
        report["peak_out_dbfs"], abs=0.0003
    )


def test_neutral_and_float_unchanged(tmp_path):
    source = tmp_path / "in.wav"
    sf.write(source, _signal(), 44100, subtype="PCM_24")
    ref = sf.read(source, dtype="int32")[0]
    rep = audio.process_file(source, tmp_path / "out", dsp.Profile())
    np.testing.assert_array_equal(sf.read(rep["dst"], dtype="int32")[0], ref)
    assert not rep.get("true_peak") and rep["guard_gain_db"] == 0
    source = tmp_path / "float.wav"
    sf.write(source, _signal(), 44100, subtype="FLOAT")
    rep = audio.process_file(source, tmp_path / "out", dsp.Profile(preamp_db=6), fmt="WAV")
    assert np.max(sf.read(rep["dst"])[0]) > 1
    assert rep["guard_gain_db"] == 0


def test_player_reports_estimate_without_opening_renderer(tmp_path, capsys):
    source = tmp_path / "in.wav"
    sf.write(source, _signal(), 48000, subtype="PCM_24")
    p = Player(Mock(), Mock(), dsp.Profile(preamp_db=-0.01), on_event=cli._print_event)
    p._cache = tmp_path / "cache"
    result = p._prepare(0, read_track(source))
    assert result.report["true_peak"]["after_dbtp"] <= -0.7
    assert "Schätzung" in capsys.readouterr().out
    direct = Player(Mock(), Mock())._prepare(1, read_track(source))
    assert direct.path == source and direct.report is None


def test_radio_reports_but_preserves_samples_and_resets_per_decoder():
    x = _signal().astype("<f4")
    pipe = RadioPipeline(None, dsp.Profile(), block_frames=3)
    pipe.ring.put = Mock()
    assert pipe._pump(BytesIO(x.tobytes())) == "eof"
    assert pipe.stats().true_peak_estimate_dbtp > 0
    actual = b"".join(c.args[0] for c in pipe.ring.put.call_args_list)
    assert actual == pack_s24le(x)[0]
    assert pipe._pump(BytesIO((x * 0.01).tobytes())) == "eof"
    assert pipe.stats().true_peak_estimate_dbtp < -35


@pytest.mark.parametrize("length", [1, 3, 10, 11, 12, 97, 65537])
def test_meter_matches_whole_signal_including_end(length):
    from scipy.signal import upfirdn

    from kefplayer.true_peak import FIR, PeakMeter, estimate

    x = np.random.default_rng(983).uniform(-1, 1, (length, 2))
    ref = max(np.abs(x).max(), np.abs(upfirdn(FIR, x, up=4, axis=0)).max())
    assert estimate(x) == pytest.approx(ref, abs=2e-14)
    m = PeakMeter(2)
    for block in np.array_split(x, 13):
        m.feed(block)
    assert m.finish() == pytest.approx(ref, abs=2e-14)


def test_no_level_increase_and_no_attenuation_if_unneeded():
    for signal in (np.zeros((1, 2)), _signal() * .05, np.empty((0, 2))):
        out, info = dsp.apply_source(signal, 48000, dsp.Profile(preamp_db=-1), ceiling=1)
        assert info["guard_gain_db"] == 0 and info["true_peak"]["after_dbtp"] < -20
        np.testing.assert_allclose(out, signal * dsp.db_to_lin(-1))


def test_threshold_equality_is_not_an_overload():
    x = np.array([[dsp.db_to_lin(-0.7)]])
    profile = dsp.Profile(channels={0: dsp.ChannelSpec(delay_ms=1)}, preamp_db=0)
    y, info = dsp.apply_source(x, 48000, profile, ceiling=1)
    assert info["guard_gain_db"] == 0 and y[-1, 0] == x[0, 0]
    _, info = dsp.apply_source(x * 1.001, 48000, profile, ceiling=1)
    assert info["guard_gain_db"] == pytest.approx(-dsp.lin_to_db(1.001))


def test_display_shows_same_estimate_for_file_and_player():
    from kefplayer.gui import controller, viewmodel

    rec = dict(
        event="track_processed", preamp_db=-1.0, guard_gain_db=-1.5,
        true_peak=dict(before_dbtp=.8, after_dbtp=-.7, reserve_db=.7),
    )
    done = controller.Msg("process_item", dict(index=0, ok=True, report=rec))
    first = viewmodel.log_line(done)
    assert first.startswith("Datei 1,")
    for text in (first, viewmodel.log_line(controller.Msg("player_event", dict(event=rec)))):
        assert "Schätzung +0.80 -> -0.70 dBTP" in text and "-1.500 dB" in text


def test_inter_sample_reference_and_filter_coefficients():
    import hashlib

    from kefplayer.true_peak import FIR, estimate

    # Reference table as little-endian float64, independent of block partitioning.
    assert hashlib.sha256(FIR.astype("<f8").tobytes()).hexdigest() == (
        "f52bbe522206878269e4eb08b72397f4a94eecb30b61e23d32d77b82ec11e812"
    )
    # One or two samples at EOF. An estimate cut off at the last input would miss the peak.
    assert estimate(np.array([[1.0]])) == 1.0
    assert estimate(np.array([[1.0], [1.0]])) == pytest.approx((6388 + 3810) / 8192)
    with pytest.raises(ValueError):
        estimate(np.array([[np.inf]]))
