"""Offline-Vergleich eines identischen Ausschnitts. Keine Geräteverbindung."""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import tempfile

import numpy as np
from scipy import signal

from . import audio, dsp, true_peak

LIMIT_LU = 0.01
ABX_SECONDS = 10

# ITU-R BS.1770-5, Annex 1, Tables 1 and 2. Filter coefficients for 48 kHz only.
_K = [
    [1.53512485958697, -2.69169618940638, 1.19839281085285, 1, -1.69065929318241, 0.73248077421585],
    [1, -2, 1, 1, -1.99004745483398, 0.99007225036621],
]


def integrated(x: np.ndarray, rate: int) -> float:
    """Gated K-weighted loudness for mono and stereo. Only complete blocks count."""
    if x.ndim != 2 or x.shape[1] not in (1, 2) or rate <= 0 or not np.isfinite(x).all():
        raise ValueError("Endliche Mono- oder Stereodaten erforderlich.")
    if len(x) * 5 < rate * 2:
        raise ValueError("Der Ausschnitt muss mindestens 400 ms lang sein.")
    if rate != 48000:
        g = math.gcd(rate, 48000)
        x = signal.resample_poly(x, 48000 // g, rate // g, axis=0, window=("kaiser", 9))
    power = np.sum(np.square(signal.sosfilt(_K, x, axis=0)), axis=1)
    sums = np.cumsum(np.r_[0.0, power])
    blocks = (sums[19200::4800] - sums[:-19200:4800]) / 19200
    if not np.isfinite(blocks).all():
        raise ValueError("Lautheit außerhalb des Zahlenbereichs.")
    active = blocks[blocks > 10 ** ((-70.0 + 0.691) / 10)]
    if not active.size:
        raise ValueError("Stille oder kein Block oberhalb der Lautheitsschwelle.")
    selected = active[active > active.mean() * 0.1]
    return 10 * math.log10(float(selected.mean())) - 0.691


def _write_checked(path, samples, rate):
    if np.abs(samples).max() >= 1:
        raise ValueError("Überlauf vor der Rundung.")
    audio._write(path, samples, rate, "PCM_24", "WAV", dither=False, seed=0)
    actual, fs, info = audio.read_audio(path)
    if (
        fs != rate
        or info.format != "WAV"
        or info.subtype != "PCM_24"
        or not np.array_equal(actual, np.rint(samples * 2**23) / 2**23)
    ):
        raise ValueError("WAV-Rückprüfung fehlgeschlagen.")
    peak = dsp.lin_to_db(true_peak.estimate(actual))
    if peak > -1.0:
        raise ValueError("Spitzenreserve nach der Ausgabe unterschritten.")
    return {
        "lufs_after": integrated(actual, fs),
        "estimated_dbtp": peak,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def export_pair(
    source: Path, out: Path, profile: dsp.Profile, *, start: float = 0, seconds: float | None = None
) -> None:
    """Prepare, verify and publish both files together, never replacing existing output."""
    if os.path.lexists(out):
        raise ValueError("Für den Vergleich einen neuen Zielordner wählen.")
    with tempfile.TemporaryDirectory(dir=out.parent) as directory:
        stage = Path(directory) / "pair"
        stage.mkdir()
        log = render(source, stage, profile, start=start, seconds=seconds)
        with (stage / "Zuordnung.json").open("x", encoding="utf8") as f:
            json.dump(log, f, ensure_ascii=False, allow_nan=False, indent=2)
        if os.name == "nt":
            os.rename(stage, out)
        else:
            audio._rename_exclusive(stage, out)


def render(
    source: Path,
    stage: Path,
    profile: dsp.Profile,
    *,
    start: float = 0,
    seconds: float | None = None,
    section: str | None = None,
    abx: bool = False,
) -> dict:
    """Render inside a caller-owned private staging directory. Never play anything."""
    if (
        not math.isfinite(start)
        or start < 0
        or (seconds is not None and (not math.isfinite(seconds) or seconds <= 0))
    ):
        raise ValueError("Start und Dauer des Ausschnitts prüfen.")
    x, fs, _ = audio.read_audio(source)
    if x.shape[1] not in (1, 2) or not len(x):
        raise ValueError("Eine nicht leere Mono- oder Stereodatei wählen.")
    if abx and section is None:
        raise ValueError("Für den Hörtest einen Ausschnitt wählen.")
    if section is not None:
        if section not in ("auto", "begin", "middle", "end"):
            raise ValueError("Unbekannter Musikausschnitt.")
        width = min(len(x), 20 * fs)
        if width < fs:
            raise ValueError("Mindestens eine Sekunde Musik auswählen.")
        firsts = [0, (len(x) - width) // 2, len(x) - width]
        if section == "auto":
            # Start with the middle. Only switch if the passage is silent.
            for first in (firsts[1], firsts[0], firsts[2]):
                try:
                    integrated(x[first : first + width], fs)
                except ValueError:
                    continue
                break
            else:
                raise ValueError("Kein hörbarer Ausschnitt für den Vergleich gefunden.")
        else:
            first = firsts[("begin", "middle", "end").index(section)]
        if abx and width > ABX_SECONDS * fs:
            # Stay within the selected passage, including for automatic fallback.
            length = ABX_SECONDS * fs
            last = first + width - length
            middle = (first + last) // 2
            positions = {"begin": first, "middle": middle, "end": last}
            if section == "auto":
                for candidate in (middle, first, last):
                    try:
                        integrated(x[candidate : candidate + length], fs)
                    except ValueError:
                        continue
                    first = candidate
                    break
                else:
                    raise ValueError("Kein hörbarer kurzer Ausschnitt gefunden.")
            else:
                first = positions[section]
            width = length
        start, seconds = first / fs, width / fs
    if start >= len(x) / fs or (seconds is not None and seconds > len(x) / fs):
        raise ValueError("Ausschnitt außerhalb der Datei.")
    first = round(start * fs)
    end = len(x) if seconds is None else first + round(seconds * fs)
    if end > len(x) or first >= end:
        raise ValueError("Ausschnitt außerhalb der Datei.")
    # Keep the filter history. Only the file export extends into the delay tail.
    filtered, info = dsp.apply_source(x, fs, profile)
    ref = np.broadcast_to(x, (len(x), filtered.shape[1]))
    if section is None and end == len(x):
        ref = np.pad(ref, ((0, len(filtered) - len(x)), (0, 0)))
        end = len(filtered)
    pair = [ref[first:end], filtered[first:end]]
    if section is not None:
        # Same soft edges. Include them in the measurement and keep the filter history.
        edge = round(0.015 * fs)
        window = np.ones(len(pair[0]))
        ramp = np.sin(np.linspace(0, np.pi / 2, edge)) ** 2
        window[:edge], window[-edge:] = ramp, ramp[::-1]
        pair = [y * window[:, None] for y in pair]
    order = secrets.randbelow(2)
    results, diff = _matched_wavs(pair, fs, stage, order)
    results["A.wav"]["profile"] = bool(order)
    results["B.wav"]["profile"] = not bool(order)
    log = dict(
        sample_rate=fs,
        start_frame=first,
        frames=end - first,
        bits=24,
        channels=filtered.shape[1],
        profile=profile.to_dict(),
        preamp_db=info["preamp_db"],
        delay_samples=info["delay_samples"],
        difference_lu=diff,
        files=results,
        warnings=info["warnings"],
    )
    return log


def match_copies(first: Path, second: Path, out: Path) -> dict:
    """Match two already aligned anonymous inputs. Preserve A/B order and the originals.

    The custodian keeps the returned report private. Nothing identifying is copied into
    the two PCM files. This function cannot establish acoustic alignment or provenance.
    """
    if os.path.lexists(out):
        raise ValueError("Ziel existiert bereits.")

    def read(path):
        before = path.stat()
        samples, rate, _ = audio.read_audio(path)
        after = path.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError("Quelldatei hat sich verändert.")
        return samples, rate

    a, rate = read(first)
    b, other_rate = read(second)
    if rate != other_rate or a.shape != b.shape or len(a) < rate:
        raise ValueError("Dauer, Abtastrate oder Kanalzahl passen nicht.")
    with tempfile.TemporaryDirectory(dir=out.parent) as directory:
        stage = Path(directory) / "pair"
        stage.mkdir()
        results, diff = _matched_wavs([a, b], rate, stage, 0)
        if os.name == "nt":
            os.rename(stage, out)
        else:
            audio._rename_exclusive(stage, out)
    return {
        "files": results,
        "difference_lu": diff,
        "sample_rate": rate,
        "frames": len(a),
        "channels": a.shape[1],
        "original_delta_lu": results["B.wav"]["lufs_before"] - results["A.wav"]["lufs_before"],
    }


def _matched_wavs(pair, fs, stage, order):
    """Attenuation, headroom, quantisation and final metering for all comparison modes."""
    levels = [integrated(y, fs) for y in pair]
    gains = [min(levels) - level for level in levels]
    peaks = [dsp.lin_to_db(true_peak.estimate(y)) for y in pair]
    # Extra 0.01 dB for rounding. The reconstructed peak is always an estimate.
    shared = min(0.0, -1.01 - max(peaks[i] + gains[i] for i in range(2)))
    if not np.isfinite([*levels, *peaks, *gains, shared]).all():
        raise ValueError("Der digitale Abgleich ist nicht überprüfbar.")
    results: dict = {}
    for j, name in enumerate(("A.wav", "B.wav")):
        i = (j + order) % 2
        gain = gains[i] + shared
        result = _write_checked(stage / name, pair[i] * dsp.db_to_lin(gain), fs)
        results[name] = dict(
            result, lufs_before=levels[i], match_db=gains[i], common_db=shared, total_db=gain
        )
    diff = abs(results["A.wav"]["lufs_after"] - results["B.wav"]["lufs_after"])
    if not math.isfinite(diff) or diff > LIMIT_LU:
        raise ValueError("Lautheitsunterschied nach der Ausgabe über 0,01 LU.")
    return results, diff
