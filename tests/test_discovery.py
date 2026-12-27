"""No multicast, device control or media server in these tests."""

import threading
from unittest.mock import Mock

import pytest

from kefplayer import upnp
from kefplayer.gui import controller as ctl, discovery
from kefplayer.player import Player, Prepared


def device(where, uid="unit", model="Model"):
    return upnp.Renderer(
        upnp.DeviceInfo(
            location=where,
            friendly_name="Private name",
            udn=uid,
            manufacturer="Maker",
            model_name=model,
        )
    )


def setup(monkeypatch, folder, devices):
    def lookup(loc, timeout):
        assert timeout == 2.0
        return devices[loc]

    monkeypatch.setattr(upnp.Renderer, "from_location", staticmethod(lookup))
    search = Mock(return_value=[{"location": k} for k in devices])
    c = ctl.Controller(
        ctl.Settings(host_ip="127.0.0.1", log_path=None), ssdp_search=search, auto_folder=folder
    )
    monkeypatch.setattr(upnp.Renderer, "play", lambda *_: pytest.fail("play"))
    monkeypatch.setattr(upnp.Renderer, "set_uri", lambda *_: pytest.fail("set_uri"))
    return c, search


def invoke(c, search, previous=None):
    return discovery.run(
        c.auto_folder,
        search,
        None,
        c._auto_stop,
        c._emit,
        c._accept_devices,
        previous,
        wait=lambda _: False,
    )


def test_search_remembers_but_never_connects(tmp_path, monkeypatch):
    devices = {"a": device("a", "another"), "b": device("b")}
    c, search = setup(monkeypatch, tmp_path, devices)
    c._search_worker()
    assert c.renderer is None
    c._connect_worker("b")
    assert c.renderer is c.devices["b"]
    assert c.devices["b"].info.udn == "unit"
    c2, search = setup(monkeypatch, tmp_path, devices)
    search.return_value.append({"location": "b"})
    assert c2.search()
    for t in c2._threads:
        t.join(2)
    assert c2.renderer is None
    rows = [m.data["devices"] for m in c2.drain() if m.kind == "devices"][-1]
    assert [r["location"] for r in rows if r["suggested"]] == ["b"]
    assert len(rows) == 2 and search.call_count == 1
    assert all(b"Private name" not in p.read_bytes() for p in tmp_path.iterdir())


@pytest.mark.parametrize(
    "devices",
    [
        {"b": device("b", "other")},
        {"b": device("b", model="changed")},
        {"b": device("b"), "c": device("c")},
        {"b": device("b"), "c": device("c", model="other")},
        {"b": device("b"), "c": None},
    ],
)
def test_changed_or_ambiguous_stops(tmp_path, monkeypatch, devices):
    c, search = setup(monkeypatch, tmp_path, devices)
    assert invoke(c, search, device("a")) == "abbruch"
    assert search.call_count == 2 and c.renderer is None


def test_incomplete_state(tmp_path, monkeypatch):
    p = tmp_path / "last.sha256"
    p.write_bytes(b"abc")
    c, search = setup(monkeypatch, tmp_path, {"a": device("a")})
    assert invoke(c, search) == "ok"
    assert not any(
        r["suggested"] for m in c.drain() if m.kind == "devices" for r in m.data["devices"]
    )
    assert c.renderer is None and p.read_bytes() == b"abc"


def test_no_device_and_unknown_id(tmp_path, monkeypatch):
    c, search = setup(monkeypatch, tmp_path, {})
    invoke(c, search, device("old", ""))
    assert search.call_count == 0
    assert invoke(c, search) == "ende"
    assert search.call_count == 3


def test_cancel_during_lookup(tmp_path, monkeypatch):
    c, search = setup(monkeypatch, tmp_path, {"b": device("b")})

    def lookup(*args, **kwargs):
        c.stop()
        return device("b")

    monkeypatch.setattr(upnp.Renderer, "from_location", staticmethod(lookup))
    assert invoke(c, search, device("a")) == "stopp"
    assert c.renderer is None and search.call_count == 1


def test_singleton_and_new_attempt(tmp_path, monkeypatch):
    c, search = setup(monkeypatch, tmp_path, {"b": device("b")})
    started = threading.Event()
    gate = threading.Event()

    def block(**kw):
        started.set()
        assert gate.wait(5)
        return [{"location": "b"}]

    search.side_effect = block
    assert c.search() and started.wait(3)
    try:
        with pytest.raises(RuntimeError):
            invoke(c, Mock(), device("a"))
    finally:
        c.stop()
        gate.set()
        assert c.shutdown()
    search.side_effect = None
    assert c.search()
    for t in c._threads:
        t.join(3)
    assert "b" in c.devices and c.renderer is None


@pytest.mark.parametrize("stop", [False, True])
def test_disconnect_stops_queue_and_never_replays(tmp_path, monkeypatch, stop):
    c, search = setup(monkeypatch, tmp_path, {"new": device("new")})
    c.renderer = device("old")
    server = Mock()
    monkeypatch.setattr(ctl, "MediaServer", lambda **kwargs: server)
    monkeypatch.setattr(Player, "_load_sink", lambda self: None)
    monkeypatch.setattr(
        Player, "_prepare", lambda self, i, t: Prepared(t.path, "", None, None, None)
    )
    calls = []

    def disconnect(self, i, *args):
        calls.append(i)
        assert self.retry_attempts == 3
        if stop:
            c.stop()
        return {"end_reason": "error", "error_category": "renderer_timeout"}

    monkeypatch.setattr(Player, "_play_one", disconnect)
    c._play_worker([tmp_path / "a.wav", tmp_path / "b.wav"], c.profile, c.renderer)
    assert calls == [0]
    server.stop.assert_called_once()
    if stop:
        assert c.renderer is None and not search.called
    else:
        assert c.renderer.info.location == "new" and search.call_count == 1
    assert not (tmp_path / "last.sha256").exists()


def test_last_missing_id_clears_previous_suggestion(tmp_path):
    assert discovery.remember(tmp_path, device("a").info)
    assert discovery.load(tmp_path)
    assert not discovery.remember(tmp_path, device("b", "").info)
    assert discovery.load(tmp_path) is None


@pytest.mark.parametrize("command", ["set_uri", "play"])
@pytest.mark.parametrize("timeouts", [1, 3])
def test_original_command_retries_before_discovery(tmp_path, monkeypatch, command, timeouts):
    c, search = setup(monkeypatch, tmp_path, {"new": device("new")})
    c.settings.player_extra = {"retry_backoff_s": 0}
    old = device("old")
    c.renderer = old
    server = Mock()
    server.register.return_value = ("http://127.0.0.1/test.wav", "token")
    server.requests_for.return_value = []
    monkeypatch.setattr(ctl, "MediaServer", lambda **kwargs: server)
    monkeypatch.setattr(Player, "_load_sink", lambda self: None)
    monkeypatch.setattr(
        Player, "_prepare", lambda self, i, t: Prepared(t.path, "audio/wav", None, None, None)
    )
    monkeypatch.setattr(Player, "_wait", lambda *a: {"end_reason": "ended"})
    actions = {"set_uri": Mock(), "play": Mock(), "stop": Mock()}
    for name, func in actions.items():
        monkeypatch.setattr(old, name, func)
    actions[command].side_effect = [TimeoutError("lost")] * timeouts + [None, None]
    files = [tmp_path / "a.wav", tmp_path / "b.wav"]
    for path in files:
        path.touch()
    c._play_worker(files, c.profile, old)
    retries = [
        m.data["event"]
        for m in c.drain()
        if m.kind == "player_event" and m.data["event"]["event"] == "renderer_retry"
    ]
    assert [e["attempt"] for e in retries] == ([1] if timeouts == 1 else [1, 2])
    assert all(e["action"] == command and e["of"] == 3 for e in retries)
    if timeouts == 1:
        assert not search.called and c.renderer is old
        assert [r["end_reason"] for r in c.results] == ["ended", "ended"]
        assert server.register.call_count == 2
        assert actions["play"].call_count == (3 if command == "play" else 2)
        actions["stop"].assert_not_called()
    else:
        assert actions[command].call_count == 3
        assert server.register.call_count == 1
        assert [r["end_reason"] for r in c.results] == ["error"]
        assert actions["play"].call_count == (0 if command == "set_uri" else 3)
        assert search.call_count == 1 and c.renderer.info.location == "new"
        actions["stop"].assert_called_once()
    server.stop.assert_called_once()
