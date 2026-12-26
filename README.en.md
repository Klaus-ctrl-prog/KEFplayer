# KEFplayer

[Deutsch](README.md)

KEFplayer sends local music files to a UPnP/DLNA media renderer. It was designed with the KEF LS50 Wireless (first generation) in mind. Discovery checks the services a device exposes, regardless of brand. **Only a simulated renderer has been tested. No physical device, including a KEF speaker, has been verified.**

## First try

Follow the [installation steps](README.md#installation). Use a device you control on your local network. Set a comfortable volume on the device before playback. KEFplayer leaves its volume control alone.

```text
kefplayer discover
kefplayer probe
kefplayer play "track.flac"
```

With no profile or explicit conversion options the player sends the original file. A profile can apply equalization, gain and delay to the audio before streaming. Other inputs on the device remain unaffected.

## When the device omits a format

The player reads the renderer’s GetProtocolInfo list once per queue. Before each track starts it checks the outgoing file's MIME type against the listed HTTP formats. When available the detected file header takes precedence over the extension. A manual MIME override skips this check. Missing information or a wildcard can leave support unknown. A listed format does not confirm the codec variant, sample rate or bit depth.

If the specific format is absent, the terminal and the GUI log suggest how to retry. Playback still proceeds because devices can report incomplete or inaccurate lists. To request conversion on the next attempt use `kefplayer play "track.flac" --format wav` or select `--format flac`. The original file on disk stays unchanged.

## Compare the same excerpt

`kefplayer compare "track.flac" --profile "room.json" --start 30 --seconds 45 --out "pair"` exports two randomly assigned 24-bit WAV files without playback. Choose a new directory. Wait until after listening to open Zuordnung.json. The log lists the applied profile, attenuation and loudness. The comparison only attenuates. After encoding, the allowed difference is 0.1 LU and the estimated ceiling is −1 dBTP. Equal measured loudness can still sound different, particularly for deep bass. The track is processed in memory. Omit both time options for the full track.

## Is EQ active?

When the renderer reports playback, check the line under the current track. It describes the outgoing audio, including filters per channel, preamp and any gain, delay or peak protection applied. The currently selected profile may differ. A preamp value alone does not measure perceived loudness. The terminal also reports radio processing. An unknown path is marked “EQ unbekannt”. These details describe the player’s output. The device’s own processing and the acoustic result remain unverified.

## Short device report

Please include device type, manufacturer, model, source format, sample rate, bit depth, original or converted stream and outcome (plays, fails to start, stops early). Omit personal file names, IP addresses, serial numbers, audio files and full logs.
