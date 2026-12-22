# KEFplayer an einer echten KEF testen

(English version: [TESTING.md](TESTING.md))

KEFplayer wurde bisher nur gegen einen simulierten Renderer getestet. Gesucht werden Besitzer einer **KEF LS50 Wireless (Gen1)**, die etwa 15 Minuten investieren. Andere UPnP/DLNA-Renderer (auch LS50 Wireless II, LSX) sind als Zusatzbericht ebenfalls willkommen, bitte das Modell angeben.

Der Test ist harmlos: KEFplayer sendet nur Audiodateien per UPnP/DLNA, **verändert nie die Lautstärke** und schreibt keine Einstellungen in den Lautsprecher. Mit neutralem Profil wird die Datei unverändert gesendet. Lautstärke vor dem Test bitte selbst auf ein leises Niveau stellen.

## Voraussetzungen

- PC und KEF im selben Netz.
- Eine FLAC-Datei (16 oder 24 Bit, 44,1 oder 48 kHz), am besten auch eine mit 96 kHz.

## 1. Installieren

**Weg A – Windows, ohne Python (empfohlen):** [KEFplayer-0.4.1-windows-portable.zip](https://github.com/Klaus-ctrl-prog/KEFplayer/releases/download/v0.4.1/KEFplayer-0.4.1-windows-portable.zip) herunterladen und entpacken. Sperrt Windows die EXE (Fehler 4551), den Schutz anlassen und Weg B oder die [Python-Anleitung im README](../README.md#wenn-windows-die-exe-blockiert) nutzen. Im entpackten Ordner eine Eingabeaufforderung öffnen (in die Adresszeile des Explorers `cmd` tippen, Enter) und in allen folgenden Befehlen `kefplayer.exe` statt `kefplayer` schreiben. Doppelklick auf `kefplayer.exe` öffnet die Oberfläche.

- Die EXE ist nicht signiert. Windows SmartScreen warnt deshalb eventuell: „Weitere Informationen“, dann „Trotzdem ausführen“.
- Beim ersten Abspielen fragt die Windows-Firewall eventuell nach Netzwerkzugriff: „Private Netzwerke“ erlauben, sonst kann die KEF die Datei nicht vom PC abrufen.

**Weg B – mit Python ab 3.10 (Windows, macOS, Linux):**

    pip install git+https://github.com/Klaus-ctrl-prog/KEFplayer@v0.4.1
    kefplayer --version

Erwartet: `kefplayer 0.4.1`. Findet das System den Befehl nicht, überall `python -m kefplayer` statt `kefplayer` verwenden.

## 2. Lautsprecher finden

    kefplayer discover

Notieren: wird die KEF gefunden (IP-Adresse)? Wenn nicht: `kefplayer probe --renderer <IP-der-KEF>` versuchen (IP aus der KEF-App oder dem Router).

## 3. Gerät abfragen

    kefplayer probe --renderer <IP-der-KEF>

Die Ausgabe in eine Datei kopieren (z. B. `probe.txt`). Sie enthält nur Gerätedaten, keine persönlichen Daten außer der lokalen IP-Adresse.

## 4. Abspielen mit neutralem Profil

    kefplayer play musik.flac --renderer <IP-der-KEF> --log test1.jsonl --diag-file diag1.json

Etwa 30 Sekunden hören, dann `n` (nächster Titel) oder `q` (Ende) mit Enter. Wenn vorhanden, dasselbe mit einer 96-kHz-Datei (`test2.jsonl`, `diag2.json`).

Notieren:
- Spielt die KEF? Nach wie vielen Sekunden beginnt der Ton?
- Aussetzer, Knackser, Abbruch?
- Reagieren `p` (Pause/Weiter) und `n` (nächster Titel)?

## 5. Optional: Oberfläche

    python -m kefplayer.gui

(Weg A: Doppelklick auf `kefplayer.exe`.) Lautsprecher suchen, eine Datei in die Warteschlange, abspielen, stoppen. Funktioniert das?

## 6. Bericht

Auf GitHub ein Issue mit der Vorlage **„Testbericht echte Hardware“** öffnen:
https://github.com/Klaus-ctrl-prog/KEFplayer/issues/new/choose

Anhängen: `probe.txt`, `test1.jsonl`, `diag1.json` (und ggf. die zweiten Dateien). Die Dateien enthalten Dateinamen der abgespielten Titel und lokale IP-Adressen; wer das nicht teilen will, kann sie vorher in einem Texteditor ersetzen.

Auch ein Bericht „funktioniert nicht“ ist wertvoll, gerade dann.

## Was nicht getestet werden muss

Filterprofile, Raum-EQ, Internetradio. Für den ersten Hardware-Test reicht das neutrale Abspielen.
