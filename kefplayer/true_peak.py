"""Four-phase true-peak estimate. Values are relative to digital full scale."""
from __future__ import annotations

import math

import numpy as np

# ITU-R BS.1770-5, Annex 2, example FIR. Each row holds the four phases
# for one tap. Coefficients are exact multiples of 1/8192.
FIR = np.array([
    14, -239, -155, -68,
    90, 240, 271, 122,
    -161, -424, -477, -218,
    272, 730, 832, 390,
    -487, -1364, -1641, -838,
    1125, 3810, 6388, 7964,
    7964, 6388, 3810, 1125,
    -838, -1641, -1364, -487,
    390, 832, 730, 272,
    -218, -477, -424, -161,
    122, 271, 240, 90,
    -68, -155, -239, 14,
]) / 8192.0
FIR.flags.writeable = False
_PHASES = FIR.reshape(-1, 4).T
_HISTORY = _PHASES.shape[1] - 1
RESERVE_DB = 0.70  # Working margin, not a bound on reconstruction error.


class PeakMeter:
    """One continuous segment. Retain 11 samples per channel across block boundaries."""

    def __init__(self, channels: int):
        self._history = np.zeros((_HISTORY, channels))
        self.peak = 0.0

    def feed(self, block: np.ndarray) -> float:
        if not len(block):
            return self.peak
        joined = np.concatenate((self._history, block))
        value = float(np.max(np.abs(block)))
        if not math.isfinite(value):
            raise ValueError("Nicht endliches Signal bei der True-Peak-Schätzung")
        for channel in joined.T:
            for phase in _PHASES:
                y = np.convolve(channel, phase, mode="valid")
                candidate = float(np.max(np.abs(y)))
                if not math.isfinite(candidate):
                    raise ValueError("True-Peak-Schätzung außerhalb des Zahlenbereichs")
                value = max(value, candidate)
        self._history[:] = joined[-_HISTORY:]
        self.peak = max(self.peak, value)
        return self.peak

    def finish(self) -> float:
        """Flush delayed estimates for the last samples without adding audio frames."""
        return self.feed(np.zeros_like(self._history))


def estimate(data: np.ndarray) -> float:
    meter = PeakMeter(data.shape[1])
    for start in range(0, len(data), 65536):
        meter.feed(data[start:start + 65536])
    return meter.finish()


def peak_text(report: dict) -> str:
    tp = report.get("true_peak")
    if not tp:
        return ""
    return (
        f", True-Peak-Schätzung {tp['before_dbtp']:+.2f} -> {tp['after_dbtp']:+.2f} dBTP"
        f", Reserve {tp['reserve_db']:.2f} dB"
        f", Pegeländerung {report['guard_gain_db']:+.3f} dB"
    )
