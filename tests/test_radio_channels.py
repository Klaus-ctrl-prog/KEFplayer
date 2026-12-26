"""Senderformat und Decoderformat beim Radio mit EQ getrennt prüfen."""

import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from kefplayer import cli, decoder, dsp, radio, radio_supervisor


@pytest.mark.parametrize(
    "source,profile,decoder_channels",
    [
        (1, dsp.Profile(), 2),
        (1, dsp.Profile(preamp_db=-3, filters=[dsp.Filter("peq", 80, -2, 1)]), 2),
        (1, dsp.Profile(channels={1: dsp.ChannelSpec()}), 2),
        (1, dsp.Profile(channels={1: dsp.ChannelSpec(delay_ms=1)}), 1),
        (1, dsp.Profile(channels={0: dsp.ChannelSpec(gain_db=-1)}), 1),
        (2, dsp.Profile(channels={1: dsp.ChannelSpec(delay_ms=1)}), 2),
        (None, dsp.Profile(), 2),
    ],
)
def test_radio_decoder_channels(monkeypatch, source, profile, decoder_channels):
    url = "https://radio.invalid/stream"
    args = cli.build_parser().parse_args(
        ["radio", url, "--ffmpeg", "test", "--profile", "profile", "--host-ip", "127.0.0.1"]
    )
    info = SimpleNamespace(url=url, hls_master=None)
    verdict = SimpleNamespace(ok=True)
    reports = [
        (info, SimpleNamespace(channels=n, sample_rate=48000), verdict)
        for n in (source, source, 2 if source == 1 else 1)
    ]
    monkeypatch.setattr(sys, "stdin", None)
    monkeypatch.setattr(radio, "quality_gate", Mock(side_effect=reports))
    monkeypatch.setattr(cli, "_print_verdict", Mock())
    monkeypatch.setattr(cli, "load_profile", lambda path: profile if path else dsp.Profile())
    monkeypatch.setattr(cli, "resolve_renderer", Mock())
    monkeypatch.setattr(cli, "MediaServer", Mock())
    monkeypatch.setattr(cli, "RunLog", Mock())
    monkeypatch.setattr(cli, "Player", Mock())
    monkeypatch.setattr(decoder, "check_ffmpeg", Mock())
    monkeypatch.setattr(decoder, "Decoder", Mock())

    def supervise(url, *, pipeline, gate, make_decoder, **kwargs):
        assert pipeline.input_channels == decoder_channels
        assert pipeline.channels == 2
        assert gate(url) is verdict
        make_decoder(url)
        assert decoder.Decoder.call_args.kwargs["channels"] == decoder_channels
        assert gate(url) is verdict
        with pytest.raises(radio.RadioError, match="Kanalzahl"):
            gate(url)
        supervisor = Mock()
        supervisor.stats.return_value.last_category = None
        return supervisor

    monkeypatch.setattr(radio_supervisor, "RadioSupervisor", supervise)
    cli.Player.return_value.play_stream.return_value = {"end_reason": "source_ended"}
    assert cli.cmd_radio(args) == 0
