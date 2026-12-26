"""Dateiverarbeitung: lesen, Profil anwenden, als FLAC/WAV schreiben, Format protokollieren.

Quantisierung erfolgt hier selbst (nicht ueber libsndfile-Gleitkomma-Konvertierung), damit ein
neutrales Profil bitgenau durchlaeuft. Ganze Datei liegt als float64 im Speicher.
"""

from __future__ import annotations

import errno
import os
import secrets
import time
import warnings
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

import numpy as np
import soundfile as sf

from . import dsp

class AudioProcessError(Exception):
    """Verarbeitungsfehler mit am Entstehungsort bestimmter Fehlerkategorie."""

    def __init__(self, category: str, message: str):
        super().__init__(message)
        self.category = category


_BITS = {
    "PCM_S8": 8,
    "PCM_U8": 8,
    "PCM_16": 16,
    "PCM_24": 24,
    "PCM_32": 32,
    "FLOAT": 32,
    "DOUBLE": 64,
}


@dataclass(frozen=True)
class AudioInfo:
    format: str
    subtype: str
    bits: int | None
    samplerate: int
    channels: int
    frames: int
    duration_s: float

    def to_dict(self) -> dict:
        return asdict(self)


class InvalidWave(ValueError):
    """The physical file contradicts its WAVE header. Never pass it through."""


def _check_wave(path: str | Path, frames: int, uncompressed: bool) -> None:
    # libsndfile can shorten the reported frame count to the available bytes.
    # Check the original RIFF lengths without allocating the declared chunks.
    with Path(path).open("rb") as stream:
        head = stream.read(12)
        if head[:4] not in (b"RIFF", b"RIFX") or head[8:] != b"WAVE":
            return  # Other containers, including RF64, have different size rules.
        order: Literal["little", "big"] = "little" if head[:4] == b"RIFF" else "big"
        length = int.from_bytes(head[4:8], order)
        physical = os.fstat(stream.fileno()).st_size
        # Streaming writers may not know the RIFF length at the start.
        end = physical if length in (0, 0xFFFFFFFF) else 8 + length
        if end > physical:
            raise InvalidWave("WAV-Datei abgeschnitten. Vollständige Quelle prüfen.")
        alignment = 0
        found = False
        while stream.tell() < end:
            if found and end - stream.tell() < 8:
                break  # Short trailer after a complete data chunk.
            chunk = stream.read(8)
            if len(chunk) != 8:
                raise InvalidWave("WAV-Blockkopf unvollständig.")
            size = int.from_bytes(chunk[4:], order)
            unknown = chunk[:4] == b"data" and size == 0xFFFFFFFF
            if unknown:
                size = end - stream.tell()
            next_offset = stream.tell() + size
            if next_offset > end:
                raise InvalidWave("WAV-Block reicht über das Dateiende hinaus.")
            if chunk[:4] == b"fmt " and size >= 16:
                alignment = int.from_bytes(stream.read(16)[12:14], order)
            if chunk[:4] == b"data":
                if not length and not size:
                    raise InvalidWave("WAV-Datei ohne Größenangaben.")
                if found or (uncompressed and (not alignment or size != frames * alignment)):
                    raise InvalidWave("WAV-Audiodaten und Anzahl der Samples widersprechen sich.")
                if unknown:
                    warnings.warn(
                        "WAV-Datenlänge unbekannt. Vollständigkeit nicht prüfbar.",
                        RuntimeWarning,
                        stacklevel=3,
                    )
                found = True
            stream.seek(next_offset + size % 2)
        if not found:
            raise InvalidWave("WAV-Audiodaten fehlen.")


def probe(path: str | Path) -> AudioInfo:
    try:
        i = sf.info(str(path))
    except sf.LibsndfileError as exc:
        if Path(path).is_file():
            with Path(path).open("rb") as stream:
                head = stream.read(12)
            if head[:4] in (b"RIFF", b"RIFX") and head[8:] == b"WAVE":
                raise InvalidWave("WAV-Datei unlesbar oder unvollständig.") from exc
        raise
    if i.format in ("WAV", "WAVEX"):
        _check_wave(path, i.frames, i.subtype in _BITS)
    return AudioInfo(
        format=i.format,
        subtype=i.subtype,
        bits=_BITS.get(i.subtype),
        samplerate=int(i.samplerate),
        channels=int(i.channels),
        frames=int(i.frames),
        duration_s=float(i.duration),
    )


def read_audio(path: str | Path):
    """Rueckgabe: (data float64 (frames, channels), samplerate, AudioInfo). PCM wird exakt
    skaliert.
    """
    info = probe(path)
    if info.subtype.startswith("PCM"):
        raw, fs = sf.read(str(path), dtype="int32", always_2d=True)
        # libsndfile liefert PCM linksbündig in int32, auch bei 16 und 24 Bit.
        data = raw.astype(np.float64) / 2147483648.0
    else:
        data, fs = sf.read(str(path), dtype="float64", always_2d=True)
        _check_samples(data)
    if int(fs) != info.samplerate or data.shape[1] != info.channels or (
        info.subtype in _BITS and len(data) != info.frames
    ):
        raise ValueError("Gelesene Audiodaten stimmen nicht mit den Dateiangaben überein.")
    return data, int(fs), info


def _check_samples(data: np.ndarray) -> None:
    if not np.isfinite(data).all():
        raise AudioProcessError(
            "source_format", "Audiodatei enthält nicht endliche Samples (NaN/Inf)"
        )


def check_float_original(path: Path) -> None:
    """Auch beim direkten Ausliefern von Float-Dateien defekte Samples vorab erkennen."""
    try:
        with sf.SoundFile(path) as src:
            for block in src.blocks(blocksize=65536, dtype="float64"):
                _check_samples(block)
    except (OSError, sf.LibsndfileError) as exc:
        raise AudioProcessError("source_format", str(exc)) from exc


def choose_output(info: AudioInfo, fmt: str, bits: int | None = None) -> str:
    """Ausgabe-Subtype. Standard: Bittiefe der Quelle (FLAC max. 24 Bit)."""
    fmt = fmt.upper()
    if fmt not in ("FLAC", "WAV"):
        raise ValueError(f"Format muss FLAC oder WAV sein (war {fmt!r})")
    if bits is not None and bits not in (16, 24, 32):
        raise ValueError(f"bits muss 16, 24 oder 32 sein (war {bits})")
    src_bits = info.bits or 24
    if fmt == "FLAC":
        if bits == 32:
            raise ValueError("FLAC unterstuetzt hoechstens 24 Bit")
        want = bits or (16 if src_bits <= 16 else 24)
        return "PCM_16" if want == 16 else "PCM_24"
    if bits is None and info.subtype in ("FLOAT", "DOUBLE"):
        return "FLOAT"
    want = bits or (16 if src_bits <= 16 else min(src_bits, 32))
    return {16: "PCM_16", 24: "PCM_24", 32: "PCM_32"}[want]


def _write(path: Path, data: np.ndarray, fs: int, subtype: str, fmt: str, dither: bool, seed: int):
    if subtype == "FLOAT":
        sf.write(str(path), data.astype(np.float32), fs, subtype="FLOAT", format=fmt)
        return
    bits = _BITS[subtype]
    full = 2.0 ** (bits - 1)
    x = data * full
    if dither:  # TPDF, +-1 LSB
        rng = np.random.default_rng(seed)
        x = x + (rng.random(x.shape) - rng.random(x.shape))
    q = np.clip(np.rint(x), -full, full - 1)
    if bits == 16:
        arr = q.astype(np.int16)
    elif bits == 24:
        arr = (q.astype(np.int64) << 8).astype(np.int32)  # libsndfile erwartet 32-Bit-Skalierung
    else:
        arr = q.astype(np.int32)
    sf.write(str(path), arr, fs, subtype=subtype, format=fmt)


def output_path(
    src: str | Path, dst_dir: str | Path, fmt: str = "FLAC", stem: str | None = None
) -> Path:
    """Zieldatei, die process_file fuer src schreiben wuerde (fuer Vorabpruefungen)."""
    src = Path(src)
    return Path(dst_dir) / f"{stem or src.stem}.{fmt.lower()}"


def process_target_problems(files, targets, *, overwrite: bool) -> list[str]:
    """Vorabpruefung (F-07): eindeutige Zielnamen (ohne Gross-/Kleinschreibung, wie unter Windows),
    Quelle != Ziel,
    vorhandene Zieldateien nur mit overwrite."""
    problems: list[str] = []
    seen: dict[str, Path] = {}
    for f, t in zip(files, targets, strict=False):
        key = os.path.normcase(str(t.resolve() if t.parent.exists() else t)).casefold()
        if key in seen:
            problems.append(f"gleicher Zielname {t.name}: {seen[key]} und {f}")
        else:
            seen[key] = f
        try:
            same = t.exists() and os.path.samefile(f, t)
        except OSError:
            same = False
        if same:
            problems.append(f"Ziel ist die Quelldatei selbst: {f}")
        elif t.exists() and not overwrite:
            problems.append(f"Zieldatei existiert bereits: {t}")
    return problems


def _same_file(a: Path, b: Path) -> bool:
    try:
        return a.exists() and b.exists() and os.path.samefile(a, b)
    except OSError:
        return False


def _rename_exclusive(source: str | Path, target: Path) -> None:
    """Ein einziger Systemaufruf. Ein Platzhalter mit replace wäre austauschbar."""
    import ctypes
    import sys

    src, dst = os.fsencode(source), os.fsencode(target)
    if b"\0" in src or b"\0" in dst:
        raise ValueError("Nullbyte im Dateinamen")
    if sys.platform in ("linux", "darwin"):
        libc = ctypes.CDLL(None, use_errno=True)
        path, flag = ctypes.c_char_p, ctypes.c_uint
        if sys.platform == "linux" and hasattr(libc, "renameat2"):
            rename = libc.renameat2
            rename.argtypes = [ctypes.c_int, path, ctypes.c_int, path, flag]
            rename.restype = ctypes.c_int
            result = rename(-100, src, -100, dst, 1)  # AT_FDCWD, RENAME_NOREPLACE
        elif sys.platform == "darwin" and hasattr(libc, "renamex_np"):
            rename = libc.renamex_np
            rename.argtypes = [path, path, flag]
            rename.restype = ctypes.c_int
            result = rename(src, dst, 4)  # RENAME_EXCL
        else:
            result = None
        if result == 0:
            return
        if result is not None:
            code = ctypes.get_errno()
            raise OSError(code, os.strerror(code), target)
    raise OSError(errno.ENOTSUP, "Sicheres Anlegen fehlt. Anderes Ziel wählen.", target)


def publish_new_file(source: str | Path, target: Path) -> None:
    """Fertige Datei im Zielordner ohne Ersetzen veröffentlichen. Tempname beim Aufrufer."""
    if os.name == "nt":
        os.rename(source, target)
        return
    try:
        os.link(source, target)
    except OSError as exc:
        unsupported = {errno.EPERM, errno.EACCES, errno.ENOTSUP, errno.EOPNOTSUPP, errno.ENOSYS}
        if exc.errno not in unsupported:
            raise
        _rename_exclusive(source, target)


def process_file(
    src: str | Path,
    dst_dir: str | Path,
    profile: dsp.Profile,
    *,
    fmt: str = "FLAC",
    bits: int | None = None,
    dither: bool = True,
    seed: int = 0,
    stem: str | None = None,
    classify_errors: bool = False,
    overwrite: bool = True,
) -> dict:
    """Filtert eine Datei und schreibt sie nach dst_dir. Rueckgabe: Protokoll-Dict.

    Geschrieben wird in eine temporaere Datei im Zielordner, die erst nach erfolgreicher Pruefung
    die Zieldatei
    ersetzt (bei Fehlern bleibt keine halbe Datei). Quelle == Ziel wird immer abgelehnt;
    overwrite=False lehnt
    eine vorhandene Zieldatei ab (FileExistsError bzw. AudioProcessError 'cache_io').
    """
    t0 = time.perf_counter()
    src = Path(src)
    dst_dir = Path(dst_dir)

    try:
        dst_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        if classify_errors:
            raise AudioProcessError("cache_io", str(exc)) from exc
        raise

    dst = output_path(src, dst_dir, fmt, stem)
    try:
        if _same_file(src, dst):
            raise FileExistsError(f"Ausgabe waere die Quelldatei selbst: {dst}")
        if not overwrite and dst.exists():
            raise FileExistsError(f"Ausgabedatei existiert bereits (nicht ueberschrieben): {dst}")
    except FileExistsError as exc:
        if classify_errors:
            raise AudioProcessError("cache_io", str(exc)) from exc
        raise

    try:
        data, fs, info = read_audio(src)
    except AudioProcessError:
        raise
    except (sf.LibsndfileError, InvalidWave) as exc:
        if classify_errors:
            raise AudioProcessError("source_format", str(exc)) from exc
        raise
    except OSError as exc:
        if classify_errors:
            raise AudioProcessError("source_file_access", str(exc)) from exc
        raise
    except Exception as exc:  # noqa: BLE001 - Fehler beim Lesen der Quelldatei
        if classify_errors:
            raise AudioProcessError("processing_error", str(exc)) from exc
        raise

    try:
        subtype = choose_output(info, fmt, bits)
        obits = _BITS[subtype]
        neutral = profile.is_neutral()
        ceiling = None if subtype == "FLOAT" else 1.0 - 2.0 ** -(obits - 1)
        out, pinfo = dsp.apply_source(data, fs, profile, ceiling=ceiling)
        if not np.isfinite(out).all():
            raise ValueError("Nicht endliches Signal nach der Filterung")
        if ceiling is None:
            if pinfo["peak_out"] > float(np.finfo(np.float32).max):
                raise ValueError("Signal außerhalb des darstellbaren FLOAT-Bereichs")
        elif neutral and out.size and (np.max(out) > ceiling or np.min(out) < -1.0):
            # Neutraler DSP bleibt identisch. Nur beim Wechsel auf ein zu kleines
            # PCM-Raster gemeinsam skalieren. Der negative Anschlag -1 ist gültig.
            dsp.limit_peak(out, pinfo, ceiling)
    except Exception as exc:  # noqa: BLE001 - Konfiguration oder Signalverarbeitung
        if classify_errors:
            raise AudioProcessError("processing_error", str(exc)) from exc
        raise

    # Dither nur bei 16 Bit und nur, wenn tatsaechlich neu quantisiert wird
    use_dither = dither and subtype == "PCM_16" and not (neutral and info.bits == 16)
    tmp = dst_dir / f".{dst.name}.{secrets.token_hex(4)}.tmp"
    try:
        try:
            _write(tmp, out, fs, subtype, fmt.upper(), use_dither, seed)
            out_info = probe(tmp)
            # Der Name kann auch nach der Vorprüfung belegt werden.
            if overwrite:
                os.replace(tmp, dst)
            else:
                publish_new_file(tmp, dst)
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
    except (OSError, sf.LibsndfileError) as exc:
        if classify_errors:
            raise AudioProcessError("cache_io", str(exc)) from exc
        raise
    except Exception as exc:  # noqa: BLE001 - unerwarteter Fehler beim Schreiben/Pruefen der Cache-Datei
        if classify_errors:
            raise AudioProcessError("processing_error", str(exc)) from exc
        raise

    return {
        "src": str(src),
        "dst": str(dst),
        "neutral": neutral,
        "profile": profile.name,
        "in": info.to_dict(),
        "out": out_info.to_dict(),
        "preamp_db": pinfo["preamp_db"],
        "peak_in_dbfs": dsp.lin_to_db(pinfo["peak_in"]),
        "peak_out_dbfs": dsp.lin_to_db(pinfo["peak_out"]),
        "guard_gain_db": pinfo["guard_gain_db"],
        "true_peak": pinfo.get("true_peak"),
        "delay_samples": pinfo["delay_samples"],
        "dither": use_dither,
        "warnings": profile.validate() + pinfo["warnings"],
        "elapsed_s": round(time.perf_counter() - t0, 3),
    }
