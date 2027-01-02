"""L+R of identical inputs relative to two copies of the louder branch."""
import cmath
import math

from scipy import signal


HZ = 76.32
ADVICE_DB = .5


def sum_loss(profile, rate):
    response = []
    for ch in (0, 1):
        samples = round(profile.channel_delay_ms(ch) * rate / 1000.)
        h = cmath.rect(10 ** (profile.channel_gain_db(ch) / 20),
                       -2 * math.pi * HZ * samples / rate)
        if ch in profile.channels:
            for fl in profile.channels[ch].filters:
                h *= signal.sosfreqz(fl.sos(rate), worN=[HZ], fs=rate)[1][0]
        if profile.fir:
            taps = profile.fir.taps(ch, rate)
            h *= signal.freqz(taps, worN=[HZ], fs=rate)[1][0]
        response.append(h)
    ref = 2 * max(map(abs, response))
    if ref < 1e-10:
        return 0.
    return -20 * math.log10(max(abs(sum(response)) / ref, 1e-12))


def advice(profile, rate):
    try:
        loss = sum_loss(profile, rate)
    except ValueError:
        # Playback checks availability and refuses mismatched filters.
        return ""
    if loss < ADVICE_DB:
        return ""
    value = "über 60" if loss > 60 else f"{loss:.1f}".replace(".", ",")
    return f"L/R bei {rate / 1000:g} kHz · Sub-Summe bei 76 Hz etwa {value} dB schwächer (Mono)."
