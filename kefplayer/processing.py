"""Beschriftung der vorbereiteten Ausgabe. Keine Auskunft über den Geräte-DSP."""
from __future__ import annotations

from .dsp import Profile

STOP_UNCONFIRMED = (
    "Stopp nicht bestätigt, bitte am Gerät stoppen. / "
    "Stop not confirmed, please stop at the device."
)

FIREWALL_HINT = (
    "Der Titel startete nie und der Renderer hat keine Datei abgerufen. Moegliche Ursache: "
    "Windows-Firewall "
    "blockiert den Medienserver. Zugriff nur im privaten Netz erlauben (Standard-Port TCP 8765)."
)


def describe(profile: Profile, preamp: float, delays: list[int], guard: float = 0.0) -> str:
    """Die Kanalzahl folgt der Ausgabe einschließlich einer möglichen Mono-Aufteilung."""
    if not delays:
        return "EQ unbekannt"
    n = len(delays)
    filters = [len(profile.channel_filters(ch)) for ch in range(n)]
    levels = [profile.channel_gain_db(ch) for ch in range(n)]
    details = []
    if any(filters):
        if n == 2:
            details.append(f"{filters[0]} Filter links, {filters[1]} rechts")
        else:
            details.append("Filter je Kanal " + "/".join(map(str, filters)))
    if profile.fir is not None:
        sizes = sorted({len(k.taps) for k in profile.fir.kernels.values()})
        details.append("FIR " + "/".join(map(str, sizes)) + " Werte")
    if preamp:
        details.append(f"Vorpegel {preamp:+.2f} dB".replace(".", ","))
    if any(levels):
        values = "/".join(f"{x:+.2f}" for x in levels).replace(".", ",")
        details.append(f"Kanalpegel {values} dB")
    if any(delays):
        details.append("Delay " + "/".join(map(str, delays)) + " Samples")
    if details:
        name = " ".join(str(profile.name or "").split())
        if name:
            details.insert(0, name[:48])
    else:
        details.append("umgewandelt")
    if guard:
        details.append(f"Schutz {guard:+.2f} dB".replace(".", ","))
    equalised = any(filters) or profile.fir is not None
    return " · ".join(["mit EQ" if equalised else "ohne EQ", *details])
