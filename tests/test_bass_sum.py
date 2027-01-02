import pytest

from kefplayer import dsp
from kefplayer.gui import bass_sum
from test_bass_rates import make_profile, bass


@pytest.mark.parametrize("db,ms,loss,flag", [
    (0, 0, 0, False), (-1, 0, .486, False), (-1.1, 0, .533, True),
    (0, 1, .2521, False), (0, 2, 1.0395, True), (-.8, 1, .643, True),
])
def test_model(db, ms, loss, flag):
    p = dsp.Profile(channels={1: dsp.ChannelSpec(gain_db=db, delay_ms=ms)})
    assert bass_sum.sum_loss(p, 48000) == pytest.approx(loss, abs=.003)
    assert bool(bass_sum.advice(p, 48000)) == flag


def test_common_eq_cancels_channel_eq_counts():
    fl = dsp.Filter("PK", bass_sum.HZ, -7, 5)
    p = dsp.Profile(filters=[fl])
    assert not bass_sum.advice(p, 48000)
    p.channels[0] = dsp.ChannelSpec(filters=[fl])
    assert "Sub-Summe" in bass_sum.advice(p, 48000)


def test_common_fir_plus_channel_delay(tmp_path):
    h = bass()
    h[:, 1] = h[:, 0]
    p = make_profile(tmp_path, h)
    assert not bass_sum.advice(p, 44100)
    p.channels[1] = dsp.ChannelSpec(delay_ms=2)
    assert bass_sum.sum_loss(p, 44100) == pytest.approx(1.04, abs=.01)
