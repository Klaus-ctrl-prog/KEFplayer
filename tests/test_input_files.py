"""Locally constructed WAV and profile files, no playback."""

import struct

import pytest

from kefplayer import audio, dsp, radio
from kefplayer.player import Player, Track


def _wav():
    def chunk(tag, payload):
        return tag + struct.pack("<I", len(payload)) + payload + b"\0" * (len(payload) % 2)

    fmt = struct.pack("<HHIIHH", 1, 1, 48000, 144000, 3, 24)
    body = b"WAVE" + chunk(b"fmt ", fmt) + chunk(b"JUNK", b"abc") + chunk(b"data", bytes(30))
    return b"RIFF" + struct.pack("<I", len(body)) + body


def test_valid_wave_with_padded_chunk(tmp_path):
    src = tmp_path / "audio.wav"
    src.write_bytes(_wav())
    data, rate, info = audio.read_audio(src)
    assert info.frames == len(data) == 10 and rate == 48000 and not data.any()


def test_valid_odd_pcm24_length(tmp_path):
    src = tmp_path / "odd.wav"
    raw = bytearray(_wav()[:-3])
    struct.pack_into("<I", raw, 4, len(raw) - 8)
    struct.pack_into("<I", raw, raw.index(b"data") + 4, 27)
    src.write_bytes(raw)
    assert audio.probe(src).frames == 9


def test_invalid_riff_is_not_forwarded_by_extension(tmp_path):
    src = tmp_path / "wrong.flac"
    src.write_bytes(_wav()[:16])
    with pytest.raises(audio.AudioProcessError) as err:
        Player(None, None)._prepare(0, Track(src, "Test"))
    assert err.value.category == "source_format"


@pytest.mark.parametrize("missing", [1, 3, 6])
def test_truncated_wave_rejected_for_dsp_and_neutral_player(tmp_path, missing):
    src = tmp_path / "audio.wav"
    raw = _wav()[:-missing]
    src.write_bytes(raw)
    with pytest.raises(ValueError, match="WAV"):
        audio.read_audio(src)
    with pytest.raises(audio.AudioProcessError) as err:
        Player(None, None)._prepare(0, Track(src, "Test"))
    assert err.value.category == "source_format"
    with pytest.raises(audio.AudioProcessError) as err:
        audio.process_file(src, tmp_path / "results", dsp.Profile(), classify_errors=True)
    assert err.value.category == "source_format"
    assert src.read_bytes() == raw and not list((tmp_path / "results").glob("*.wav"))


def test_inconsistent_data_length_still_rejected_when_container_size_fits(tmp_path):
    src = tmp_path / "length.wav"
    raw = bytearray(_wav())
    struct.pack_into("<I", raw, raw.index(b"data") + 4, 33)
    src.write_bytes(raw)
    with pytest.raises(ValueError, match="WAV"):
        audio.probe(src)


@pytest.mark.parametrize("text", [
    '{"preamp_db":-5,"preamp_db":1}',
    '{"channels":{"R":{"gain_db":1,"gain_db":2}}}',
    '{"channels":{"L":{},"L":{}}}',
    '{"channels":{"R":{"gain_db":-5}," r ":{"gain_db":1}}}',
])
def test_duplicate_profile_setting_is_ambiguous(tmp_path, text):
    path = tmp_path / "settings.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="Doppelter"):
        dsp.Profile.load(path)


def test_duplicate_favorite_field_rejected(tmp_path):
    path = tmp_path / "favorites.json"
    path.write_text('[{"name":"A","name":"B","url":"https://example.org/audio"}]')
    with pytest.raises(radio.RadioError):
        radio.load_favorites(path)
