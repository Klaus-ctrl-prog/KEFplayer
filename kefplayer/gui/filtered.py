"""The GUI hands the verified connection to a pipe-only decoder. One DSP per station."""
from __future__ import annotations

import subprocess
import threading
import time
from contextlib import suppress

from .bass_sum import advice
from .. import decoder, quality, radio, radio_pipeline, radio_supervisor, tuner


class PipeDecoder(decoder.Decoder):
    def __init__(self, info, stream, rate):
        self.stream = stream
        codec = stream.format.codec
        if rate != stream.format.rate or codec not in {"mp3", "flac", "aac"}:
            tuner.reject("Unbekanntes Senderformat oder geänderte Rate.")
        if codec != "aac":
            info = decoder.Builtin()
        elif not isinstance(info, decoder.FfmpegInfo):
            tuner.reject("Für AAC mit Filter bitte FFmpeg auswählen.")
        super().__init__(info, "https://radio.invalid/", rate=rate)
        if codec == "aac":
            self._args = [
                "-nostdin", "-hide_banner", "-loglevel", "warning",
                "-protocol_whitelist", "pipe", "-f", codec, "-i", "pipe:0",
                "-vn", "-sn", "-dn", "-f", "f32le", "-ac", "2", "-ar", str(rate), "pipe:1",
            ]
        else:
            self._args = [codec, str(rate)]
        self._stdin = subprocess.PIPE
        self._feeding = threading.Thread(target=self._feed, name="radio-input", daemon=True)
        self._closing = threading.Event()
        self._stop_lock = threading.Lock()

    def start(self):
        super().start()
        self._feeding.start()

    def _feed(self):
        proc = self._proc
        assert proc is not None and proc.stdin is not None
        try:
            with proc.stdin as dest:
                while not self._closing.is_set():
                    chunk = self.stream.read1(16384)
                    if not chunk:
                        break
                    view = memoryview(chunk)
                    while view and not self._closing.is_set():
                        n = dest.write(view)
                        if not n:
                            return
                        view = view[n:]
        except (ValueError, OSError):
            pass
        finally:
            with suppress(OSError):
                self.stream.close()

    def stop(self, grace_s=0.5):
        with self._stop_lock:
            self._closing.set()
            rc = super().stop(grace_s)
            if self._feeding.is_alive():
                # HTTPResponse.close can wait for a blocked read. Never block
                # the controller on it. Checked.close is idempotent.
                threading.Thread(target=self.stream.close, daemon=True).start()
                self._feeding.join(timeout=0.3)
            return rc


class _Reader:
    """Each new GET takes over the single WAV consumer, including after a probe."""

    def __init__(self, owner):
        self.owner = owner
        self.source = owner.pipe.open_source()

    def read1(self, n=8192):
        with self.owner.reader_lock:
            if self.owner.reader is not self or self.owner.cancel.is_set():
                return b""
            return self.source.read1(n)

    read = read1

    def close(self):
        self.source.close()
        with self.owner.reader_lock:
            if self.owner.reader is self:
                self.owner.reader = None


class Filtered:
    mime = "audio/wav"
    ext = ".wav"

    def __init__(self, url, cancel, profile, ref, report):
        self.cancel, self.report = cancel, report
        self.reader_lock = threading.Lock()
        self.reader = None
        self.remaining = 6
        self.url, self.ff = url, None
        self.first = tuner.checked(url, cancel, public=True)
        self.pending = self.first
        self.last = None
        try:
            fmt = self.first.format
            self.rate = radio_pipeline.choose_rate(fmt.rate)
            if self.rate != fmt.rate:
                raise ValueError("Unklare Senderrate. Keine automatische Ersatzrate.")
            if fmt.codec == "aac":
                if not isinstance(ref, dict) or not isinstance(ref.get("sha256"), str):
                    tuner.reject("Für AAC mit Filter bitte FFmpeg auswählen.")
                try:
                    self.ff = decoder.check_ffmpeg(ref["path"], pin_sha256=ref["sha256"])
                except (radio.RadioError, OSError, TypeError, KeyError):
                    tuner.reject("Für AAC mit Filter bitte FFmpeg erneut auswählen.")
            self.pipe = radio_pipeline.RadioPipeline(
                None, profile, rate=self.rate, channels=2, supervised=True, guard_peaks=True,
            )
            if self.pipe.dsp.warnings:
                raise ValueError("Profil ohne ausreichende Pegelreserve.")
            self.bass_hint = advice(profile, self.rate)
            self.processing = (
                f"Filter aktiv · {profile.name} · {self.rate} Hz · WAV 24 Bit"
            )
            self.sup = radio_supervisor.RadioSupervisor(
                url, pipeline=self.pipe, gate=self.gate, make_decoder=self.make, emit=self.event,
            )
        except BaseException:
            self.first.close()
            raise

    def gate(self, url):
        if self.cancel.is_set():
            return quality.Verdict("rejected", "stopped", ["Stopp"])
        if self.last is not None:
            self.last.stop()
            self.last = None
        if self.pending is None:
            try:
                stream = tuner.checked(url, self.cancel, public=True)
            except OSError as exc:
                raise radio.RadioError("stream_unreachable", "Empfang unterbrochen.") from exc
            old, new = self.first.format, stream.format
            if (old.codec, old.rate) != (new.codec, new.rate) or self.cancel.is_set():
                stream.close()
                return quality.Verdict("rejected", "stream_format_unsupported", ["Formatwechsel"])
            self.pending = stream
        return quality.Verdict("full", None, [])

    def make(self, url):
        stream, self.pending = self.pending, None
        try:
            if self.cancel.is_set() or (
                self.ff is not None and decoder.sha256_file(self.ff.path) != self.ff.sha256
            ):
                raise radio.RadioError("decoder_unavailable", "Decoder prüfen.")
            dec = PipeDecoder(self.ff, stream.take(), self.rate)
            dec.start()
            self.last = dec
            return dec
        except BaseException:
            stream.close()
            raise

    def event(self, name, **kw):
        if self.cancel.is_set():
            return
        if name == "radio_reconnect_wait":
            self.report(f"Empfang unterbrochen · neuer Versuch in {kw['delay_s']:g} s")
        elif name == "radio_stream_up" and not kw["initial"]:
            self.report("Neu verbunden · " + self.processing)
        elif name == "radio_failed":
            self.report("Sender unterbrochen. Bitte neu starten.")

    def prepare(self):
        self.pipe.start()
        self.sup.start()
        deadline = time.monotonic() + 30
        while not self.cancel.wait(0.03):
            if self.failed or time.monotonic() >= deadline:
                raise radio.RadioError("stream_format_unsupported", "Kein gefilterter Empfang.")
            if self.pipe.stats().buffered_bytes > 0:
                return

    def take(self):
        with self.reader_lock:
            if self.cancel.is_set() or self.remaining <= 0:
                raise OSError("Stopp oder Abrufgrenze erreicht")
            self.remaining -= 1
            self.reader = _Reader(self)
            return self.reader

    def done(self):
        stats = self.pipe.stats()
        return stats.state in {"failed", "ended", "stopped"} and not stats.buffered_bytes

    @property
    def failed(self):
        return self.sup.stats().state == "failed" or self.pipe.stats().state == "failed"

    def close(self):
        try:
            self.sup.stop()
        finally:
            self.pipe.stop()
            with self.reader_lock:
                self.reader = None
                self.remaining = 0
            if self.pending is not None:
                self.pending.close()
