"""Local checks for HTTP input handling and the port probe."""

import http.client
import time

import pytest

from kefplayer import health
from kefplayer.mediaserver import RangeNotSatisfiable, parse_range
from tests.mock_renderer import MockRenderer


@pytest.mark.parametrize(
    "header,expected",
    [
        ("bytes=0-0", (0, 0)),
        (" bytes =  2 - 20 ", (2, 9)),
        ("bytes=4-", (4, 9)),
        ("bytes=-2", (8, 9)),
        ("bytes=5-4", None),
        ("bytes=0-1,3-4", None),
        ("bytes=1--2", None),
        ("bytes=-", None),
        ("bytes=0-４", None),
        ("rows=1-2", None),
        ("bytes=0-1".ljust(128), (0, 1)),
        ("bytes=0-1".ljust(129), None),
    ],
)
def test_range(header, expected):
    assert parse_range(header, 10) == expected


def test_length_checked_before_conversion():
    oversized = "bytes=" + "0" * 65536 + "-1"
    start = time.monotonic()
    for _ in range(1000):
        assert parse_range(oversized, 10) is None
    assert time.monotonic() - start < 1
    with pytest.raises(RangeNotSatisfiable):
        parse_range("bytes=-0", 10)


@pytest.mark.parametrize("address", ["127.0.0.1", "0.0.0.0"])
@pytest.mark.parametrize("busy", [False, True])
def test_probe_binds_once_without_listening(monkeypatch, address, busy):
    events = []

    class Probe:
        def bind(self, target):
            events.append(target)
            if busy:
                raise OSError("busy")

        def close(self):
            events.append("closed")

    monkeypatch.setattr(health.socket, "socket", lambda *a: Probe())
    result = health.check_media_server(None, address, 8765)
    assert result["status"] == ("warn" if busy else "ok")
    assert events == [(address, 8765), "closed"]


@pytest.mark.parametrize(
    "body", [b"", b"<unfinished", b"<!DOCTYPE test><test><Body><action/></Body></test>"]
)
def test_mock_rejects_invalid_requests(body):
    with MockRenderer() as renderer:
        conn = http.client.HTTPConnection("127.0.0.1", renderer.port, timeout=3)
        try:
            conn.request("POST", "/avt/control", body=body)
            assert conn.getresponse().status == 400
        finally:
            conn.close()
