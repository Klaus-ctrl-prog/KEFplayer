"""FIR-Filter eines Profils. Je Abtastrate eine geprüfte Stereo-WAV neben der Profildatei."""

from __future__ import annotations

import hashlib
import io
from functools import lru_cache
import math
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

MAX_TAPS = 65536
MAX_BYTES = 2 * 1024 * 1024
RATES = (44100, 48000, 88200, 96000, 176400, 192000)
SUBTYPES = ("PCM_24", "PCM_32", "FLOAT", "DOUBLE")
# Rasterdichte gegenüber der Filterlänge. Zwischen zwei Punkten bleibt der Betrag
# des FIR höchstens um den Faktor 1/cos(pi/(2*DICHTE)) höher, hier 0,003 dB.
DICHTE = 64


@dataclass(frozen=True, eq=False)
class Kernel:
    rate: int
    file: str
    sha256: str
    taps: np.ndarray  # (Werte, 2), schreibgeschützt

    def spectrum(self, ch: int) -> tuple[np.ndarray, np.ndarray]:
        """Frequenzen und Betrag auf einem dichten Raster einschließlich 0 Hz und Nyquist."""
        n = max(65536, 2 ** math.ceil(math.log2(DICHTE * len(self.taps))))
        return np.fft.rfftfreq(n, 1 / self.rate), np.abs(np.fft.rfft(self.taps[:, ch], n))


@lru_cache(maxsize=4)
def _bass_rate(base: Kernel, rate: int, limit_db: float) -> Kernel:
    """Only convert a bass correction with a clear direct path at sample zero.

    The direct impulse is kept separate to avoid low-passing music above
    24 kHz, and to avoid losing the leading half of the resampling kernel.
    A common integer delay gives the residual room on both sides.
    """
    common = math.gcd(rate, base.rate)
    up, down = rate // common, base.rate // common
    pad = math.ceil(32 / down) * down
    shift = pad * up // down
    h = base.taps.copy()
    direct = np.zeros(2)
    for ch in range(2):
        high = np.fft.rfft(h[:, ch], 131072)[-8192:]
        direct[ch] = high[-1].real
        if (abs(direct[ch]) < 1e-6
                or np.max(np.abs(high / direct[ch] - 1)) > .03):
            raise ValueError("kein eindeutiger Direktanteil")
    h[0] -= direct
    padded = np.pad(h, ((pad, pad), (0, 0)))
    x = signal.resample_poly(padded, up, down, axis=0, window=("kaiser", 10.0))
    x *= down / up
    x[shift] += direct
    x = x[:MAX_TAPS].copy()
    x.setflags(write=False)
    digest = hashlib.sha256(x.astype("<f8", copy=False).tobytes()).hexdigest()
    result = Kernel(rate, base.file, digest, x)
    # Compare complex pressures on a shared 0.05 Hz grid with the delay removed.
    freq = np.linspace(20., 200., 3601)
    phase = np.exp(2j * np.pi * shift * freq / rate)
    for ch in range(2):
        def band(k, channel=ch):
            return signal.zoom_fft(k.taps[:, channel], [20., 200.], m=len(freq),
                                   fs=k.rate, endpoint=True)
        ref = band(base)
        if np.min(abs(ref)) < 1e-8:
            raise ValueError("Nullstelle im Bass")
        ratio = phase * band(result) / ref
        if (np.max(abs(20 * np.log10(np.maximum(abs(ratio), 1e-12)))) > .08
                or np.max(abs(np.angle(ratio))) > .01):
            raise ValueError("Betrag oder Phase weicht im Bass ab")
        peak = result.spectrum(ch)[1].max() / math.cos(math.pi / (2 * DICHTE))
        if not np.isfinite(peak) or 20 * math.log10(peak) > limit_db:
            raise ValueError("Verstärkung zu hoch")
    return result


@dataclass(frozen=True, eq=False)
class FirSet:
    kernels: dict[int, Kernel]
    limit_db: float = 24.0

    def at(self, fs: float) -> Kernel:
        kernel = self.kernels.get(int(fs)) if float(fs).is_integer() else None
        reason = "Keine geprüfte Umrechnung möglich."
        if kernel is None and fs in (44100, 88200, 96000) and 48000 in self.kernels:
            try:
                return _bass_rate(self.kernels[48000], int(fs), self.limit_db)
            except ValueError as exc:
                reason = f"Umrechnung abgelehnt ({exc})."
        if kernel is None:
            have = ", ".join(str(r) for r in sorted(self.kernels))
            raise ValueError(
                f"FIR-Filter für {fs:g} Hz fehlt (vorhanden: {have} Hz). {reason}"
            )
        return kernel

    def taps(self, ch: int, fs: float) -> np.ndarray:
        if ch not in (0, 1):
            raise ValueError("FIR-Filter gelten nur für L und R")
        return self.at(fs).taps[:, ch]

    def response_db(self, ch: int, fs: float, freqs: np.ndarray) -> np.ndarray:
        _, h = signal.freqz(self.taps(ch, fs), worN=freqs, fs=fs)
        return 20.0 * np.log10(np.maximum(np.abs(h), 1e-12))

    def notes(self) -> list[str]:
        out = [
            "FIR-Filter wirkt auf das gesamte Signal dieses Wegs (PC -> DLNA). "
            "Doppelkorrektur mit Filtern in Lautsprecher oder Subwoofer vermeiden."
        ]
        for rate, k in sorted(self.kernels.items()):
            left, right = (int(np.argmax(np.abs(k.taps[:, c]))) for c in (0, 1))
            if left != right:
                out.append(
                    f"FIR {rate} Hz: Hauptspitze links bei Wert {left}, rechts bei {right}. "
                    "Zeitversatz zwischen den Kanälen prüfen."
                )
        return out

    def to_list(self) -> list[dict]:
        return [
            {"rate": k.rate, "file": k.file, "sha256": k.sha256}
            for _, k in sorted(self.kernels.items())
        ]


def _kernel(entry, folder: Path, limit_db: float) -> Kernel:
    if not isinstance(entry, dict) or set(entry) != {"rate", "file", "sha256"}:
        raise ValueError("Jeder FIR-Eintrag braucht genau rate, file und sha256")
    rate, name, digest = entry["rate"], entry["file"], entry["sha256"]
    if type(rate) is not int or rate not in RATES:
        raise ValueError(f"FIR-Abtastrate nicht unterstützt: {rate!r}")
    if not isinstance(name, str) or not re.fullmatch(r"[\w][\w .+-]*\.wav", name, re.I):
        raise ValueError(f"FIR-Datei muss ein einfacher WAV-Name neben dem Profil sein: {name!r}")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError(f"FIR-Prüfsumme fehlt oder ist unlesbar: {name}")
    with (folder / name).open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError(f"FIR-Datei zu groß: {name}")
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"FIR-Datei verändert, Prüfsumme stimmt nicht: {name}")
    # Dieselben geprüften Bytes dekodieren, die Datei nicht ein zweites Mal öffnen.
    try:
        with sf.SoundFile(io.BytesIO(raw)) as w:
            if w.format not in ("WAV", "WAVEX") or w.subtype not in SUBTYPES:
                raise ValueError(f"FIR-Datei muss WAV mit 24 Bit oder mehr sein: {name}")
            if w.samplerate != rate:
                raise ValueError(f"FIR-Datei hat {w.samplerate} statt {rate} Hz: {name}")
            if w.channels != 2 or not 1 <= w.frames <= MAX_TAPS:
                raise ValueError(f"FIR-Datei braucht L und R mit 1 bis {MAX_TAPS} Werten: {name}")
            taps = w.read(dtype="float64", always_2d=True)
    except sf.LibsndfileError as exc:
        raise ValueError(f"FIR-Datei nicht lesbar: {name}") from exc
    if not np.isfinite(taps).all() or not np.any(taps, axis=0).all():
        raise ValueError(f"FIR-Datei leer oder mit ungültigen Werten: {name}")
    taps.setflags(write=False)
    kernel = Kernel(rate, name, digest, taps)
    # Obere Schranke, auch für Spitzen zwischen den Rasterpunkten.
    top = max(float(kernel.spectrum(ch)[1].max()) for ch in (0, 1))
    top /= math.cos(math.pi / (2 * DICHTE))
    if 20 * math.log10(top) > limit_db:
        raise ValueError(f"FIR-Filter verstärkt um mehr als {limit_db:g} dB: {name}")
    return kernel


def load(entries, folder: Path | None, limit_db: float) -> FirSet:
    if not isinstance(entries, list) or not entries:
        raise ValueError("'fir' muss eine nicht leere Liste sein")
    if folder is None:
        raise ValueError("FIR-Filter lassen sich nur mit der Profildatei laden")
    kernels: dict[int, Kernel] = {}
    for entry in entries:
        k = _kernel(entry, folder, limit_db)
        if k.rate in kernels:
            raise ValueError(f"Doppelter FIR-Filter für {k.rate} Hz")
        kernels[k.rate] = k
    return FirSet(kernels, limit_db)
