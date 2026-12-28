"""0.4.1 data remains usable under the new display name."""
import json
import sys

import pytest

from kefplayer import cli, radio
from kefplayer.gui.controller import Controller, Settings
from kefplayer.runlog import RunLog


@pytest.mark.parametrize("name,expected", [
    ("kefplayer", "kefplayer 0.6.1"),
    ("roomeq-player", "RoomEQ-Player 0.6.1"),
])
def test_alias(name, expected, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", [name])
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == expected


def test_existing_data(tmp_path):
    profile = tmp_path / "Profil.json"
    profile.write_text('{"name":"neutral","preamp_db":"auto","filters":[]}', encoding="utf8")
    fav = tmp_path / "favorites.json"
    fav.write_text('[{"name":"Test","url":"https://example.invalid/stream"}]', encoding="utf8")
    original = (profile.read_bytes(), fav.read_bytes())
    settings = Settings(fmt="flac", bits=24, cache_dir=str(tmp_path / "cache"))
    c = Controller(settings)
    assert c.load_profile(str(profile))
    assert c.profile_info()["neutral"]
    assert c.settings.bits == 24 and c.settings.fmt == "flac"
    assert c.settings.log_path == "kefplayer_log.jsonl"
    assert radio.load_favorites(fav)[0]["name"] == "Test"
    assert original == (profile.read_bytes(), fav.read_bytes())
    path = tmp_path / "logs" / "kefplayer_log.jsonl"
    path.parent.mkdir()
    path.write_bytes(b'{"event":"previous"}\n')
    RunLog(path).write("next")
    assert [json.loads(line)["event"] for line in path.read_bytes().splitlines()] == [
        "previous", "next"
    ]


def test_theme_preference(tmp_path, monkeypatch):
    from kefplayer.gui import appearance

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert not appearance.is_light()
    assert appearance.remember(True) and appearance.is_light()
    assert appearance.remember(False) and not appearance.is_light()
    appearance.preference().write_bytes(b"corrupt")
    assert not appearance.is_light()
    monkeypatch.setenv("LOCALAPPDATA", str(appearance.preference()))
    assert not appearance.remember(True)
