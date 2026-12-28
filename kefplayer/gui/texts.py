"""Alle deutschen Texte der Oberflaeche an einer Stelle (keine Zahlen oder Aussagen ueber die
Hardware, die nicht belegt sind).
"""

from ..processing import FIREWALL_HINT as FIREWALL_HINT
from ..processing import STOP_UNCONFIRMED as STOP_UNCONFIRMED

NEUTRAL_SUMMARY = "Profil: neutral. Dateien werden unverändert gesendet."
NEUTRAL_CONVERT_SUMMARY = "Profil: neutral. Dateien werden umgewandelt ({what})."
PROFILE_SUMMARY = "Profil: {name}. Dateien werden verarbeitet (Preamp {preamp})."

VOLUME_HINT = "Die Lautstärke des Geräts wird nicht verändert."
SIGNALPATH_HINT = (
    "Das Profil wirkt nur auf Wiedergabe über RoomEQ-Player (PC -> DLNA). Equalizer APO, TV "
    "(optisch), "
    "Bluetooth und andere Quellen bleiben unverändert. Kanalunterschiede gibt es nur hier."
)
NO_RENDERER_HINT = (
    "Kein Renderer gefunden. Tipps: gleiches Netz prüfen, bei mehreren Netzwerkkarten die "
    "eigene IP "
    "(Bind-IP) setzen, die Adresse der Gerätebeschreibung (http://...) direkt eintragen, "
    "Firewall (UDP 1900) prüfen."
)
REJECTED_HINT = (
    "Der Renderer hat den Titel nicht gespielt. Ausweichoptionen (unverifiziert): MIME erzwingen "
    "(z. B. audio/x-flac) oder einfache protocolInfo verwenden."
)

ERR_NO_DEVICE = "Kein Gerät gewählt. Zuerst ein Gerät suchen und auswählen."
ERR_EMPTY_QUEUE = "Die Warteschlange enthält keine abspielbaren Dateien."
ERR_PROCESS_TARGETS = (
    "Nichts verarbeitet (Zieldateien würden kollidieren oder vorhandene überschreiben):"
)
ERR_BUSY = "Es läuft bereits ein Vorgang ({state})."
ERR_SERVER = "Medienserver konnte nicht starten ({error}). Anderen Port wählen."
ERR_NOT_AUDIO = "Keine unterstützte Audiodatei: {name}"
ERR_UNREADABLE = "Nicht lesbar: {name} ({error})"
