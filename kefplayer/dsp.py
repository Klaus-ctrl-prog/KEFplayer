"""DSP-Kern: Biquad-Filter, Preamp/Headroom, Profile.

Biquad-Formeln nach dem "Audio EQ Cookbook" (RBJ). Peaking, Lowpass und Highpass
folgen dem Cookbook. Ob die Shelf-Filter bei gleichem Q exakt wie in Equalizer APO
oder REW klingen, ist NICHT verifiziert (unterschiedliche Q-Konventionen moeglich).

Das Standardprofil ist neutral (keine Filter, kein Pegeleingriff).
"""

from __future__ import annotations

import json
import math
from typing import Any
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy import signal

from . import fir as fir_filter
from .input_json import unique_fields
from .true_peak import RESERVE_DB, estimate

SQRT_HALF = math.sqrt(0.5)
MAX_GAIN_DB = 24.0
MAX_CHANNEL_GAIN_DB = 12.0
MAX_DELAY_MS = 50.0
BASS_LIMIT_HZ = 150.0

TYPES = ("peq", "lowshelf", "highshelf", "lowpass", "highpass")
_ALIASES = {
    "peq": "peq", "pk": "peq", "peaking": "peq",
    "lowshelf": "lowshelf", "ls": "lowshelf", "lsc": "lowshelf",
    "highshelf": "highshelf", "hs": "highshelf", "hsc": "highshelf",
    "lowpass": "lowpass", "lp": "lowpass", "lpq": "lowpass",
    "highpass": "highpass", "hp": "highpass", "hpq": "highpass",
}
CHANNEL_INDEX = {"L": 0, "R": 1}


def normalize_type(name: str) -> str:
    key = str(name).strip().lower()
    if key not in _ALIASES:
        raise ValueError(
            f"Unbekannter Filtertyp {name!r}. Erlaubt: {', '.join(sorted(_ALIASES))}"
        )
    return _ALIASES[key]


def db_to_lin(db: float) -> float:
    return 10.0 ** (db / 20.0)


def lin_to_db(x: float) -> float:
    return 20.0 * math.log10(max(x, 1e-12))


@dataclass(frozen=True)
class Filter:
    type: str
    fc: float
    gain_db: float = 0.0
    q: float = SQRT_HALF

    def __post_init__(self):
        object.__setattr__(self, "type", normalize_type(self.type))
        for name in ("fc", "gain_db", "q"):
            if not math.isfinite(float(getattr(self, name))):
                raise ValueError(f"{name} muss eine endliche Zahl sein")
        if self.fc <= 0:
            raise ValueError(f"fc muss > 0 sein (war {self.fc})")
        if self.q <= 0:
            raise ValueError(f"q muss > 0 sein (war {self.q})")
        if abs(self.gain_db) > MAX_GAIN_DB:
            raise ValueError(
                f"|gain_db| darf {MAX_GAIN_DB} dB nicht ueberschreiten (war {self.gain_db})"
            )
        if self.type in ("lowpass", "highpass") and self.gain_db != 0:
            raise ValueError("gain_db ist bei lowpass/highpass nicht zulaessig")

    def sos(self, fs: float) -> np.ndarray:
        """Ein Biquad-Abschnitt als SOS-Zeile [b0 b1 b2 1 a1 a2]."""
        if self.fc >= fs / 2:
            raise ValueError(
                f"fc {self.fc} Hz liegt bei fs={fs} Hz nicht unter Nyquist ({fs / 2} Hz)"
            )
        w0 = 2.0 * math.pi * self.fc / fs
        cosw, sinw = math.cos(w0), math.sin(w0)
        alpha = sinw / (2.0 * self.q)
        A = 10.0 ** (self.gain_db / 40.0)
        t = self.type
        if t == "peq":
            b0, b1, b2 = 1 + alpha * A, -2 * cosw, 1 - alpha * A
            a0, a1, a2 = 1 + alpha / A, -2 * cosw, 1 - alpha / A
        elif t == "lowpass":
            b0, b1, b2 = (1 - cosw) / 2, 1 - cosw, (1 - cosw) / 2
            a0, a1, a2 = 1 + alpha, -2 * cosw, 1 - alpha
        elif t == "highpass":
            b0, b1, b2 = (1 + cosw) / 2, -(1 + cosw), (1 + cosw) / 2
            a0, a1, a2 = 1 + alpha, -2 * cosw, 1 - alpha
        elif t == "lowshelf":
            s = 2.0 * math.sqrt(A) * alpha
            b0 = A * ((A + 1) - (A - 1) * cosw + s)
            b1 = 2 * A * ((A - 1) - (A + 1) * cosw)
            b2 = A * ((A + 1) - (A - 1) * cosw - s)
            a0 = (A + 1) + (A - 1) * cosw + s
            a1 = -2 * ((A - 1) + (A + 1) * cosw)
            a2 = (A + 1) + (A - 1) * cosw - s
        else:  # highshelf
            s = 2.0 * math.sqrt(A) * alpha
            b0 = A * ((A + 1) + (A - 1) * cosw + s)
            b1 = -2 * A * ((A - 1) + (A + 1) * cosw)
            b2 = A * ((A + 1) + (A - 1) * cosw - s)
            a0 = (A + 1) - (A - 1) * cosw + s
            a1 = 2 * ((A - 1) - (A + 1) * cosw)
            a2 = (A + 1) - (A - 1) * cosw - s
        return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]])

    def to_dict(self) -> dict:
        d = {"type": self.type, "fc": self.fc}
        if self.type not in ("lowpass", "highpass"):
            d["gain_db"] = self.gain_db
        d["q"] = self.q
        return d


@dataclass
class ChannelSpec:
    gain_db: float = 0.0
    delay_ms: float = 0.0
    filters: list[Filter] = field(default_factory=list)

    def __post_init__(self):
        self.gain_db = _finite(
            self.gain_db, "gain_db"
        )  # F-18: NaN/Inf/Nicht-Zahlen direkt bei der Konstruktion ablehnen
        self.delay_ms = _finite(self.delay_ms, "delay_ms")
        if abs(self.gain_db) > MAX_CHANNEL_GAIN_DB:
            raise ValueError(
                f"|gain_db| je Kanal max. {MAX_CHANNEL_GAIN_DB} dB (war {self.gain_db})"
            )
        if not 0 <= self.delay_ms <= MAX_DELAY_MS:
            raise ValueError(f"delay_ms muss in 0..{MAX_DELAY_MS} liegen (war {self.delay_ms})")

    def is_neutral(self) -> bool:
        return not self.filters and self.gain_db == 0 and self.delay_ms == 0


def _finite(value, name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} muss eine Zahl sein (war {value!r})")
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} muss eine Zahl sein (war {value!r})") from None
    if not math.isfinite(v):
        raise ValueError(f"{name} muss eine endliche Zahl sein (war {value!r})")
    return v


@dataclass
class Profile:
    name: str = "neutral"
    preamp_db: float | None = None  # None = automatisch (Headroom gegen Clipping)
    filters: list[Filter] = field(default_factory=list)  # gelten fuer alle Kanaele
    channels: dict[int, ChannelSpec] = field(default_factory=dict)  # 0 = L, 1 = R
    notes: list[str] = field(default_factory=list)
    fir: fir_filter.FirSet | None = None  # zusätzlich zu den Filtern, je Abtastrate L und R

    def __post_init__(self):
        if self.preamp_db is not None:  # F-18: auch bei direkter Python-Konstruktion
            self.preamp_db = _finite(self.preamp_db, "preamp_db")

    # ---- Aufbau ---------------------------------------------------------
    def is_neutral(self) -> bool:
        return (
            not self.filters
            and self.fir is None
            and all(c.is_neutral() for c in self.channels.values())
            and self.preamp_db in (None, 0, 0.0)
        )

    def channel_filters(self, ch: int) -> list[Filter]:
        spec = self.channels.get(ch)
        return list(self.filters) + (list(spec.filters) if spec else [])

    def channel_gain_db(self, ch: int) -> float:
        spec = self.channels.get(ch)
        return spec.gain_db if spec else 0.0

    def channel_delay_ms(self, ch: int) -> float:
        spec = self.channels.get(ch)
        return spec.delay_ms if spec else 0.0

    # ---- Frequenzgang, Headroom ------------------------------------------
    def response_db(self, ch: int, fs: float, freqs) -> np.ndarray:
        """Betragsgang des Kanals in dB (ohne Preamp, inkl. Kanalpegel)."""
        freqs = np.asarray(freqs, dtype=float)
        fl = self.channel_filters(ch)
        if fl:
            sos = np.vstack([f.sos(fs) for f in fl])
            _, h = signal.sosfreqz(sos, worN=freqs, fs=fs)
            mag = 20.0 * np.log10(np.maximum(np.abs(h), 1e-12))
        else:
            mag = np.zeros_like(freqs)
        if self.fir is not None:
            mag = mag + self.fir.response_db(ch, fs, freqs)
        return mag + self.channel_gain_db(ch)

    def peak_gain_db(self, ch: int, fs: float) -> float:
        if self.fir is not None:
            return self._fir_peak_gain_db(ch, fs)
        top = fs / 2 * 0.9999
        grid = np.geomspace(5.0, top, 8000)
        extra = [f.fc for f in self.channel_filters(ch) if 0 < f.fc < top]
        if extra:
            grid = np.union1d(grid, np.array(extra))
        return float(np.max(self.response_db(ch, fs, grid)))

    def _fir_peak_gain_db(self, ch: int, fs: float) -> float:
        """Dichtes Raster des FIR, an jedem Punkt mit den übrigen Filtern verrechnet."""
        assert self.fir is not None
        self.fir.taps(ch, fs)  # lehnt fehlende Raten und weitere Kanäle ab
        freqs, mag = self.fir.at(fs).spectrum(ch)
        fl = self.channel_filters(ch)
        peak = -math.inf
        if fl:
            sos = np.vstack([f.sos(fs) for f in fl])
            mag = mag * np.abs(signal.sosfreqz(sos, worN=freqs, fs=fs)[1])
            # Schmale und eng benachbarte Filter liegen zwischen den Rasterpunkten.
            # Um jede Mitte deshalb fein abtasten, Schritt 1/50 der Filterbreite.
            near = np.concatenate([f.fc * (1 + np.linspace(-4, 4, 401) / f.q) for f in fl])
            near = near[(near > 0) & (near < fs / 2)]
            peak = float(np.max(self.response_db(ch, fs, near)))
        peak = max(peak, lin_to_db(float(mag.max())) + self.channel_gain_db(ch))
        return peak - lin_to_db(math.cos(math.pi / (2 * fir_filter.DICHTE)))

    def auto_preamp_db(self, n_channels: int, fs: float) -> float:
        """Preamp, der den hoechsten Betragsgang aller Kanaele auf <= 0 dB bringt."""
        peak = max(self.peak_gain_db(ch, fs) for ch in range(n_channels))
        if peak <= 0:
            return 0.0
        return -math.ceil(peak * 100.0) / 100.0

    def resolve_preamp_db(self, n_channels: int, fs: float) -> float:
        if self.preamp_db is not None:
            return float(self.preamp_db)
        return self.auto_preamp_db(n_channels, fs)

    # ---- Hinweise nach Projektregeln ------------------------------------
    def output_channels(self, inputs: int) -> int:
        """Erst Mono auf beide Signalwege legen, dann Pegel, Filter und Delay anwenden."""
        if inputs == 1 and (
            self.fir is not None
            or any(ch in (0, 1) and not spec.is_neutral() for ch, spec in self.channels.items())
        ):
            return 2
        return inputs

    def validate(self) -> list[str]:
        """Hinweise zu den EQ-Regeln des Projekts. Keine Blockade, nur Warnungen."""
        out: list[str] = []
        all_filters = list(self.filters)
        for spec in self.channels.values():
            all_filters += spec.filters
        for f in all_filters:
            active = f.type in ("lowpass", "highpass") or f.gain_db != 0
            if f.fc < BASS_LIMIT_HZ and active:
                out.append(
                    f"Filter {f.type} bei {f.fc:g} Hz liegt im Bassbereich (< {BASS_LIMIT_HZ:g} "
                    "Hz): "
                    "wirkt auf das gesamte Signal, das der Lautsprecher erhält, "
                    "und kann damit auch ein "
                    "Subwoofer-Signal des Geräts "
                    "beeinflussen (an echter Hardware nicht geprüft). "
                    "Doppelkorrektur mit EQ-Einstellungen von Subwoofer "
                    "oder Lautsprecher vermeiden."
                )
            elif (
                f.fc >= BASS_LIMIT_HZ
                and f.gain_db != 0
                and f.type in ("peq", "lowshelf", "highshelf")
            ):
                out.append(
                    f"Filter {f.type} bei {f.fc:g} Hz ({f.gain_db:+g} dB): oberhalb ca. "
                    f"{BASS_LIMIT_HZ:g} Hz nur "
                    "auf Basis ueber mehrere Positionen gemittelter Messungen, Kammfilter nicht "
                    "wegfiltern."
                )
            if f.gain_db > 0 and f.type in ("peq", "lowshelf", "highshelf"):
                out.append(
                    f"Boost {f.gain_db:+g} dB bei {f.fc:g} Hz: vorher pruefen, dass dort kein "
                    "Einbruch durch "
                    "Ausloeschung (SBIR, Raummoden-Knoten, Interferenz) liegt. Solche Einbrueche "
                    "lassen sich nicht wegentzerren."
                )
        if any(not c.is_neutral() for c in self.channels.values()):
            out.append(
                "Kanalunterschiede (Pegel, Delay, Filter je Seite) wirken nur auf diesen Signalweg "
                "(PC -> DLNA). TV (optisch), Bluetooth und andere Quellen bleiben unveraendert."
            )
        if self.preamp_db is not None and self.preamp_db > 0:
            out.append(f"Preamp {self.preamp_db:+g} dB ist positiv: Clipping-Gefahr.")
        if self.fir is not None:
            out += self.fir.notes()
        return out

    # ---- Serialisierung -----------------------------------------------------
    def to_dict(self) -> dict:
        d: dict = {
            "name": self.name,
            "preamp_db": "auto" if self.preamp_db is None else self.preamp_db,
            "filters": [f.to_dict() for f in self.filters],
        }
        chans = {}
        for idx, spec in sorted(self.channels.items()):
            key = {0: "L", 1: "R"}.get(idx, str(idx))
            chans[key] = {
                "gain_db": spec.gain_db,
                "delay_ms": spec.delay_ms,
                "filters": [f.to_dict() for f in spec.filters],
            }
        if chans:
            d["channels"] = chans
        if self.fir is not None:
            d["fir"] = self.fir.to_list()
        return d

    @classmethod
    def from_dict(cls, d: dict, folder: Path | None = None) -> "Profile":
        if not isinstance(d, dict):  # F-19: Wurzel muss ein JSON-Objekt sein
            raise ValueError(f"Profil muss ein JSON-Objekt sein (war {_typename(d)})")
        allowed = {"name", "description", "preamp_db", "filters", "channels", "fir"}
        unknown = set(d) - allowed
        if unknown:
            raise ValueError(f"Unbekannte Profilfelder: {sorted(unknown)}")
        pre = d.get("preamp_db", "auto")
        if isinstance(pre, str):
            if pre.strip().lower() != "auto":
                raise ValueError(f"preamp_db muss Zahl oder 'auto' sein (war {pre!r})")
            pre = None
        elif pre is not None:
            pre = _finite(pre, "preamp_db")
        channels: dict[int, ChannelSpec] = {}
        raw_channels = d.get("channels")
        if raw_channels is None:
            raw_channels = {}
        if not isinstance(raw_channels, dict):
            raise ValueError(f"'channels' muss ein Objekt sein (war {_typename(raw_channels)})")
        for key, spec in raw_channels.items():
            k = str(key).strip().upper()
            if k not in CHANNEL_INDEX:
                raise ValueError(f"Unbekannter Kanal {key!r} (erlaubt: L, R)")
            if CHANNEL_INDEX[k] in channels:
                raise ValueError(f"Doppelter Kanal {k} in den Profileinstellungen")
            if not isinstance(spec, dict):
                raise ValueError(f"Kanal {key} muss ein Objekt sein (war {_typename(spec)})")
            bad = set(spec) - {"gain_db", "delay_ms", "filters"}
            if bad:
                raise ValueError(f"Unbekannte Felder in Kanal {key}: {sorted(bad)}")
            channels[CHANNEL_INDEX[k]] = ChannelSpec(
                gain_db=_finite(spec.get("gain_db", 0.0), f"gain_db (Kanal {key})"),
                delay_ms=_finite(spec.get("delay_ms", 0.0), f"delay_ms (Kanal {key})"),
                filters=_filters_from(spec.get("filters"), f"filters (Kanal {key})"),
            )
        return cls(
            name=str(d.get("name", "profile")),
            preamp_db=pre,
            filters=_filters_from(d.get("filters"), "filters"),
            channels=channels,
            fir=fir_filter.load(d["fir"], folder, MAX_GAIN_DB) if "fir" in d else None,
        )

    @classmethod
    def load(cls, path: str | Path) -> "Profile":
        p = Path(path)
        text = p.read_text(encoding="utf-8-sig")
        if p.suffix.lower() == ".json":
            d = json.loads(text, object_pairs_hook=unique_fields)
            if not isinstance(d, dict):  # F-19: vor setdefault pruefen
                raise ValueError(f"Profil muss ein JSON-Objekt sein (war {_typename(d)})")
            d.setdefault("name", p.stem)
            return cls.from_dict(d, p.parent)
        return parse_apo(text, name=p.stem)


def _typename(v) -> str:
    return "null" if v is None else type(v).__name__


def _filters_from(value, where: str) -> list[Filter]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"'{where}' muss eine Liste sein (war {_typename(value)})")
    return [_filter_from_dict(x) for x in value]


def _filter_from_dict(x: dict) -> Filter:
    if not isinstance(x, dict):
        raise ValueError(f"Filtereintrag muss ein Objekt sein (war {_typename(x)})")
    bad = set(x) - {"type", "fc", "gain_db", "q"}
    if bad:
        raise ValueError(f"Unbekannte Filterfelder: {sorted(bad)}")
    if "type" not in x or "fc" not in x:
        raise ValueError(f"Filter braucht mindestens 'type' und 'fc': {x}")
    if not isinstance(x["type"], str):
        raise ValueError(f"Filtertyp muss ein Text sein (war {_typename(x['type'])})")
    kwargs: dict[str, Any] = {"type": x["type"], "fc": _finite(x["fc"], "fc")}
    if "gain_db" in x:
        kwargs["gain_db"] = _finite(x["gain_db"], "gain_db")
    if "q" in x:
        kwargs["q"] = _finite(x["q"], "q")
    return Filter(**kwargs)


# ---- Equalizer-APO-Textformat (Import) ---------------------------------------

_FILTER_LINE = re.compile(r"^filter\s*\d*\s*:\s*(on|off)\s+(\w+)\s*(.*)$", re.I)


_NUMBER = r"[-+]?(?:[0-9]+(?:[.,][0-9]+)?|[.,][0-9]+)"
_PARAMETER = re.compile(rf"(fc|gain|q)\s+({_NUMBER})(?:\s*(hz|db))?(?=\s|$)", re.I)


def _apo_number(token: str, lineno: int) -> float:
    if re.fullmatch(r"[-+]?[1-9][0-9]{0,2},[0-9]{3}", token):
        raise ValueError(
            f"Zeile {lineno}: {token!r} mehrdeutig, Dezimalpunkt oder ganze Zahl verwenden"
        )
    return _finite(token.replace(",", "."), f"Zeile {lineno}: Zahl")


def _num(text: str, unit: str, lineno: int) -> float:
    m = re.fullmatch(rf"\s*({_NUMBER})\s*{unit}\s*", text, re.I)
    if not m:
        raise ValueError(f"Zeile {lineno}: Zahl erwartet in {text!r}")
    return _apo_number(m[1], lineno)


def _filter_params(rest: str, lineno: int) -> dict[str, float]:
    params = {}
    units = {"fc": "hz", "gain": "db", "q": ""}
    while rest:
        m = _PARAMETER.match(rest)
        if not m:
            raise ValueError(f"Zeile {lineno}: Filterparameter nicht lesbar: {rest!r}")
        key = m[1].lower()
        if key in params or (m[3] or "").lower() != units[key]:
            raise ValueError(f"Zeile {lineno}: {key} doppelt oder falsche Einheit")
        params[key] = _apo_number(m[2], lineno)
        rest = rest[m.end():].lstrip()
    return params


_DIRECTIVE_LINE = re.compile(r"^(?:#|filter(?=[\s\d:]|$)|[a-z_]+\s*\d*\s*:)", re.I)


def _rew_header_lines(lines: list[str], *, notes: list[str] | None = None) -> int:
    """Zeilenzahl des Kopfs einer REW-Textdatei (Filter Settings file ... Equaliser, Titel).

    Nur wenn die erste nichtleere Zeile REWs Kennung ist, sonst 0. Der Kopf enthaelt freien Text
    (Notizen, Messungsname) und darf nicht als Filter gelesen werden. Sieht die Zeile nach
    "Equaliser:" wie eine Anweisung aus (Wort mit Doppelpunkt, "Filter 2 ..."), gilt sie als
    Anweisung. Bei gültiger Syntax bleibt die Bedeutung mehrdeutig, daher der Importhinweis.
    """
    first = next((i for i, s in enumerate(lines) if s.strip()), None)
    if first is None or lines[first].strip().lower() != "filter settings file":
        return 0
    for i in range(first + 1, len(lines)):
        if lines[i].strip().lower().startswith("equaliser:"):
            title = next((j for j in range(i + 1, len(lines)) if lines[j].strip()), None)
            # Was wie eine Anweisung aussieht, ist kein Titel, sonst ginge "Channel: L" verloren
            if title is None:
                return i + 1
            line = lines[title].strip()
            if _DIRECTIVE_LINE.match(line):
                if notes is not None and not line.startswith("#"):
                    notes.append(
                        f"REW-Import, Zeile {title + 1}: Die erste Zeile nach „Equaliser“ "
                        "wird als Anweisung gelesen. Falls das der Messungstitel ist, "
                        "bitte umbenennen und erneut exportieren."
                    )
                return i + 1
            return title + 1
    raise ValueError("REW-Datei ohne Zeile 'Equaliser:', Kopf nicht erkennbar")


_SPATIAL_HEADER = re.compile(
    r"# Spatial-Analyzer APO v1 channels=(LR|L|R) L=(0|[1-9][0-9]*) R=(0|[1-9][0-9]*)"
)


def _spatial_channels(lines: list[str]) -> bool:
    """Check marked exports before normal APO parsing discards comments and OFF lines."""
    candidates = [
        line.strip()
        for line in lines
        if "#" in line
        and re.search(r"Spatial-Analyzer\s+APO|APO\s+v\S*\s+channels=", line, re.I)
    ]
    if not candidates:
        return False
    if len(candidates) != 1 or not (match := _SPATIAL_HEADER.fullmatch(candidates[0])):
        raise ValueError("Spatial-APO: Kanalangabe beschädigt oder mehrfach vorhanden")
    expected, left, right = match.groups()
    seen = ""
    counts = {"L": 0, "R": 0}
    preamp = False
    for raw in lines:
        line = raw.partition("#")[0].strip()
        if not line:
            continue
        if not preamp and line.startswith("Preamp:"):
            preamp = True
        elif preamp and line in ("Channel: L", "Channel: R"):
            seen += line[-1]
            if not expected.startswith(seen):
                raise ValueError("Spatial-APO: unerwarteter Kanal oder falsche Reihenfolge")
        elif seen and line.startswith(f"Filter {counts[seen[-1]] + 1}: ON PK "):
            counts[seen[-1]] += 1
        else:
            raise ValueError("Spatial-APO: unerwartete Anweisung oder fehlender Kanal")
    active = "".join(ch for ch, count in counts.items() if count)
    if seen != expected or active != expected or (str(counts["L"]), str(counts["R"])) != (
        left,
        right,
    ):
        raise ValueError("Spatial-APO: Kanäle oder Filterzahlen stimmen nicht mit dem Kopf überein")
    return True


def parse_apo(text: str, name: str = "apo") -> Profile:
    """Liest Preamp/Filter/Channel/Delay im Equalizer-APO-Textformat (REW-Export eingeschlossen).

    Der Kopf einer REW-Datei wird uebersprungen, leere REW-Filterplaetze (ON None) ebenso.
    Alles andere (Include, Convolution, Copy, ...) fuehrt zu einem Fehler, damit nichts still
    ignoriert wird.
    """
    prof = Profile(name=name)
    scope: tuple[int, ...] | None = None  # None = alle Kanaele
    lines = text.splitlines()
    marked = _spatial_channels(lines)
    header = _rew_header_lines(lines, notes=prof.notes)
    for lineno, raw in enumerate(lines[header:], header + 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        low = line.lower()
        if low.startswith("preamp:"):
            if scope is not None or prof.preamp_db is not None:
                raise ValueError(f"Zeile {lineno}: nur ein gemeinsamer Preamp ist unterstützt")
            prof.preamp_db = _num(line.split(":", 1)[1], "dB", lineno)
        elif low.startswith("channel:"):
            tokens = [t.upper() for t in line.split(":", 1)[1].split()]
            if tokens == ["ALL"]:
                scope = None
            else:
                if not tokens:
                    raise ValueError(f"Zeile {lineno}: Kanal fehlt")
                for t in tokens:
                    if t not in CHANNEL_INDEX:
                        raise ValueError(
                            f"Zeile {lineno}: Kanal {t!r} nicht unterstuetzt (nur L, R, ALL)"
                        )
                selected = tuple(sorted({CHANNEL_INDEX[t] for t in tokens}))
                scope = None if selected == (0, 1) else selected
        elif low.startswith("delay:"):
            rest = line.split(":", 1)[1]
            if "sample" in rest.lower():
                raise ValueError(
                    f"Zeile {lineno}: Delay in Samples nicht unterstuetzt, bitte in ms angeben"
                )
            ms = _num(rest, "ms", lineno)
            if not 0 <= ms <= MAX_DELAY_MS:  # die Zuweisung unten umgeht ChannelSpec.__post_init__
                raise ValueError(
                    f"Zeile {lineno}: Delay muss in 0..{MAX_DELAY_MS:g} ms liegen (war {ms:g} ms)"
                )
            for idx in scope if scope is not None else (0, 1):
                prof.channels.setdefault(idx, ChannelSpec()).delay_ms = ms
        elif low.startswith("filter"):
            m = _FILTER_LINE.match(line)
            if not m:
                raise ValueError(f"Zeile {lineno}: Filterzeile nicht lesbar: {raw.strip()!r}")
            state, ftype, rest = m.groups()
            if state.lower() == "off" or (ftype.lower() == "none" and not rest.strip()):
                continue
            if re.search(r"\bbw\b", rest, re.I):
                raise ValueError(f"Zeile {lineno}: 'BW Oct' nicht unterstuetzt, bitte Q angeben")
            t = normalize_type(ftype)
            if t in ("lowshelf", "highshelf") and re.match(rf"{_NUMBER}\s*db\b", rest, re.I):
                raise ValueError(
                    f"Zeile {lineno}: Shelf mit dB/Oktave-Angabe ({ftype.upper()} x dB) nicht "
                    "unterstuetzt, "
                    "bitte die Q-Form (Fc, Gain, Q) verwenden"
                )
            params = _filter_params(rest, lineno)
            fc = params.get("fc")
            if fc is None:
                raise ValueError(f"Zeile {lineno}: Fc fehlt")
            gain = params.get("gain")
            q = params.get("q")
            if t not in ("lowpass", "highpass") and gain is None:
                raise ValueError(f"Zeile {lineno}: Gain fehlt bei {ftype.upper()}")
            if t == "peq" and q is None:
                raise ValueError(f"Zeile {lineno}: Q fehlt bei PK")
            if t in ("lowshelf", "highshelf"):
                # Equalizer APO kennt mehrere Shelf-Varianten (LS/HS, LSC/HSC, LS 6dB/12dB) mit
                # unterschiedlicher
                # Fc-Definition (Eck- oder Mittenfrequenz) und Steilheit. Nur die Q-Form wird
                # gelesen.
                prof.notes.append(
                    f"Zeile {lineno}: Shelf {ftype.upper()}: Fc- und Q-Definition gegen "
                    "Equalizer APO/REW nicht "
                    "verifiziert, Frequenzgang vor Nutzung vergleichen"
                )
            if t in ("lowshelf", "highshelf") and q is None:
                prof.notes.append(
                    f"Zeile {lineno}: Q fehlt bei {ftype.upper()}, {SQRT_HALF:.4f} angenommen "
                    "(unverifiziert)"
                )
            kwargs: dict[str, Any] = {"type": t, "fc": fc}
            if t not in ("lowpass", "highpass"):
                kwargs["gain_db"] = gain if gain is not None else 0.0
            elif gain not in (None, 0.0):
                raise ValueError(f"Zeile {lineno}: Gain bei {ftype.upper()} nicht zulaessig")
            if q is not None:
                kwargs["q"] = q
            f = Filter(**kwargs)
            if scope is None:
                prof.filters.append(f)
            else:
                for idx in scope:
                    prof.channels.setdefault(idx, ChannelSpec()).filters.append(f)
        else:
            raise ValueError(f"Zeile {lineno}: nicht unterstuetzt: {raw.strip()!r}")
    if not marked and len(prof.channels) == 1:
        side = "LR"[next(iter(prof.channels))]
        prof.notes.append(
            f"APO ohne Kanalangabe im Kopf: nur Kanal {side} separat belegt. "
            "Bitte prüfen, ob der andere Kanal fehlt."
        )
    return prof


# ---- Anwenden -----------------------------------------------------------------


MONO_NOTICE = "Mono vor dem Filtern auf L und R kopiert. Ausgabe in Stereo."


def apply_source(data: np.ndarray, fs: float, profile: Profile, ceiling: float | None = None):
    """Dateiquelle passend zum Profil aufteilen. apply_profile behält die Kanalzahl bei."""
    if data.ndim != 2:
        raise ValueError("data muss die Form (frames, channels) haben")
    channels = profile.output_channels(data.shape[1])
    prepared = np.broadcast_to(data, (len(data), channels)) if channels != data.shape[1] else data
    # Eine gemeinsame Absenkung nach EQ und Delay, vor Dither oder Quantisierung.
    out, info = apply_profile(prepared, fs, profile)
    if ceiling is not None and not profile.is_neutral():
        if not math.isfinite(ceiling) or ceiling <= 0:
            raise ValueError("Die Pegelgrenze muss endlich und positiv sein")
        peak = estimate(out)
        target = ceiling * db_to_lin(-RESERVE_DB)
        if peak > target:
            # limit_peak erwartet die Grenze der diskreten Samples.
            limit_peak(out, info, info["peak_out"] * (target / peak))
        info["true_peak"] = {
            "before_dbtp": lin_to_db(peak),
            "after_dbtp": lin_to_db(peak) + info["guard_gain_db"],
            "reserve_db": RESERVE_DB,
        }
    if channels != data.shape[1]:
        info["warnings"].append(MONO_NOTICE)
    return out, info


def apply_profile(data: np.ndarray, fs: float, profile: Profile, ceiling: float | None = None):
    """Wendet das Profil auf data (frames, channels) an. Rueckgabe: (out, info).

    Preamp wirkt auf alle Kanaele gleich (Balance bleibt). ceiling: Skalierung des ganzen Stuecks,
    falls die Spitze darueber liegt (Clipping-Schutz). Bei neutralem Profil unveraendert.
    """
    if data.ndim != 2:
        raise ValueError("data muss die Form (frames, channels) haben")
    n, nch = data.shape
    info: dict[str, Any] = {
        "preamp_db": 0.0,
        "peak_in": float(np.max(np.abs(data))) if data.size else 0.0,
        "guard_gain_db": 0.0,
        "delay_samples": [0] * nch,
        "warnings": [],
    }
    if profile.is_neutral():
        info["peak_out"] = info["peak_in"]
        return data.copy(), info

    for idx in profile.channels:
        if idx >= nch:
            info["warnings"].append(
                f"Profil enthaelt Kanal {idx}, Datei hat nur {nch} Kanal/Kanaele: ignoriert"
            )

    preamp = profile.resolve_preamp_db(nch, fs)
    info["preamp_db"] = preamp
    if profile.preamp_db is not None:
        needed = profile.auto_preamp_db(nch, fs)
        if preamp > needed + 1e-9:
            info["warnings"].append(
                f"Manueller Preamp {preamp:+.2f} dB liegt ueber dem noetigen Headroom "
                f"{needed:+.2f} dB: Clipping moeglich"
            )
    g = db_to_lin(preamp)

    delays = [int(round(profile.channel_delay_ms(ch) * fs / 1000.0)) for ch in range(nch)]
    maxd = max(delays) if delays else 0
    info["delay_samples"] = delays
    # Der Nachlauf des FIR gehört zum Titel und wird nicht abgeschnitten.
    tail = len(profile.fir.at(fs).taps) - 1 if profile.fir is not None and n else 0
    out = np.zeros((n + tail + maxd, nch), dtype=np.float64)
    for ch in range(nch):
        x = data[:, ch]
        fl = profile.channel_filters(ch)
        if fl:
            sos = np.vstack([f.sos(fs) for f in fl])
            x = signal.sosfilt(sos, np.pad(x, (0, tail)) if tail else x)
        if profile.fir is not None and n:
            x = signal.oaconvolve(x, profile.fir.taps(ch, fs))[: n + tail]
        y = x * (g * db_to_lin(profile.channel_gain_db(ch)))
        out[delays[ch]:delays[ch] + len(y), ch] = y

    info["peak_out"] = float(np.max(np.abs(out))) if out.size else 0.0
    if ceiling is not None and info["peak_out"] > ceiling:
        limit_peak(out, info, ceiling)
    return out, info


def limit_peak(out: np.ndarray, info: dict, ceiling: float) -> None:
    """Nur bei Überschreitung den ganzen Titel auf allen Kanälen gemeinsam absenken."""
    peak = info["peak_out"]
    if not math.isfinite(peak):
        raise ValueError("Nicht endliche Spitze nach der Filterung")
    if not math.isfinite(ceiling) or ceiling <= 0:
        raise ValueError("Die Pegelgrenze muss endlich und positiv sein")
    if peak < 0:
        raise ValueError("Die Spitze darf nicht negativ sein")
    if peak <= ceiling:
        return
    scale = ceiling / peak
    if scale == 0:
        raise ValueError("Absenkung nicht darstellbar")
    out *= scale
    info["guard_gain_db"] = 20.0 * math.log10(scale)
    info["warnings"].append(
        f"Clipping-Schutz: Stueck um {-info['guard_gain_db']:.2f} dB abgesenkt (Spitze "
        f"{lin_to_db(peak):+.2f} dBFS)"
    )
    info["peak_out"] = ceiling
