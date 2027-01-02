"""Only synthetic bytes through a local pipe. No devices, media files or stations."""
import io
import subprocess
import sys
import threading
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf
from scipy import signal

from kefplayer import decoder, dsp, radio, tuner
from kefplayer.gui.filtered import Filtered, PipeDecoder


def encoded(codec, rate):
    buf = io.BytesIO()
    samples = np.random.default_rng(42).normal(0, .05, (rate * 2, 2))
    if codec == "flac":
        sf.write(buf, samples, rate, format="FLAC", subtype="PCM_24")
    else:
        sf.write(buf, samples, rate, format="MP3", bitrate_mode="CONSTANT", compression_level=0)
    return buf.getvalue()


def checked(data, codec):
    class Response(io.BytesIO):
        headers = {"Content-Type": "audio/flac" if codec == "flac" else "audio/mpeg"}

    return tuner.Checked(Response(data), threading.Event())


@pytest.mark.parametrize("codec,rate", [
    ("mp3", 44100), ("mp3", 48000), ("flac", 44100), ("flac", 96000),
])
def test_two_readers(codec, rate):
    data = encoded(codec, rate)
    stream = checked(data, codec)
    pipe = PipeDecoder(None, stream.take(), rate)
    assert pipe._args == [codec, str(rate)] and isinstance(pipe.info, decoder.Builtin)
    pipe.start()
    result = bytearray()
    try:
        while chunk := pipe.read(65536):
            result.extend(chunk)
        assert pipe._proc.wait(timeout=4) == 0, pipe.stderr_tail()
    finally:
        pipe.stop()
    assert stream.closed.is_set() and not pipe._feeding.is_alive()
    x = np.frombuffer(result, "<f4").reshape(-1, 2)
    ref, hz = sf.read(io.BytesIO(data))
    assert rate == hz and len(ref) == 2 * hz
    if codec == "flac":
        np.testing.assert_array_equal(x, ref)
    else:
        # File decoders can trim encoder delay and padding, live MP3 cannot
        # count on that metadata. Compare the whole common signal on both sides.
        lags = signal.correlation_lags(len(x), len(ref))
        lag = int(lags[np.argmax(signal.correlate(x[:, 0], ref[:, 0]))])
        assert 0 <= lag <= 2304 and 0 <= len(x) - lag - len(ref) <= 2304
        common = x[lag:lag + len(ref)].astype(np.float64)
        db = 10 * np.log10(np.sum(common**2, axis=0) / np.sum(ref**2, axis=0))
        np.testing.assert_allclose(db, 0, atol=.002)
        np.testing.assert_allclose(common, ref, atol=.0003)


def run(data, codec="flac", rate=44100):
    return subprocess.run(
        [*decoder.Builtin().prefix(), codec, str(rate)],
        input=data, capture_output=True, timeout=12,
    )


def test_bad_flac():
    data = encoded("flac", 44100)
    for damaged in (b"?" + data, data[:22], data[:-200], data + encoded("flac", 48000)):
        assert run(damaged).returncode != 0
    assert run(data, rate=48000).returncode != 0
    assert run(data, codec="aac").returncode != 0
    assert run(data[:42] + b"\x81\xff\xff\xff").returncode != 0


def _check_bytes(data, width):
    # Bitwise fixture writer, independent of the decoder lookup table.
    check = 0
    for byte in data:
        check ^= byte << (width - 8)
        for _ in range(8):
            check <<= 1
            if check & (1 << width):
                check ^= 0x107 if width == 8 else 0x18005
    return check.to_bytes(width // 8, "big")


def test_sync_inside_valid_verbatim_frame():
    # Stereo 16-bit, one 4096-sample block. No seek table or stream digest.
    info = (b"\x10\x00" * 2 + bytes(6)
            + ((44100 << 44) | (1 << 41) | (15 << 36) | 4096).to_bytes(8, "big")
            + bytes(16))
    head = b"\xff\xf8\xc9\x18\x00"
    frame = head + _check_bytes(head, 8) + b"\x02"
    # The first three bytes of a spurious 48 kHz header fit in the first
    # 8192-byte read. Give it a wrong CRC-8 but a matching prior CRC-16.
    frame = frame.ljust(8187, b"\x00")
    frame += _check_bytes(frame, 16)
    assert _check_bytes(frame, 16) == b"\x00\x00"
    fake = b"\xff\xf8\xca\x18\x01"
    frame += fake + bytes([_check_bytes(fake, 8)[0] ^ 1])
    frame += bytes(4)
    assert len(frame) == 8199
    frame += b"\x02" + b"\x0f\x00" * 4096
    data = b"fLaC\x80\x00\x00\x22" + info + frame + _check_bytes(frame, 16)
    expected, hz = sf.read(io.BytesIO(data), dtype="float32")
    assert hz == 44100 and expected.shape == (4096, 2)
    assert expected[4091, 0] != 0 and expected[0, 1] == .1171875
    decoded = run(data)
    assert decoded.returncode == 0
    assert decoded.stdout == expected.astype("<f4").tobytes()


def test_header_across_reads():
    from kefplayer.mini_worker import _flac_frames

    # Longest possible header. Variable block size, seven-byte sample
    # number, explicit block length and explicit two-byte sample rate.
    def make(rate):
        h = b"\xff\xf9\x7d\x18\xfe\x82\x80\x80\x80\x80\x80\x0f\xff"
        h += rate.to_bytes(2, "big")
        frame = h + _check_bytes(h, 8) + bytes(6)
        return frame + _check_bytes(frame, 16)

    prefix = bytes(20) + b"\x02\xf0"  # two channels at 16 bits
    valid = make(44100)
    invalid = make(48000)

    class Split(io.BytesIO):
        def __init__(self, data, first):
            super().__init__(data)
            self.first = first

        def read(self, n=-1):
            return super().read(self.first if not self.tell() else n)

    for i in range(1, 16):
        source = Split(valid + valid, len(valid) + i)
        assert list(_flac_frames(source, prefix, 44100)) == [valid, valid]
        source = Split(valid + invalid, len(valid) + i)
        frames = _flac_frames(source, prefix, 44100)
        assert next(frames) == valid
        with pytest.raises(ValueError, match="rate change"):
            next(frames)


def test_flac_live_without_length():
    def frames(rate):
        f = io.BytesIO()
        sf.write(f, np.zeros((6 * 4096, 2)), rate, format="FLAC", subtype="PCM_24")
        data = bytearray(f.getvalue())
        data[21] &= 240
        data[22:26] = bytes(4)
        pos = 4
        while True:
            last = data[pos] & 128
            pos += 4 + int.from_bytes(data[pos + 1:pos + 4], "big")
            if last:
                return data[:pos], data[pos:]

    header, normal = frames(44100)
    _, changed = frames(48000)
    ok = run(header + normal)
    assert ok.returncode == 0 and len(ok.stdout) == 4096 * 6 * 8
    for invalid in (normal[:-2], normal + changed, changed):
        bad = run(header + invalid)
        assert bad.returncode != 0 and len(bad.stdout) <= len(ok.stdout)


def test_bad_mp3():
    data = encoded("mp3", 44100)
    with pytest.raises(radio.RadioError):
        checked(b"junk" + data, "mp3")
    for damaged in (data[:-100], data + encoded("mp3", 48000)):
        s = checked(damaged, "mp3")
        with pytest.raises(OSError):
            while s.read1(16384):
                pass
        assert s.failed and s.done.is_set()
        s.close()
    assert run(data, "mp3", 48000).returncode != 0


def test_stop_during_read():
    reading, closed = threading.Event(), threading.Event()

    def read(n):
        reading.set()
        closed.wait(5)
        return b""

    s = SimpleNamespace(format=tuner.Format("flac", 0, 44100), read1=read, close=closed.set)
    d = PipeDecoder(None, s, 44100)
    d.start()
    try:
        assert reading.wait(2)
    finally:
        d.stop()
    assert closed.is_set() and not d._feeding.is_alive() and d.poll() is not None
    assert not d.read(8)
    d.stop()


def test_child_exit(monkeypatch):
    def fail(self):
        return [sys.executable, "-IB", "-c", "import os; os._exit(21)"]

    monkeypatch.setattr(decoder.Builtin, "prefix", fail)
    s = checked(encoded("flac", 44100), "flac")
    d = PipeDecoder(None, s, 44100)
    d.start()
    try:
        assert not d.read(8) and d._proc.wait(timeout=4) == 21
    finally:
        d.stop()
    assert s.closed.is_set() and not d._feeding.is_alive()


def test_aac_still_pinned(monkeypatch):
    url = "https://station.invalid/"
    closed = threading.Event()
    stream = SimpleNamespace(format=tuner.Format("aac", 256, 44100), close=closed.set)
    monkeypatch.setattr(tuner, "checked", lambda *a, **kw: stream)
    for ref in (None, {"path": sys.executable, "sha256": "0" * 64}):
        closed.clear()
        with pytest.raises(radio.RadioError, match="AAC.*FFmpeg"):
            Filtered(url, threading.Event(), dsp.Profile(), ref, print)
        assert closed.is_set()


def test_frozen_dispatch(monkeypatch):
    from kefplayer import mini_worker
    from tools.windows import kefplayer_portable

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert decoder.Builtin().prefix() == [sys.executable, "--roomeq-decode"]
    monkeypatch.setattr(mini_worker, "main", lambda args: 7 if args == ["mp3", "44100"] else 8)
    assert kefplayer_portable.main(["--roomeq-decode", "mp3", "44100"]) == 7
