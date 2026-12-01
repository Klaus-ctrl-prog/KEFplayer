# Testing KEFplayer on a real KEF speaker

(Deutsche Fassung: [TESTEN.md](TESTEN.md))

So far KEFplayer has only been tested against a simulated renderer. We are looking for owners of a **KEF LS50 Wireless (Gen1)** who can spare about 15 minutes. Reports from other UPnP/DLNA renderers (including LS50 Wireless II and LSX) are welcome as additional reports; please state the model.

The test is harmless: KEFplayer only sends audio files via UPnP/DLNA, **never changes the volume** and writes no settings to the speaker. With the neutral profile the file is sent unchanged. Please set the volume to a low level yourself before testing.

## Requirements

- PC and KEF on the same network.
- A FLAC file (16 or 24 bit, 44.1 or 48 kHz), ideally also one at 96 kHz.

## 1. Install

**Option A – Windows, no Python needed (recommended):** download and unzip [KEFplayer-0.3.0-windows-portable.zip](https://github.com/Klaus-ctrl-prog/KEFplayer/releases/download/v0.3.0/KEFplayer-0.3.0-windows-portable.zip). Open a command prompt in the unzipped folder (type `cmd` into the Explorer address bar, press Enter) and write `kefplayer.exe` instead of `kefplayer` in all commands below. Double-clicking `kefplayer.exe` opens the user interface.

- The EXE is not signed, so Windows SmartScreen may warn: "More info", then "Run anyway".
- On first playback the Windows Firewall may ask for network access: allow "Private networks", otherwise the KEF cannot fetch the file from the PC.

**Option B – with Python 3.10 or later (Windows, macOS, Linux):**

    pip install git+https://github.com/Klaus-ctrl-prog/KEFplayer@v0.3.0
    kefplayer --version

Expected: `kefplayer 0.3.0`. If the command is not found, use `python -m kefplayer` instead of `kefplayer` everywhere.

## 2. Find the speaker

    kefplayer discover

Note: is the KEF found (IP address)? If not, try `kefplayer probe --renderer <KEF-IP>` (IP from the KEF app or your router).

## 3. Query the device

    kefplayer probe --renderer <KEF-IP>

Copy the output into a file (e.g. `probe.txt`). It contains only device data, no personal data apart from the local IP address.

## 4. Play with the neutral profile

    kefplayer play music.flac --renderer <KEF-IP> --log test1.jsonl --diag-file diag1.json

Listen for about 30 seconds, then type `n` (next track) or `q` (quit) and press Enter. If available, repeat with a 96 kHz file (`test2.jsonl`, `diag2.json`).

Note:
- Does the KEF play? After how many seconds does sound start?
- Dropouts, clicks, aborts?
- Do `p` (pause/resume) and `n` (next track) work?

## 5. Optional: user interface

    python -m kefplayer.gui

(Option A: double-click `kefplayer.exe`.) Search for speakers, add a file to the queue, play, stop. Does it work?

## 6. Report

Open a GitHub issue using the template **"Testbericht echte Hardware"** (test report, real hardware); answers in English are fine:
https://github.com/Klaus-ctrl-prog/KEFplayer/issues/new/choose

Attach: `probe.txt`, `test1.jsonl`, `diag1.json` (and the second set if available). The files contain the file names of the tracks played and local IP addresses; if you don't want to share these, replace them in a text editor first.

A "doesn't work" report is valuable too, especially then.

## What does not need testing

Filter profiles, room EQ, internet radio. For the first hardware test, neutral playback is enough.
