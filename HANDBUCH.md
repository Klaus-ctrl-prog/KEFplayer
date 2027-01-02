# RoomEQ-Player 0.8.0 · Handbuch zum Entwurf

Vorabversion. Echte KEF, echter Sender, echtes FFmpeg und 176,4 oder 192 kHz sind ungeprüft. [Versionshinweise](CHANGELOG.md).

## Automatische Suche im Fenster ab 0.5.1

**Stopp bei der Wiedergabe.** Auch während des Ladens kannst du „Stopp“ wählen. Meldet der Player „Stopp nicht bestätigt“, stoppe sofort am Gerät und prüfe, ob die Wiedergabe beendet ist. Die Folge endet in diesem Fall auch beim Überspringen. Ein weiterer Titel oder Sender startet erst nach einer neuen Bedienung. Ein fehlgeschlagener Stopp steht als `stop_failed` im Protokoll, das Ergebnis lautet `stop_unconfirmed`. Ein angenommener Stoppbefehl belegt keine Stille am Lautsprecher. Getestet wurde die Korrektur nur mit simulierten Empfängern.

Beim Öffnen sucht der Player im lokalen Netz. Mit „Stopp“ brichst du die Suche ab.
Er versucht es höchstens dreimal mit je zwei Sekunden Pause. Er sucht je zwei Sekunden
und liest bis zu acht Gerätebeschreibungen für je höchstens zwei Sekunden.
Beim zweiten gleichen Fehler hält er an. Mit „Suchen“ kannst du erneut beginnen.
Der Fenstertest mit --selftest und die Kommandozeile starten diese Suche nicht.

Der Player merkt sich für die Vorauswahl einen lokalen Prüfwert aus Gerätekennung,
Hersteller und Modell. Er liegt neben der Farbeinstellung im Ordner discovery.
Dort steht auch das Suchprotokoll. Prüfe das vorgeschlagene Gerät vor „Verbinden“.
Ein Gerätename allein reicht nicht. Die Kennung ist eine Selbstauskunft des Empfängers.

Bei kurzen Netzwerkausfällen versucht der Player denselben Startbefehl bis zu dreimal.
Zwischen den Versuchen wartet er eine halbe und dann eine Sekunde. Stopp bricht die Wartezeit ab.
Scheitert auch der dritte Versuch, hält die Warteschlange an.
Auch nach einem Verbindungsverlust während der Wiedergabe kann der Player erneut suchen.
Nur wenn derselbe Empfänger eindeutig wiedergefunden wird, verbindet der Player ihn neu.
Die Stoppwarnung bleibt mit der Fehlerursache bis zum nächsten Start sichtbar.
Hast du selbst „Stopp“ gedrückt, entfällt die Suche.
Der Player startet weder die Wiedergabe noch den nächsten Titel und ändert die Lautstärke nicht.
Prüfe am Empfänger, ob der alte Titel noch zu hören ist. Starte nur selbst erneut.

**Vorabversion · früher KEFplayer**

Unabhängiges Projekt, gehört nicht zu Room EQ Wizard (REW) oder KEF.
„Latest“ bleibt bei 0.3.0. Profile, Einstellungen, Radiofavoriten und Protokollordner aus 0.4.1 bleiben verwendbar.

[English quick start](README.en.md)

RoomEQ-Player spielt Audiodateien (FLAC, WAV, AIFF, Ogg, MP3; siehe „Dateiformate“) per UPnP/DLNA auf einem als UPnP/DLNA-Renderer erreichbaren Gerät ab und kann die Dateien vorher mit einem Filterprofil bearbeiten (PEQ, Preamp mit automatischem Headroom, Pegel/Delay je Kanal). Pro Titel wird protokolliert, was tatsächlich gesendet wurde und wie sich der Renderer verhielt.

## Wozu?

Im Bass prägt der Raum den Klang oft stärker als Lautsprecher oder Quelle: Raummoden erzeugen einzelne dröhnende Frequenzen, typischerweise zwischen 30 und 150 Hz. Die KEF-App zum Beispiel bietet dafür nur grobe Klangregler, keinen parametrischen EQ und keine getrennte Einstellung für links und rechts. RoomEQ-Player soll diese Lücke schließen: gezielte PEQ-Korrektur, Pegel und Delay je Kanal (z. B. bei außermittigem Hörplatz), ohne Zusatzgerät wie einen externen DSP.

**Gegenüber direktem Streaming (Tidal Connect, Spotify Connect, KEF-App):** Der einzige Vorteil ist diese Korrektur. Streaming direkt ist bequemer, braucht keinen laufenden PC und bietet den ganzen Katalog; RoomEQ-Player spielt nur eigene Dateien (siehe „Dateiformate“) und kann Streams von Diensten nicht bearbeiten. Wer im Raum keine hörbaren Bassprobleme hat, ist mit direktem Streaming besser bedient. Ob es solche Probleme gibt, zeigt eine Messung am Hörplatz (z. B. mit REW).

**Messung nötig:** Für eine sinnvolle Korrektur braucht man eine Messung am Hörplatz, z. B. mit REW und einem Messmikrofon. RoomEQ-Player liest EQ-Exporte von REW und Equalizer APO direkt ein (siehe „Filterprofil (JSON)“). Zum reinen Abspielen, auch für den Hardware-Test, ist keine Messung nötig.

Ein Klanggewinn durch RoomEQ-Player ist noch **nicht nachgewiesen** (siehe „Tests und Prüfstand“).

## Messungstitel bei REW-Textdateien

Steht direkt nach `Equaliser:` eine Anweisung wie `Channel: L` oder
`Preamp: -6 dB`, kann sie auch der Messungstitel sein. RoomEQ-Player zeigt
beim Import einen Hinweis und verarbeitet die Zeile weiterhin als Anweisung.
War sie als Titel gedacht, die Messung vor dem Abspielen umbenennen
(z. B. in „Sofa links“), erneut exportieren und die Kanäle und Pegel prüfen.

## Mono und getrennte Einstellungen

Hat ein Profil für links oder rechts einen Filter, Pegelversatz oder Delay,
kopiert RoomEQ-Player Mono vor der Bearbeitung auf beide Seiten. Jede Seite
bekommt ihre eigene Kette. Die automatische Vorabsenkung richtet sich nach
der lauteren Seite. Im Protokoll steht der Wechsel zu Stereo. Bei Radio mit EQ
setzt diese Aufteilung voraus, dass die Qualitätsprüfung Mono erkennt.

Bei ausschließlich gemeinsamen Einstellungen bleiben Monodateien einkanalig.
Im Radiofenster mit Profil erhält die Filterkette immer Stereo vom jeweiligen Decoder.
Die direkten Python-Aufrufe
`apply_profile` und `StreamingProfile` verarbeiten wie bisher genau die
übergebenen Kanäle. Für Audiodateien übernimmt `apply_source` die Aufteilung.

Bei gekennzeichneten Spatial-Profilen prüft der Import die Kanalblöcke
und die Zahl aktiver Filter. Ältere APO-Profile bleiben lesbar. Eine
einseitige Belegung ohne Kennung löst einen Hinweis aus.

## Dateiformate

- **Eingelesen:** FLAC, WAV, AIFF (`.aif`, `.aiff`), Ogg, MP3 (Dekodierung über libsndfile).
- **Ohne Filterprofil:** Die Originaldatei wird unverändert gesendet; der Renderer muss das Format selbst abspielen können.
- **Mit Filterprofil:** Die Datei wird dekodiert, bearbeitet und als FLAC (Standard) oder WAV (`--format`) neu geschrieben. Bei MP3 bleibt die Qualität der MP3-Quelle die Grenze.
- **Nicht unterstützt:** ALAC, AAC/M4A, DSD (DSF/DFF), WMA, APE. Solche Dateien vorher z. B. nach FLAC umwandeln.
- Für Radio gelten eigene [Qualitätsregeln](docs/radio.md).

Der neue Befehl heißt `roomeq-player`. Der Befehl `kefplayer` und das gleichnamige Python-Paket bleiben erhalten. Es gilt die MIT-Lizenz. Die [Änderungsübersicht](CHANGELOG.md) beschreibt die bisherigen Versionen.

> **Stand der Prüfung:** Getestet wurde bisher nur gegen einen **simulierten Renderer**. **Noch kein echtes Wiedergabegerät wurde getestet, auch kein KEF-Lautsprecher.** Die Validierung mit echter Hardware steht aus und ist frühestens ab März 2027 vorgesehen. Es gibt keine Aussage über einen nachgewiesenen Klanggewinn oder eine validierte Kompatibilität mit KEF-Hardware.

## Herunterladen

RoomEQ-Player entstand für die KEF LS50 Wireless (Gen1). Die Suche verwendet UPnP/DLNA-Dienste ohne Markenfilter.

### Vor der Wiedergabe

Mit `kefplayer probe` lassen sich die gemeldeten Formate ansehen. Beim Start einer Warteschlange liest der Player die Formatliste des Geräts über `GetProtocolInfo`. Vor jedem Titel vergleicht er den MIME-Typ der angebotenen Datei mit den HTTP-Formaten dieser Liste. Dabei geht der erkannte Dateiinhalt vor der Endung. Eine erzwungene MIME-Angabe überspringt den Abgleich. Eine fehlende Liste oder eine allgemeine Platzhalterangabe lässt die Unterstützung offen.

Bei einer Abweichung erscheint ein Hinweis im Terminal und im Protokoll der Oberfläche. Die Wiedergabe wird versucht. Abtastrate, Bittiefe und konkrete Codec-Varianten sind dadurch nicht bestätigt. Ohne Profil und ohne ausdrückliche Umwandlung bleibt die Originaldatei erhalten. Für einen neuen Versuch mit einer WAV-Übertragung etwa `kefplayer play "Titel.flac" --format wav` aufrufen. Alternativ ist `--format flac` möglich.

**Kurze Rückmeldung** · Geräteart, Hersteller und Modell, Dateiformat mit Hz und Bit, Original oder Umwandlung und das Ergebnis (spielt, startet nicht, bricht ab). Bitte keine IP-Adresse, Seriennummer, privaten Pfade, Musikdateien oder vollständigen Protokolle beifügen.

### Radio im Fenster

1. Öffne **Radio** und wähle **Senderliste laden**. Wähle eine lokale Liste aus PotPlayer (DPL), M3U oder PLS. Auch einfache Senderlisten mit der Endung M3U8 sind möglich. Verwende nur Listen aus vertrauenswürdigen Quellen. Beim Laden ruft der Player die enthaltenen Webadressen kurz zur Prüfung ab. Es bleibt still.
2. Der Player zeigt geeignete Sender mit Format und Bitrate. **Ausgelassene Sender anzeigen** nennt die Gründe. Bei erfolgreichem Import ersetzt die Auswahl die bisherigen lokalen Radiofavoriten. Eine leere oder unlesbare Liste überschreibt sie nicht. Die Datei mit der ursprünglichen Senderliste bleibt erhalten.
3. Ein Klick in die Senderzeile startet die erneute Prüfung und danach die Wiedergabe. Die laufende Zeile ist mit **Läuft** gekennzeichnet. Klicke zum Wechsel direkt auf einen anderen Sender. Wenn der Empfänger den Stopp des bisherigen Senders nicht bestätigt, bleibt der nächste gesperrt. Mit **Stopp** brichst du auch eine laufende Prüfung ab.

**Radio mit und ohne Filter** · Bei Neutral wird der geprüfte Sender direkt weitergereicht. Mit Profil verarbeitet der Player die Sendung einmal auf dem PC und liefert Stereo-WAV mit 24 Bit. Für MP3 und FLAC startet er seinen eingebauten Decoder in einem eigenen Prozess mit der Abtastrate des Senders. Für AAC mit Filter wähle unter **FFmpeg für AAC …** einmal eine vertrauenswürdige lokale Programmdatei. Kontrolliere Herkunft und Prüfsumme vor der Bestätigung. Der Player installiert nichts. Er prüft die Datei vor dem Start und übergibt dem Decoder ausschließlich die bereits geprüften Audiodaten über eine Pipe. Fehlt bei AAC die Freigabe oder passt das Profil nicht zur Senderrate, bleibt der Start gesperrt. Der Empfänger muss das Ausgabeformat annehmen. Die Anzeige „Filter aktiv“ bestätigt die Verarbeitung am PC. Die Gerätelautstärke bleibt unverändert.

**Ein Profil für Dateien und Radio** · Der Player merkt sich Pfad und Prüfsumme des Profils, die Decoderwahl sowie eine Kennung des letzten Senders in `wiedergabe.json` im lokalen Anwendungsordner. Die Geräteerkennung verwendet die bisherige Kennung. Ein geändertes Profil erneut laden oder bewusst Neutral wählen. Die Vorauswahl startet keinen Ton. Verzögerung, Pegel und EQ je Seite wirken zusammen mit gemeinsamen Filtern. Eine Absenkung zum Spitzenschutz gilt für beide Seiten. Beim Radio bleibt sie für den Rest dieses Senderstarts erhalten.

**Hinweis zur Sub-Summe** · Ab 0,5 dB rechnerischer Abschwächung bei 76,32 Hz erscheint ein Hinweis. Annahme sind identische Eingangssignale und eine Subwoofer-Summe aus L und R. Der Bezug sind zwei phasengleiche Kopien der stärkeren Seite. Die Vorschau nutzt 48 kHz oder die kleinste vorhandene FIR-Rate. Im Radio zählt die aktuelle Ausgaberate. Musik, Raum und die Trennung im Gerät können davon abweichen.

**Explorer** · In der portablen Windows-Fassung mit „Explorer …“ den FLAC-Eintrag für das eigene Windows-Konto hinzufügen oder wieder entfernen. Im Explorer „Mit RoomEQ Player öffnen“ wählen, gegebenenfalls unter „Weitere Optionen anzeigen“. Die Datei kommt in das bereits offene Fenster des Windows-Kontos. Nur lokale FLAC-Dateien ohne Umleitung sind zugelassen. Erst „Abspielen“ startet Musik. Vor dem Verschieben oder Löschen den Eintrag im gleichen Paket entfernen. Die Standardanwendung bleibt erhalten.

Manche Empfänger fragen zuerst eine kurze Probe ab. Im neutralen Betrieb prüft der Player den Sender für jeden weiteren Abruf erneut. Bei Filterbetrieb übernimmt eine neue Anfrage die laufende WAV-Ausgabe. Nach einem Empfangsabbruch gibt es begrenzte Wiederholungsversuche mit erneuter Prüfung. Codec und Abtastrate müssen gleich bleiben. Je Start sind bis zu fünf weitere Abrufe und höchstens zwei offene Verbindungen möglich. **Stopp** beendet die Verbindungen.

Die Favoriten liegen unter Windows im lokalen Anwendungsordner unter RoomEQ Player/Radio/stations.json. Die Datei enthält die Senderadressen im Klartext und kann private Zugangsparameter enthalten. Halte sie privat. Der Reiter verarbeitet bis zu 100 Einträge und 512 KiB pro Liste. [Prüfkriterien und Einschränkungen](docs/radio.md)

### Vorher und Nachher im Fenster

Wähle einen Titel und ein Profil mit aktiver Korrektur. Bei einem einzigen lesbaren Titel ist keine Auswahl nötig. **Vergleich vorbereiten** wählt bis zu 20 Sekunden aus der Mitte. Ist die Stelle still, versucht das Programm den Anfang und das Ende. **Ausschnitt** wechselt zwischen diesen Stellen. Der Ausschnitt muss mindestens eine Sekunde lang sein. Beim Vorbereiten bleibt es still.

Der Player verarbeitet den Titel samt Vorlauf, blendet beide Ausschnitte an den Rändern gleich ein und aus und gleicht sie nur durch Absenken ab. Übersteigt der Rest nach dem Schreiben und erneuten Lesen der 24-Bit-WAVs 0,01 LU oder die geschätzte Spitze −1 dBTP, sperrt er das Paar. Die angezeigten dB sind die zusätzliche Absenkung im Vergleich. Die Vorverstärkung des Profils ist davor schon eingerechnet.

**Ohne EQ** und **Mit EQ** starten jeweils dieselbe Stelle per Klick. Kein automatischer Titelwechsel. Ein Stopp vor dem Ende zählt nicht als vollständiger Durchlauf. Der Empfänger muss die ganze WAV abrufen und das Ende melden. Bei unklarem Abruf oder nach einem Gerätewechsel ist eine neue Vorbereitung nötig.

- Im **Blindvergleich** spielt A oder B die zufällig zugeordnete Fassung. Nach beiden Fassungen zeigt **Auflösen** die Zuordnung.
- Für den **Hörtest** wählt der Player innerhalb derselben Stelle höchstens zehn Sekunden und gleicht beide Fassungen dafür neu ab. Höre A und B zu Beginn einmal vollständig an. Danach genügt in jeder der 16 Runden ein Klick auf **X hören** und nach dem Ende auf **X ist A** oder **X ist B**. X wird in jeder Runde neu ausgelost. Du kannst A, B und X wiederholen. Ohne Wiederholungen sind es höchstens drei Minuten Musik. Treffer und Zuordnung siehst du erst am Schluss. Pause und Fortsetzung starten selbst keinen Ton. Die Vorliebe wird am Schluss getrennt erfragt und kann ausgelassen werden. Bei unabhängigem Raten erreichen rund 3,84 % der vorab festgelegten Serien mindestens 12 von 16 Treffern. Das Ergebnis sagt nichts darüber aus, was besser gefällt.
- Das lokale Protokoll im Unterordner Vergleiche neben dem Wiedergabeprotokoll enthält je Durchgang den Restunterschied. Erst am Ende stehen Zuordnung und Ergebnis darin. Die Titel für den Empfänger heißen in allen Fällen Ausschnitt.wav. USB, Bluetooth und externe Gerätefilter sind keine Bestandteile dieses Abgleichs.

**Nur digital abgeglichen.** Gleiche integrierte Lautheit der Dateien ist keine Garantie für gleiche Lautheit am Hörplatz. Geräteautomatiken, Startlatenz, Geräusche und Raumwirkung können Hinweise geben. Der Player verstellt keine Gerätelautstärke. Ohne bestätigten Geräteweg und gleichmäßiges Umschalten bleibt der Hörtest ein Probelauf.

### Mit und ohne Profil als Dateien vergleichen

```text
roomeq-player compare "Titel.flac" --profile "Raum.json" --start 30 --seconds 45 --out "Vergleich"
```

Der Befehl erstellt einen neuen Ordner mit A.wav und B.wav in zufälliger Reihenfolge. Er spielt nichts ab. Ohne Zeitangaben wird die gesamte Datei verglichen. Die Quelle muss in den Arbeitsspeicher passen. Beide WAVs haben 24 Bit und dieselbe Kanalzahl, Länge und Abtastrate. Zuerst den ganzen Titel filtern, dann denselben Ausschnitt wählen. Bei getrennten Monoeinstellungen wird auch die Referenz auf Stereo erweitert. Am Titelende wird die zusätzliche Laufzeit bei Delay berücksichtigt.

Zuordnung.json nennt die Profilseite, Anfangslautheit, Absenkungen, Endlautheit und geschätzte Spitzen. Erst nach dem Vergleich ansehen. Der Abgleich senkt ausschließlich ab. Die integrierte Lautheit orientiert sich an [ITU-R BS.1770-5](https://www.itu.int/rec/R-REC-BS.1770-5-202311-I/en). Tiefbass wird anders gewichtet als beim Hören in Zimmerlautstärke. Die digitale Lautheit bestimmt keinen sicheren Wiedergabepegel. Nach der Rundung werden höchstens 0,01 LU Unterschied und eine geschätzte Spitze bis −1 dBTP akzeptiert. Stille und Abschnitte unter 400 ms liefern keinen Vergleich. Ein vorhandenes Ziel wird nie ersetzt.

### Spielt der Titel mit EQ?

Sobald das Gerät Wiedergabe meldet, zeigt das Fenster beim Titel die für diese Ausgabe eingesetzten Filter pro Kanal, den Vorpegel und gegebenenfalls Kanalpegel, Delay und Schutzabsenkung. Der Vorpegel allein beschreibt keine Lautheitsänderung. Das geladene Profil und der gerade gesendete Titel können voneinander abweichen. Das Terminal zeigt denselben Status auch für Radio an. Bei Durchleitung bleibt der Stream ohne EQ. Bei fehlenden Angaben steht „EQ unbekannt“.

Die Anzeige beschreibt die von RoomEQ-Player angebotene Fassung. Was das Gerät intern verarbeitet und was am Hörplatz ankommt, lässt sich daraus nicht ablesen.

Die [Vorabversionen](https://github.com/Klaus-ctrl-prog/RoomEQ-Player/releases) enthalten das Windows-Paket. Bis zum Paket für 0.8.0 für den bisherigen Stand die Datei `RoomEQ-Player-0.7.0-windows-portable.zip` auswählen. Entpacke sie vollständig und lass `RoomEQ Player.exe` und `_internal` zusammen. Die EXE ist unsigniert.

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

Zum erneuten Start genügt der letzte Befehl im selben Ordner. Die [Anleitung zum Bau der Windows-ZIP](tools/windows/README.md) richtet sich an Entwickler.

Für die Installation der bisherigen Version 0.7.0 mit Git und Python ab 3.10 gilt

    pip install git+https://github.com/Klaus-ctrl-prog/RoomEQ-Player@v0.7.0

Etwas klappt nicht oder läuft mit einem anderen Modell? Ein kurzer Satz als [Issue](https://github.com/Klaus-ctrl-prog/RoomEQ-Player/issues) reicht. Wer genauer prüfen möchte: [docs/TESTEN.md](docs/TESTEN.md) (English: [docs/TESTING.md](docs/TESTING.md)). Die Lautstärke wird nie verändert.

## Einordnung

- Entwickelt und getestet ausschließlich gegen einen simulierten Renderer (`tests/mock_renderer.py`). Das Verhalten eines echten Geräts ist damit **nicht belegt**.
- Das Standardprofil ist **neutral**: ohne Profil und ohne `--format`/`--bits` werden Dateien unverändert gesendet. Es gibt keine Bass-Voreinstellung. Beispielwerte in dieser Datei sind Syntaxbeispiele, keine Empfehlungen und keine Messwerte.
- Nicht enthalten: Musikbibliothek, Streamingdienste (Spotify, Tidal, Qobuz u. a.), Lautstärkeregelung (die Lautstärke des Renderers wird nie verändert). Das Profil gilt für Dateien und den Reiter **Radio**. Die Oberfläche (tkinter, einfach gehalten, siehe „Oberfläche (GUI, 0.3.0)“) ist ein zusätzlicher Einstieg neben der Kommandozeile.

## Installation

Das Python-Paket benötigt Python ab 3.10, NumPy, SciPy und SoundFile. Zum Bauen installiert `pip` bei Bedarf `setuptools>=77`. Die Prüfergebnisse der früheren Versionen stehen unter „Tests und Prüfstand“.

Im Projektordner (dort liegt `pyproject.toml`):

    pip install .
    kefplayer --version          # oder, falls das Skript nicht im PATH liegt:  python -m kefplayer --version

## Befehle

| Befehl | Zweck |
|---|---|
| `kefplayer discover` | Renderer per SSDP suchen, zeigt IP und Beschreibungs-URL |
| `kefplayer probe [--renderer IP-oder-URL]` | Gerät, Dienste, Transportstatus und die vom Gerät gemeldeten Formate (Eigenangabe, kein Wiedergabetest) |
| `kefplayer response --profile P.json --fs 44100` | Rechnerischen Frequenzgang je Kanal und Preamp anzeigen, ohne etwas abzuspielen |
| `kefplayer process DATEI... --out ORDNER [--profile P.json]` | Dateien filtern und speichern |
| `kefplayer radio URL-oder-Favorit [--favorites DATEI]` | Internetradio mit geprüften MP3-, AAC- und FLAC-Streams. [Grenzen und Formate](docs/radio.md) |
| `kefplayer health [--renderer IP-oder-URL] [--json]` | Einmalige Gesundheitsprüfung: Renderer (HTTP, UPnP), Medienserver-Port (ohne laufenden Server muss er frei sein), Cache. Exitcode 1 nur bei `error`; `warn`/`unknown` liefern 0 (Entwicklungsstand nach 0.3.0) |
| `kefplayer play DATEI-ODER-ORDNER... [--profile P.json]` | Abspielen auf dem Renderer, Protokoll in `kefplayer_log.jsonl`; lokale, lesende Status-API auf `127.0.0.1:8766` (abschaltbar mit `--no-api`) |

Während `play` im Terminal: `n` = nächster Titel, `p` = Pause/Weiter, `q` = Ende (jeweils mit Enter).

Wichtige Optionen bei `play`:
- `--format flac|wav`, `--bits 16|24|32`: verlangen eine Umwandlung (FLAC höchstens 24 Bit, kein Resampling). Bei neutralem Profil wird **nur dann** umgewandelt, wenn eine dieser Optionen angegeben ist. Umgewandelte oder gefilterte Dateien verlieren Tags und Cover (Titel/Interpret gehen per DLNA-Metadaten an den Renderer).
- `--no-dither` (kein TPDF-Dither bei 16 Bit), `--cache-dir` (gefilterte Dateien behalten), `--always-process` (auch ohne Profil neu schreiben).
- `--poll` (Abfrageintervall, Standard 0,5 s), `--bind-ip` (mehrere Netzwerkkarten/VPN), `--host-ip`, `--port`, `--bind` (Schnittstelle des Medienservers, Standard `0.0.0.0`, siehe „Grenzen“).
- `--log DATEI`: Protokoll im JSON-Lines-Format. Standardmäßig wird `kefplayer_log.jsonl` verwendet; mit `--log DATEI` lässt sich ein eigener Protokollpfad bzw. Dateiname festlegen (z. B. `--log T01_neutral_16_44.jsonl`).
- Status-API (ab 0.2.0, Details in `docs/status-api.md`): `--no-api` (ganz aus), `--api-port` (Standard 8766), `--api-live` (Position/Transportstatus per gedrosselter Renderer-Abfrage, Standard aus), `--api-live-interval` (Mindestabstand der Live-Abfragen in Sekunden, mindestens 0,5, Standard 1,0), `--api-details` (Pfade/Gerätedaten zeigen, Standard verborgen), `--diag-file DATEI` (Diagnoseexport am Ende). Gesundheitsüberwachung (Entwicklungsstand nach 0.3.0, Standard an): `--no-health`, `--health-interval` (Standard 30 s, mindestens 15 s), `--health-fail-threshold` (Standard 2: ein einzelner Ausreißer meldet noch keinen Fehler, 1 = sofort); sie fragt im Leerlauf den Renderer lesend ab, nie während ein Titel spielt (Verhalten an einem echten Gerät ungeprüft). D1-Shadow-Entscheidungen werden im Diagnose-Endpunkt mit ausgegeben; sie führen keine Reparaturen aus (Details und PowerShell-Abfrage: [docs/repair-decisions.md](docs/repair-decisions.md)).
- Falls das Gerät Titel ablehnt, sind `--mime audio/x-flac` und `--plain-protocolinfo` Ausweichoptionen. Ob sie nötig sind, ist unverifiziert.

## Oberfläche

Start: `python -m kefplayer.gui` (im Projektordner bzw. mit installiertem Paket). Voraussetzung ist `tkinter`: Bei python.org-Installationen für Windows enthalten, unter Linux ist es meist ein eigenes Paket (z. B. `python3-tk`). Ohne `tkinter` meldet die Oberfläche das und beendet sich mit Exitcode 2; die Kommandozeile braucht `tkinter` nicht und importiert die Oberfläche nicht.

Die Oberfläche nutzt den unveränderten Player-Kern und bietet:
- Renderer suchen und verbinden, auch per Adresse.
- Warteschlange: Dateien oder Ordner hinzufügen, entfernen, nach oben/unten verschieben, leeren; Statusspalte je Titel.
- Profil laden (JSON oder Equalizer-APO-Text) oder neutral; Warnungen werden angezeigt, ein fehlerhaftes Profil wird im Protokoll gemeldet und das bisherige bleibt erhalten.
- Abspielen, Pause/Weiter, nächster Titel, Stopp; Protokollanzeige. Das Wiedergabeprotokoll ist dasselbe wie bei `play` (`kefplayer_log.jsonl` im aktuellen Ordner).

Optionen: `--no-dpi` (kein DPI-Aufruf unter Windows, zum Vergleich der Darstellung), `--selftest` (Fenster kurz öffnen, Daten ausgeben, beenden).

Einschränkungen:
- Nicht enthalten: Profil-Editor, Verarbeiten von Dateien ohne Wiedergabe (dafür `kefplayer process`), Frequenzgang-Anzeige, Anzeige der Status-API. Es gibt keine Windows-EXE der Oberfläche.
- Pause/Weiter ist nur eine Anforderung; der Zustand wird nicht bestätigt. Angezeigt wird die Wandzeit seit Titelstart, keine Wiedergabeposition.
- Preamp „auto“ wird ohne berechneten Wert angezeigt. Die Fehlermeldung bei einer ungültigen Profildatei nennt die erlaubten Formate noch nicht. Die Texte sind ohne Umlaute.
- **Ungeprüft:** Wiedergabe über die Oberfläche an einem echten Gerät (nur Simulator), das Aussehen mit `--no-dpi` unter Windows und das Verhalten der Statusspalte bei echten Fehlern am Gerät.

## Filterprofil (JSON)

Syntaxbeispiel, keine Empfehlung:

    {
      "name": "beispiel",
      "preamp_db": "auto",
      "filters": [ {"type": "peq", "fc": 3000, "gain_db": -2.0, "q": 3.0} ],
      "channels": { "R": {"gain_db": -0.5, "delay_ms": 0.0, "filters": []} }
    }

- Typen: `peq`, `lowshelf`, `highshelf`, `lowpass`, `highpass` (Biquads nach RBJ-Cookbook, Q-Form; Tief-/Hochpass 2. Ordnung).
- `fir` (optional): FIR-Filter als Stereo-WAV mit L und R, je Abtastrate ein Eintrag `{"rate": 48000, "file": "fir-48000.wav", "sha256": "..."}`. Die WAV liegt neben der Profildatei, hat 24 Bit oder mehr und 1 bis 65536 Werte je Kanal. Prüfsumme und Abtastrate müssen stimmen. Eine mitgelieferte passende Rate hat Vorrang. Nur aus einem geprüften 48-kHz-Bassfilter mit erkennbarem Direktanteil lassen sich fehlende 44,1, 88,2 und 96 kHz automatisch im Speicher erzeugen. Der Player rechnet beide Seiten getrennt und prüft Verstärkung, Betrag und Phase. Er vergleicht 20 bis 200 Hz alle 0,05 Hz mit der Vorlage. Maximal 0,08 dB und 0,01 Radiant nach Abzug einer beidseits gleichen Verzögerung sind zulässig. Die Umrechnung kann bis zu 3,34 ms gemeinsame Verzögerung hinzufügen. Ungeeignete Filter und fehlende Raten führen zu einem Fehler. Für 176,4 und 192 kHz bleibt eine eigene Datei nötig. Der FIR wirkt zusätzlich zu den übrigen Filtern, auch beim Radio. Bei Dateien bleibt der Nachlauf erhalten. Mono wird auf L und R gelegt, mehr als zwei Kanäle werden abgelehnt. Die Verzögerung im Filter selbst wird nicht herausgerechnet.
- `preamp_db`: `"auto"` setzt den Preamp so, dass der höchste Betragsgang aller Kanäle ≤ 0 dB bleibt (gemeinsam für beide Kanäle, die Balance bleibt). Ein manueller Wert wird verwendet, bei zu wenig Headroom gibt es eine Warnung. Für bearbeitete Dateien mit ganzzahligem PCM prüft RoomEQ-Player danach die Spitzen des ganzen Titels.
- Import von Equalizer-APO-/REW-Textdateien (`Preamp`, `Filter n: ON PK|LS|HS|LSC|HSC|LP|HP ...`, `Channel: L|R`, `Delay: ms` mit 0 bis 50 ms). Nicht Unterstütztes (z. B. `Include`, `Convolution`, `BW Oct`, Delay in Samples) und Delay außerhalb von 0 bis 50 ms führen zu einem Fehler statt stillem Ignorieren.
- **Shelf-Filter aus APO-Dateien:** Equalizer APO kennt mehrere Shelf-Varianten (LS/HS, LSC/HSC, "LS 6dB/12dB") mit unterschiedlicher Definition von Fc (Eck- oder Mittenfrequenz) und Steilheit. Gelesen wird nur die Q-Form (`Fc`, `Gain`, `Q`); Formen mit dB/Oktave-Angabe werden abgelehnt. Auch bei der Q-Form ist **nicht verifiziert**, dass Fc und Q exakt wie in APO/REW zu verstehen sind. Dazu erscheint bei jedem importierten Shelf ein Hinweis. Vor der Nutzung den Frequenzgang mit `kefplayer response` gegen REW vergleichen. Ebenso unverifiziert: der Standard-Q (0,7071) von `LP`/`HP` ohne Q-Angabe.
- Hinweise beim Laden eines Profils (nur Warnungen, keine Sperre): Filter im Bassbereich unter 150 Hz (mögliche Doppelkorrektur, wenn dieselbe Korrektur schon an anderer Stelle im Signalweg wirkt, z. B. in einem Subwoofer-DSP), Filter über 150 Hz (sinnvoll nur auf Basis über mehrere Positionen gemittelter Messungen), Boosts (vorher prüfen, ob an der Stelle ein Einbruch durch Auslöschung vorliegt; solche Einbrüche lassen sich nicht wegentzerren), positiver Preamp (Clipping-Gefahr), Kanalunterschiede wirken nur auf diesen Signalweg.
- Ohne Umwandlung bleibt das neutrale Original bytegleich. Vor der Wiedergabe prüft der Player erkannte Float-Dateien auf NaN und unendliche Werte. Bei Bearbeitung werden ungültige Samples vor der Filterung abgewiesen.
- Bei aktivem Profil und ganzzahliger PCM-Ausgabe schätzen Dateiverarbeitung und Player vor der Quantisierung auch Spitzen zwischen Samples. Sie verwenden die vier Phasen des Beispielfilters aus [ITU-R BS.1770-5, Anhang 2](https://www.itu.int/rec/R-REC-BS.1770-5-202311-I/en) und berücksichtigen mindestens die größte Sample-Amplitude. Erst wenn die Schätzung mit 0,70 dB Reserve die PCM-Grenze überschreitet, senken sie den ganzen Titel auf allen Kanälen gemeinsam ab. Die Anzeige nennt Schätzung und Pegeländerung. Extreme Signale können trotz der Reserve bei der Rekonstruktion übersteuern.
- Die direkte Auslieferung des Originals bleibt unverändert. Die Python-Funktion `apply_profile` verwendet weiterhin eine Samplegrenze. Die zusätzliche Schätzung übernimmt `apply_source` mit aktivem Profil und angegebener Grenze. Die Radio-Pipeline zeigt nur die höchste Schätzung des letzten Decoderabschnitts vor der PCM-Ausgabe an. Sie passt dafür weder Pegel noch Pufferung an. Beim Decoderwechsel beginnt die Schätzung von vorn.
- Beim Umwandeln in ganzzahliges PCM werden zu hohe Spitzen auch bei neutralem Profil mit einem gemeinsamen Faktor für alle Kanäle abgesenkt. Die Wiedergabe meldet die Absenkung. Gleitkomma-Ausgaben dürfen Werte über 1 enthalten. Bei erneuter Quantisierung auf 16 Bit wird standardmäßig TPDF-Dither eingesetzt. Die Abtastrate bleibt erhalten.
- Für EQ-Vergleiche mit WAV-Quellen in beiden Durchläufen dasselbe Zielformat wählen, etwa `--format wav --bits 24` für PCM24. Die Schutzabsenkung je Durchlauf im Protokoll prüfen.
- APO-Import unterstützt einen gemeinsamen Preamp. Zahlen mit mehrdeutigem Komma wie `1,000` bitte als `1000` oder `1.000` schreiben. Frequenz, Gain und Delay benötigen die Einheiten Hz, dB und ms. Exponenten und getrennte Vorverstärkungen für einzelne Kanäle werden abgewiesen.

## Protokoll (`kefplayer_log.jsonl`)

Ein JSON-Objekt pro Zeile. Wichtige Felder im Ereignis `track_end`:

| Aspekt | Feld |
|---|---|
| Format | `served_format` (Format, Untertyp, Bit, Samplerate, Kanäle der gesendeten Datei) und `mime` |
| Abbrüche | `end_reason`: `ended`, `error`, `never_started`, `timeout`, `skipped`, `stopped`, `prepare_error`. Dazu `ended_early` (Ende deutlich vor der Dauer) und `last_position_s` |
| Startverzögerung | `startup_delay_s` (Play-Befehl bis Status PLAYING) |
| Lückenübergänge | `gap_before_s` (Ende des Vorgängers erkannt bis PLAYING des nächsten) |
| Pegel | Ereignis `track_processed`: `preamp_db`, `peak_in_dbfs`, `peak_out_dbfs`, `guard_gain_db` |
| Verhalten des Renderers am Medienserver | `requests`: HEAD/GET, `Range`, Status, gesendete Bytes |

Das Ereignis `sink` enthält die vom Gerät gemeldeten Formate. `cleanup_failed` meldet eine temporäre Datei, die nicht gelöscht werden konnte (die Wiedergabe läuft weiter).

**Zeitauflösung:** Beim Warten auf den Start und in den letzten 3 s vor dem Titelende wird alle 0,05 s abgefragt, sonst alle `--poll` s. Die Werte sind daher auf etwa 0,05 s genau (bei Startverzögerung und Lücke), sonst gröber. Ein Hörvergleich bleibt für die Beurteilung von Lücken maßgeblich.

## Tests und Prüfstand

**Historischer Stand im PR #2 (Branch `phase-bc-diagnose-health`, Commit `0fa0568`, 17.11.2026):** GitHub Actions hat die vollständige Testsuite mit 769 gesammelten Tests auf beiden Plattformen erfolgreich ausgeführt:

- [Windows, Python 3.12 — Run 44062638651](https://github.com/Klaus-ctrl-prog/RoomEQ-Player/actions/runs/44062638651): 757 bestanden, 12 übersprungen, 0 fehlgeschlagen. Die 12 übersprungenen Tests benötigen unter Windows/MSVC zusätzliche `np.longdouble`-Präzision, die dort nicht verfügbar ist.
- [Ubuntu — Run 44062638651](https://github.com/Klaus-ctrl-prog/RoomEQ-Player/actions/runs/44062638651): 758 bestanden, 11 übersprungen, 0 fehlgeschlagen. Die übersprungenen GUI-Tests benötigen ein Display.
- Beide CI-Jobs verwenden den Renderer-Simulator. Das ist kein Nachweis für das Verhalten eines realen Geräts. Der PR bleibt offen und ungemergt.

Historischer Stand 0.3.0: Die Testsuite umfasste 679 Tests: 51 zur Oberfläche (`tests/test_gui_*.py`: 25 Controller, 15 Anzeigelogik, 11 Fenster) und 628 bis 0.2.1 (119 zur Wiedergabe, 145 zur Status-API, 53 zu den L/R-Funktionen und zur APO-Delay-Grenze, 311 zu Rückwärtskompatibilität gegen 0.2.0, numerischer Stabilität, Randfällen, Simulator und Fehlerbehandlung von `process`; Stand der Veröffentlichung 0.2.0: 264). Sie läuft ausschließlich gegen den simulierten Renderer (`tests/mock_renderer.py`) und braucht weder ein Wiedergabegerät noch ein Heimnetz. **Alle Nachweise stammen aus Tests mit dem Simulator, nicht aus Tests mit echter Hardware.**

**Windows** (vom Entwickler ausgeführt, getrennt von den Linux-Läufen):

| Umgebung | Nachweis |
|---|---|
| Windows 11, CPython 3.12.10, pytest 9.2.0 | 264 Tests, drei erfolgreiche vollständige Testläufe |
| Windows 11, CPython 3.12.10 | `tests/test_upnp.py::test_server_request_log` einzeln wiederholt: 10 von 10 Läufen erfolgreich |
| Windows, CPython 3.12.10 (Prüfziel; Windows-Version und Bibliotheksversionen für diesen Lauf nicht festgehalten) | 628 Tests (Stand nach 0.2.0): 616 bestanden, 12 übersprungen (Referenz in erweiterter Genauigkeit unter Windows nicht verfügbar, siehe CHANGELOG), 0 fehlgeschlagen; ein Lauf |
| Windows 11 Home (Build 26300), CPython 3.12.10 (64 Bit), numpy 2.5.4, scipy 1.18.1, soundfile 0.14.0 (libsndfile 1.2.2), pytest 9.2.0 | 628 Tests mit dem Release-ZIP v0.2.1 (SHA-256 `43fb5fe0f269cc8993d05f00f2b58bc61d2762cf05445379ef81835969af784c`): 616 bestanden, 12 übersprungen (`np.longdouble` nur float64), 0 fehlgeschlagen, 84,9 s; ein Lauf am 15.11.2026. Zusätzlich `kefplayer process` mit einer beschädigten Datei: Meldung `Fehler: …`, Exitcode 2, kein Traceback |

Die Windows-Läufe mit 264 Tests erfolgten vor der reinen Textänderung des Hinweises zu Filtern im Bassbereich in `kefplayer/dsp.py` (siehe CHANGELOG, Abschnitt „Geändert“) und wurden nicht wiederholt. Die Filterlogik ist unverändert. Der erste Lauf mit 628 Tests (vorletzte Zeile der Tabelle) umfasst die geänderte Fassung und alle Tests nach 0.2.0 (siehe CHANGELOG, Abschnitt „0.2.1“). Er erfolgte vor dem Entfernen vereinzelter CR-Zeichen und einer zusätzlichen Leerzeile am Dateiende in `kefplayer/cli.py`, `tests/test_cli.py` und `tests/test_audio_edge_cases.py`, vor der Berichtigung eines Satzes in der Modulbeschreibung von `tests/test_audio_edge_cases.py` und vor der Anhebung der Version auf 0.2.1 (`kefplayer/__init__.py`, `pyproject.toml`, eine Zeile in `tests/test_api.py`). Mit dem Release-ZIP v0.2.1 wurde unter Windows danach erneut getestet (letzte Zeile der Tabelle).

**Linux** (jeweils frische virtuelle Umgebung, `pip install ".[test]"`, `pip check` ohne Befund, `kefplayer --version` und `python -m kefplayer --version` ergeben `kefplayer 0.2.0`; Lauf vom 15.11.2026 mit dem Stand von 0.2.0, pytest 9.2.0):

| CPython | numpy | scipy | soundfile | Ergebnis |
|---|---|---|---|---|
| 3.10.20 | 2.2.6 | 1.15.3 | 0.14.0 | 264 bestanden |
| 3.11.18 | 2.4.6 | 1.17.1 | 0.14.0 | 264 bestanden |
| 3.12.3 | 2.5.4 | 1.18.1 | 0.14.0 | 264 bestanden |
| 3.13.18 | 2.5.4 | 1.18.1 | 0.14.0 | 264 bestanden |

**Linux, Zwischenstand nach 0.2.0 (vor 0.2.1):** volle Testsuite mit 317 Tests am 15.11.2026, in den bereits vorhandenen Testumgebungen (nicht neu aufgesetzt, ohne erneutes `pip install` und `pip check`) mit denselben Bibliotheksversionen wie in der Tabelle: CPython 3.10.20, 3.11.18, 3.12.3 und 3.13.18, jeweils 317 bestanden.

**Linux, Stand 0.2.1:** volle Testsuite mit 628 Tests am 15.11.2026 mit denselben Bibliotheksversionen wie in der Tabelle: CPython 3.10.20, 3.11.18, 3.12.3 und 3.13.18, jeweils 628 bestanden, keine übersprungen. Diese Läufe erfolgten wie der Windows-Lauf vor der Bereinigung der drei genannten Dateien und vor der Anhebung der Version auf 0.2.1. Mit dem veröffentlichten Stand wurde nur CPython 3.12.3 ausgeführt: 628 bestanden.

**Stand 0.3.0 (Oberfläche):** Linux, CPython 3.12.3 mit Tk unter xvfb: volle Testsuite mit 679 Tests, 679 bestanden, davon 51 neue Tests der Oberfläche; ohne Display werden 11 Tk-Tests übersprungen. Windows 11, dokumentierter Testlauf vom 16.11.2026 (CPython 3.12.10, Tk 8.6.15, neue virtuelle Umgebung): die 51 Tests der Oberfläche bestanden. Diese Angaben stammen aus dem vorliegenden Testbericht des Entwicklers und wurden im aktuellen Arbeitslauf nicht erneut ausgeführt. Ausgeführt wurden nur die Tests der Oberfläche; die volle Testsuite wurde für 0.3.0 unter Windows **nicht** ausgeführt. Für 0.3.0 wurde auf Linux nur CPython 3.12.3 ausgeführt, die weiteren Versionen der älteren Linux-Zeilen oben sind für 0.3.0 nicht neu ausgeführt.

Nicht getestet: Windows mit anderen Python-Versionen als 3.12.10, macOS sowie echte Wiedergabegeräte.

Die Tests decken unter anderem ab: Filter-Eigenschaften, unabhängige L/R-Funktionen (EQ, Pegel, Delay, Kanaltrennung, Dateilänge), neutralen Durchlauf bitgenau (16/24 Bit; 44,1/48/96 kHz), Medienserver (Range, HEAD, 416, nur registrierte Token), UPnP (Beschreibung, SOAP-Fehlercodes, DIDL, SSDP per Unicast) und Wiedergabe (Reihenfolge, Pause, Überspringen, Stopp, Ablehnung, nie startender Renderer, zu frühes Ende, verschwindender Renderer, fehlgeschlagenes Löschen).

Status-API (0.2.0): 145 Tests (Sammler, Datenschutz, HTTP-Härtung, Wiedergabe unter API-Last unverändert, Live-Abfrage nur `Get*` und gedrosselt, Kommandozeile, Beenden). Vierzehn absichtliche Sabotageversuche an den Schutzmaßnahmen wurden bei der Entwicklung jeweils von einem Test erkannt (die dafür verwendeten Skripte liegen nicht im Repository). Siehe `docs/status-api.md`.

### Weitere Eigenprüfungen der Entwicklung

Einmalig am 14.11.2026 unter Linux mit Skripten durchgeführt, die **nicht im Repository liegen**. Die Ergebnisse sind daher nicht unabhängig nachvollziehbar. „Bitgenauigkeit“ bezieht sich auf die vom Medienserver ausgelieferten Bytes (gegen den Simulator), nicht auf das, was ein Renderer daraus macht.

| Frage | Prüfung | Ergebnis |
|---|---|---|
| Filterformeln | 4000 Zufallsfilter (5 Typen, 44,1–192 kHz) gegen die analogen RBJ-Prototypen mit Bilinear-Transformation und Vorverzerrung | größte Abweichung 5·10⁻⁸ dB, wo der Betrag über −80 dB liegt |
| Rechengenauigkeit | float64-Kette (wie im Player) gegen longdouble-Referenz, 2 s Rauschen | höchstens −215 dBFS (192 kHz, tiefe schmale Filter); zum Vergleich 24-Bit-LSB = −138,5 dBFS |
| Headroom | 300 Zufallsprofile, 400 000 Frequenzpunkte | Spitze nach Preamp nie über 0 dB, höchstens 0,01 dB zu konservativ |
| Einschwingen | Vollaussteuerungs-Sinus auf der Boost-Frequenz, hart eingeschaltet | keine Spitze über dem Eingangspegel (Q 2, 5, 10) |
| Bitgenauigkeit | 6 MiB Zufallsbytes ganz und in 7 Range-Stücken; 14,5 MB 24/96-FLAC über Player und Simulator | Bytes identisch (sha256) |

Lücke im Simulator (Renderer-Sicht, Standard-`--poll` 0,5 s): von 0,53 s (vor der Umstellung auf schnelles Abfragen) auf 0,08 s; darin stecken 0,05 s künstliche Startverzögerung des Simulators. Das sagt nichts über das Gerät.

## Was **nicht** geprüft ist

- Reale Geräte (Validierung ausstehend, frühestens ab März 2027): ob sie die Titel annimmt, welche Formate/Samplerates/Bittiefen sie wirklich spielt, wie sie auf DIDL-Metadaten und `protocolInfo` reagiert, Startzeiten, Lücken, Abbrüche, Pegelverhalten.
- Ob Shelf-Filter und `LP`/`HP`-Standard-Q wie in Equalizer APO/REW wirken (siehe oben). Die tatsächliche Spitzenspannung am analogen Ausgang wurde nicht gemessen. Das Ausklingen von Filtern (Schwanz) nach dem Dateiende wird nicht erzeugt.
- SSDP-Multicast im Heimnetz (getestet nur per Unicast). Echte Zeitwerte (Simulator läuft beschleunigt). Windows mit anderen Python-Versionen als 3.12.10 sowie macOS.
- Schnelles Abfragen (alle 0,05 s beim Warten auf den Start und in den letzten 3 s vor dem Titelende, je zwei Anfragen): ob die UPnP-Umsetzung des Geräts das verträgt, ist unbekannt. Das Intervall lässt sich bisher nur im Code ändern (`fast_poll_s`), nicht auf der Kommandozeile.
- Die schnelle Endeerkennung setzt voraus, dass das Gerät die Wiedergabeposition (`RelTime`) meldet. Fehlt sie, fällt der Player auf `--poll` zurück, und die Lücke ist dann wieder etwa ein Abfrageintervall groß. Nicht getestet.
- Import echter REW-/APO-Exportdateien: nur mit selbst geschriebenen Beispielzeilen getestet.
- Aufräumen temporärer Dateien unter realen Sperrbedingungen (Virenscanner, offene Verbindungen): nur mit simuliertem Löschfehler getestet. Die Aufräum-Option des Temp-Ordners (`ignore_cleanup_errors`) ist nicht durch einen eigenen Test abgedeckt.
- Status-API: die PowerShell-Beispiele in `docs/status-api.md` sind nicht geprüft; `--api-live` nicht gegen ein echtes Gerät (Verhalten bei zusätzlichen Abfragen unbekannt).
- Oberfläche: Wiedergabe über die Oberfläche an einem echten Gerät, das Aussehen mit `--no-dpi` unter Windows, die Statusspalte bei echten Fehlern, andere Windows- und Python-Versionen.
- Hörbarkeit/Klang. Es wurde nichts gemessen oder gehört.

## Hinweise für Windows 11

Die Testsuite lief unter Windows 11 (CPython 3.12.10) gegen den Simulator. Die folgenden Punkte betreffen den Betrieb mit echtem Renderer; sie sind erwartbare Stolpersteine und nicht praktisch geprüft.

- Start: Liegt `kefplayer` nicht im PATH, `python -m kefplayer` (oder `py -m kefplayer`) verwenden.
- Firewall: Beim ersten `play` fragt Windows nach Zugriff für Python. Eingehend TCP 8765 im **privaten** Netz erlauben. Symptom bei Blockade: `never_started`, im Protokoll bei `requests` keine Einträge.
- Mehrere Netzwerkadapter (WLAN, Ethernet, Hyper-V, WSL, VPN): findet `discover` nichts, `--bind-ip <PC-IP>` setzen oder die Beschreibungs-URL direkt mit `--renderer` angeben. Die eigene Adresse für den Renderer wird anhand der Route zum Gerät bestimmt.
- Temporäre Dateien können durch Virenscanner oder offene Verbindungen gesperrt sein: wird abgefangen (`cleanup_failed`, Wiedergabe läuft weiter).
- Pfade über 260 Zeichen (tiefe Album-Ordner) können scheitern, sofern lange Pfade in Windows nicht aktiviert sind. Nicht abgefangen.
- Ruhezustand: Schläft der PC während der Wiedergabe ein, bricht sie ab. Nicht abgefangen, Energiesparplan anpassen.
- Konsole: Sonderzeichen in Dateinamen werden bei der Anzeige ersetzt, Dateien selbst bleiben unverändert.

## Informationen zur KEF (Quellen, nicht selbst geprüft)

- Offizielle KEF-FAQ ([us.kef.com/pages/ls50-wireless-faq](https://us.kef.com/pages/ls50-wireless-faq)): "LS50 Wireless does not support gapless playback." (B16); "Disabling Gapless Control on media players (e.g. BubbleUPnP) may solve some playback stability issues." (B5); die KEF ist ein DLNA Digital Media Renderer (B13); Hi-Res-Dateien über 5-GHz-WLAN empfohlen. Die Seite nennt die Hardware-Generation nicht. Die unterstützten Netzwerkformate stehen dort nur als Bild und waren nicht lesbar.
- Community-Berichte, widersprüchlich: Roon-Forum 2019 ([Thread](https://community.roonlabs.com/t/kef-ls50w-cant-play-hi-res-above-96khz/70103)): ein Nutzer kann über 96 kHz nicht abspielen, andere berichten 24/192 ohne Probleme. Audirvana-Forum ([Thread](https://community.audirvana.com/t/audirvana-stops-end-of-first-track-upnp-kef-lsx/16808)): bei KEF LSX/LS50 Wireless stoppt UPnP-Wiedergabe am Titelende oder nach dem ersten Titel, Abhilfe nur durch Aus- und Einstecken der KEF, keine bestätigte Ursache. JRiver-Forum ([Thread](https://yabb.jriver.com/interact/index.php/topic,118497.0.html)): ein Geräteprotokoll nennt `SetNextAVTransportURI` als unterstützt, gleichzeitig werden 1–2 s Pause bei Live-Aufnahmen berichtet (aus zweiter Hand, Generation unklar).
- Folgerung für diesen Player: Lückenlosigkeit wird nicht angestrebt, `SetNextAVTransportURI` ist bewusst nicht umgesetzt. Ziel ist die kleinstmögliche, gemessene Lücke. Ob die KEF 24 Bit/192 kHz über UPnP annimmt, ist unbelegt, bis die Tests ab T02 (unten) mit echter Hardware gelaufen sind.

## Geplante Hardware-Validierung (ausstehend, frühestens ab März 2027)

Diese Prüfliste ist für Tests mit einer echten KEF vorgesehen und wurde **noch nicht ausgeführt**. Pro Schritt nur eine Änderung.

Vorab: Lautstärke der KEF fest einstellen und notieren, keine weiteren Einstellungen am Renderer ändern. Software-Equalizer, die systemweit auf dem PC wirken (z. B. Equalizer APO), greifen auf diesem Weg nicht, weil die Datei per DLNA ausgeliefert wird; eine Doppelfilterung entsteht dadurch nicht. Immer mit `--log` und einem eindeutigen Dateinamen pro Test arbeiten, z. B. `--log T01_neutral_16_44.jsonl`.

1. `kefplayer discover`, dann `kefplayer probe`. Notieren: IP, Beschreibungs-URL, gemeldete Sink-Formate. Findet `discover` nichts: `--bind-ip <PC-IP>`, Firewall prüfen, sonst die URL direkt mit `--renderer` angeben.
2. **T01** neutral, 16 Bit/44,1 kHz: ein Album-Ordner (mindestens 3 Titel, davon zwei, die nahtlos ineinander übergehen) ohne Profil und ohne `--format`/`--bits`. Auswerten: Wird gespielt? `served_format`, `startup_delay_s`, `gap_before_s`, `end_reason`. Hören: Lücke an den Übergängen?
3. **T02, T03, …** nur das Format ändern: 16/48, dann 24/48, 24/96, 24/192. Samplerate kommt aus der Quelldatei (kein Resampling), die Bittiefe lässt sich mit `--bits` ändern. Möglichst dasselbe Stück in verschiedenen Formaten verwenden (sonst im Log vermerken, dass Stück und Format wechseln). Notieren, ab wann `error`, `never_started` oder `ended_early` auftreten.
4. **T10** Wirksamkeit der Filterkette: `--profile examples/test_tiefpass_500.json` mit einem Titel aus T01. Erwartung: deutlich dumpferer Klang (Tiefpass 500 Hz). Hört man ihn nicht, wird die gefilterte Datei nicht gespielt. Zurück zu neutral, gegenhören.
5. **T11** Pegel/Headroom: eigenes Profil mit einem Boost laden (vorher `kefplayer response` ansehen), laut aufgenommenen Titel spielen. Prüfen: `preamp_db` im Log, `peak_out_dbfs` ≤ 0, kein Clipping hörbar. Boosts nur, wenn kein Einbruch durch Auslöschung vorliegt.
6. Falls Titel abgelehnt werden: einzeln `--mime audio/x-flac`, danach `--plain-protocolinfo` testen und das Ergebnis protokollieren.
7. Logdateien und Beobachtungen (Hörnotizen, Uhrzeit, Lautstärke) sichern und auswerten. Danach bewerten: funktioniert ein Weg zuverlässig und mit wirksamer DSP-Kette?

## Offen für stabile Wiedergabe mit kleinen Lücken

Erst nach T01 sinnvoll zu entscheiden, weil das Fehlerbild der KEF unbekannt ist:
- Kein Ereignis-Abo (UPnP-Events, `LastChange`): Titelende und Start werden per Abfrage erkannt.
- Keine Wiederholung bei `never_started`: der Titel wird übersprungen, die Warteschlange läuft weiter.
- Ein externer Stopp (Fernbedienung, Eingangswechsel an der KEF, Abbruch am Titelende) erscheint als Ende. Er wird mit `ended_early` markiert, die Warteschlange läuft aber mit dem nächsten Titel weiter. Kein Fortsetzen per Seek.
- Kein zeitbasierter Rückfall für die Endeerkennung (nur über die gemeldete Position) und keine Kommandozeilenoption für das schnelle Abfrageintervall.
- Kein Schutz vor Ruhezustand des PCs.
- Kein Dauerstream-Modus (die ganze Warteschlange als ein durchgehender Strom, damit das Gerät nie einen Titelwechsel sieht). Das wäre die einzige Möglichkeit zu echter Lückenlosigkeit, kostet aber Titelgrenzen, Überspringen und Positionsanzeige, und ob die KEF unbegrenzte Streams annimmt, ist unbekannt.

## Status-API (0.2.0)

- Lokal (nur `127.0.0.1`), nur lesend (GET/HEAD, keine Steuerbefehle), eigenständiges Modul `kefplayer/api.py`, vollständig abschaltbar mit `--no-api` (dann wird das Modul nicht einmal importiert). Endpunkte: `/api/v1/status`, `renderer`, `dsp`, `audio`, `logs`, `diagnostics` (Entwicklungsstand nach 0.3.0 zusätzlich `health`). Ausführlich: `docs/status-api.md`.
- Festlegungen: (1) Port **8766** statt 8765, weil 8765 der Standardport des Medienservers ist. (2) Die API ist bei `play` **standardmäßig an** (die API selbst sendet keine Renderer-Abfragen; die getrennte Gesundheitsüberwachung des Entwicklungsstands nach 0.3.0 fragt im Leerlauf lesend ab, siehe `docs/status-api.md`); `--no-api` schaltet die API ab. (3) Position und Transportstatus gibt es nur mit `--api-live` (Standard aus, weil zusätzlicher Verkehr zum Gerät). (4) Titel = Dateiname, nicht Tag-Titel.
- Ungetestet: die PowerShell-Beispiele und die echte KEF.

## Grenzen

- Ganze Datei wird als float64 im Speicher gefiltert (für normale Alben unkritisch, bei sehr langen Hi-Res-Dateien nicht).
- Nur Titel/Interpret als Metadaten. Kein Resampling. FLAC nur 16/24 Bit.
- Die Status-API bindet ausschließlich an 127.0.0.1 und hat keine Anmeldung: jeder Prozess und Benutzer auf demselben PC kann sie lesen (Standard-Datenschutz verbirgt Pfade und Gerätedaten; auf geteilten PCs `--no-api`).
- **Der Medienserver bindet standardmäßig an alle Schnittstellen (`0.0.0.0`) und kann dadurch im Netzwerk erreichbar sein.** Ausgeliefert werden nur Dateien, die für den laufenden Titel registriert sind (zufälliger Token in der URL), und nur solange der Titel läuft. Mit `--bind` lässt sich eine andere Schnittstelle für den Medienserver festlegen.
- Der MIME-Typ wird aus dem Dateiinhalt bestimmt (nicht aus der Endung); bei unbekanntem Format aus der Endung.
- Kanalunterschiede (Pegel, Delay, Filter je Seite) wirken nur auf Wiedergabe über diesen Player, nicht auf TV, Bluetooth oder andere Quellen.

## Änderungsstand

- **0.3.0** (gegenüber 0.2.1): Grafische Oberfläche `kefplayer/gui/` (tkinter), Start mit `python -m kefplayer.gui`; 51 neue Tests; `pyproject.toml` nimmt `kefplayer.gui` in die Pakete auf. Player-Kern, Kommandozeile, Status-API und Profilformat unverändert. Einzelheiten: siehe CHANGELOG.
- **0.2.1** (gegenüber 0.2.0): `dsp.py`: Der APO-Import lehnt `Delay:` außerhalb von 0 bis 50 ms mit einer Fehlermeldung ab (vorher wurde die Grenze dort nicht geprüft). `cli.py`: `process` meldet eine nicht lesbare oder beschädigte Audiodatei mit „Fehler: …“ und Exitcode 2 statt mit einem Traceback (Exitcode 1). 364 neue Tests (Testsuite jetzt 628): 53 Tests (`tests/test_lr_channels.py`, neu, 49 Tests zu den unabhängigen L/R-Funktionen, und vier Tests in `tests/test_dsp.py`) sowie 311 weitere Tests (`tests/test_compat_020.py`, `tests/test_numeric_stability.py`, `tests/test_audio_edge_cases.py` und `tests/test_lr_simulator.py`, alle neu, dazu ein Test in `tests/test_cli.py`). `__init__.py`, `pyproject.toml` (Version 0.2.1) und eine Zeile in `tests/test_api.py` (erwartete Versionsnummer). Sonst unverändert gegenüber 0.2.0. Siehe CHANGELOG.
- **0.2.0** (gegenüber 0.1.2): Lokale, lesende Status-API (`kefplayer/api.py`, `docs/status-api.md`), Optionen `--no-api`, `--api-port`, `--api-live`, `--api-live-interval`, `--api-details`, `--diag-file` bei `play`; 145 neue Tests. Geändert gegenüber 0.1.2: `cli.py` (Optionen, Start/Stopp der API), `dsp.py` (nur der Text des Hinweises zu Filtern im Bassbereich, keine Logik), `__init__.py` (Version), `player.py` (verwendet für Laufzeitmessungen `time.perf_counter()` statt `time.monotonic()`. In der getesteten Windows-Umgebung mit CPython 3.12.10 lieferte `time.monotonic()` eine effektive Auflösung von etwa 15,6 ms), `pyproject.toml` (Version, Metadaten, Build-Anforderung `setuptools>=77`), die Testhelfer `tests/mock_renderer.py` (gleiche Zeitmessung), `tests/test_player.py` (eine Zeile) und `tests/test_upnp.py` (Synchronisation im Test `test_server_request_log`, der Medienserver schreibt den Protokolleintrag erst nach dem Senden der Antwort). Unverändert gegenüber 0.1.2: `audio.py`, `upnp.py`, `mediaserver.py`, `runlog.py`, `__main__.py` sowie `tests/test_audio.py`, `test_cli.py`, `test_dsp.py`, `test_review_fixes.py`. Schnittstellen: `cli.cmd_play` hat neue Argumente (nur über die Kommandozeile erreichbar), `Player(on_event=...)` unverändert.
- **0.1.2** (gegenüber 0.1.1): Ausgabe sagt "verarbeitet" statt "gefiltert", wenn nur umgewandelt wird. Drei Tests ergänzt (Kommandozeilenpfad von `--bits`, Kopfzeile, weitere Formate). Dokumentation: bekannte Schwächen, geplante Status-API.
- **0.1.1** (gegenüber 0.1.0): `--format`/`--bits` wirken auch bei neutralem Profil. Fehlgeschlagenes Löschen temporärer Dateien bricht die Warteschlange nicht mehr ab. Schnelles Abfragen beim Start und kurz vor dem Titelende (Lücke im Simulator 0,53 s → 0,08 s). MIME-Typ und URL-Endung nach Dateiinhalt. APO-Import: Shelf-Formen mit dB/Oktave abgelehnt, Hinweis bei jedem Shelf. Start per `python -m kefplayer`. Ereignis `cleanup_failed` im Protokoll neu.
- Schnittstellen: `Player(fmt=...)` ist jetzt standardmäßig `None` (vorher `"FLAC"`), neue Parameter `fast_poll_s`, `end_window_s`. `upnp.pick_mime` hat den optionalen Parameter `fmt`, `upnp.ext_for_format` ist neu. Kommandozeile: `play --format` hat keinen Standardwert mehr (für `process` weiterhin flac).

## Entwicklung

### Vollständige Testsuite unter Windows (PowerShell)

Die folgenden Befehle im Projektordner ausführen, in dem `pyproject.toml` liegt. Sie verwenden Python 3.12 und eine lokale virtuelle Umgebung. Die Aktivierung der Umgebung ist nicht erforderlich; dadurch muss auch kein PowerShell-Ausführungsrichtlinien-Skript gestartet werden.

```powershell
py -3.12 -m venv .venv
$Python = ".\.venv\Scripts\python.exe"

& $Python -m pip install --upgrade pip
& $Python -m pip install ".[test]"
& $Python -m pip check
& $Python -m kefplayer --version
& $Python -m pytest -q -p no:cacheprovider -rs
```

Der letzte Befehl führt die vollständige Testsuite aus. Die Tests verwenden den Renderer-Simulator; ein Wiedergabegerät und ein Heimnetz sind dafür nicht erforderlich. `-rs` zeigt die Gründe für übersprungene Tests an. Der Aufruf entspricht dem Testschritt der GitHub-Actions-CI; dort wird zusätzlich auf Ubuntu getestet.

Bei Bedarf kann die virtuelle Umgebung später mit `Remove-Item -Recurse -Force .venv` entfernt werden. Die Befehle verändern keine globale Python-Installation.

Aufbau: `kefplayer/dsp.py` (Filter, Profile), `audio.py` (Dateien), `upnp.py` (SSDP, SOAP, DIDL), `mediaserver.py` (HTTP mit Range), `player.py` (Warteschlange, Messung), `cli.py`, `runlog.py`, `api.py` (Status-API, nur lesend), `gui/` (Oberfläche: `controller.py` ohne Toolkit-Import, `viewmodel.py` Anzeigelogik, `view_main.py` tkinter-Fenster, `texts.py`, `__main__.py`). Tests der Oberfläche: `tests/test_gui_*.py`. Tests der API: `tests/test_api*.py`, gemeinsame Hilfen in `tests/api_helpers.py`.

## Lizenz

MIT, siehe [LICENSE](LICENSE). Copyright (c) 2026 Klaus.

KEF, LS50 Wireless und LSX sind Marken der KEF / GP Acoustics; REW (Room EQ Wizard) und Equalizer APO sind Produkte ihrer jeweiligen Autoren. RoomEQ-Player ist ein unabhängiges Projekt und steht mit keinem dieser Hersteller oder Autoren in Verbindung. Die Namen dienen nur der Beschreibung von Kompatibilität und Dateiformaten.
