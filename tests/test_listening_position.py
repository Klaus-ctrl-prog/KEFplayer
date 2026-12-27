"""Synthetic, time-aligned transfer paths. Never select a real measurement here."""

import numpy as np
import pytest
import soundfile as sf
from scipy.signal import fftconvolve

from kefplayer import compare


def seat(stereo, left, right, sub_left, sub_right):
    # Four coherent paths at one microphone. Each sub path includes its routing gain.
    return sum(
        fftconvolve(stereo[:, channel], response) for channel, response in enumerate((left, right))
    ) + sum(
        fftconvolve(stereo[:, channel], response)
        for channel, response in enumerate((sub_left, sub_right))
    )


def test_same_electrical_loudness_different_room(tmp_path):
    fs = 48000
    t = np.arange(2 * fs) / fs
    low = 0.1 * np.sin(2 * np.pi * 80 * t)
    high = 0.1 * np.sin(2 * np.pi * 1600 * t)
    x = np.column_stack([low + high, low - high])
    y = np.column_stack([low * 0.2 + high, low * 0.2 - high])
    stage = tmp_path / "electrical"
    stage.mkdir()
    info, delta = compare._matched_wavs([x, y], fs, stage, 0)
    assert delta <= 0.01
    paths = np.zeros((4, 260))
    paths[0, 20], paths[0, 218] = 0.6, 0.2
    paths[1, 38], paths[1, 204] = 0.4, -0.1
    paths[2:, 65:245] = 0.35 / 180
    originals = []
    for label in ("A", "B"):
        data, _ = sf.read(stage / (label + ".wav"), always_2d=True)
        p = tmp_path / (label + ".flac")
        sf.write(p, np.asarray(seat(data, *paths)), fs, subtype="PCM_24")
        originals.append(p)
    raw = [p.read_bytes() for p in originals]
    result = compare.match_copies(originals[0], originals[1], tmp_path / "copies")
    assert abs(result["original_delta_lu"]) > 0.1
    assert [p.read_bytes() for p in originals] == raw
    assert result["difference_lu"] <= 0.01
    assert all(v["total_db"] <= 0 and v["estimated_dbtp"] <= -1 for v in result["files"].values())
    assert set(p.name for p in (tmp_path / "copies").iterdir()) == {"A.wav", "B.wav"}
    with pytest.raises(ValueError):
        compare.match_copies(originals[0], originals[1], tmp_path / "copies")


def test_equal_inputs_and_wrong_rate(tone_factory, tmp_path):
    p = tone_factory("original", seconds=1.2)
    out = tmp_path / "copies"
    result = compare.match_copies(p, p, out)
    assert result["difference_lu"] == result["original_delta_lu"] == 0
    assert (out / "A.wav").read_bytes() == (out / "B.wav").read_bytes()
    wrong = tmp_path / "bad"
    with pytest.raises(ValueError):
        compare.match_copies(p, tone_factory("other", fs=32000), wrong)
    assert not wrong.exists()


def test_sub_polarity_and_channel_order():
    x = np.array([[1.0, -1.0], [0.0, 0.0]])
    assert np.allclose(seat(x, [1], [1], [1], [1]), 0)
    assert np.allclose(seat(x, [1], [1], [1], [-1]), [2, 0])
    assert np.allclose(seat(x, [1], [0], [0], [0]), [1, 0])
