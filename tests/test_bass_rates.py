"""FIR-Freigaben immer für genau die wirksame Rate."""
import hashlib

import numpy as np
import pytest
import soundfile as sf

from kefplayer import dsp
from kefplayer.streaming_dsp import StreamingProfile


def make_profile(folder, h, rate=48000, **extra):
    name = folder / "Bass.wav"
    sf.write(str(name), h, rate, subtype="DOUBLE")
    item = dict(rate=rate, file=name.name, sha256=hashlib.sha256(name.read_bytes()).hexdigest())
    return dsp.Profile.from_dict({"name": "Bass", "fir": [item], **extra}, folder=folder)


def bass():
    i = np.arange(8000)
    a = .002 * np.exp(-i / 1250) * np.cos(2 * np.pi * i * 76 / 48000)
    h = np.column_stack((-a * .43, -a * .56))
    h[0] += [1., .96]
    return h


@pytest.mark.parametrize("rate", [44100, 88200, 96000])
def test_auto(tmp_path, rate):
    profile = make_profile(tmp_path, bass())
    h = profile.fir.at(rate)
    assert h.rate == rate and not h.taps.flags.writeable
    assert len(profile.fir.to_list()) == 1
    assert h is profile.fir.at(rate)
    f = np.arange(20, 200.01, .13)
    for c in (0, 1):
        db = profile.fir.response_db
        assert np.max(abs(db(c, rate, f) - db(c, 48000, f))) < .08


def test_no_unverified_fallback(tmp_path):
    p = make_profile(tmp_path, bass())
    for rate in (32000, 44100.1, 176400, 192000):
        with pytest.raises(ValueError, match="fehlt"):
            StreamingProfile(p, rate, 2)
    h = bass()
    h[-900:] *= 0
    h[31] += .25
    with pytest.raises(ValueError, match="fehlt"):
        make_profile(tmp_path, h).fir.at(44100)
    with pytest.raises(ValueError, match="fehlt"):
        make_profile(tmp_path, bass(), rate=44100).fir.at(48000)
