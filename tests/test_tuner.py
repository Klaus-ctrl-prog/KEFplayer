"""Synthesized frames, fake stations and local HTTP only."""

import io
from http.client import HTTPMessage
import threading
import time
import urllib.request

import pytest

from kefplayer import radio, tuner
from kefplayer.gui import stations
from radio_helpers import FakeStation, adts_stream


def mp3(k=192, padding=0):
    index = {128: 9, 160: 10, 192: 11, 256: 13, 320: 14}[k]
    return bytes([255, 251, (index << 4) | (padding << 1), 0]) + bytes(
        k * 144000 // 44100 + padding - 4
    )


def inspect(body, mime="audio/mpeg", floor=0, **h):
    if "icy" in h:
        h["icy-br"] = h.pop("icy")

    class Reply(io.BytesIO):
        headers = {"Content-Type": mime, **h}

    src = Reply(body)
    return tuner.Checked(src, threading.Event(), floor)


@pytest.mark.parametrize("k", [192, 256, 320])
def test_padding_and_minimum(k):
    data = (mp3(k) + mp3(k, 1)) * 8
    live = inspect(data)
    assert live.format.kbps == k and live.format.rate == 44100
    assert live.take() is live
    with pytest.raises(OSError):
        live.take()
    received = bytearray()
    while len(received) < len(data):
        part = live.read1(8192)
        assert part
        received.extend(part)
    assert bytes(received) == data


@pytest.mark.parametrize(
    "body",
    [
        mp3(128) * 20,
        mp3(160) * 10,
        mp3() * 9,
        mp3() * 8 + mp3(128) + mp3() * 8,
        b"\xff\xfb\xb0\x00" + bytes(9660),
        adts_stream(40),
        bytes(5000),
    ],
)
def test_unconfirmed_or_low(body):
    with pytest.raises(radio.RadioError):
        inspect(body)


def test_mismatch_floor_and_midstream_change():
    data = mp3() * 10
    with pytest.raises(radio.RadioError):
        inspect(data, icy="320")
    with pytest.raises(radio.RadioError):
        inspect(data, floor=256)
    with pytest.raises(radio.RadioError):
        inspect(data, "audio/aac")
    live = inspect(data + mp3(128) * 2)
    assert live.read1(10000) == data
    with pytest.raises(OSError):
        live.read1(10000)
    assert live.done.is_set() and live.failed


def test_aac_and_flac():
    assert inspect(adts_stream(40, payload_len=920), "audio/aac").format.codec == "aac"
    low = inspect(adts_stream(40, payload_len=400), "audio/aacp")
    assert "reduzierte" in low.format.label
    with pytest.raises(radio.RadioError):
        inspect(adts_stream(40, payload_len=160), "audio/aac", icy="320")
    with pytest.raises(radio.RadioError):
        inspect(b"fLaC" + bytes(40), "audio/flac")
    info = b"fLaC\x80\x00\x00\x22\x10\x00\x10\x00" + bytes(6) + b"\x0b\xb8\x02" + bytes(21)
    assert inspect(info, "audio/flac").format.rate == 48000


def test_mp3_candidate_must_pass_frames_and_preference():
    data = mp3() * 12
    with FakeStation(body=data, content_type="audio/mpeg") as st:
        info, rep, v = radio.quality_gate(st.url)
        assert rep.mp3_frames_kbps == 192 and v.ok and info.ext == ".mp3"
        assert len(st.requests) == 1
        assert not radio.quality_gate(st.url, favorite={"min_bitrate_kbps": 256})[2].ok
        assert not radio.quality_gate(st.url, favorite={"expected_codec": "flac"})[2].ok
        src = radio.relay(info, {})
        try:
            assert src.read1(8192) == data[: 10 * len(mp3())]
        finally:
            src.close()


@pytest.mark.parametrize(
    ("ext", "text", "encoding"),
    [
        ("dpl", "DAUMPLAYLIST\n1*file*{url}\n1*title*Hören (MP3 128)", "utf-16"),
        ("m3u", "#EXTM3U\n#EXTINF:-1,Hören\n{url}", "cp1252"),
        ("pls", "[playlist]\nTitle1=Hören\nFile1={url}\nNumberOfEntries=1", "utf-8-sig"),
    ],
)
def test_local_only_import_save_and_readback(ext, text, encoding, tmp_path, monkeypatch):
    with FakeStation(body=mp3() * 12, content_type="audio/mpeg") as st:
        path = tmp_path / ("test." + ext)
        path.write_text(text.format(url=st.url), encoding=encoding)
        before = path.read_bytes()
        items, skipped = stations.import_list(path, threading.Event(), lambda *_: None)
        assert not items and skipped and not st.requests
        monkeypatch.setattr(radio, "public_station", lambda _: None)
        items, skipped = stations.import_list(path, threading.Event(), lambda *_: None)
        assert len(items) == 1 and not skipped and items[0].name == "Hören"
        assert "192" in items[0].label and "GEHEIM" not in repr(items)
        stations.save(tmp_path, items)
        with pytest.raises(ValueError):
            stations.save(tmp_path, ())
        assert stations.load(tmp_path) == items and path.read_bytes() == before
        assert len(st.requests) == 1


def test_duplicate_fields_hls_credentials_and_private_redirect(tmp_path):
    p = tmp_path / "x.pls"
    p.write_text("File1=x\nFile1=y")
    with pytest.raises(ValueError):
        stations.parse(p)
    p = tmp_path / "x.m3u8"
    p.write_text("#EXTM3U\n#EXT-X-TARGETDURATION:10\nx.ts")
    with pytest.raises(ValueError):
        stations.parse(p)
    p.write_text("file:///x\nhttps://test@example.org/track\nhttp://[bad\n")
    items, skipped = stations.import_list(p, threading.Event(), lambda *_: None)
    assert not items and len(skipped) == 3 and "example" not in repr(skipped)
    with FakeStation() as st:
        handler = radio._PublicRedirect()
        with pytest.raises(radio.RadioError):
            handler.redirect_request(
                urllib.request.Request(st.url), io.BytesIO(), 302, "", HTTPMessage(), st.url
            )
        assert not st.requests


def live_receiver(mock, monkeypatch, probes=None):
    """Read an actual relay prefix before returning PLAYING to the controller."""
    monkeypatch.setattr(radio, "public_station", lambda _: None)

    def receive(gen, url):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        if probes is not None:
            with opener.open(urllib.request.Request(url, method="HEAD"), timeout=4) as head:
                probes.append(head.status)
            with opener.open(url, timeout=4) as probe:
                probes.append(probe.read(4))
        with opener.open(url, timeout=4) as src:
            content = src.read(len(mp3()) * 10)
            with mock._lock:
                if mock._gen != gen:
                    return
                mock.fetched.append({"data": content, "content_type": src.headers["Content-Type"]})
                mock._state = "PLAYING"
                mock._t_ref = time.perf_counter()
            while not mock._closed and gen == mock._gen:
                time.sleep(0.01)

    monkeypatch.setattr(mock, "_run", receive)


def test_receiver_rechecks_and_limits(monkeypatch):
    monkeypatch.setattr(radio, "public_station", lambda _: None)
    with FakeStation(body=mp3() * 12, content_type="audio/mpeg") as st:
        session = tuner.ReceiverSession(st.url, threading.Event())
        first = session.take()
        second = session.take()
        assert first is session.first and first is not second
        assert first.read1(4) == second.read1(4) == mp3()[:4]
        with pytest.raises(OSError, match="Abrufgrenze"):
            session.take()
        assert len(st.requests) == 2 and not session.done()
        first.close()
        second.close()
        assert session.done()
        for _ in range(4):
            stream = session.take()
            assert not session.done() and stream.read1(4) == mp3()[:4]
            stream.close()
        with pytest.raises(OSError, match="Abrufgrenze"):
            session.take()
        session.close()
        assert session.done() and not session.failed and len(st.requests) == 6


@pytest.mark.parametrize("change", ["codec", "rate", "bitrate", "private"])
def test_receiver_rejects_changed_stream(change, monkeypatch):
    monkeypatch.setattr(radio, "public_station", lambda _: None)
    with FakeStation(body=mp3() * 12, content_type="audio/mpeg") as st:
        session = tuner.ReceiverSession(st.url, threading.Event())
        a = session.take()
        if change == "codec":
            st.content_type, st.body = "audio/aac", adts_stream(40, payload_len=920)
        elif change == "rate":
            st.body = (bytes([255, 251, 180, 0]) + bytes(572)) * 10
            assert inspect(st.body).format.rate == 48000
        elif change == "private":
            monkeypatch.undo()
        else:
            st.body = mp3(128) * 12
        with pytest.raises((OSError, radio.RadioError)):
            session.take()
        assert session.done() and session.failed and a.read1(4) == b""
        assert all(s.response.closed for s in session.streams)
        with pytest.raises(OSError):
            session.take()
        assert len(st.requests) == (1 if change == "private" else 2)


def test_receiver_stop_in_flight(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    incoming, release, cancel = threading.Event(), threading.Event(), threading.Event()
    opened = []

    def slow(url, token, *, public):
        assert public
        stream = inspect(mp3() * 12)
        opened.append(stream)
        if len(opened) > 1:
            incoming.set()
            assert release.wait(3)
        return stream

    monkeypatch.setattr(tuner, "checked", slow)
    session = tuner.ReceiverSession("station", cancel)
    session.take()
    with ThreadPoolExecutor(1) as pool:
        task = pool.submit(session.take)
        try:
            assert incoming.wait(2)
            with pytest.raises(OSError, match="Abrufgrenze"):
                session.take()
            cancel.set()
            with pytest.raises(OSError):
                session.take()
            session.close()
        finally:
            release.set()
        with pytest.raises(OSError):
            task.result(timeout=2)
    assert len(opened) == 2 and all(s.response.closed for s in opened)
    assert session.done() and not session.failed
