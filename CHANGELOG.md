# Changelog

## RoomEQ-Player 0.8.0 · Vorabversion / Preview

[Windows ZIP herunterladen · Download for Windows](https://github.com/Klaus-ctrl-prog/RoomEQ-Player/releases/download/v0.8.0/RoomEQ-Player-0.8.0-windows-portable.zip)

- Im Radiofenster benötigen MP3 und FLAC mit Filter keine Auswahl mehr. Nur für AAC mit Filter einmal ein vertrauenswürdiges FFmpeg auswählen. Der interne Decoder liest nur die geprüften Daten in einem eigenen Prozess. Die Kommandozeile bleibt unverändert.
- Filtered MP3 and FLAC in the Radio tab use a separate, built-in decoder process fed only verified bytes. Only filtered AAC needs a trusted FFmpeg. The command line is unchanged.
- Die gepackte EXE hat die stumme FLAC-Probe samplegenau bestanden. Windows kann die unsignierte EXE blockieren. Echter Sender, echte KEF, echtes FFmpeg und Wiedergabe mit 176,4 oder 192 kHz bleiben ungeprüft.
- The packaged executable passed the silent FLAC test sample for sample. Windows may block the unsigned executable. Live stations, a physical KEF speaker, real FFmpeg and playback at 176.4 or 192 kHz remain unverified.

## RoomEQ-Player 0.7.0 · Vorabversion / Preview

[Windows ZIP herunterladen · Download for Windows](https://github.com/Klaus-ctrl-prog/RoomEQ-Player/releases/download/v0.7.0/RoomEQ-Player-0.7.0-windows-portable.zip)

- Dateien und Radio im Fenster verwenden dasselbe Profil. Für gefiltertes Radio einmal ein vertrauenswürdiges FFmpeg auswählen. FFmpeg ist separat erhältlich. Neutral funktioniert ohne FFmpeg. Pegel, Verzögerung und EQ je Seite bleiben mit dem Raumfilter kombiniert. Ein gemeinsamer Spitzenschutz erhält das Verhältnis beider Seiten.
- Passende Stereo-FIR-Dateien haben Vorrang. Aus geeigneten 48-kHz-Bassfiltern berechnet der Player bei Bedarf geprüfte Varianten für 44,1, 88,2 und 96 kHz. Der Hinweis zur Sub-Summe beruht auf einem Mono-Modell bei 76 Hz.
- Der optionale Explorer-Eintrag für lokale FLAC-Dateien fügt Titel dem offenen Fenster des Windows-Kontos hinzu. Erst „Abspielen“ startet die Wiedergabe. Die letzte Senderauswahl allein startet keinen Ton.
- Geprüft mit Simulation. Echte KEF, echter Sender, echtes FFmpeg und Empfang mit 176,4 oder 192 kHz sind offen. Der Explorer-Eintrag wurde in einer Nachbildung geprüft.

**English**

- Files and desktop radio share a profile. Select a trusted, separately installed FFmpeg once for filtered radio. Neutral mode needs no FFmpeg. Independent left and right levels, delays and EQ work alongside the room filter with linked peak protection.
- The player can derive and check 44.1, 88.2 and 96 kHz versions of suitable 48 kHz bass FIR filters. An optional warning estimates mono bass summation at 76 Hz.
- The optional Explorer action queues local FLAC tracks in the existing window for the current Windows account. Press Play to start.
- Simulated tests only. A physical KEF, live stations, actual FFmpeg, 176.4 and 192 kHz reception and Explorer registration on a real system remain unverified.

## RoomEQ-Player 0.6.1 · Vorabversion / Preview

- Der Player prüft vor dem Laden und vor dem Abspielen, ob du Stopp oder Überspringen gewählt hast. Scheitert der Stoppbefehl, erscheint „Stopp nicht bestätigt“. Die Titelfolge endet, ein Senderwechsel unterbleibt und ein laufender Vergleich ist ungültig. Stoppe direkt am Gerät.
- Bei einem Verbindungsverlust kann der Player denselben Empfänger wiederfinden. Die Warnung bleibt bis zum nächsten Start sichtbar. Die Wiedergabe startet erst wieder auf deinen Wunsch.
- Die Korrektur wurde nur mit simulierten Empfängern geprüft. Ein angenommener Stoppbefehl beweist keine Stille am Lautsprecher.
- The player checks for stop and skip requests before loading and before playback. If the stop command fails, “Stop not confirmed” appears. The queue ends, a pending station switch is cancelled and an active comparison is invalidated. Stop playback on the receiver.
- The player can reconnect to the same receiver after a connection loss. The warning stays visible until the next start. Playback resumes only when you start it again.
- This fix was tested with simulated receivers only. An accepted stop command does not prove that the speaker is silent.

## RoomEQ Player 0.6.0 · 27.12.2026 · Vorabversion

- Das Fenster vergleicht ohne und mit Profil bei digital abgeglichener Lautheit. Ein verdeckter Vergleich und ein Hörtest über 16 Runden trennen Erkennen und Vorliebe.
- Der neue Reiter Radio liest DPL-, M3U- und PLS-Listen, prüft die Sender und merkt sich die geeigneten Einträge lokal. Ein Klick startet oder wechselt den Sender.
- Fordert der Empfänger nach einer kurzen Probe weitere Datenverbindungen an, prüft der Player sie erneut. Stopp beendet auch diese Verbindungen.
- Für direkte MP3-Streams gelten mindestens 192 kbit/s anhand der MPEG-Frames. Das Fenster leitet Radio ohne Raumkorrektur weiter. Eine Geräteprobe steht noch aus.

## RoomEQ Player 0.5.1 · 27.12.2026 · Vorabversion

- Der Medienserver prüft angeforderte Dateibereiche mit begrenzter Eingabelänge.
- Der simulierte Testempfänger lehnt XML mit einer Dokumenttypdefinition ab.
- Die Oberfläche sucht beim Öffnen Empfänger und schlägt das letzte eindeutige Gerät vor.
- Bei Verbindungsverlust hält die Warteschlange an. Der Player sucht nur nach demselben Empfänger.
- Das Mausrad bewegt auch die Seite, wenn die Fensterhöhe nicht ausreicht.
- Das Fenster beginnt links oben im Arbeitsbereich. Layouttests laufen unsichtbar und ohne Eingabe.

## RoomEQ Player 0.5.0 · 27.12.2026 · Vorabversion

- Aus KEFplayer wird RoomEQ Player. Der bisherige Befehl bleibt verwendbar.
- Vor dem Start meldet der Player mögliche Formatprobleme beim Empfänger.
- Die Anzeige nennt die Filter der tatsächlich vorbereiteten Ausgabe.
- Zwei zufällig zugeordnete WAV-Dateien ermöglichen einen lautheitsangepassten Vergleich.
- Der Player erkennt vorzeitige Abbrüche und Stillstand am Titelende.
- Unvollständige Dateien und mehrdeutige Profile werden abgewiesen.
- Getestet wurde nur mit einem Simulator. Auch für KEF fehlt ein Gerätetest.

### Weitere Änderungen seit v0.4.1

- Das Fenster startet dunkel. „Dunkel / Hell“ speichert die Wahl. Windows-Kontrast hat beim Start Vorrang.

- Neuer Befehl `roomeq-player`. Das Python-Paket, der Befehl `kefplayer`, die API-Felder und die bisherigen Speicherorte bleiben erhalten.
- Kanalangaben, Mono mit getrennten Filtern, Vorpegel, Spitzenschätzung und exklusives Speichern verbessert. REW-Textimport ergänzt.
- Unvollständige HTTP-Antworten, fehlerhafte Radiodaten, Zeitgrenzen für Verbindungen und abgelehnte Anfragen werden zuverlässiger behandelt.
- Prüfung des Monitorwechsels sowie automatisierte Tests und Codeprüfung erweitert.

## KEFplayer 0.4.1 · 22.12.2026 · Vorabversion

- Portables Windows-Paket und Anleitung bei Windows-Fehler 4551 ergänzt.
- Ungültige Audiodaten, Spitzen bei der PCM-Umwandlung und unvollständige APO-Eingaben abgefangen.
- Fehler im Monitorneustart, beim Beenden des Medienservers und bei der Übertragung einer 503-Antwort behoben.

## KEFplayer 0.4.0 · 18.11.2026

Änderungen gegenüber KEFplayer 0.3.0.

### Hinzugefügt

- **Health-Hysterese**: `--health-fail-threshold N` (Standard 2, 1 = altes Verhalten). Ein einzelner fehlgeschlagener Probe kippt einen gesunden Zustand nicht mehr in den Fehlerstatus und löst keine Diagnose-/Reparaturentscheidung aus; echte Ausfälle werden um höchstens (N−1) Intervalle später gemeldet (Arbeitswert).
- **Fehlerklassifikation und Wiederholung** (B1/B2): Fehler beim Vorbereiten und bei Renderer-Aufrufen werden in Kategorien eingeordnet; vorübergehende Fehler werden begrenzt wiederholt.
- **Gesundheitsprüfung und -überwachung** (C1–C3): neues Modul `kefplayer/health.py` mit Prüfungen für Renderer (HTTP, UPnP), Medienserver und Cache, Kommando `kefplayer health` und ein Hintergrund-Monitor (Standard an, `--no-health` schaltet ihn ab, `--health-interval` Standard 30 s, mindestens 15 s). Der Monitor sendet nie Renderer-Abfragen, während ein Titel spielt. Neuer Endpunkt `/api/v1/health`.
- **Status-API** (C4): Fehlerkategorien und Befunde in den Endpunkten; Beschreibung in `docs/status-api.md`.
- **D0 Diagnose** (`kefplayer/diagnosis.py`): deterministische Gruppierung der Befunde mit vorsichtigen Ursachenhypothesen. Rein lesend.
- **D1 Schattenentscheidungen** (`kefplayer/repair_decision.py`, `docs/repair-decisions.md`): bewertet D0-Hypothesen gegen Originalbefunde und Health-Zustand; Status nur `deferred` oder `suppressed`, nie `eligible`; keine Seiteneffekte. Ausgegeben unter `repair_decisions` im Diagnose-Endpunkt.
- **D2 Opt-in-Reparatur** (`kefplayer/repair_exec.py`, `kefplayer/repair_budget.py`, `docs/repair-d2.md`): Standard **aus**. Nur mit `kefplayer play --enable-repair` (nicht zusammen mit `--no-health`) wird eine einzige Aktion ausgeführt: R5, Neustart eines hängenden Diagnose-Monitors. Nie während ein Titel spielt, nie `RENDERER_LOCK`, Versuchsbudget mit Pause und Flapping-Sperre, Prüfung nach dem Neustart, Ereignisse `repair_start`/`repair_result`/`repair_blocked` im Protokoll und Abschnitt `repair` in `/api/v1/health`.
- **Internetradio E1** (`kefplayer radio`, `kefplayer/radio.py`, `docs/radio.md`): Stream wird über den Medienserver unverändert durchgeleitet; nur AAC/Ogg/Opus/FLAC, **MP3 abgelehnt**; Favoritenliste; URLs in Meldungen maskiert; keine ICY-Metadaten; Live-DIDL (`audioBroadcast`, `DLNA.ORG_OP=00`); Wartezeit ohne Zeitgrenze. Kein Raum-EQ (E1b folgt), keine API/Health für Radio. Nur Simulator.
- **E1.1 Qualitätsprüfung** (`kefplayer/quality.py`, `kefplayer radio-check`): Regel E-6 (FLAC oder AAC ab 128 kbit/s, Ziel 192, MP3/Ogg/Opus/HLS abgelehnt) vor jeder Radiowiedergabe; Bitrate wird gemessen, optional `--ffprobe`; bei Nichterfüllung wird nichts an die KEF gesendet. Nur Simulator.
- **E1b Schritt 1** (`kefplayer/streaming_dsp.py`): `StreamingProfile` wendet ein Profil blockweise mit erhaltenem Filterzustand und Delay-Leitungen an (fester Preamp statt Stück-Clipping-Schutz). Reiner DSP-Code, noch nicht an Radio angebunden; Äquivalenztests gegen `apply_profile`.
- **E1b Schritt 2** (`kefplayer/decoder.py`): ffmpeg-Wrapper mit absolutem Pfad (keine PATH-Suche), Version und SHA-256 (optionaler Pin), `shell=False`, Protokoll-Whitelist, ohne `-reconnect*`, stderr-Drain mit URL-Bereinigung, sanftes dann hartes Beenden. Getestet nur mit Fake-Decoder; kein echtes ffmpeg, noch nicht an Radio angebunden.
- **E1b Schritt 3** (`kefplayer/wavstream.py`, `ringbuffer.py`, `radio_pipeline.py`): Decoder-PCM → `StreamingProfile` → WAV PCM 24 Bit (Kopf mit unbekannter Länge, Übersteuerungs- und Ungültig-Zähler, kein Dither) → Ringpuffer (Überlauf verwirft Ältestes, Unterlauf liefert Stille) → Quelle für den MediaServer. Noch ohne Reconnect und ohne CLI-Anbindung; nur Simulator/Fake-Decoder.
- **E1b Schritt 4** (`kefplayer/radio_supervisor.py`, `radio_pipeline.py` erweitert): Reconnect-Supervisor (Standard an, nur Upstream): Backoff und Budget (Arbeitswerte, nicht gemessen), Qualitätsprüfung vor jedem Versuch, Stillstandserkennung, Stille während der Lücke, Ereignisse mit maskierter Quelle. Berührt Renderer und `RENDERER_LOCK` nicht. Noch ohne CLI-Anbindung; nur Simulator.
- **E1b Schritt 5** (CLI): `kefplayer radio ... --ffmpeg PFAD --profile RAUM.json [--ffmpeg-sha256] [--radio-rate] [--no-reconnect]` startet Raum-EQ für Radio (Dekodieren, EQ, WAV 24 Bit, Reconnect). Ohne `--ffmpeg` unverändert E1. HLS bleibt abgelehnt. Nur Simulator mit Fake-Decoder; kein echtes ffmpeg, keine echte KEF. Dokumentation in `docs/radio.md`.
- **E1b Schritt 6** (`kefplayer/hls.py`): HLS (`.m3u8`) nur mit `--ffmpeg` (und `radio-check --hls`). Höchste Audio-Variante, ffmpeg bekommt die Varianten-URL, Qualitätsprüfung vor der Wiedergabe aus den Segment-Nutzdaten (TS/ADTS, fMP4; Codec aus den Daten, `CODECS` darf nur widersprechen), Regel E-6 unverändert, verschlüsselte Playlists abgelehnt, URL-Prüfung und Größengrenzen, erneute Prüfung vor jedem Reconnect. Ohne `--ffmpeg` bleibt HLS abgelehnt. Nur Simulator; kein echter Sender, kein echtes ffmpeg, keine echte KEF.
- Detailentwurf E1b (`docs/radio-e1b-design.md`, nur Dokumentation): Ausgabe als WAV (PCM 24 Bit) ohne FLAC, ein ffmpeg-Prozess (Decoder), Reconnect standardmäßig an.
- Planung Phase E (`docs/radio-plan.md`, `docs/favorites.example.json`): Codec-Regel (FLAC oder AAC ab 128 kbit/s, Ziel 192, MP3 ausgeschlossen), E1b mit ffmpeg als externer Decoder-/Encoder-Stufe. Nur Dokumentation, kein Code.
- Neue Tests für alle genannten Teile (u. a. D1-Invarianten, Regressionstests, Simulator); die Testsuite umfasst nun mehr Tests (siehe CI).

### Behoben

- Radio: Weiterleitungen beim Stream-Abruf (`radio.open_stream`, damit auch HLS-Prüfung) werden geprüft: kein `ftp://`, keine Zugangsdaten im Ziel, nie von https auf http, höchstens 5 Weiterleitungen. Vorher folgte urllib auch `ftp://`-Zielen. Betrifft nur den Abruf zur Qualitätsprüfung; ffmpeg arbeitet mit Protokoll-Whitelist.
- Test `test_unreachable_upstream_gives_502_not_hang` war ein Race (Protokolleintrag wird nach der Antwort geschrieben); wartet jetzt.
- D0/D1: Gruppenkollision zwischen Befunden gleichen Codes und Evidenz-Aliasing; Härtung gegen fehlerhafte Kategorien und Eingaben.
- Health-Monitor: Zustand beim Beenden (`stopping`/`stopped`).

### Geändert

- Version 0.4.0 in `pyproject.toml` und `kefplayer/__init__.py`; `tests/test_api.py` erwartet 0.4.0.
- Der Diagnose-Endpunkt enthält zusätzliche Felder (`repair_decisions`); der Health-Endpunkt den Abschnitt `repair`.

### Bekannte Einschränkungen

- Es wurde **kein echter KEF-Lautsprecher** getestet; alle Nachweise stammen aus dem Simulator (Hardware-Validierung frühestens ab März 2027). Das Verhalten von Health-Monitor und R5 an der echten KEF Gen1 ist ungeprüft.
- Weitere Reparaturaktionen (R1 Medienserver neu starten, R3 Renderer neu auflösen) sind **nicht** enthalten; sie liegen ungemergt in PR #10.
- CI (GitHub Actions) lief für den D2-Merge auf Ubuntu und Windows grün; ein manueller Windows-Lauf mit dem Release-ZIP wurde für 0.4.0 nicht gemacht.

## 0.3.0

Änderungen gegenüber 0.2.1.

### Hinzugefügt

- **Grafische Oberfläche (tkinter/ttk)** im neuen Paket `kefplayer/gui/` (`controller.py`, `viewmodel.py`, `view_main.py`, `texts.py`, `__main__.py`). Start: `python -m kefplayer.gui`; Optionen `--no-dpi` und `--selftest`.
  - Funktionen: Renderer suchen und verbinden (auch per Adresse), Warteschlange (Dateien oder Ordner hinzufügen, entfernen, nach oben/unten verschieben, leeren), Profil laden (JSON oder Equalizer-APO-Text) oder neutral mit Anzeige der Warnungen, Abspielen, Pause/Weiter, nächster Titel, Stopp, Statusspalte je Titel, Protokollanzeige. Ein fehlerhaftes Profil wird im Protokoll gemeldet, das bisherige Profil bleibt.
  - Die Oberfläche verwendet den unveränderten Player-Kern und dasselbe Wiedergabeprotokoll (`kefplayer_log.jsonl`) wie `play`. Die Lautstärke des Renderers wird nicht verändert.
- 51 neue Tests: `tests/test_gui_controller.py` (25), `tests/test_gui_viewmodel.py` (15), `tests/test_gui_view.py` (11). Die Testsuite umfasst damit 679 Tests (0.2.1: 628). Ohne Display werden 11 Tk-Tests übersprungen.

### Geändert

- `pyproject.toml`: `packages` enthält jetzt `kefplayer.gui` (sonst fehlte die Oberfläche in Wheel und sdist); Version 0.3.0. `kefplayer/__init__.py`: Version 0.3.0. `tests/test_api.py`: die eine Zeile, die die Versionsnummer prüft, erwartet jetzt 0.3.0.
- Sonst keine Änderung an Player-Kern, Kommandozeile, Status-API, DSP-Funktionen oder Profilformat. Keine neue Pflichtabhängigkeit; `tkinter` wird nur für die Oberfläche benötigt, die Kommandozeile importiert die Oberfläche nicht.

### Bekannte Einschränkungen

- Wie bisher: Es wurde **kein echter KEF-Lautsprecher** getestet, auch nicht über die Oberfläche (Hardware-Validierung frühestens ab März 2027).
- Linux: 679 Tests bestanden mit CPython 3.12.3 (mit Tk unter xvfb); weitere Python-Versionen wurden für 0.3.0 nicht ausgeführt. Windows 11 (CPython 3.12.10): die 51 Tests der Oberfläche bestanden, die volle Testsuite wurde für 0.3.0 unter Windows nicht ausgeführt.
- Nicht geprüft: das Aussehen mit `--no-dpi` unter Windows und die Statusspalte bei echten Fehlern an der KEF.
- Pause/Weiter wird nur angefordert, der Zustand wird nicht bestätigt; angezeigt wird die Wandzeit seit Titelstart, keine Wiedergabeposition. Preamp „auto“ wird ohne berechneten Wert angezeigt. Die Fehlermeldung bei einer ungültigen Profildatei nennt die erlaubten Formate nicht. Die Texte der Oberfläche sind ohne Umlaute.
- Dateien werden beim Hinzufügen im Oberflächen-Thread gelesen (`Controller.add_paths`), und beim Schließen des Fensters wird `self.c.shutdown(10.0)` aufgerufen.
- Keine Windows-EXE der Oberfläche.

## 0.2.1 (veröffentlicht am 15.11.2026)

Änderungen gegenüber 0.2.0.

### Behoben

- `kefplayer/dsp.py`: Der Import von Equalizer-APO-Dateien lehnt `Delay:` außerhalb von 0 bis 50 ms jetzt mit einer Fehlermeldung ab (Zeilennummer, Grenze, Wert). Bisher umging der Import die Grenzprüfung von `ChannelSpec`: `Delay: 100 ms` wurde angenommen und angewandt, `Delay: -1 ms` wurde angenommen und führte erst beim Anwenden des Profils zu einem Fehler. Für JSON-Profile galt die Grenze schon vorher, ihre Verarbeitung ist unverändert.
- `kefplayer/cli.py`: `kefplayer process` meldet eine nicht lesbare oder beschädigte Audiodatei jetzt mit `Fehler: …` und Exitcode 2. Bisher fing `main()` die Ausnahmen von soundfile (`soundfile.SoundFileError`, darunter `LibsndfileError`) nicht ab: `process` endete mit einem Traceback und Exitcode 1. Die Änderung gilt in `main()` für alle Befehle, geprüft ist sie für `process`. Unverändert: Bei mehreren Dateien bricht `process` am ersten defekten Titel ab (bereits geschriebene Ausgabedateien bleiben liegen, die übrigen Titel werden nicht verarbeitet). Die Meldung stammt von libsndfile und nennt den Dateinamen nicht in jedem Fall (zum Beispiel nicht bei einer abgeschnittenen FLAC-Datei).

### Hinzugefügt

- 53 neue Tests (Zwischenstand: 317 Tests, 0.2.0: 264).
  - `tests/test_lr_channels.py` (neu, 49 Tests): unabhängige L/R-Funktionen mit Impulsen und getrennten L/R-Signalen, Sollwerte fest im Test. EQ (getrennte Ketten, unterschiedliche Filtertypen, Kanaltrennung), Pegel (unabhängige Verstärkung, Grenzen ±12 dB, Ausgangsamplituden, gemeinsamer Preamp) und Delay (Sample-Rundung, Grenzen 0 bis 50 ms, Dateilänge).
  - `tests/test_dsp.py` (4 neue Tests): Delay-Grenze beim APO-Import (−1, 0, 50 und 100 ms).
- 311 weitere Tests, nur Testcode und Testdaten. Die Testsuite umfasst damit 628 Tests (0.2.0: 264).
  - `tests/test_cli.py` (1 neuer Test): `test_process_corrupt_audio_returns_2` (siehe „Behoben“).
  - `tests/test_compat_020.py` (neu, 187 Tests), dazu `tests/compat_020_cases.py` und `tests/data/compat_020/`: Rückwärtskompatibilität gegen 0.2.0. Profile (Beispiele, JSON, Equalizer-APO-Text) ergeben im aktuellen Stand dieselben Werte wie 0.2.0. Die gespeicherten Sollwerte (`expected.json`) wurden mit `make_expected.py` aus dem unveränderten Tag v0.2.0 erzeugt. Zusätzlich wird die Filterausgabe mit einer unabhängigen Referenzrechnung (`tests/dsp_reference.py`) verglichen.
  - `tests/test_numeric_stability.py` (neu, 35 Tests): Stabilität, Endlichkeit und Genauigkeit der Biquad-Filter über ein Raster extremer Parameter (384 Fälle: 44,1 bis 192 kHz, 20 Hz bis 20 kHz, Güte 0,5 bis 1000, ±24 dB) und der Auto-Preamp bei sehr schmalen Spitzen.
  - `tests/test_audio_edge_cases.py` (neu, 76 Tests): Randfälle beim Verarbeiten von Audiodateien (Formate und Bittiefen, 1, 3, 6 und 8 Kanäle, sehr kurze, leere und nicht lesbare Dateien, Filter oberhalb der Nyquistfrequenz, Befehl `process`).
  - `tests/test_lr_simulator.py` (neu, 12 Tests): Stereo und Mono mit unterschiedlichen L/R-Ketten gegen den simulierten Renderer. Mono und Dither sind als Ist-Zustand festgehalten, nicht bewertet.
  - Unter Windows werden 12 Tests aus `tests/test_numeric_stability.py` übersprungen, weil `numpy.longdouble` dort nur float64 ist und die Referenz in erweiterter Genauigkeit fehlt. Diese Genauigkeitsprüfung ist unter Windows nicht belegt, unter Linux läuft sie.

### Geändert

- `kefplayer/__init__.py`, `pyproject.toml`: Version 0.2.1. `tests/test_api.py`: die eine Zeile, die die Versionsnummer prüft, erwartet jetzt 0.2.1.
- Sonst keine Änderung an DSP-Funktionen, Audioausgabe oder Profilformat.

### Bekannte Einschränkungen

- Wie bei 0.2.0: Es wurde **kein echter KEF-Lautsprecher** getestet, die Hardware-Validierung ist frühestens ab März 2027 vorgesehen. Die übrigen Einschränkungen von 0.2.0 (siehe unten) gelten unverändert.
- Windows: 628 Tests, davon 616 bestanden und 12 übersprungen (siehe oben; Python-Version und Bibliotheksversionen für diesen Lauf nicht festgehalten, Prüfziel CPython 3.12.10). Der Lauf erfolgte vor der Anhebung der Version, vor dem Entfernen vereinzelter CR-Zeichen und einer zusätzlichen Leerzeile am Dateiende in `kefplayer/cli.py`, `tests/test_cli.py` und `tests/test_audio_edge_cases.py` und vor der Berichtigung eines Satzes in der Modulbeschreibung von `tests/test_audio_edge_cases.py`. Nachtrag nach der Veröffentlichung: Mit dem Release-ZIP v0.2.1 wurde unter Windows erneut getestet (CPython 3.12.10, 616 bestanden, 12 übersprungen, 0 fehlgeschlagen, siehe README).
- Linux: 628 Tests bestanden auf CPython 3.10, 3.11, 3.12 und 3.13 vor diesen Änderungen. Mit dem veröffentlichten Stand wurde nur CPython 3.12.3 ausgeführt.
- Keine Windows-EXE enthalten.

## 0.2.0 (veröffentlicht am 15.11.2026)

Änderungen gegenüber 0.1.2 (die Versionen 0.1.x waren nicht öffentlich).

### Hinzugefügt

- **Lokale, nur lesende Status-API** (`kefplayer/api.py`, Beschreibung in `docs/status-api.md`):
  - bindet ausschließlich an `127.0.0.1`, erlaubt nur GET und HEAD (alles andere wird mit 405 abgelehnt), höchstens 16 gleichzeitige Verbindungen (darüber 503), 5 s Zeitlimit je Verbindung;
  - Endpunkte `/api/v1/status`, `/api/v1/renderer`, `/api/v1/dsp`, `/api/v1/audio`, `/api/v1/logs`, `/api/v1/diagnostics`;
  - bei `kefplayer play` standardmäßig an (Port 8766, ohne zusätzliche Renderer-Abfragen); Pfade und Gerätedaten sind standardmäßig verborgen.
- **Neue Optionen bei `play`:** `--no-api`, `--api-port`, `--api-live`, `--api-live-interval`, `--api-details`, `--diag-file`.
  - `--no-api` lädt das API-Modul gar nicht.
  - Widersprüchliche Angaben werden vor dem Start gemeldet: `--api-live`, `--api-details` oder `--diag-file` zusammen mit `--no-api`, `--api-port` gleich `--port`, `--api-live-interval` unter 0,5 s.
  - Ein belegter API-Port verhindert die Wiedergabe nicht (Warnung, die Wiedergabe läuft ohne API).
- `docs/status-api.md` und `docs/beispiel_diagnose_simulator.json` (Beispiel mit Werten aus dem Simulator, nicht von echter Hardware).
- 145 neue Tests zur Status-API. Die Testsuite umfasst damit 264 Tests (0.1.2: 119).
- `LICENSE` (MIT), `.gitignore`, `CHANGELOG.md`.

### Geändert

- `kefplayer/player.py` verwendet für Laufzeitmessungen (Start der Wiedergabe, Titelende, Warteschleife) `time.perf_counter()` statt `time.monotonic()`. In der getesteten Windows-Umgebung mit CPython 3.12.10 lieferte `time.monotonic()` eine effektive Auflösung von etwa 15,6 ms. Die aus diesen Zeitpunkten berechneten Protokollwerte (`startup_delay_s`, `wall_s`, `gap_before_s`) waren dadurch nur in Schritten dieser Größe aufgelöst. Im beobachteten Windows-Testlauf trat der sporadische Fehler `tests/test_player.py::test_neutral_serves_original_bytes` auf, weil `startup_delay_s` mit 0,015–0,016 s unter dem im Test erwarteten Mindestwert von 0,020 s lag.
- `kefplayer/cli.py`: neue Optionen und Start/Stopp der Status-API (siehe oben).
- `kefplayer/dsp.py`: nur der Text des Hinweises zu Filtern im Bassbereich (< 150 Hz) wurde allgemein verständlich umformuliert, projektinterne Begriffe sind entfernt. Keine Änderung an DSP-Logik, Filterberechnung, Schwellwerten oder an den übrigen Hinweisen.
- `kefplayer/__init__.py`, `pyproject.toml`: Version 0.2.0. `pyproject.toml` enthält jetzt Autor (Klaus), Lizenz (`license = "MIT"`, `license-files`), README als Beschreibung und die Build-Anforderung `setuptools>=77`. Laufzeitabhängigkeiten unverändert (numpy, scipy, soundfile).
- Tests:
  - `tests/mock_renderer.py` und `tests/test_player.py` (eine Zeile) verwenden dieselbe Zeitquelle `time.perf_counter()`.
  - `tests/test_upnp.py`: `test_server_request_log` wartet nach jeder Anfrage, bis der Medienserver den Protokolleintrag geschrieben hat. Der Server schreibt den Eintrag erst nach dem Senden der Antwort; der Test war dadurch zeitabhängig und schlug sporadisch fehl.
- `README.md` überarbeitet (Teststand, Hinweis auf die ausstehende Hardware-Validierung, Sicherheitshinweis zum Medienserver).

### Unverändert gegenüber 0.1.2

`kefplayer/audio.py`, `upnp.py`, `mediaserver.py`, `runlog.py`, `__main__.py`, die Beispielprofile in `examples/` sowie die Tests `test_audio.py`, `test_cli.py`, `test_dsp.py`, `test_review_fixes.py` und `conftest.py`.

### Bekannte Einschränkungen

- Es wurde **kein echter KEF-Lautsprecher** getestet. Alle Tests laufen gegen einen simulierten Renderer. Die Hardware-Validierung steht aus und ist frühestens ab März 2027 vorgesehen.
- Windows: getestet nur mit CPython 3.12.10 (Windows 11). Linux: CPython 3.10, 3.11, 3.12 und 3.13. Einzelheiten und Versionen der Bibliotheken: siehe README, Abschnitt „Tests und Prüfstand“.
- Der Medienserver bindet standardmäßig an `0.0.0.0` und kann dadurch im Netzwerk erreichbar sein.
- Es werden keine Aussagen über Klang, Klanggewinn oder Hardwarekompatibilität gemacht.
