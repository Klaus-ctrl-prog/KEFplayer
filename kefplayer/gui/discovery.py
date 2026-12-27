"""Read-only discovery. The only remembered device data is a pseudonymous digest."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from .. import upnp
from . import schleife

LIMITS = "Bis zu 3 Suchen, je 2 s Pause. Pro Suche 2 s und bis zu 8 Beschreibungen à 2 s."
MAX_DEVICES = 8


def identity(info: upnp.DeviceInfo) -> str | None:
    fields = [x.strip().casefold() for x in (info.udn, info.manufacturer, info.model_name)]
    if not fields[0]:
        return None
    return hashlib.sha256(json.dumps(fields).encode()).hexdigest()


def load(folder: Path) -> str | None:
    try:
        with schleife.lokal_datei(folder / "last.sha256").open("rb") as f:
            raw = f.read(65)
    except FileNotFoundError:
        return None
    if raw == b"none":
        return None
    if not re.fullmatch(b"[0-9a-f]{64}", raw):
        raise ValueError("Gerätemerker unvollständig. Bitte Gerät aus der Liste wählen.")
    return raw.decode("ascii")


def remember(folder: Path, info: upnp.DeviceInfo):
    value = identity(info)
    with schleife.exklusiv(folder, "last"):
        target = schleife.lokal_datei(folder / "last.sha256")
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as f:
            f.write((value or "none").encode("ascii"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name, target)
    return value is not None


def discover(search, bind, stop):
    found = search(timeout=2.0, bind_ip=bind)
    schleife.aktiv(stop)
    locations = list(dict.fromkeys(item["location"] for item in found))
    if len(locations) > MAX_DEVICES:
        raise ValueError("Mehr als acht Geräte. Keine eindeutige automatische Zuordnung.")
    devices = {}
    failed = False
    for location in locations:
        schleife.aktiv(stop)
        try:
            renderer = upnp.Renderer.from_location(location, timeout=2.0)
            devices[location] = upnp.Renderer(renderer.info)
        except Exception:
            failed = True
        schleife.aktiv(stop)
    return devices, failed


def match(devices, wanted):
    matches = [loc for loc, r in devices.items() if wanted and identity(r.info) == wanted]
    if len(matches) != 1:
        return None
    udn = devices[matches[0]].info.udn.strip().casefold()
    if sum(r.info.udn.strip().casefold() == udn for r in devices.values()) != 1:
        return None
    return matches[0]


def run(folder, search, bind, stop, emit, accept, previous=None, *, wait=None):
    emit("warning", text=LIMITS)
    reconnect = previous is not None
    if reconnect:
        wanted = identity(previous.info)
        if not wanted:
            emit("warning", text="Gerätekennung fehlt. Bitte selbst neu verbinden.")
            return
    else:
        try:
            wanted = load(folder)
        except (ValueError, OSError):
            wanted = None
            emit("warning", text="Gerätemerker nicht lesbar. Bitte Gerät auswählen.")

    def check(event):
        try:
            devices, failed = discover(search, bind, event)
        except OSError as e:
            raise RuntimeError("Netzwerksuche fehlgeschlagen.") from e
        selected = None if failed else match(devices, wanted)
        schleife.aktiv(event)
        accept(devices, selected, reconnect)
        if failed:
            raise ValueError("Gerätebeschreibung unvollständig. Keine automatische Verbindung.")
        if not devices:
            raise schleife.Warten("Noch kein Gerät gefunden.")
        if wanted and selected is None:
            raise ValueError("Letztes Gerät fehlt oder ist nicht eindeutig.")
        if reconnect:
            return "Wieder verbunden. Wiedergabe nur mit erneutem Start."
        return "Letztes Gerät vorgeschlagen." if selected else "Bitte Gerät auswählen."

    def report(code, reason):
        prefix = {"abbruch": "Angehalten. ", "fehler": "Erneuter Versuch. "}.get(code, "")
        emit("warning", text=prefix + reason)

    try:
        return schleife.lauf(
            folder, "discovery", check, stop, report, anzahl=3, pause=2, warte=wait, einmal=True
        )
    except schleife.Halt:
        return "stopp"
