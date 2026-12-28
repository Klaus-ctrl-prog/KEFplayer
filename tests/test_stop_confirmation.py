"""Single-process renderer double, no network requests or playback."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from kefplayer.gui import viewmodel
from kefplayer.gui.controller import Msg
from kefplayer.player import Player, Prepared


def setup_player(tmp_path):
    target = Mock()
    target.info.friendly_name = "Test"
    target.sink_protocol_infos.return_value = []
    target.position_s.return_value = 0
    target.transport_state.side_effect = ["PLAYING", "STOPPED"] * 3
    server = Mock()
    server.register.return_value = server.register_stream.return_value = (
        "http://invalid.invalid/a",
        "id",
    )
    server.requests_for.return_value = []
    events = []
    player = Player(target, server, poll_s=0, retry_attempts=1, on_event=events.append)
    path = tmp_path / "model.wav"
    path.write_bytes(b"test")
    player._prepare = Mock(return_value=Prepared(path, "audio/wav", True, None, None))
    return player, target, server, events, path


@pytest.mark.parametrize("when", ["track_start", "set_uri"])
@pytest.mark.parametrize("action,reason", [("stop", "stopped"), ("skip", "skipped")])
def test_cancel_before_play(tmp_path, when, action, reason):
    p, r, server, events, path = setup_player(tmp_path)

    def cancel(*args):
        getattr(p, action)()

    if when == "set_uri":
        r.set_uri.side_effect = cancel
    else:
        p.on_event = lambda event: cancel() if event["event"] == when else events.append(event)
    rows = p.play_queue([path])
    assert [row["end_reason"] for row in rows] == [reason]
    assert not r.play.called
    assert r.set_uri.call_count == int(when == "set_uri")
    server.unregister.assert_called_once_with("id")
    assert not p.track_active.is_set()
    assert not p._skip.is_set()
    assert events[-1]["reasons"] == [reason]


@pytest.mark.parametrize("mode", ["stop", "skip", "gone", "stream", "stream_error", "poll"])
def test_unconfirmed_halts_queue(tmp_path, mode):
    p, r, server, events, path = setup_player(tmp_path)
    r.stop.side_effect = TimeoutError("timeout")
    if mode in {"gone", "stream_error"}:
        r.play.side_effect = ConnectionRefusedError("offline")
    elif mode == "poll":
        r.transport_state.side_effect = ConnectionError("offline")
    else:
        r.play.side_effect = p.skip if mode == "skip" else p.stop
    if mode.startswith("stream"):
        rows = [p.play_stream(Mock(), "audio/mpeg", ".mp3", "Test", "Test")]
        server.unregister_stream.assert_called_once_with("id")
    else:
        rows = p.play_queue([path, path])
        server.unregister.assert_called_once_with("id")
        assert events[-1]["reasons"] == ["stop_unconfirmed"]
    assert len(rows) == 1 and rows[0]["end_reason"] == "stop_unconfirmed"
    assert rows[0]["stop_error"] == "timeout"
    assert r.play.call_count == r.stop.call_count == 1
    assert not p.track_active.is_set()
    (failed,) = [e for e in events if e["event"] == "stop_failed"]
    line = viewmodel.log_line(Msg("player_event", {"event": failed}))
    assert line is not None
    assert "Stopp nicht bestätigt" in line and "stop at the device" in line.lower()
    assert "nicht bestätigt" in viewmodel.end_text("stop_unconfirmed")


def test_stop_during_pause_check_does_not_resume(tmp_path):
    p, r, server, events, path = setup_player(tmp_path)

    def stopped():
        p.stop()
        return "PAUSED_PLAYBACK"

    r.transport_state.side_effect = stopped
    r.play.side_effect = p.toggle_pause
    (row,) = p.play_queue([path])
    assert row["end_reason"] == "stopped"
    r.play.assert_called_once()


@pytest.mark.parametrize("switch", [False, True])
def test_radio_warning(monkeypatch, switch):
    from kefplayer.gui.controller import Controller
    from kefplayer.gui import radio_control
    from kefplayer.gui.stations import Station

    c = Controller()
    target = Mock()
    c.renderer = target
    c.settings.host_ip = "127.0.0.1"
    c.radio.items = (Station("A", "invalid"), Station("B", "invalid"))
    c.radio._prepare(0)
    server = Mock()
    server.register_stream.return_value = ("http://invalid.invalid/a", "stream")
    server.requests_for.return_value = []
    monkeypatch.setattr(radio_control, "MediaServer", Mock(return_value=server))
    stream = SimpleNamespace(mime="audio/mpeg", ext=".mp3", format=SimpleNamespace(label="MP3"))
    receiver = Mock(return_value=Mock(first=stream))
    monkeypatch.setattr(radio_control.tuner, "ReceiverSession", receiver)

    def cancel():
        c.radio.cancel.set()
        if switch:
            c.radio.request = 1
        assert c._player is not None
        c._player.stop()

    target.play.side_effect = cancel
    target.stop.side_effect = TimeoutError("offline")
    c.radio._run(target)
    target.play.assert_called_once()
    assert receiver.call_count == 1
    assert "bitte am Gerät stoppen" in c.radio.status
    assert "stop at the device" in c.radio.status


def test_clip_unconfirmed_has_priority(monkeypatch):
    from kefplayer.gui import controller as gui

    c = gui.Controller()
    c.settings.host_ip = "127.0.0.1"
    monkeypatch.setattr(gui, "MediaServer", Mock())

    def queue(*args):
        c._stop_requested = True
        return [dict(end_reason="stop_unconfirmed")]

    monkeypatch.setattr(gui.Player, "play_queue", queue)
    clip = Mock(data=b"test", sha256=gui.hearing.digest(b"test"))
    session = Mock(invalid=False)
    c._clip_worker(session, "A", clip, Mock())
    assert session.invalid
    assert any("bitte am Gerät stoppen" in m.data.get("text", "") for m in c.drain())
    session.finished.assert_not_called()


@pytest.mark.parametrize("where", ["set_uri", "play"])
def test_skip_during_retry_does_not_restart(tmp_path, where):
    p, r, server, events, path = setup_player(tmp_path)
    p.retry_attempts = 2
    p.retry_backoff_s = 0
    getattr(r, where).side_effect = [TimeoutError("timeout"), None]
    p.on_event = lambda rec: p.skip() if rec["event"] == "renderer_retry" else events.append(rec)
    (row,) = p.play_queue([path])
    assert getattr(r, where).call_count == 1
    if where == "set_uri":
        assert not r.play.called
    assert not p._skip.is_set()
    r.stop.assert_called_once()


def test_successful_skip_starts_only_next(tmp_path):
    p, r, server, events, path = setup_player(tmp_path)
    r.set_uri.side_effect = lambda *args: p.skip() if r.set_uri.call_count == 1 else None
    first, second = p.play_queue([path, path])
    assert first["end_reason"] == "skipped" and second["end_reason"] == "ended"
    r.play.assert_called_once()


@pytest.mark.parametrize("mode", ["stream", "file"])
def test_stop_during_set_uri_failure_does_not_play(tmp_path, mode):
    p, r, server, events, path = setup_player(tmp_path)
    r.set_uri.side_effect = lambda *args: p.stop()
    r.stop.side_effect = ConnectionRefusedError("disconnected")
    if mode == "stream":
        row = p.play_stream(Mock(), "audio/mpeg", ".mp3", "Test", "Test")
    else:
        (row,) = p.play_queue([path, path])
    assert row["end_reason"] == "stop_unconfirmed"
    assert not r.play.called and r.set_uri.call_count == 1


def test_console_shows_stop_failure(capsys):
    from kefplayer.cli import _print_event

    _print_event({"event": "stop_failed", "error": "offline"})
    log = capsys.readouterr()
    assert "bitte am Gerät stoppen" in log.err and "stop at the device" in log.err
