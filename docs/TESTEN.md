# RoomEQ-Player 0.8.0 mit einem DLNA-Gerät testen

[English](TESTING.md) · [Einrichtung](../README.md#wenn-windows-die-exe-blockiert)

Die Wiedergabe wurde am Simulator geprüft. Im Pakettest hat die EXE eine künstliche FLAC-Datei samplegenau decodiert. Echte Radiosender, echtes FFmpeg und Wiedergabe mit 176,4 oder 192 kHz sind ungeprüft. Kein echtes Gerät wurde getestet, auch keine KEF. Verwende ein eigenes Gerät und stelle die Lautstärke vor dem Start leise ein.

1. Windows-ZIP vollständig entpacken und RoomEQ Player.exe öffnen. Blockiert Windows den Start, etwa mit Fehler 4551, den Schutz eingeschaltet lassen und die kostenlose Python-Anleitung im README verwenden.
2. Automatische Suche abwarten, Gerät auswählen und **Verbinden**. Über **Dateien hinzufuegen** einen kurzen eigenen Titel wählen. Das Profil neutral lassen.
3. **Abspielen**, dann **Stopp** wählen. Beobachten, ob die Wiedergabe startet, abbricht oder das Ende erreicht. Bei einer Formatwarnung das Format notieren. Optional über die Kommandozeile mit WAV-Umwandlung versuchen.
4. [Kurze Rückmeldung](https://github.com/Klaus-ctrl-prog/RoomEQ-Player/issues/new/choose) mit Gerät, Modell, Format und Ergebnis. Nur eine bereinigte Meldung teilen. Keine Adressen, Pfade, Seriennummern oder vollständigen Protokolle.

Nach einer Python-Installation funktionieren die folgenden Befehle auch unter dem bisherigen Namen.

    roomeq-player discover
    roomeq-player probe
    roomeq-player play "music.flac" --format wav
