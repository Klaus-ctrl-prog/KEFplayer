"""One verified digital pair for sighted, blind and ABX listening."""

from __future__ import annotations

import hashlib
import json
import math
import secrets
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import compare, dsp


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True, repr=False)
class Clip:
    data: bytes
    sha256: str
    eq: bool
    lufs: float
    gain_db: float
    peak_dbtp: float

    def validate(self):
        if type(self.eq) is not bool or digest(self.data) != self.sha256 or not self.data:
            raise ValueError("Die Fassung ist nicht mehr eindeutig zugeordnet.")
        if not all(map(math.isfinite, (self.gain_db, self.peak_dbtp, self.lufs))) or (
            self.gain_db > 0 or self.peak_dbtp > -1
        ):
            raise ValueError("Lautheit oder Spitzenreserve nicht bestätigt.")


@dataclass(frozen=True, repr=False)
class Pair:
    a: Clip
    b: Clip
    start: float
    duration: float
    rate: int
    source: Path
    signature: tuple[int, int]
    profile: str

    @property
    def difference(self):
        return abs(self.a.lufs - self.b.lufs)

    def validate(self):
        self.a.validate()
        self.b.validate()
        if self.a.eq == self.b.eq or len(self.a.data) != len(self.b.data):
            raise ValueError("Die beiden Fassungen passen nicht zusammen.")
        if self.difference > compare.LIMIT_LU:
            raise ValueError("Lautheitsunterschied über 0,01 LU.")
        if (
            self.duration < 1
            or not math.isfinite(self.duration)
            or self.start < 0
            or not math.isfinite(self.start)
            or type(self.rate) is not int
            or self.rate <= 0
        ):
            raise ValueError("Der Ausschnitt ist zu kurz.")

    def version(self, eq: bool):
        return self.a if self.a.eq == eq else self.b

    def current(self, source, profile):
        return (
            source == self.source
            and stamp(source) == self.signature
            and fingerprint(profile) == self.profile
        )


def stamp(p: Path):
    s = p.stat()
    return (s.st_size, s.st_mtime_ns)


def fingerprint(profile):
    return digest(json.dumps(profile.to_dict(), sort_keys=True, allow_nan=False).encode())


def prepare(source: Path, profile: dsp.Profile, section="auto", *, abx=False) -> Pair:
    if profile.is_neutral():
        raise ValueError("Bitte ein Profil mit aktiver Korrektur auswählen.")
    before = stamp(source)
    ident = fingerprint(profile)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        report = compare.render(source, folder, profile, section=section, abx=abx)

        def clip(label):
            name = label + ".wav"
            item = report["files"][name]
            return Clip(
                (folder / name).read_bytes(),
                item["sha256"],
                item["profile"],
                item["lufs_after"],
                item["total_db"],
                item["estimated_dbtp"],
            )

        rate = report["sample_rate"]
        pair = Pair(
            clip("A"),
            clip("B"),
            report["start_frame"] / rate,
            report["frames"] / rate,
            rate,
            source,
            before,
            ident,
        )
        pair.validate()
        if not pair.current(source, profile):
            raise ValueError("Titel oder Profil hat sich beim Vorbereiten geändert.")
        return pair


@dataclass(repr=False)
class Listening:
    pair: Pair
    journal: Path
    mode: str = "open"
    heard: set[str] = field(default_factory=set)
    answers: list[str] = field(default_factory=list)
    _keys: tuple[str, ...] = field(default_factory=tuple)
    paused: bool = False
    invalid: bool = False
    revealed: bool = False
    preference: str | None = None
    device: object | None = None

    _log: bytes = b""
    _started: str | None = None

    def record(self, event, **data):
        entry = {
            "utc": datetime.now(timezone.utc).isoformat(),
            "event": event,
            "round": min(16, len(self.answers) + 1),
            "difference_lu": self.pair.difference,
            "mode": self.mode,
            **data,
        }
        if event in {"reveal", "result"}:
            entry["files"] = [
                {
                    "sha256": clip.sha256,
                    "lufs": clip.lufs,
                    "gain_db": clip.gain_db,
                    "estimated_dbtp": clip.peak_dbtp,
                }
                for clip in (self.pair.a, self.pair.b)
            ]
        try:
            line = (json.dumps(entry, ensure_ascii=False, allow_nan=False) + "\n").encode()
            if event == "prepared":
                self.journal.parent.mkdir(parents=True, exist_ok=True)
            with self.journal.open("xb+" if event == "prepared" else "rb+") as f:
                if f.read(len(self._log) + 1) != self._log:
                    raise ValueError("Protokoll verändert.")
                f.write(line)
                f.seek(0)
                expected = self._log + line
                if f.read(len(expected) + 1) != expected:
                    raise ValueError("Schreiben fehlgeschlagen.")
                self._log = expected
        except (OSError, ValueError) as exc:
            self.invalid = True
            raise ValueError("Protokoll nicht verfügbar. Vergleich gesperrt.") from exc

    @classmethod
    def create(cls, pair, folder):
        pair.validate()
        s = cls(pair, folder / ("vergleich-" + secrets.token_hex(12) + ".jsonl"))
        s.record(
            "prepared",
            rate=pair.rate,
            start=pair.start,
            duration=pair.duration,
            scope="digital",
            limit_lu=compare.LIMIT_LU,
        )
        return s

    def _ready(self):
        if self.invalid or self.paused or self.revealed:
            raise ValueError("Dieser Durchgang ist nicht verfügbar.")
        self.pair.validate()

    def blind(self, abx=False):
        self._ready()
        if self.mode != "open":
            raise ValueError("Der verdeckte Vergleich läuft bereits.")
        if self.pair.a.sha256 == self.pair.b.sha256:
            raise ValueError("Die Fassungen sind identisch. Kein verdeckter Test.")
        if abx and self.pair.duration > compare.ABX_SECONDS:
            raise ValueError("Den Hörtest mit höchstens zehn Sekunden vorbereiten.")
        self.mode = "abx" if abx else "blind"
        self._started = None
        self.heard.clear()
        if abx:
            self._keys = tuple(secrets.choice(("A", "B")) for _ in range(16))
        self.record("begin")

    def choose(self, label: str, device: object) -> Clip:
        self._ready()
        if device is None:
            raise ValueError("Zuerst einen Empfänger verbinden.")
        if self.device is not None and self.device is not device:
            self.invalid = True
            raise ValueError("Empfänger gewechselt. Bitte neu vorbereiten.")
        self.device = device
        self._started = None
        if self.mode == "open" and label in ("ohne", "mit"):
            self._started = label
            return self.pair.version(label == "mit")
        if self.mode != "open" and label in ("A", "B"):
            self._started = label
            return self.pair.a if label == "A" else self.pair.b
        if self.mode == "abx" and label == "X" and len(self.answers) < 16:
            if not {"A", "B"} <= self.heard:
                raise ValueError("Erst A und B vollständig anhören.")
            self._started = label
            return self.pair.a if self._keys[len(self.answers)] == "A" else self.pair.b
        raise ValueError("Unbekannte Auswahl.")

    def finished(self, label, startup=None):
        self._ready()
        if not self._started or label != self._started:
            self.invalid = True
            raise ValueError("Keine passende Wiedergabe.")
        self._started = None
        self.record("heard", button=label, startup_delay_s=startup)
        self.heard.add(label)

    def answer(self, label):
        self._ready()
        if (
            self.mode != "abx"
            or len(self.answers) >= 16
            or label not in ("A", "B")
            or not {"A", "B", "X"} <= self.heard
        ):
            raise ValueError("A und B zu Beginn und X in jeder Runde vollständig anhören.")
        self._started = None
        self.record("answer", answer=label)
        self.answers.append(label)
        self.heard.discard("X")

    def reveal(self, preference=None):
        self._ready()
        if self.mode == "blind":
            if not {"A", "B"} <= self.heard:
                raise ValueError("Erst A und B anhören.")
            self.record("reveal", eq="A" if self.pair.a.eq else "B")
        elif self.mode == "abx" and len(self.answers) == len(self._keys) == 16:
            if preference not in ("A", "B", "gleich", "offen"):
                raise ValueError("Vorliebe getrennt beantworten oder auslassen.")
            self.preference = preference
            self.record(
                "result",
                hits=self._score(),
                preference=preference,
                solutions=list(self._keys),
                eq="A" if self.pair.a.eq else "B",
            )
        else:
            raise ValueError("Auflösung erst am Ende.")
        self.revealed = True

    def _score(self):
        return sum(a == b for a, b in zip(self.answers, self._keys, strict=True))

    @property
    def hits(self):
        if self.mode != "abx" or not self.revealed or self.invalid:
            return None
        return self._score()
