"""Playback indicators with generated files, a synthetic clock and simulated renderers."""
from unittest.mock import Mock

import pytest

from kefplayer import cli, dsp, player
from kefplayer.processing import describe
from kefplayer.streaming_dsp import StreamingProfile


def test_prepared_not_selected(tone_factory, tmp_path, monkeypatch, capsys):
    track = player.Track(tone_factory("Example", channels=1), "Example")
    right = dsp.ChannelSpec(filters=[dsp.Filter("PK", 77, -3)])
    old = dsp.Profile(name="Saal", channels={1: right}, preamp_db=-3.2)
    events = []
    renderer, server = Mock(), Mock()
    server.register.return_value = ("http://127.0.0.1/example", "t")
    server.requests_for.return_value = []
    renderer.position_s.return_value = 1.0
    renderer.transport_state.side_effect = [
        "TRANSITIONING", "PLAYING", "PLAYING", "PAUSED_PLAYBACK", "PLAYING", "STOPPED",
    ]
    p = player.Player(renderer, server, old, on_event=events.append)
    p._cache = tmp_path
    prep = p._prepare(0, track)
    assert prep.info.channels == 2
    p.profile = dsp.Profile(name="Neu")
    monkeypatch.setattr(player, "time", Mock())
    p._play_one(0, track, prep, None)
    status = [e for e in events if e["event"] == "processing"]
    assert len(status) == 3
    assert status[1]["text"].startswith("Pausiert")
    assert status[0]["text"] == status[2]["text"]
    cli._print_event(status[0])
    line = capsys.readouterr().out
    assert "Spielt mit EQ · Saal · 0 Filter links, 1 rechts · Vorpegel -3,20 dB" in line
    assert "Neu" not in line
    assert p._prepare(1, track).processing == "ohne EQ · Datei unverändert"


def test_convert_and_no_playing(tone_factory, tmp_path):
    events = []
    renderer = Mock()
    renderer.transport_state.return_value = "STOPPED"
    server = Mock()
    server.register.return_value = ("http://127.0.0.1/example", "t")
    server.requests_for.return_value = []
    p = player.Player(renderer, server, bits=24, start_timeout_s=-1, on_event=events.append)
    p._cache = tmp_path
    track = player.Track(tone_factory("Test"), "Test")
    prep = p._prepare(0, track)
    assert prep.processing == "ohne EQ · umgewandelt"
    p._play_one(0, track, prep, None)
    assert not any(e["event"] == "processing" for e in events)


@pytest.mark.parametrize("level,delay,word", [
    (-1, 0, "Kanalpegel -1,00/+0,00 dB"), (0, 1, "Delay 48/0 Samples"),
])
def test_radio_without_filter(level, delay, word):
    spec = dsp.ChannelSpec(gain_db=level, delay_ms=delay)
    profile = dsp.Profile("A", preamp_db=0, channels={0: spec})
    stream = StreamingProfile(profile, 48000, 2)
    profile.name = "B"
    assert stream.processing == "ohne EQ · A · " + word


def test_radio_filters_and_protection_are_distinct():
    profile = dsp.Profile("C", filters=[dsp.Filter("PK", 40, 2)])
    radio = StreamingProfile(profile, 48000, 2)
    assert radio.processing.startswith("mit EQ · C · 1 Filter links, 1 rechts")
    assert "Schutz" not in radio.processing
    assert "Schutz -1,25 dB" in describe(profile, 0, [0, 0], -1.25)
    assert describe(profile, 0, []) == "EQ unbekannt"
