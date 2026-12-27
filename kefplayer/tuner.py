"""Bounded inspection of a live station. Pass the inspected bytes on exactly once."""

from __future__ import annotations

from dataclasses import dataclass
import threading
from http.client import HTTPException
import time
from typing import NoReturn

from . import quality, radio


def reject(reason) -> NoReturn:
    raise radio.RadioError("stream_format_unsupported", reason)


def mp3_frame(h):
    """Read the bitrate index, not the rounded size of a padded frame."""
    if len(h) < 4 or h[0] != 255 or h[1] & 254 != 250 or h[3] & 3 == 2:
        reject("MP3 ohne gültige MPEG-1-Layer-III-Frames.")
    rate = (44100, 48000, 32000, 0)[(h[2] >> 2) & 3]
    kbps = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0)[h[2] >> 4]
    if not rate or not kbps:
        reject("MP3 ohne bestätigte Bitrate.")
    return rate, kbps, 144000 * kbps // rate + ((h[2] >> 1) & 1)


@dataclass(frozen=True)
class Format:
    codec: str
    kbps: int
    rate: int

    @property
    def label(self):
        if self.codec == "flac":
            return "FLAC · verlustfrei"
        reduced = self.codec == "aac" and self.kbps < quality.TARGET_KBPS
        suffix = " · reduzierte Qualität" if reduced else ""
        approx = "ca. " if self.codec == "aac" else ""
        return f"{self.codec.upper()} · {approx}{self.kbps} kbit/s{suffix}"


def declared(headers):
    raw = headers.get("icy-br")
    if raw is None:
        return None
    if not raw.strip().isdigit() or len(raw) > 6 or int(raw) <= 0:
        reject("Widersprüchliche Angabe der Bitrate.")
    return int(raw)


class Checked:
    """The media server gets the very connection checked before the Play command."""

    def __init__(self, response, cancel, floor=0):
        self.response = response
        self.cancel = cancel
        self.lock = threading.Lock()
        self.taken = False
        self.done = threading.Event()
        self.closed = threading.Event()
        self.failed = False
        self.pending = bytearray()
        self.floor = max(quality.MP3_MIN, floor)
        self.start = time.monotonic()
        h = response.headers
        if h.get("icy-metaint") or h.get("Content-Encoding", "identity").lower() != "identity":
            reject("Unerwartete Zusatzdaten im Audiostrom.")
        self.mime = radio.normalize_mime(h.get("Content-Type"))
        if self.mime in radio.MP3_MIMES:
            self.mime, self.ext = "audio/mpeg", ".mp3"
            self.format = self._mp3(declared(h))
        else:
            self.mime, self.ext = radio.check_codec(self.mime)
            if self.ext == ".flac":
                self._ensure(42)
                b = self.pending
                if b[:4] != b"fLaC" or b[4] & 127 or b[5:8] != b"\x00\x00\x22":
                    reject("Kein FLAC-Stream mit STREAMINFO.")
                rate = int.from_bytes(b[18:21], "big") >> 4
                if not rate or int.from_bytes(b[8:10], "big") < 16:
                    reject("Ungültige FLAC-Kopfdaten.")
                self.format = Format("flac", 0, rate)
            else:
                self.format = self._aac(declared(h), floor)

    def _ensure(self, n):
        while len(self.pending) < n:
            if self.cancel.is_set() or time.monotonic() - self.start > 5 or n > 65536:
                reject("Prüfung unterbrochen oder Zeitlimit erreicht.")
            chunk = self.response.read(min(2048, n - len(self.pending)))
            if not chunk:
                reject(
                    "MP3-Prüfung unvollständig." if self.ext == ".mp3" else "Zu wenig Audiodaten."
                )
            self.pending.extend(chunk)

    def _mp3(self, header):
        offset = 0
        rate = 0
        rates = []
        for _ in range(10):
            self._ensure(offset + 4)
            hz, kbps, size = mp3_frame(self.pending[offset : offset + 4])
            if rate and rate != hz:
                reject("MP3 mit wechselnder Abtastrate.")
            rate = hz
            if kbps < self.floor:
                reject(f"MP3 mit {kbps} kbit/s unter der Grenze von {self.floor:g} kbit/s.")
            self._ensure(offset + size)
            rates.append(kbps)
            offset += size
        if header is not None and not min(rates) <= header <= max(rates):
            reject("MP3-Bitrate widerspricht den Frames.")
        return Format("mp3", min(rates), rate)

    def _aac(self, header, floor):
        offset = 0
        rate = 0
        samples = 0
        for _ in range(32):
            self._ensure(offset + 7)
            data = self.pending[offset : offset + 7]
            frame = quality._adts_header(bytes(data), 0)
            if (
                data[0] != 255
                or data[1] & 246 != 240
                or not frame
                or frame["frame_len"] < 8
                or (rate and frame["sample_rate"] != rate)
            ):
                reject("AAC ohne durchgehende ADTS-Frames.")
            rate = frame["sample_rate"]
            samples += 1024 * (1 + (data[6] & 3))
            offset += frame["frame_len"]
            self._ensure(offset)
        measured = offset * 8 * rate / samples / 1000
        rep = quality.StreamReport(codec="aac", measured_kbps=measured, declared_kbps=header)
        verdict = quality.evaluate(rep, floor_kbps=floor)
        if not verdict.ok or (floor and min(measured, header or measured) < floor):
            reject(f"AAC mit ca. {min(measured, header or measured):.0f} kbit/s unter der Grenze.")
        return Format("aac", round(min(header or measured, measured)), rate)

    def take(self):
        with self.lock:
            if self.taken or self.cancel.is_set() or self.done.is_set():
                raise OSError("Strom nicht mehr verfügbar.")
            self.taken = True
            return self

    def read1(self, n):
        if self.cancel.is_set() or self.done.is_set():
            return b""
        try:
            if not self.pending and self.ext == ".mp3":
                h = self.response.read(4)
                hz, kbps, size = mp3_frame(h)
                if hz != self.format.rate or kbps < self.floor:
                    reject("MP3-Format geändert.")
                rest = self.response.read(size - 4)
                if len(rest) != size - 4:
                    reject("MP3-Frame abgebrochen.")
                self.pending.extend(h + rest)
            if self.pending:
                x = bytes(self.pending[:n])
                del self.pending[:n]
                return x
            return (getattr(self.response, "read1", None) or self.response.read)(n)
        except (OSError, radio.RadioError, EOFError, ValueError, HTTPException) as e:
            self.failed = True
            self.done.set()
            raise OSError("Sender liefert keine gültigen Daten mehr.") from e

    def close(self):
        with self.lock:
            if self.closed.is_set():
                return
            self.done.set()
            try:
                self.response.close()
            finally:
                self.closed.set()


def checked(url, cancel, floor=0, *, public=False):
    if cancel.is_set():
        raise OSError("Sender gestoppt.")
    response = radio.open_stream(radio.validate_url(url), timeout=4, public=public)
    try:
        return Checked(response, cancel, floor)
    except BaseException:
        response.close()
        raise


class ReceiverSession:
    """One user start. Only a receiver GET can request another checked stream."""

    def __init__(self, url, cancel):
        self.url = url
        self.cancel = cancel
        self.first = checked(url, cancel, public=True)
        self.streams = [self.first]
        self.lock = threading.Lock()
        self.remaining = 5
        self.opening = 0
        self.closed = False
        self._failed = False

    @property
    def failed(self):
        return self._failed or any(s.failed for s in self.streams)

    def done(self):
        with self.lock:
            return self.closed or (not self.opening and all(s.done.is_set() for s in self.streams))

    def is_set(self):
        # Cancellation token for requests that may outlive the media server.
        return self.closed or self.cancel.is_set() or self.failed

    def take(self):
        with self.lock:
            if self.is_set():
                raise OSError("Sender gestoppt.")
            if not self.first.taken:
                return self.first.take()
            active = sum(not s.closed.is_set() for s in self.streams)
            if not self.remaining or active + self.opening >= 2:
                raise OSError("Abrufgrenze erreicht.")
            self.remaining -= 1
            self.opening += 1

        # Reserve a slot before network I/O. Never block stop() on this lock.
        try:
            stream = checked(self.url, self, public=True)
            with self.lock:
                self.streams.append(stream)
                old, new = self.first.format, stream.format
                if (old.codec, old.rate) != (new.codec, new.rate):
                    raise OSError("Senderformat geändert.")
                if self.is_set():
                    raise OSError("Sender gestoppt.")
                return stream.take()
        except Exception:
            if not self.is_set():
                self._failed = True
            self.close()
            raise
        finally:
            with self.lock:
                self.opening -= 1

    def close(self):
        with self.lock:
            self.closed = True
            streams = tuple(self.streams)
        for stream in streams:
            try:
                stream.close()
            except (OSError, HTTPException):
                self._failed = True
