### ⬇️ [RoomEQ-Player 0.7.0 für Windows herunterladen (ZIP)](https://github.com/Klaus-ctrl-prog/RoomEQ-Player/releases/download/v0.7.0/RoomEQ-Player-0.7.0-windows-portable.zip)

# RoomEQ-Player 0.8.0

**Vorabversion · früher KEFplayer** · [English](README.en.md) · [Handbuch](HANDBUCH.md)

RoomEQ-Player sendet Musik vom PC an einen UPnP/DLNA-Empfänger. Du kannst deine
Dateien unverändert abspielen oder ein Filterprofil laden. Pegel, Verzögerung
und Equalizer lassen sich für links und rechts getrennt einstellen.

Unabhängiges Projekt, gehört nicht zu Room EQ Wizard (REW) oder KEF.

**Entwurf für 0.8.0** · [Hinweise zur Vorabversion](CHANGELOG.md). Im Radiofenster läuft das gewählte Profil bei MP3 und FLAC automatisch. Nur bei AAC mit Filter ist einmalig ein vertrauenswürdiges FFmpeg auszuwählen. Der Download oben enthält die vorige Version. Der optionale Explorer-Eintrag legt lokale FLAC-Dateien ins offene Fenster. Erst „Abspielen“ startet Musik. Die Prüfung mit echter KEF, echtem Sender und echtem FFmpeg sowie der Empfang mit 176,4 und 192 kHz stehen aus.

## Grenzen

Das Profil wirkt nur auf Musik, die der Player selbst verarbeitet. Andere
Quellen bleiben unverändert. Der Player misst den Raum nicht. Welches Format
dein Gerät annimmt und ob ein Filter am Hörplatz hilft, musst du selbst prüfen.

**Stopp** · Wenn du während des Ladens stoppst, prüft der Player das noch einmal vor dem Start. Erscheint „Stopp nicht bestätigt“, **stoppe direkt am Gerät** und prüfe, ob du noch etwas hörst. Die Titelfolge endet und ein Senderwechsel unterbleibt. Nach einem Verbindungsverlust kann sich der Player wieder verbinden. Erst dein Klick startet die Wiedergabe erneut.

Wir haben die Korrektur nur mit simulierten Empfängern geprüft. Selbst wenn der Empfänger den Stoppbefehl annimmt, kann noch Musik aus seinem Puffer zu hören sein.

## Start in drei Schritten

1. Entpacke die [Windows-Vorabversion](https://github.com/Klaus-ctrl-prog/RoomEQ-Player/releases) vollständig. Lass `RoomEQ Player.exe` und `_internal` zusammen. „Latest“ bleibt 0.3.0.
2. Öffne das Fenster. „Dunkel / Hell“ merkt sich deine Wahl. Die Suche im lokalen Netz beginnt von selbst. Wähle deinen Empfänger und klicke auf „Verbinden“.
3. Stelle am Gerät eine niedrige Lautstärke ein. Füge eine Datei hinzu und starte zunächst mit dem Profil „Neutral“. Der Player ändert die Gerätelautstärke nicht.

## Prüfstand

Nur ein simulierter Empfänger wurde geprüft. **Kein echtes Gerät wurde getestet,
auch keine KEF.** Bei einem früheren Windows-Test blockierte die Anwendungssteuerung
die unsignierte EXE. Der Python-Weg öffnete das Fenster und übertrug eine stille
FLAC-Datei an den Simulator. Ein Klanggewinn ist offen.

## Fenster

**Radio** übernimmt eine lokale DPL-, M3U- oder PLS-Liste. Nach der stillen Prüfung genügt ein Klick auf den Sender zum Starten oder Wechseln. **Stopp** fordert das Ende der Wiedergabe an. Falls „Stopp nicht bestätigt“ erscheint, stoppe direkt am Gerät und prüfe die Ausgabe. Die Warteschlange oder der Senderwechsel bleibt dann stehen. Das gewählte Profil gilt auch für Radio. MP3 und FLAC nutzen den eingebauten Decoder. Nur für AAC mit Filter wähle einmal **FFmpeg für AAC …**. Neutral leitet der Player den geprüften Sender direkt weiter. [Sender und Formate](HANDBUCH.md#radio-im-fenster)

Im Bereich **Vorher / Nachher** wählt der Player einen Ausschnitt und prüft beide Fassungen nach dem Speichern. Du startest jede Wiedergabe mit einem Klick. Der offene Vergleich und der Blindvergleich dauern je Ausschnitt bis zu 20 Sekunden. Der Hörtest gleicht höchstens zehn Sekunden neu ab. Höre A und B einmal und dann je Runde X. Wiederholen ist jederzeit möglich. Der Abgleich gilt für die Dateien. Am Hörplatz kann das Ergebnis abweichen. [So funktioniert der Vergleich](HANDBUCH.md#vorher-und-nachher-im-fenster).

![Dunkle Ansicht mit leerer Warteschlange und neutralem Profil](docs/de-dark.png)

[Helle Ansicht](docs/de-light.png) · [Gerätetest melden](docs/TESTEN.md) · [Änderungen](CHANGELOG.md)

Die Bilder zeigen das Python-Fenster mit erklärender Fußzeile und leerem Protokoll.
Hoher Windows-Kontrast hat beim Start Vorrang.

### Wenn Windows die EXE blockiert


Windows kann die unsignierte EXE durch die Anwendungssteuerung sperren, etwa mit Fehler 4551. Lass den Schutz aktiviert. Du kannst RoomEQ-Player kostenlos aus dem Python-Quellpaket starten.

1. Lade unter [Releases](https://github.com/Klaus-ctrl-prog/RoomEQ-Player/releases) den **Quellcode** der gewünschten Version als ZIP herunter und entpacke ihn.
2. Öffne PowerShell im entpackten Ordner mit `pyproject.toml`. Für das Beispiel brauchst du Python 3.12 mit Tcl/Tk und dem Python-Launcher für Windows. Die Installation der Abhängigkeiten benötigt eine Internetverbindung.
3. Führe diese Befehle aus. Der Selbsttest öffnet kurz das Fenster. Der letzte Befehl startet die Oberfläche ohne Wiedergabe.

   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install .
   .\.venv\Scripts\python.exe -m kefplayer --version
   .\.venv\Scripts\python.exe -m kefplayer.gui --selftest
   .\.venv\Scripts\python.exe -m kefplayer.gui
   ```


## Installation

Profile, Einstellungen, Favoriten und Protokollorte von 0.4.1 bleiben verwendbar.
Der neue Befehl `roomeq-player` und der alte Befehl `kefplayer` starten dieselbe Anwendung.

[Installation und Befehle](HANDBUCH.md#installation) · [Radio](docs/radio.md) · [Status-API](docs/status-api.md) · [Windows-Paket bauen](tools/windows/README.md) · [MIT-Lizenz](LICENSE)
