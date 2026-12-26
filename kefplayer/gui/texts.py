"""Alle deutschen Texte der Oberflaeche an einer Stelle (keine Zahlen oder Aussagen ueber die
Hardware, die nicht belegt sind).
"""

from ..processing import FIREWALL_HINT as FIREWALL_HINT

NEUTRAL_SUMMARY = "Profil: neutral. Dateien werden unveraendert gesendet."
NEUTRAL_CONVERT_SUMMARY = "Profil: neutral. Dateien werden umgewandelt ({what})."
PROFILE_SUMMARY = "Profil: {name}. Dateien werden verarbeitet (Preamp {preamp})."

VOLUME_HINT = "Die Lautstaerke des Geraets wird nicht veraendert."
SIGNALPATH_HINT = (
    "Das Profil wirkt nur auf Wiedergabe ueber KEFplayer (PC -> DLNA). Equalizer APO, TV "
    "(optisch), "
    "Bluetooth und andere Quellen bleiben unveraendert. Kanalunterschiede gibt es nur hier."
)
NO_RENDERER_HINT = (
    "Kein Renderer gefunden. Tipps: gleiches Netz pruefen, bei mehreren Netzwerkkarten die "
    "eigene IP "
    "(Bind-IP) setzen, die Adresse der Geraetebeschreibung (http://...) direkt eintragen, "
    "Firewall (UDP 1900) pruefen."
)
REJECTED_HINT = (
    "Der Renderer hat den Titel nicht gespielt. Ausweichoptionen (unverifiziert): MIME erzwingen "
    "(z. B. audio/x-flac) oder einfache protocolInfo verwenden."
)

ERR_NO_DEVICE = "Kein Geraet gewaehlt. Zuerst ein Geraet suchen und auswaehlen."
ERR_EMPTY_QUEUE = "Die Warteschlange enthaelt keine abspielbaren Dateien."
ERR_PROCESS_TARGETS = (
    "Nichts verarbeitet (Zieldateien wuerden kollidieren oder vorhandene ueberschreiben):"
)
ERR_BUSY = "Es laeuft bereits ein Vorgang ({state})."
ERR_SERVER = "Medienserver konnte nicht starten ({error}). Anderen Port waehlen."
ERR_NOT_AUDIO = "Keine unterstuetzte Audiodatei: {name}"
ERR_UNREADABLE = "Nicht lesbar: {name} ({error})"
