# Internetradio · 02.01.2027

## Im Fenster

[Anleitung](../HANDBUCH.md#radio-im-fenster) · **Radio** übernimmt eigene öffentliche Websender aus lokalen DPL-, M3U- und PLS-Dateien. Die Eingabedatei bleibt unberührt. Lokale Dateipfade, nicht öffentliche Ziele, Zugangsdaten im Adressteil und ein Wechsel von HTTPS auf HTTP sind unzulässig. Beim Import wird jede Adresse kurz geprüft. Die gespeicherte Auswahl wird erst beim Start eines Senders erneut abgerufen.

- Direkte MP3-Streams brauchen mindestens zehn zusammenhängende MPEG-1-Layer-III-Frames mit jeweils mindestens 192 kbit/s. Der Bitratenindex zählt auch bei Padding. Widersprüchliche ICY-Angaben sperren den Start. Während der Durchleitung endet die Ausgabe vor einem erkannten zu schwachen Folgeframe. Andere MPEG-Versionen, vorangestellte ID3-Blöcke und nicht eindeutig erkennbare Daten bleiben offen.
- Bei AAC prüft das Fenster 32 aufeinanderfolgende ADTS-Frames. Es berücksichtigt eine angegebene niedrigere Bitrate und die bisherige Messtoleranz. Ziel sind 192 kbit/s, Untergrenze 128 kbit/s. Unterhalb des Ziels zeigt das Fenster reduzierte Qualität an. Die Bitrate ist eine Schätzung am Anfang der Verbindung. Das AAC-Profil ist auf diesem Weg nicht gesichert.
- Natives FLAC benötigt einen plausiblen STREAMINFO-Kopf. Die Prüfung bestätigt keine fehlerfreie Dekodierung der gesamten Sendung. Für den Reiter sind weder HLS noch ein Container mit MPEG-4 vorgesehen.

**Mit Profil im Fenster ab 0.8.0** · [Radio im Fenster](../HANDBUCH.md#radio-im-fenster). Der Player reicht die geprüften Bytes über eine Pipe an einen getrennten Prozess weiter. MP3 und FLAC verarbeitet miniaudio ohne eigene Netzverbindung oder Geräteausgabe mit der Rate des Senders. Nur für AAC mit Filter wähle einmal unter **FFmpeg für AAC …** ein vertrauenswürdiges FFmpeg. Der Player prüft die Datei vor dem Start per SHA-256. Die Kommandozeile unten hat weiterhin ihren eigenen FFmpeg-Weg. Der Empfänger bekommt einen gefilterten 24-Bit-WAV-Strom. Bis zu sechs Abrufe je Start sind möglich. Jede neue Anfrage übernimmt den laufenden Strom. Nach Empfangsausfall sind begrenzte Wiederholungen mit erneuter Prüfung vorgesehen. Vor der Fortsetzung wird der Filterzustand geleert. Ein Formatwechsel stoppt den Empfang. Bei unklarer Abtastrate bleibt die Ausgabe aus.

**Neutral** · Eine reine Kopfabfrage (HEAD) verbraucht keinen Abruf. Beim ersten GET erhält der Empfänger die geprüfte Verbindung samt Anfangsdaten. Fordert er den Stream erneut an, prüft der Player die neue Verbindung vor der Ausgabe. Codec und Abtastrate müssen gleich bleiben. Je Start sind fünf weitere Abrufe und höchstens zwei gleichzeitig offene Verbindungen zulässig. Stopp sperrt weitere Abrufe und beendet die Verbindungen. Der Player startet den Sender nicht selbst neu. Das Verhalten der KEF ist noch offen. [Entscheidungsverlauf](radio-plan.md)

## Über die Kommandozeile

`kefplayer radio <URL oder Favoritenname> [--favorites DATEI] [--renderer ...]`

- **Durchleitung:** Der PC holt den Stream und reicht ihn unverändert über den Medienserver (`/s/<token>/...`) an den Renderer. Kein Decodieren, **kein Raum-EQ/Profil** (kommt in E1b), keine Status-API und keine Gesundheitsüberwachung in dieser Stufe.
- Direkte Übertragung unterstützt geprüftes MP3 ab 192 kbit/s, AAC und FLAC. Ogg, Opus und unbekannte Inhaltstypen bleiben ausgeschlossen. HLS erfordert den gesonderten ffmpeg-Weg.
- **Qualitätsprüfung (E1.1, `kefplayer/quality.py`):** MP3 nutzt die kurze Frameprüfung. Für andere direkte Streams wird der Strom selbst gelesen (ADTS-Kopf, Codec-Erkennung, **gemessene Bitrate** nach 3 s Einlauf über 10 s; Optionen `--quality-warmup`, `--quality-window`). Optional liefert `--ffprobe PFAD` (vom Nutzer installiert) Profil und deklarierte Bitrate; ffprobe wird nie automatisch geladen. Bei mehreren Bitratenwerten zählt der **kleinere**. Ist keine Bitrate bestimmbar, gilt der Stream als **nicht verifiziert und wird abgelehnt**. Bei gemessener Bitrate gilt eine Toleranz von 5 % (Arbeitswert, offen E-9); sie gilt nur, wenn der massgebliche Wert allein gemessen ist (nicht deklariert, oder gemessen kleiner als deklariert). Eine deklarierte Bitrate, auch bei Gleichstand mit der gemessenen, wird exakt verglichen.
- **HE-AAC:** Mit dem eigenen Messweg ist HE-AAC (SBR) **nicht sicher erkennbar**; solche Ströme werden gekennzeichnet (`he_aac_possible`), nicht abgelehnt. `--strict-lc` lehnt sie ab (dafür ist ffprobe nötig). Standardwert vorläufig, E-10 offen.
- **Favoritenfelder:** `expected_codec` (Abweichung → abgelehnt), `min_bitrate_kbps` (hebt die Untergrenze nur an, nie unter 128; die 5 %-Toleranz für gemessene Werte gilt auch hier).
- **URLs:** nur `http://` und `https://`, ohne Zugangsdaten in der URL. In Meldungen, Protokoll und Ereignissen erscheint nur `Schema://Host:Port/...` (Pfad und Query können Token enthalten).
- **Favoritenliste:** JSON `[{"name": "...", "url": "http://..."}]`, Namen eindeutig (ohne Beachtung der Groß-/Kleinschreibung).
- **ICY-Metadaten** werden nicht angefordert (kein Titelanzeige-Dienst in E1).
- **Ende:** `q` + Enter oder Strg+C; auch Ende des Senders oder Stopp durch den Renderer beendet die Sitzung. Es gibt keine Zeitgrenze für Live-Streams.
- **Nicht unterstützt:** HLS ohne `--ffmpeg`, Playlist-URLs (PLS/M3U) und Shoutcast-v1-Sender, die mit `ICY 200 OK` antworten (Meldung `stream_unreachable`).

## E1b: Raum-EQ für Radio (`--ffmpeg`, Stand 18.11.2026, nur Simulator)

`kefplayer radio <URL oder Favorit> --ffmpeg C:\\Pfad\\ffmpeg.exe --profile RAUM.json [--ffmpeg-sha256 HEX] [--radio-rate HZ] [--no-reconnect]`

- **Ablauf:** Qualitätsprüfung (E-6, wie oben) → ffmpeg dekodiert nach PCM → Raum-EQ (`--profile`, Filterzustand über Blöcke erhalten, fester Preamp) → WAV PCM **24 Bit** (Python) → Medienserver → KEF. Ohne `--ffmpeg` bleibt alles wie in E1 (unverändert durchgeleitet). `--profile`, `--ffmpeg-sha256`, `--radio-rate` und `--no-reconnect` ohne `--ffmpeg` werden mit Fehler abgelehnt.
- **ffmpeg:** nur **absoluter Pfad**, keine PATH-Suche, nie automatisch geladen. Beim Start werden Pfad, Version und SHA-256 ausgegeben; mit `--ffmpeg-sha256` wird bei Abweichung **nicht gestartet**. Windows Application Control wird nicht umgangen (blockiert sie ffmpeg, kommt `decoder_unavailable`). Aufruf ohne Shell, mit Protokoll-Whitelist und ohne eigenes Reconnect von ffmpeg.
- **Samplerate (E-17):** Senderrate ohne unnötiges Resampling, Rückfall 48 kHz (auch bei Raten unter 32 kHz, z. B. HE-AAC-Kernrate); `--radio-rate` überschreibt.
- **Reconnect (E-11):** standardmäßig an, nur Upstream; vor **jedem** Versuch läuft die Qualitätsprüfung erneut. Während einer Lücke bekommt die KEF **Stille**. Backoff und Budget sind **Arbeitswerte, nicht gemessen** (2/5/10/30/60 s, höchstens 5 Versuche je 10 min, 30 je Sitzung, Stillstand nach 10 s). Endet das Budget: `stream_reconnect_exhausted`, Exitcode 1. Am Ende werden Zähler ausgegeben (Reconnects, Lücken, Unterläufe, Überlauf, übersteuerte Samples). Der Renderer und `RENDERER_LOCK` werden vom Reconnect nicht berührt.
- **Pegel:** Es gibt keinen Stück-Limiter. Ist der Preamp zu hoch, werden übersteuerte Samples begrenzt und gezählt (kein Dither). Ohne manuellen Preamp setzt das Profil einen Headroom-Preamp aus dem Filter-Betragsgang.
- **HLS (.m3u8, nur mit `--ffmpeg`):** siehe unten. Ohne `--ffmpeg` bleibt HLS abgelehnt.
- **Grenzen:** Keine Status-API/Health für Radio, keine Titelanzeige. Kein echtes ffmpeg und keine echte KEF getestet.

### HLS (`.m3u8`) mit `--ffmpeg` (E1b Schritt 6, nur Simulator)

Für ARD-Sender (1LIVE, WDR 2, hr3, SWR3 u. a.), sofern sie AAC per HLS anbieten. Die URLs sind **nicht belegt**; sie müssen vom Nutzer aus der Senderseite stammen. `kefplayer radio-check FAVORITEN.json --hls` prüft HLS-Favoriten ohne Renderer.

- **Variantenwahl:** Aus der Master-Playlist wird die **höchste** zulässige Audio-Variante gewählt (Video, MP3 und fremde Codecs scheiden aus). ffmpeg bekommt die **URL genau dieser Variante**, nie die Master-Playlist, und kann keine andere Stufe wählen.
- **Prüfung vor der Wiedergabe:** Einige Segmente der gewählten Variante werden geladen und die Bitrate aus den **Nutzdaten** gemessen (ADTS-Rahmen in TS/Packed Audio, `mdat` bei fMP4). Der Codec kommt aus den Segmentdaten; die `CODECS`-Angabe darf nur widersprechen (Widerspruch = abgelehnt), nie allein genügen. Die deklarierte `BANDWIDTH` zählt nicht (enthält Container-Overhead). Danach gilt dieselbe Regel E-6 wie überall: **FLAC oder AAC ab 128 kbit/s, Ziel 192**; 128 bis unter 192 = „reduzierte Qualität“, darunter und alles Unbekannte wird abgelehnt, MP3 immer. Soll nur 192 genügen, `min_bitrate_kbps: 192` im Favoriten setzen; die Toleranz von 5 % gilt dabei weiter, eine **gemessene** Bitrate genügt also ab 182,4 kbit/s (192 × 0,95), eine deklarierte wird exakt verglichen. Optional `--ffprobe` (kleinerer Wert zählt).
- **Reconnect:** Vor jedem Versuch wird die Master-Playlist neu gelesen und die Variante erneut geprüft.
- **Sicherheit:** nur http/https, jede URL aus der Playlist wird geprüft (kein `file:`, keine Zugangsdaten, kein Wechsel von https auf http); Größen- und Zeitgrenzen (Playlist 512 KiB, Segment 6 MiB, höchstens 10 Segmente); ffmpeg bleibt bei der Protokoll-Whitelist; in Meldungen steht nur `Schema://Host:Port/...`; `RENDERER_LOCK` wird nicht berührt.
- **Nicht unterstützt:** verschlüsselte Playlists (`EXT-X-KEY`, nicht prüfbar, abgelehnt), CMAF mit mehreren Audiospuren per `EXT-X-MEDIA`, FLAC außerhalb fMP4. HE-AAC lässt sich bei ADTS/fMP4 nur über `CODECS` erkennen (`he_aac_possible` bleibt gesetzt; `--strict-lc` lehnt ab).
- **Ungeprüft:** kein echter Sender, kein echtes ffmpeg, keine echte KEF. Die Zahl der geladenen Segmente, die Größenlimits und die Annahme, dass TS-PAT/PMT je in einem Paket stehen, sind Arbeitswerte.

### Bekannte Grenzen (Stand 19.11.2026, Simulator)

- **HLS-Abruf (`hls.http_fetch`):** Die Gesamtzeit von 60 s zählt erst nach dem Verbindungsaufbau; dieser ist separat durch `CONNECT_TIMEOUT_S` (10 s) begrenzt, ein Abruf dauert im normalen Ablauf etwa bis 70 s. Das ist ein **Richtwert, keine garantierte Obergrenze**: Das Timeout gilt je Socket-Operation, DNS-Auflösung und bis zu fünf Weiterleitungen (`max_redirections = 5`, je mit eigenem Verbindungsaufbau) können zusätzliche Zeit beanspruchen. Vor jedem Read wird das Socket-Timeout auf die Restzeit gesetzt. Das nutzt ein **internes Attribut** der Antwort (`resp.fp.raw._sock`); fehlt es (andere Python-Version), gilt nur das Socket-Timeout je Read und die Gesamtzeit ist dann nicht garantiert. Geprüft nur mit Python 3.12.
- **Stopp während der Qualitätsprüfung:** Die Prüfung ist nicht abbrechbar; `RadioSupervisor.stop()` wartet höchstens 10 s. Nach einem Stopp kann kurz noch ein Decoder-Prozess anlaufen. Er wird danach von `pipeline.stop()` bzw. dem Supervisor gestoppt (kein unverwalteter Prozess), ein Prozessstart nach dem Stopp ist aber nicht ausgeschlossen.
- **Pipeline-Fehler:** Ein Verarbeitungsfehler im Pump-Thread ist endgültig (`decoder_failed`, kein Reconnect, Decoder wird gestoppt); `PipelineStats.error_type` enthält nur den Klassennamen.
- **Mehrere gleichzeitige GETs** auf denselben Live-Stream teilen sich den Ringpuffer (offen, ob die KEF so etwas tut).
- **Ende der Quelle:** Der Player erhält kein Signal vom Supervisor. Bleibt der Renderer nach dem Stream-Ende auf `PLAYING`, hängt `kefplayer radio` (offen bis zum Hardware-Test; xfail-Test `test_l5_...`).
- **MediaServer:** `stop()` wartet höchstens 2 s auf laufende Handler; hängende Handler bleiben Daemon-Threads.

## Nicht geprüft
Alles nur im Simulator (lokaler Fake-Sender, `MockRenderer`, Fake-Decoder statt ffmpeg). **Ungeprüft an einer echten KEF Gen1:** ob sie `audioBroadcast`, `DLNA.ORG_OP=00`, den Live-Header-Satz und endlose Antworten ohne Content-Length akzeptiert und puffert; für E1b zusätzlich, ob sie einen endlosen **WAV-24-Bit**-Strom mit unbekannter Länge und die eingefügte Stille akzeptiert. Die DLNA-FLAGS für Live sind aus dem Dateimodus übernommen (Annahme). Hardware-Test frühestens März 2027.
