"""Boundary conditions for filters and for writing complete PCM files."""

from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from kefplayer import audio, dsp


def test_filter_rejects_zero_and_nyquist_but_accepts_maximum_gain():
    with pytest.raises(ValueError):
        dsp.Filter("peq", 0.0, -3.0)
    with pytest.raises(ValueError):
        dsp.Filter("peq", 24000.0, -3.0).sos(48000)
    for gain in (-dsp.MAX_GAIN_DB, dsp.MAX_GAIN_DB):
        assert dsp.Filter("peq", 1000.0, gain).gain_db == gain


def test_unknown_channel_setting_is_not_silently_dropped():
    with pytest.raises(ValueError, match="delay_msec"):
        dsp.Profile.from_dict({"channels": {"R": {"delay_msec": 3}}})


def test_exact_negative_full_scale_and_nearest_sample_rounding(tmp_path):
    source = tmp_path / "quantize.wav"
    levels = np.array([-32768, -100.75, 0, 1.75, 32767])
    sf.write(source, levels / 32768, 48000, subtype="PCM_24")
    report = audio.process_file(
        source, tmp_path / "a" / "b", dsp.Profile(), fmt="WAV", bits=16, dither=False
    )
    actual, fs = sf.read(report["dst"], dtype="int16")
    assert fs == 48000 and not report["dither"]
    np.testing.assert_array_equal(actual, [-32768, -101, 0, 2, 32767])


def test_dither_is_centered_and_uses_the_requested_seed(tmp_path):
    source = tmp_path / "silence.wav"
    sf.write(source, np.zeros(16384), 48000, subtype="PCM_24")
    report = audio.process_file(
        source, tmp_path / "dither", dsp.Profile(), fmt="WAV", bits=16, dither=True, seed=71
    )
    actual, _ = sf.read(report["dst"], dtype="int16")
    assert report["dither"] and abs(float(actual.mean())) < 0.03
    assert set(actual) == {-1, 0, 1}
    rng = np.random.default_rng(71)
    expected = np.rint(rng.random(actual.size) - rng.random(actual.size))
    np.testing.assert_array_equal(actual, expected)


def test_report_describes_actual_output_after_conversion(tmp_path):
    src = tmp_path / "original.wav"
    sf.write(src, np.zeros(40), 48000, subtype="PCM_24")
    dst = tmp_path / "export"
    report = audio.process_file(src, dst, dsp.Profile(), fmt="FLAC", bits=16, stem="output")
    assert Path(report["dst"]) == dst / "output.flac"
    assert report["in"]["subtype"] == "PCM_24"
    assert report["out"] == audio.probe(dst / "output.flac").to_dict()


def test_classify_errors_preserves_directory_and_existing_file_failures(tmp_path):
    src = tmp_path / "source.wav"
    sf.write(src, np.zeros(30), 48000, subtype="PCM_16")
    folder = tmp_path / "folder"
    folder.mkdir()
    existing = folder / src.name
    existing.write_bytes(b"occupied")
    for destination in (src, folder):
        with pytest.raises(audio.AudioProcessError) as error:
            audio.process_file(src, destination, dsp.Profile(), fmt="WAV",
                               overwrite=False, classify_errors=True)
        assert error.value.category == "cache_io"
        assert isinstance(error.value.__cause__, OSError)
    assert existing.read_bytes() == b"occupied"


def test_unexpected_write_failure_is_classified_and_no_temp_file_remains(tmp_path, monkeypatch):
    src = tmp_path / "source.wav"
    sf.write(src, np.zeros(30), 48000, subtype="PCM_16")
    dst = tmp_path / "export"

    def broken(name, *_):
        Path(name).write_bytes(b"incomplete")
        raise RuntimeError("write error")

    monkeypatch.setattr(audio, "_write", broken)
    with pytest.raises(audio.AudioProcessError) as error:
        audio.process_file(src, dst, dsp.Profile(), classify_errors=True)
    assert error.value.category == "processing_error"
    assert isinstance(error.value.__cause__, RuntimeError)
    assert not list(dst.iterdir())


def test_existing_target_stops_before_reading_input(tmp_path, monkeypatch):
    src = tmp_path / "source.wav"
    src.write_bytes(b"unreadable")
    dst = tmp_path / "out"
    dst.mkdir()
    target = dst / "source.flac"
    target.write_bytes(b"existing")
    monkeypatch.setattr(audio, "read_audio", lambda *_: pytest.fail("unexpected read"))
    with pytest.raises(FileExistsError):
        audio.process_file(src, dst, dsp.Profile(), overwrite=False)
    assert target.read_bytes() == b"existing"


def test_concurrent_target_created_by_final_probe_survives(tmp_path, monkeypatch):
    src = tmp_path / "source.wav"
    sf.write(src, np.zeros(100), 48000, subtype="PCM_16")
    dst = tmp_path / "out"
    target = dst / "source.flac"
    probe = audio.probe

    def occupy(path):
        result = probe(path)
        if Path(path).suffix == ".tmp":
            target.write_bytes(b"other")
        return result

    monkeypatch.setattr(audio, "probe", occupy)
    with pytest.raises(FileExistsError):
        audio.process_file(src, dst, dsp.Profile(), overwrite=False)
    assert target.read_bytes() == b"other"
    assert list(dst.iterdir()) == [target]


def test_limit_peak_rejects_zero_ceiling_even_when_silent():
    silence = np.zeros((1, 1))
    info = {"peak_out": 0.0, "guard_gain_db": 0.0, "warnings": []}
    with pytest.raises(ValueError):
        dsp.limit_peak(silence, info, 0.0)
    assert not silence.any() and not info["warnings"]
