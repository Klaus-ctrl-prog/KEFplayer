"""Check delay units, the sample rate boundary and unexpected APO gains."""

import pytest

from kefplayer.dsp import Profile, parse_apo
from kefplayer.streaming_dsp import StreamingProfile


def test_delay_in_milliseconds_is_applied_to_right_channel_only():
    profile = Profile.from_dict({"preamp_db": 0, "channels": {"R": {"delay_ms": 50}}})
    assert StreamingProfile(profile, 48000, 2).delay_samples == [0, 2400]


def test_apo_high_pass_rejects_explicit_gain():
    with pytest.raises(ValueError, match="Gain"):
        parse_apo("Filter 1: ON HP Fc 80 Hz Gain 3 dB Q 0.707")


def test_zero_sample_rate_rejected_even_without_filters():
    with pytest.raises(ValueError, match="fs"):
        StreamingProfile(Profile(), 0, 2)
