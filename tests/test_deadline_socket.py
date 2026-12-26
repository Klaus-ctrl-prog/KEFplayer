"""Ownership and ordering for the HTTP response deadline."""

import socket
import threading

from kefplayer.upnp import _Watchdog


def test_cancel_disarms_callback_and_leaves_owner_open():
    with socket.socket() as owner:
        deadline = _Watchdog(60)
        deadline.attach(owner)
        deadline.cancel()
        deadline._fire()  # callback was queued just before cancellation
        assert not deadline.fired
        assert deadline._sock is None
        assert owner.fileno() >= 0
        assert owner.gettimeout() is None


def test_deadline_never_uses_closed_reader_handle(monkeypatch):
    with socket.socket() as owner:
        deadline = _Watchdog(60)
        deadline.attach(owner)
        seen = []
        monkeypatch.setattr(deadline, "_kill", lambda s: seen.append((s, s.fileno())))
        owner.close()
        deadline._fire()
        deadline.cancel()
        assert len(seen) == 1
        duplicate, fd = seen[0]
        assert duplicate is not owner and fd >= 0
        assert duplicate.fileno() == -1


def test_timeout_before_connect_keeps_deadline():
    reader, peer = socket.socketpair()
    with reader, peer:
        wd = _Watchdog(60)
        wd._fire()
        assert not wd.fired
        try:
            wd.attach(reader)
            assert wd.fired
            peer.settimeout(1)
            assert peer.recv(1) == b""
            assert reader.gettimeout() is None
        finally:
            wd.cancel()


def test_cancel_waits_for_callback_before_releasing_its_handle(monkeypatch):
    entered = threading.Event()
    finish = threading.Event()
    used = []

    def interrupt(s):
        entered.set()
        finish.wait(2)
        used.append((s, s.fileno()))

    wd = _Watchdog(0)
    monkeypatch.setattr(wd, "_kill", interrupt)
    with socket.socket() as owner:
        wd.attach(owner)
        wd.start()
        assert entered.wait(2)
        owner.close()
        stop = threading.Thread(target=wd.cancel)
        stop.start()
        finish.set()
        stop.join(3)
        wd._timer.join(3)
        assert not stop.is_alive() and not wd._timer.is_alive()
        assert used and used[0][1] >= 0 and used[0][0].fileno() == -1
        wd.cancel()
