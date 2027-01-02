"""No audio devices, network, executable from disk, or real radio."""
import io
import json
import sys
import threading
import time
from types import SimpleNamespace

import numpy as np
import pytest
from scipy import signal

from kefplayer import decoder, dsp, radio_pipeline, tuner
from kefplayer.gui import filtered, radio_control, stations
from kefplayer.gui.choices import station_id
from kefplayer.gui.controller import Controller
from test_bass_rates import make_profile, bass
from test_gui_controller import env as receiver_setup  # noqa: F401


URL = "https://station.invalid/private"
RATE = 44100


class Stream:
    def __init__(self, rate=RATE):
        self.format = tuner.Format("flac", 0, rate)
        self.closed = False
        self.taken = False
        self.data = io.BytesIO(b"checked-by-tuner")

    def take(self):
        assert not self.taken
        self.taken = True
        return self

    def read1(self, n):
        return self.data.read(n)

    def close(self):
        self.closed = True


def info():
    return decoder.FfmpegInfo(sys.executable, "fake", decoder.sha256_file(sys.executable))


def stereo(fir, tmp):
    sides = {
        "L": {"gain_db": -2.5, "delay_ms": 1., "filters": [dsp.Filter("PK", 970, -2, 1).to_dict()]},
        "R": {"gain_db": .5, "delay_ms": 2.6, "filters": [dsp.Filter("PK", 3150, 1, .9).to_dict()]},
    }
    if fir:
        return make_profile(tmp, bass(), channels=sides)
    return dsp.Profile.from_dict({"name": "Beide", "channels": sides,
                                  "filters": [dsp.Filter("PK", 76.32, -6, 7).to_dict()]})


def fake(monkeypatch, blocks, rates):
    streams, decoders = [], []

    def checked(url, cancel, *, public):
        assert public and url == URL
        streams.append(Stream(rates[len(streams)]))
        return streams[-1]

    class Memory:
        def __init__(self, ff, stream, rate):
            assert rate == RATE and stream.taken
            self.stream = stream
            self.pcm = io.BytesIO(blocks[len(decoders)].astype("<f4").tobytes())
            decoders.append(self)

        def start(self):
            pass

        def read(self, n):
            return self.pcm.read(n)

        def stop(self, *args):
            self.stream.close()

    monkeypatch.setattr(tuner, "checked", checked)
    monkeypatch.setattr(filtered, "PipeDecoder", Memory)
    return streams, decoders


def input_signal():
    x = np.zeros((radio_pipeline.BLOCK_FRAMES * 6, 2))
    x[0] = [.25, -.125]
    x[299] = [-.08, .06]
    return x.astype("<f4").astype(float)


def unpack(data):
    a = np.frombuffer(data, np.uint8).reshape(-1, 3).astype(np.int32)
    pcm = ((a[:, 2] << 24) | (a[:, 1] << 16) | (a[:, 0] << 8)) >> 8
    return pcm.reshape(-1, 2) / 8388608.


def wait(fn):
    end = time.monotonic() + 4.
    while not fn():
        assert time.monotonic() < end
        time.sleep(.01)


@pytest.mark.parametrize("fir", [False, True])
def test_filtered_gui_receiver(monkeypatch, tmp_path, fir):
    x = input_signal()
    p = stereo(fir, tmp_path)
    file_out, stats = dsp.apply_source(x, RATE, p, ceiling=.95)
    assert not stats["guard_gain_db"]
    # Independent order and gain check per channel.
    for c, gain, delay in ((0, -2.5, 1.), (1, .5, 2.6)):
        lag = round(delay * RATE / 1000.)
        expected = x[:, c]
        for fl in p.filters + p.channels[c].filters:
            expected = signal.sosfilt(fl.sos(RATE), expected)
        if fir:
            expected = signal.fftconvolve(expected, p.fir.taps(c, RATE))
        expected *= 10 ** ((stats["preamp_db"] + gain) / 20.)
        np.testing.assert_allclose(file_out[lag:len(x), c], expected[:len(x)-lag], atol=1e-12)
    streams, decoders = fake(monkeypatch, [x], [RATE])
    c = Controller(auto_folder=tmp_path / "discovery")
    c.settings.host_ip = "127.0.0.1"
    c.renderer = object()
    c.profile = p
    s = stations.Station("Test", URL)
    c.radio.items = (s,)
    assert not c.choices.values.get("decoder")
    monkeypatch.setattr(decoder, "check_ffmpeg", lambda *a, **k: pytest.fail("FFmpeg"))
    monkeypatch.setattr(radio_control, "MediaServer", lambda **kw: SimpleNamespace(
        start=lambda: None, stop=lambda: None))

    observed = []

    class Receiver:
        def __init__(self, renderer, server, profile, **kw):
            assert profile.is_neutral()
            self.emit = kw["on_event"]

        def play_stream(self, opener, mime, ext, *a, **kw):
            assert mime == "audio/wav" and ext == ".wav"
            assert "Filter aktiv" in kw["processing"] and p.name in kw["processing"]
            self.emit({"event": "processing", "text": kw["processing"]})
            source = opener()
            assert source.read1()[:4] == b"RIFF"
            data = b""
            while len(data) < len(x)*6:
                data += source.read1(len(x)*6 - len(data))
            observed.append(unpack(data))
            return {"end_reason": "ended"}

    monkeypatch.setattr(radio_control, "Player", Receiver)
    assert c.radio.select(0)
    wait(lambda: not c.radio.busy)
    assert len(observed) == len(streams) == len(decoders) == 1, c.radio.status
    assert streams[0].closed
    np.testing.assert_allclose(observed[0], file_out[:len(x)], atol=3e-7)
    saved = (tmp_path / "wiedergabe.json").read_text()
    assert URL not in saved and json.loads(saved)["last_station"] == station_id(s)


def test_reconnect_then_wrong_rate(monkeypatch, tmp_path):
    x = input_signal()
    x[-1] = .3
    streams, decoders = fake(monkeypatch, [x, x * 0], [RATE, RATE, 48000])
    events = []
    s = filtered.Filtered(URL, threading.Event(), stereo(True, tmp_path), info(), events.append)
    s.sup.poll_s = .01
    s.sup.budget.backoff = (.08,)
    try:
        s.prepare()
        wait(lambda: s.failed)
        assert len(decoders) == 2 and len(streams) == 3
        assert any("Neu verbunden" in t for t in events)
        assert s.pipe.stats().frames_in == 2 * len(x)
        src = s.take()
        src.read1()
        out = unpack(src.read1(12 * len(x)))
        assert np.any(out[:len(x)]) and not np.any(out[len(x):])
        assert s.sup.stats().last_category == "stream_format_unsupported"
    finally:
        s.close()
    assert all(t.closed for t in streams)


def test_pipes_only():
    stream = Stream()
    stream.format = tuner.Format("aac", 256, RATE)
    d = filtered.PipeDecoder(info(), stream, RATE)
    assert URL not in " ".join(d._args)
    assert d._args[d._args.index("-protocol_whitelist")+1] == "pipe"
    assert d._args[d._args.index("-i")+1] == "pipe:0"
    assert d._args[-1] == "pipe:1"


def test_stop_before_decode_and_missing_rate(monkeypatch, tmp_path):
    streams, decoders = fake(monkeypatch, [], [32000, RATE])
    stop = threading.Event()
    p = stereo(True, tmp_path)
    with pytest.raises(ValueError, match="fehlt"):
        filtered.Filtered(URL, stop, p, info(), print)
    s = filtered.Filtered(URL, stop, p, info(), print)
    stop.set()
    try:
        s.prepare()
        with pytest.raises(OSError):
            s.take()
    finally:
        s.close()
    assert not decoders and all(t.closed for t in streams)


def test_shared_guard():
    g = radio_pipeline.StreamGuard(2)
    x = np.array([[1.6, -.8], [-1.8, .9]] * 200)
    y = g.apply(x)
    assert 0 < g.gain < 1 and np.max(abs(y)) < 1
    np.testing.assert_allclose(y[:, 0], -2*y[:, 1])


def test_saved_profile_not_silently_lost(tmp_path):
    f = tmp_path / "discovery"
    path = tmp_path / "p.json"
    path.write_text(json.dumps(stereo(False, tmp_path).to_dict()))
    c = Controller(auto_folder=f)
    assert c.load_profile(str(path))
    assert not Controller(auto_folder=f).profile.is_neutral()
    path.write_text("{}")
    c = Controller(auto_folder=f)
    assert c.profile_missing and not c.start()
    c.renderer = object()
    c.radio.items = (stations.Station("Test", URL),)
    assert not c.radio.select(0)
    c.set_neutral()
    assert not Controller(auto_folder=f).profile_missing


def test_simulated_dlna_switch(tmp_path, monkeypatch, request):
    from test_gui_controller import connect, wait_for, ctl
    from test_tuner import live_receiver

    mock, c, col = request.getfixturevalue('receiver_setup')()
    connect(c, col, mock)
    live_receiver(mock, monkeypatch)
    c.profile = stereo(True, tmp_path)
    c.remember(decoder={"path": sys.executable, "sha256": info().sha256})
    monkeypatch.setattr(decoder, "check_ffmpeg", lambda *a, **k: info())
    x = input_signal()
    streams, _ = fake(monkeypatch, [x, -x], [RATE, RATE])
    r = c.radio
    r.items = (stations.Station("Eins", URL), stations.Station("Zwei", URL))
    assert r.select(0)
    assert wait_for(lambda: r.checked, 5), r.status
    assert r.select(1)
    assert wait_for(lambda: r.checked and r.current == 1, 5), r.status
    c.stop()
    assert wait_for(lambda: c.state == ctl.STATE_IDLE, 5)
    assert [a for a, _ in mock.actions if a in ("Play", "Stop", "SetVolume")] == [
        "Play", "Stop", "Play", "Stop",
    ]
    assert len(mock.fetched) == 2 and all(st.closed for st in streams)
    for i, row in enumerate(mock.fetched):
        data = row["data"]
        assert data[:4] == b"RIFF" and data[8:12] == b"WAVE"
        assert int.from_bytes(data[24:28], "little") == RATE
        raw = data[data.index(b"data") + 8:]
        n = len(raw) // 6
        file_out, _ = dsp.apply_source((-1)**i * x, RATE, c.profile, ceiling=.95)
        assert n > 300
        np.testing.assert_allclose(unpack(raw[:6*n]), file_out[:n], atol=3e-7)


def test_pipe_process_closes():
    # The fake decoder just returns the checked bytes. No sockets or sound device.
    from dataclasses import replace

    fake_ff = replace(info(), argv_prefix=(
        sys.executable, "-I", "-B", "-c",
        "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())",
    ))
    stream = Stream()
    stream.format = tuner.Format("aac", 256, RATE)
    d = filtered.PipeDecoder(fake_ff, stream, RATE)
    d.start()
    try:
        assert d.read(4096) == b"checked-by-tuner"
        assert not d.read(4096)
    finally:
        d.stop()
    assert stream.closed and not d._feeding.is_alive() and d.poll() is not None


def test_probe_get_limit_and_stop(monkeypatch, tmp_path):
    fake(monkeypatch, [], [RATE])
    s = filtered.Filtered(URL, threading.Event(), stereo(False, tmp_path), info(), print)
    try:
        old = s.take()
        for _ in range(5):
            current = s.take()
            assert not old.read1()
            old.close()
            assert current.read1().startswith(b"RIFF")
            old = current
        with pytest.raises(OSError):
            s.take()
        s.cancel.set()
        assert not old.read1()
    finally:
        s.close()
