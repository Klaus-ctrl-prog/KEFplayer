"""Synthetic protocol replies only. No hardware or network access."""
from unittest.mock import Mock

import pytest

from kefplayer import cli, upnp
from kefplayer.gui import viewmodel
from kefplayer.player import Player, Track


@pytest.mark.parametrize("formats,mime,match", [
    ([" Audio/X-FLAC ;rate=44100 "], "audio/x-flac", True),
    (["audio/wav"], "audio/flac", False),
    (["audio/*"], "audio/flac", None),
    (["*"], "audio/flac", None),
    (["*/*", "audio/flac"], "audio/flac", True),
    ([], "audio/flac", None),
])
def test_header_wins_and_wildcard_is_unknown(formats, mime, match):
    assert upnp.pick_mime(".mp3", formats, "FLAC") == (mime, match)


def test_advice_precedes_play_and_does_not_convert(tmp_path, capsys, monkeypatch):
    original = tmp_path / "track.flac"
    original.write_bytes(b"synthetic test input")
    renderer, server = Mock(), Mock()
    renderer.sink_protocol_infos.return_value = [
        "rtsp-rtp-udp:*:audio/flac:*", "http-get:*:audio/wav:*", "malformed",
    ]
    server.register.return_value = ("http://127.0.0.1/example", "token")
    server.requests_for.return_value = []
    events = []

    def on_event(event):
        if event["event"] == "track_start":
            renderer.set_uri.assert_not_called()
            renderer.play.assert_not_called()
            events.append(event)
            cli._print_event(event)

    player = Player(renderer, server, on_event=on_event)
    player._load_sink()
    assert player.sink_mimes == ["audio/wav"]
    track = Track(original, "Example")
    monkeypatch.setattr("kefplayer.audio.probe", Mock(side_effect=ValueError("unknown")))
    prep = player._prepare(0, track)
    assert prep.path == original and prep.report is None and prep.in_sink is False
    monkeypatch.setattr(player, "_wait", lambda *args: {"end_reason": "ended"})
    player._play_one(0, track, prep, None)
    renderer.play.assert_called_once()
    assert original.read_bytes() == b"synthetic test input"
    assert len(events) == 1
    line = viewmodel._player_line(events[0])
    assert line and "Warnung" in line and "umwandeln" in line and "--format" not in line
    terminal = capsys.readouterr().out
    assert "Warnung" in terminal and "--format wav" in terminal and "--format flac" not in terminal


def test_failed_query_does_not_reuse_previous_queue():
    renderer = Mock()
    renderer.sink_protocol_infos.side_effect = [["http-get:*:audio/mpeg:*"], OSError("offline")]
    player = Player(renderer, Mock())
    player._load_sink()
    assert player.sink_mimes == ["audio/mpeg"]
    player._load_sink()
    assert player.sink_mimes == []
    assert upnp.pick_mime(".flac", player.sink_mimes)[1] is None
