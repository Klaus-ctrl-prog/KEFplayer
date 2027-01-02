# Test RoomEQ-Player 0.8.0 with a DLNA device

[Deutsch](TESTEN.md) · [Setup](../README.en.md)

Playback has been tested with a simulator. The packaged executable decoded a synthetic FLAC file sample for sample. Live stations, real FFmpeg and playback at 176.4 or 192 kHz remain unverified. No physical device, including a KEF speaker, is verified. Use a device you control and start with its volume low.

1. Extract the whole Windows ZIP and open RoomEQ Player.exe. If Windows blocks startup, including error 4551, leave protection on and use the free Python steps in the README.
2. Wait for discovery, select the device, then choose **Verbinden**. Use **Dateien hinzufuegen** to add one short local track. Leave the profile neutral.
3. Choose **Abspielen**, then **Stopp**. Note whether the music starts, stops early or finishes. If a format warning appears, note the format. You may retry from the command line with WAV conversion.
4. Send a [short report](https://github.com/Klaus-ctrl-prog/RoomEQ-Player/issues/new/choose). Include the device model, file format and outcome. Share only a redacted message. Leave out addresses, file paths, serial numbers and full logs.

In a Python installation the commands below use the new name. The old command remains available.

    roomeq-player discover
    roomeq-player probe
    roomeq-player play "music.flac" --format wav
