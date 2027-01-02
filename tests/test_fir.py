"""FIR im Dateiweg, im Radio und im Profil. Künstliche Daten, keine Wiedergabe."""

import hashlib
import json

import numpy as np
import pytest
import soundfile as sf

from kefplayer import audio, dsp, fir
from kefplayer.processing import describe
from kefplayer.streaming_dsp import StreamingProfile


def schreiben(ordner, taps, rate=48000, name=None, subtype="DOUBLE", **mehr):
    name = name or f"k-{rate}.wav"
    sf.write(ordner / name, taps, rate, subtype=subtype)
    digest = hashlib.sha256((ordner / name).read_bytes()).hexdigest()
    return {"rate": rate, "file": name, "sha256": digest, **mehr}


def profil(ordner, *eintraege, **mehr):
    p = ordner / "p.json"
    p.write_text(json.dumps({"name": "Raum", "fir": list(eintraege), **mehr}), encoding="utf-8")
    return dsp.Profile.load(p)


@pytest.fixture
def taps():
    rng = np.random.default_rng(3)
    h = rng.normal(0, 0.02, (600, 2)) * np.exp(-np.arange(600) / 90)[:, None]
    h[0] += 1
    return h


def test_datei_gleich_direkter_faltung(tmp_path, taps):
    filt = [{"type": "peq", "fc": 65, "gain_db": -4.8, "q": 2.7}]
    p = profil(
        tmp_path, schreiben(tmp_path, taps), filters=filt,
        channels={"R": {"gain_db": -1.5, "delay_ms": 1}},
    )
    x = np.random.default_rng(1).normal(0, 0.1, (5000, 2))
    out, info = dsp.apply_profile(x, 48000, p)
    assert out.shape == (5000 + 599 + 48, 2)
    sos = p.filters[0].sos(48000)
    for ch, (start, gain) in enumerate(((0, 0.0), (48, -1.5))):
        voll = dsp.signal.sosfilt(np.atleast_2d(sos), np.pad(x[:, ch], (0, 599)))
        soll = np.convolve(voll, taps[:, ch])[:5599] * dsp.db_to_lin(info["preamp_db"] + gain)
        np.testing.assert_allclose(out[start : start + 5599, ch], soll, rtol=0, atol=1e-10)
    assert not out[:48, 1].any() and not out[5599:, 0].any()


def test_radio_blockweise_gleich_datei(tmp_path, taps):
    p = profil(tmp_path, schreiben(tmp_path, taps), channels={"L": {"delay_ms": 2}})
    x = np.random.default_rng(2).normal(0, 0.1, (6000, 2))
    s = StreamingProfile(p, 48000, 2)
    grenzen = [0, 1, 8, 8, 500, 1700, 1701, 6000]  # auch leer und kürzer als der Kern
    teile = [s.process(x[a:b]) for a, b in zip(grenzen, grenzen[1:], strict=False)]
    ganz, _ = dsp.apply_profile(x, 48000, p)
    np.testing.assert_allclose(np.concatenate(teile), ganz[:6000], rtol=0, atol=1e-10)
    s.reset()
    assert not s.process(np.zeros((900, 2))).any()


def test_vorpegel_gemeinsam_und_zwischen_rastern(tmp_path):
    h = np.zeros((8192, 2))
    h[0] = 1
    n = np.arange(8192)
    h[:, 1] += 0.002 * np.cos(2 * np.pi * 57.123 / 48000 * n) * np.hanning(16384)[8192:]
    p = profil(tmp_path, schreiben(tmp_path, h))
    f = np.arange(40, 75, 0.01)
    spitze = p.response_db(1, 48000, f).max()
    vor = p.resolve_preamp_db(2, 48000)
    assert spitze > 3 and -spitze - 0.02 <= vor <= -spitze
    out, info = dsp.apply_profile(np.full((10, 2), 0.1), 48000, p)
    assert info["preamp_db"] == vor
    assert out[0, 0] == pytest.approx(0.1 * dsp.db_to_lin(vor))


def test_schmaler_filter_neben_fir(tmp_path):
    h = np.zeros((1, 2))
    h[0] = 1
    ohne = dsp.Profile(filters=[dsp.Filter("peq", 40.1, 12, 30)])
    mit = profil(
        tmp_path, schreiben(tmp_path, h),
        filters=[{"type": "peq", "fc": 40.1, "gain_db": 12, "q": 30}],
    )
    unterschied = mit.auto_preamp_db(2, 48000) - ohne.auto_preamp_db(2, 48000)
    assert -0.02 <= unterschied <= 0


def test_datei_hinein_datei_heraus_mit_spitzenschutz(tmp_path, taps):
    p = profil(tmp_path, schreiben(tmp_path, taps), preamp_db=6)
    q = tmp_path / "lied.wav"
    x = np.sign(np.random.default_rng(5).normal(size=(9600, 2))) * 0.99
    sf.write(q, x, 48000, subtype="PCM_24")
    r = audio.process_file(q, tmp_path / "aus", p, fmt="WAV", bits=24)
    y, _ = sf.read(r["dst"])
    assert len(y) == 9600 + 599 and abs(y).max() < 1
    assert r["true_peak"]["after_dbtp"] <= -r["true_peak"]["reserve_db"] + 1e-6
    assert not r["neutral"]
    text = describe(p, r["preamp_db"], r["delay_samples"])
    assert text.startswith("mit EQ · Raum · FIR 600 Werte")


def test_mono_und_fehlende_rate(tmp_path, taps):
    p = profil(tmp_path, schreiben(tmp_path, taps))
    out, _ = dsp.apply_source(np.ones((100, 1)) * 0.1, 48000, p)
    assert out.shape[1] == 2
    with pytest.raises(ValueError, match="44100 Hz fehlt.*48000"):
        dsp.apply_source(np.ones((100, 2)), 44100, p)
    with pytest.raises(ValueError, match="44100 Hz fehlt"):
        StreamingProfile(p, 44100, 2)
    with pytest.raises(ValueError, match="nur für L und R"):
        dsp.apply_profile(np.ones((100, 6)), 48000, p)


def test_profil_hin_und_zurueck(tmp_path, taps):
    a, b = schreiben(tmp_path, taps), schreiben(tmp_path, taps, 44100)
    p = profil(tmp_path, a, b)
    d = p.to_dict()
    assert d["fir"] == [b, a]
    assert dsp.Profile.from_dict(d, tmp_path).to_dict() == d
    with pytest.raises(ValueError, match="nur mit der Profildatei"):
        dsp.Profile.from_dict(d)
    assert "fir" not in dsp.Profile().to_dict() and dsp.Profile().is_neutral()
    assert not p.is_neutral()
    with pytest.raises(ValueError):
        p.fir.at(48000).taps[0, 0] = 2


def test_hinweis_bei_zeitversatz(tmp_path):
    h = np.zeros((20, 2))
    h[0, 0] = h[5, 1] = 1
    p = profil(tmp_path, schreiben(tmp_path, h))
    assert any("Hauptspitze links bei Wert 0, rechts bei 5" in z for z in p.validate())


@pytest.mark.parametrize(
    ("aendern", "text"),
    [
        ({"file": "../k-48000.wav"}, "einfacher WAV-Name"),
        ({"file": "C:k.wav"}, "einfacher WAV-Name"),
        ({"rate": 44100}, "48000 statt 44100"),
        ({"rate": 48000.0}, "nicht unterstützt"),
        ({"rate": 8000}, "nicht unterstützt"),
        ({"sha256": "0" * 64}, "Prüfsumme stimmt nicht"),
        ({"sha256": None}, "Prüfsumme fehlt"),
        ({"extra": 1}, "genau rate"),
    ],
)
def test_fremde_angaben(tmp_path, taps, aendern, text):
    with pytest.raises(ValueError, match=text):
        profil(tmp_path, {**schreiben(tmp_path, taps), **aendern})


@pytest.mark.parametrize(
    ("daten", "subtype", "text"),
    [
        (np.ones((5, 1)), "DOUBLE", "L und R"),
        (np.zeros((0, 2)), "DOUBLE", "L und R"),
        (np.zeros((5, 2)), "DOUBLE", "leer"),
        (np.c_[np.ones(5), np.zeros(5)], "DOUBLE", "leer"),
        (np.full((5, 2), np.nan), "DOUBLE", "ungültig"),
        (np.full((1, 2), 0.5), "PCM_16", "24 Bit"),
        (np.full((1, 2), 20.0), "DOUBLE", "mehr als 24 dB"),
        (np.ones((fir.MAX_TAPS + 1, 2)), "PCM_24", "1 bis 65536"),
    ],
)
def test_fremde_dateien(tmp_path, daten, subtype, text):
    with pytest.raises(ValueError, match=text):
        profil(tmp_path, schreiben(tmp_path, daten, subtype=subtype))


def test_kein_wav_leer_und_doppelt(tmp_path, taps):
    (tmp_path / "x.wav").write_bytes(b"kein Ton")
    h = hashlib.sha256(b"kein Ton").hexdigest()
    with pytest.raises(ValueError, match="nicht lesbar"):
        profil(tmp_path, {"rate": 48000, "file": "x.wav", "sha256": h})
    with pytest.raises(ValueError, match="nicht leere Liste"):
        profil(tmp_path)
    a = schreiben(tmp_path, taps)
    with pytest.raises(ValueError, match="Doppelter"):
        profil(tmp_path, a, a)


def test_eng_benachbarte_schmale_filter(tmp_path):
    h = np.ones((1, 2))
    paar = [{"type": "peq", "fc": f, "gain_db": 6, "q": 60} for f in (40.02, 40.18)]
    p = profil(tmp_path, schreiben(tmp_path, h), filters=paar)
    spitze = p.response_db(0, 48000, np.linspace(39, 41, 200001)).max()
    assert spitze > 11.3
    assert -0.02 <= p.auto_preamp_db(2, 48000) + spitze <= 0


def test_leerer_block_mit_filter_und_delay(tmp_path, taps):
    kw = {
        "filters": [{"type": "peq", "fc": 65, "gain_db": -4.8, "q": 2.7}],
        "channels": {"L": {"delay_ms": 2}},
    }
    s = StreamingProfile(profil(tmp_path, schreiben(tmp_path, taps), **kw), 48000, 2)
    ohne = StreamingProfile(dsp.Profile.from_dict(kw), 48000, 2)
    for strom in (s, ohne):
        assert strom.process(np.zeros((0, 2))).shape == (0, 2)


def test_leere_angabe_statt_filter(tmp_path):
    p = tmp_path / "p.json"
    p.write_text('{"fir": null}', encoding="utf-8")
    with pytest.raises(ValueError, match="nicht leere Liste"):
        dsp.Profile.load(p)


def test_grenze_auch_zwischen_den_rasterpunkten(tmp_path):
    n = np.arange(1024)
    ton = np.cos(2 * np.pi * 12000.36621 / 48000 * n) * np.hanning(1024)
    f = np.linspace(11999, 12002, 6001)
    hoch = abs(np.exp(-2j * np.pi * np.outer(f, n) / 48000) @ ton).max()
    knapp = ton / hoch * 10 ** (24.0001 / 20)
    with pytest.raises(ValueError, match="mehr als 24 dB"):
        profil(tmp_path, schreiben(tmp_path, np.c_[knapp, knapp]))
    leiser = knapp * 10 ** (-0.02 / 20)
    profil(tmp_path, schreiben(tmp_path, np.c_[leiser, leiser]))
