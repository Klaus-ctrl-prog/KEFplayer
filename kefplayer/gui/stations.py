"""Local station lists. Reading existing favourites never opens a connection."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
from http.client import HTTPException
import re
import tempfile
from urllib.parse import urlsplit

from .. import radio, tuner
from ..input_json import unique_fields
from . import schleife

MAX_FILES = 100
MAX_BYTES = 512 * 1024


@dataclass(frozen=True)
class Station:
    name: str
    url: str = field(repr=False)
    label: str = ""


def local(path):
    p = Path(path)
    if str(p).startswith(("\\\\", "//")):
        raise ValueError("Eine lokale Datei wählen.")
    return schleife.lokal_datei(p)


def read(path):
    with local(path).open("rb") as f:
        data = f.read(MAX_BYTES + 1)
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Die Senderliste ist leer oder zu groß.")
    return data


def title(raw, number):
    raw = " ".join(raw.split())
    if not raw or "://" in raw or "@" in raw or "?" in raw or not raw.isprintable():
        return f"Sender {number}"
    # Remove old quality claims copied by playlist editors.
    clean = re.sub(r"\s*\((?:mp3|aac|flac)\s*\d*(?:\s*kbit/s)?\)$", "", raw, flags=re.I)
    return clean[:72].strip() or f"Sender {number}"


def address(raw):
    value = radio.validate_url(raw)
    if len(value) > 2048 or urlsplit(value).fragment or not value.isprintable():
        raise ValueError("Ungültige Adresse.")
    return value


def parse(path):
    path = Path(path)
    data = read(path)
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            if path.suffix.lower() == ".m3u8":
                raise
            text = data.decode("cp1252")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    suffix = path.suffix.lower()
    entries = []
    if suffix in (".m3u", ".m3u8"):
        pending = ""
        for line in lines:
            if line.upper().startswith("#EXT-X-"):
                raise ValueError("HLS-Wiedergabelisten benötigen ffmpeg.")
            if line.upper().startswith("#EXTINF:"):
                pending = line.partition(",")[2]
            elif not line.startswith("#"):
                entries.append((pending, line))
                pending = ""
    elif suffix in (".pls", ".dpl"):
        fields = {}
        pattern = (
            r"(\d{1,8})\*(file|title)\*(.*)"
            if suffix == ".dpl"
            else r"(file|title)(\d{1,8})\s*=(.*)"
        )
        for line in lines:
            match = re.fullmatch(pattern, line, re.I)
            if not match:
                continue
            index, key, value = match.groups()
            if suffix == ".pls":
                key, index = index, key
            record = fields.setdefault(int(index), {})
            if key.lower() in record:
                raise ValueError("Mehrdeutiger Eintrag in der Senderliste.")
            record[key.lower()] = value.strip()
        entries = [(v.get("title", ""), v.get("file", "")) for _, v in sorted(fields.items())]
    if not 1 <= len(entries) <= MAX_FILES:
        raise ValueError("Bitte eine Liste mit 1 bis 100 Sendern wählen.")
    return entries


def import_list(path, cancel, progress):
    entries = parse(path)
    accepted = []
    reasons = []
    seen = set()
    for num, (name, raw) in enumerate(entries, 1):
        schleife.aktiv(cancel)
        label = title(name, num)
        progress(num, len(entries))
        try:
            url = address(raw)
            if url in seen:
                reasons.append((label, "Adresse doppelt."))
                continue
            seen.add(url)
            stream = tuner.checked(url, cancel, public=True)
            try:
                accepted.append(Station(label, url, stream.format.label))
            finally:
                stream.close()
        except radio.RadioError as e:
            reason = (
                str(e)
                if e.category == "stream_format_unsupported"
                else {
                    "stream_url_invalid": "Adresse nicht zulässig.",
                    "stream_http_error": "Fehler beim Sender.",
                }.get(e.category, "Sender nicht erreichbar.")
            )
            reasons.append((label, reason))
        except (ValueError, OSError, EOFError, HTTPException):
            reasons.append((label, "Adresse oder Daten nicht prüfbar."))
    schleife.aktiv(cancel)
    return tuple(accepted), tuple(reasons)


def load(folder):
    obj = json.loads(
        read(folder / "stations.json").decode("utf-8"), object_pairs_hook=unique_fields
    )
    if not isinstance(obj, list) or not 1 <= len(obj) <= MAX_FILES:
        raise ValueError("Favoriten nicht lesbar.")
    items = []
    for i, row in enumerate(obj, 1):
        if (
            not isinstance(row, dict)
            or set(row) != {"name", "url", "label"}
            or not all(isinstance(v, str) and v.isprintable() for v in row.values())
            or len(row["label"]) > 72
            or title(row["name"], i) != row["name"]
        ):
            raise ValueError("Favoriten nicht lesbar.")
        items.append(Station(row["name"], address(row["url"]), row["label"]))
    return tuple(items)


def save(folder, items):
    if not items or len(items) > MAX_FILES:
        raise ValueError("Keine gültigen Sender.")
    content = (
        json.dumps([asdict(item) for item in items], ensure_ascii=False, indent=2) + "\n"
    ).encode()
    if len(content) > MAX_BYTES:
        raise ValueError("Die Favoriten sind zu groß.")
    with schleife.exklusiv(local(folder), "radio"):
        target = local(folder / "stations.json")
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            stage = Path(tmp) / "stations.json"
            stage.write_bytes(content)
            if load(Path(tmp)) != tuple(items):
                raise ValueError("Favoriten nicht bestätigt.")
            os.replace(stage, target)
            if read(target) != content:
                raise ValueError("Speicherung nicht bestätigt.")
