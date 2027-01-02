### ⬇️ [Download RoomEQ-Player 0.7.0 for Windows (ZIP)](https://github.com/Klaus-ctrl-prog/RoomEQ-Player/releases/download/v0.7.0/RoomEQ-Player-0.7.0-windows-portable.zip)

# RoomEQ-Player 0.8.0

**[Preview notes](CHANGELOG.md)** · The optional Explorer action adds local FLAC files to the open window. The download above is the previous release. In the 0.8.0 draft the Radio tab handles filtered MP3 and FLAC internally. Select a trusted FFmpeg once for filtered AAC. Neutral mode needs no FFmpeg. A physical KEF, live station, real FFmpeg and 176.4 or 192 kHz playback are unverified.

**Preview · formerly KEFplayer**

Independent project. No affiliation with Room EQ Wizard (REW) or KEF.
The latest stable release remains 0.3.0. Profile files, radio favourites and log locations remain compatible with 0.4.1.

[Deutsch](README.md)

RoomEQ-Player sends local music files to a UPnP/DLNA media renderer. It was designed with the KEF LS50 Wireless (first generation) in mind. Discovery checks the services a device exposes, regardless of brand. **Only a simulated renderer has been tested. No physical device, including a KEF speaker, has been verified.**

## Limits

The filters apply to audio processed by this player. It cannot measure your room or
change other sources. Check the supported formats on your receiver.

**Stopping playback** · If you press **Stopp** while a track is loading, the player checks again before starting it. If you see “Stop not confirmed”, **stop playback on the receiver** and check whether you can still hear audio. The queue ends and the player cancels any pending station switch. After a connection loss the player can reconnect. Playback requires a new click.

We tested this fix with simulated receivers only. Even if a receiver accepts the stop command, you may still hear buffered audio.

## Start in three steps

1. Extract the [Windows preview ZIP](https://github.com/Klaus-ctrl-prog/RoomEQ-Player/releases) and keep `RoomEQ Player.exe` next to `_internal`.
2. Double-click the EXE, wait for discovery, select your receiver and choose “Verbinden” to connect.
3. Turn the device volume down first. Use “Dateien hinzufügen” to add a track and “Abspielen” to start with the neutral profile.

In PowerShell use `& ".\RoomEQ Player.exe" --selftest` for a silent window check. Windows may refuse to start the unsigned app, including error 4551. Keep protection on and use the free Python option below.

## Test status

The Python window opened and sent a silent FLAC to a local simulator. Windows blocked an earlier unsigned build on the test computer. No physical device or acoustic improvement has been verified.

## Window

In the **Radio** tab, use **Senderliste laden** to import a trusted local DPL, M3U or PLS file. The app contacts the listed stations for a silent format check. Click a row to start or switch stations. **Stopp** requests the end of playback. If you see “Stop not confirmed”, stop at the device and check the output. The queue or station switch will not proceed. Neutral mode relays MP3 at 192 kbit/s or higher, AAC in ADTS frames and native FLAC without room EQ. Filtered radio uses the file profile for radio. Only filtered AAC needs a trusted FFmpeg executable. Use **FFmpeg für AAC …** to select one. A missing filter stops playback. The optional Windows Explorer action queues a FLAC file and waits for Play. Favourites are stored locally with the full station URLs. Keep that file private. If your receiver requests a new connection after an initial probe, the player checks the stream again. Codec and sample rate must match.

![Dark theme with empty queue and neutral profile](docs/en-dark.png)

[Light theme](docs/en-light.png) · [German manual](HANDBUCH.md) · [MIT licence](LICENSE)

The interface is in German. Both screenshots include an English caption and an empty log. “Dunkel / Hell” saves the theme. Windows high contrast takes priority at startup.

## Free Python option

With Python 3.12 and Tk installed, open PowerShell in the extracted source folder containing pyproject.toml.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\roomeq-player.exe --version
.\.venv\Scripts\python.exe -m kefplayer.gui
```

After activating the environment, either `roomeq-player` or the original `kefplayer` command works. The Python package is still named `kefplayer`. [Device test](docs/TESTING.md). Use a device you control on your local network. Start with a low volume on the device before playback. RoomEQ-Player leaves its volume control alone.

```text
roomeq-player discover
roomeq-player probe
roomeq-player play "track.flac"
```

With no profile or explicit conversion options the player sends the original file. A profile can apply equalization, gain and delay to the audio before streaming. Other inputs on the device remain unaffected.

## When the device omits a format

The player reads the renderer’s GetProtocolInfo list once per queue. Before each track starts it checks the outgoing file's MIME type against the listed HTTP formats. When available the detected file header takes precedence over the extension. A manual MIME override skips this check. Missing information or a wildcard can leave support unknown. A listed format does not confirm the codec variant, sample rate or bit depth.

If the specific format is absent, the terminal and the GUI log suggest how to retry. Playback still proceeds because devices can report incomplete or inaccurate lists. To request conversion on the next attempt use `kefplayer play "track.flac" --format wav` or select `--format flac`. The original file on disk stays unchanged.

## Compare the same excerpt

In the desktop window, select a track and an active profile. **Vergleich vorbereiten** silently picks a matching excerpt for **Ohne EQ** and **Mit EQ**. Click to start each playback. Open and blind A/B use up to 20 seconds. ABX rematches up to ten seconds of that passage. Listen to A and B once, then X in each of the 16 rounds. You can replay the references at any time. The final preference is separate from identification. Equal digital loudness cannot establish equality at the seat. Receiver processing and playback timing still need checking.

`kefplayer compare "track.flac" --profile "room.json" --start 30 --seconds 45 --out "pair"` exports two randomly assigned 24-bit WAV files without playback. Choose a new directory. Wait until after listening to open Zuordnung.json. The log lists the applied profile, attenuation and loudness. The comparison only attenuates. After encoding, the allowed difference is 0.01 LU and the estimated ceiling is −1 dBTP. Equal measured loudness can still sound different, particularly for deep bass. The track is processed in memory. Omit both time options for the full track.

## Is EQ active?

When the renderer reports playback, check the line under the current track. It describes the outgoing audio, including filters per channel, preamp and any gain, delay or peak protection applied. The currently selected profile may differ. A preamp value alone does not measure perceived loudness. The terminal also reports radio processing. An unknown path is marked “EQ unbekannt”. These details describe the player’s output. The device’s own processing and the acoustic result remain unverified.

## Short device report

Please include device type, manufacturer, model, source format, sample rate, bit depth, original or converted stream and outcome (plays, fails to start, stops early). Omit personal file names, IP addresses, serial numbers, audio files and full logs.

## Automatic discovery since 0.5.1

The window searches on launch. Stop cancels discovery. Up to three attempts run two seconds
apart. Each includes a two-second search and up to eight descriptions at two seconds each.
The second identical error ends the search. A digest of the receiver's identifier, make and
model and the search log stay in the local discovery folder next to the colour preference.
Check the suggestion before connecting. Identity is self-reported.
For transient network failures the same start command gets up to three attempts,
waiting 0.5 and 1 second between them. Stop cancels the wait. After three failed attempts
the queue stops. Only a unique matching receiver can reconnect.
Playback requires a new start and volume stays unchanged. Check for residual playback first.
