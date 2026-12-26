"""Synthetic transport responses and simulated time. No network or playback."""
from unittest.mock import Mock

import pytest

from kefplayer import cli, player
from kefplayer.gui import texts


@pytest.mark.parametrize("case", ["stuck", "pause", "unknown", "progress", "no_position"])
def test_deadline(monkeypatch, case):
    now = 0.0

    def advance(seconds):
        nonlocal now
        now += seconds
        assert now < 500

    def state():
        if case == "pause" and 179 <= now < 279:
            return "PAUSED_PLAYBACK"
        if case in ("unknown", "progress", "no_position") and now >= 193:
            return "STOPPED"
        return "PLAYING"

    def position():
        if case == "no_position":
            return None
        if case == "progress" and now > 186:
            return 179.75
        return min(now, 179)

    monkeypatch.setattr(player, "_clock", lambda: now)
    monkeypatch.setattr(player, "time", Mock(sleep=advance))
    renderer = Mock()
    renderer.transport_state.side_effect = state
    renderer.position_s.side_effect = position
    p = player.Player(renderer, Mock(), fast_poll_s=0.5)
    res = p._wait(0.0, None if case == "unknown" else 180.0)
    if case in ("stuck", "pause"):
        assert res["end_reason"] == "timeout"
        assert "ohne Fortschritt" in res["error"]
        assert now == (190 if case == "stuck" else 290)
        renderer.stop.assert_called_once()
    else:
        assert res["end_reason"] == "ended"
        renderer.stop.assert_not_called()


def test_missing_get_hint(capsys):
    event = {"event": "track_end", "end_reason": "never_started", "requests": []}
    cli._print_event(event)
    assert texts.FIREWALL_HINT in capsys.readouterr().out
    cli._print_event(dict(event, requests=[{"method": "GET"}]))
    assert texts.FIREWALL_HINT not in capsys.readouterr().out
