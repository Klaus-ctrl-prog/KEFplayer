"""Tk-Rauch- und Ablauftests des Hauptfensters gegen den simulierten Renderer.

Laufen nur, wenn tkinter importierbar ist und ein Display zur Verfuegung steht (Linux: ``xvfb-run
-a pytest ...``);
sonst werden sie uebersprungen.
"""

import gc
import json
import subprocess
import sys
import time
import traceback
import weakref
from pathlib import Path

import pytest

tk = pytest.importorskip("tkinter")

from kefplayer.gui import controller as ctl  # noqa: E402
from kefplayer.gui.controller import Controller, Settings  # noqa: E402
from kefplayer.gui.view_main import MainWindow  # noqa: E402
from mock_renderer import MockRenderer  # noqa: E402


class FakeDialogs:
    def __init__(self):
        self.files, self.folder, self.profile, self.quit_ok, self.quit_asked = [], "", "", True, 0

    def open_files(self, parent):
        return self.files

    def open_folder(self, parent):
        return self.folder

    def open_profile(self, parent):
        return self.profile

    def confirm_quit(self, parent):
        self.quit_asked += 1
        return self.quit_ok


def pump_until(root, win, pred, timeout=20.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        root.update()
        win.pump()
        if pred():
            return True
        time.sleep(0.02)
    return False


def _new_root():
    try:
        return tk.Tk()
    except tk.TclError as exc:
        # Ein teilweise erzeugter Interpreter darf nicht mit dem Fehler-Traceback
        # bis zum naechsten GC in einem Serverthread am Leben bleiben.
        message = str(exc)
        traceback.clear_frames(exc.__traceback__)
    gc.collect()
    if "display" in message.lower():
        pytest.skip(f"kein Display: {message}")
    pytest.fail(f"Tk-Initialisierung fehlgeschlagen: {message}")


def test_failed_tk_start_releases_partial_root(monkeypatch):
    class PartialRoot:
        pass

    refs = []

    def fail():
        partial = PartialRoot()
        refs.append(weakref.ref(partial))
        raise tk.TclError("init.tcl fehlt")

    monkeypatch.setattr(tk, "Tk", fail)
    with pytest.raises(pytest.fail.Exception, match="init.tcl fehlt") as caught:
        _new_root()
    assert caught.value.__context__ is None
    assert refs[0]() is None


@pytest.fixture(scope="module")
def tk_host():
    # Nur einen Tcl-Interpreter initialisieren. Jeder Test bekommt ein eigenes
    # Fenster, auch die Layouttests mit geaenderter Skalierung.
    host = _new_root()
    host.withdraw()
    try:
        yield host
    finally:
        host.destroy()
        del host
        gc.collect()


@pytest.fixture
def gui(tmp_path, tk_host):
    original_scaling = tk_host.tk.call("tk", "scaling")
    from kefplayer.gui.fenster import hide_test_window

    root = tk.Toplevel(tk_host)
    hide_test_window(root)
    made = {}

    def build(*, scaling=None, **settings_kw):
        if scaling is not None:
            root.tk.call("tk", "scaling", scaling)
        mock = MockRenderer().start()
        settings_kw.update(
            bind="127.0.0.1",
            port=0,
            poll_s=0.02,
            log_path=str(tmp_path / "gui_log.jsonl"),
            player_extra={"end_tolerance_s": 1.0},
        )
        c = Controller(
            Settings(**settings_kw),
            ssdp_search=lambda **kw: [{"location": mock.location, "_from": "127.0.0.1"}],
        )
        dlg = FakeDialogs()
        win = MainWindow(root, c, dlg)
        made.update(mock=mock, c=c, win=win, dlg=dlg)
        return root, win, c, mock, dlg

    try:
        yield build
    finally:
        try:
            if "c" in made:
                made["c"].shutdown(5.0)
                made["mock"].stop()
        finally:
            try:
                if "win" in made and made["win"]._after_id is not None:
                    root.after_cancel(made["win"]._after_id)
                root.destroy()
            except tk.TclError:
                pass  # on_close hat das Fenster bereits zerstoert
            tk_host.tk.call("tk", "scaling", original_scaling)
            made.clear()
            root = None  # auch die Referenz im zurueckgegebenen build aufheben
            gc.collect()


def ttk_style_lookup(root, style, option):
    from tkinter import ttk
    return ttk.Style(root).lookup(style, option) or 0


def widgets(w):
    yield w
    for ch in w.winfo_children():
        yield from widgets(ch)


def settle(root, win):
    """Wie ein Poll-Takt: Meldungen verarbeiten und Tk-Ereignisse abarbeiten."""
    root.update()
    win.pump()
    root.update()


def connect_first(root, win):
    win.on_search()
    assert pump_until(root, win, lambda: len(win.devices) == 1)
    win.combo.current(0)
    win.on_connect()
    assert pump_until(root, win, lambda: win.device_var.get().startswith("Verbunden"))


def test_status_follows_current_audio_instead_of_profile_panel(gui):
    root, win, controller, mock, dlg = gui()
    win._on_player_event({"event": "track_start", "index": 0, "path": "Titel.flac"})
    assert not win.processing_var.get()
    line = "Spielt mit EQ · Halle · 1 Filter links, 1 rechts"
    win._on_player_event({"event": "processing", "text": line})
    win.refresh_profile()  # Die geladene Auswahl ist bereits neutral.
    assert "neutral" in win.profile_var.get()
    assert win.processing_var.get() == line
    win._on_player_event({"event": "track_end", "index": 0, "end_reason": "ended"})
    assert not win.processing_var.get()


def test_initial_state_and_forbidden_controls(gui):
    root, win, c, mock, dlg = gui()
    root.update()
    assert "RoomEQ-Player" in root.title()
    for b in (win.btn_play, win.btn_pause, win.btn_skip, win.btn_stop):
        assert "disabled" in b.state()
    assert "!disabled" in win.btn_search.state() or "disabled" not in win.btn_search.state()
    assert win.profile_var.get().startswith(
        "Profil: neutral. Dateien werden unverändert gesendet."
    )
    assert win.warn_text.get("1.0", "end-1c") == "Keine Warnungen."
    assert "Protokolldatei" in win.log_contents()
    kinds = {type(w).__name__ for w in widgets(root)}
    assert not kinds & {"Scale", "Spinbox"}  # keine Lautstaerke-/Pegelregler
    all_text = " ".join(str(w.cget("text")) for w in widgets(root) if "text" in w.keys()).lower()
    assert "lautstärke des geräts wird nicht verändert" in all_text
    assert "bass" not in all_text and "preset" not in all_text
    assert "Equalizer APO" in " ".join(
        str(w.cget("text")) for w in widgets(root) if "text" in w.keys()
    )


def test_full_flow_search_connect_queue_play(gui, tone_factory):
    root, win, c, mock, dlg = gui()
    connect_first(root, win)
    dlg.files = [str(tone_factory("a", seconds=1.0)), str(tone_factory("b", seconds=1.0))]
    win.on_add_files()
    settle(root, win)
    assert len(win.tree.get_children()) == 2
    assert (
        win.tree.item("0", "values")[1] == "a.flac"
        and "FLAC 44.1 kHz 16 Bit" in win.tree.item("0", "values")[2]
    )
    assert "disabled" not in win.btn_play.state()
    seen_now = []
    win.on_play()
    assert pump_until(
        root,
        win,
        lambda: (
            (seen_now.append(win.now_var.get()) or True)
            and win.tree.item("1", "values")[3] == "gespielt"
            and win.tree.item("0", "values")[3] == "gespielt"
        ),
    )
    assert any(s.startswith("Titel 1 von 2: a.flac | Wandzeit seit Titelstart") for s in seen_now)
    assert pump_until(root, win, lambda: win.state_var.get() == "Bereit")
    # playback_done wird ueber die GUI-Nachrichtenqueue zugestellt; nicht
    # voraussetzen, dass die Abschlussmeldung im selben Tk-Pump-Zyklus erscheint.
    assert pump_until(
        root, win, lambda: "Fertig: 2 Titel, 0 mit Problemen" in win.log_contents(), timeout=5.0
    )
    assert "Fertig: 2 Titel, 0 mit Problemen" in win.log_contents()
    assert "> 001 a.flac" in win.log_contents() and "Ende: gespielt" in win.log_contents()
    assert [d["data"] for d in mock.fetched] == [Path(f).read_bytes() for f in dlg.files]
    assert not any("Volume" in a for a, _ in mock.actions)
    assert "disabled" in win.btn_stop.state()


def test_queue_buttons_move_remove_clear_and_lock(gui, tone_factory):
    root, win, c, mock, dlg = gui()
    dlg.files = [str(tone_factory(n, seconds=3.0)) for n in "abc"]
    win.on_add_files()
    settle(root, win)
    win.tree.selection_set("0")
    win.on_move(1)
    assert [win.tree.item(i, "values")[1] for i in win.tree.get_children()] == [
        "b.flac",
        "a.flac",
        "c.flac",
    ]
    assert win.selected_index() == 1
    win.on_remove()
    settle(root, win)
    assert [win.tree.item(i, "values")[1] for i in win.tree.get_children()] == ["b.flac", "c.flac"]
    # waehrend der Wiedergabe sind die Bearbeitungsschalter gesperrt
    connect_first(root, win)
    win.on_play()
    assert pump_until(
        root,
        win,
        lambda: "gespielt" not in win.now_var.get() and win.now_var.get().startswith("Titel 1"),
    )
    assert all("disabled" in b.state() for b in win.queue_buttons)
    assert "disabled" in win.btn_play.state() and "disabled" not in win.btn_stop.state()
    win.on_stop()
    assert pump_until(root, win, lambda: win.state_var.get() == "Bereit")
    assert "gestoppt" in win.tree.item("0", "values")[3]
    win.on_clear()
    settle(root, win)
    assert win.tree.get_children() == ()


def test_pause_skip_stop_buttons(gui, tone_factory):
    root, win, c, mock, dlg = gui()
    connect_first(root, win)
    dlg.files = [str(tone_factory("a", seconds=4.0)), str(tone_factory("b", seconds=4.0))]
    win.on_add_files()
    settle(root, win)
    win.on_play()
    assert pump_until(root, win, lambda: mock.state == "PLAYING")
    win.on_pause()
    assert pump_until(root, win, lambda: mock.state == "PAUSED_PLAYBACK")
    assert "Pause/Weiter angefordert (Zustand nicht bestätigt)" in win.now_var.get()
    win.on_pause()
    assert pump_until(root, win, lambda: mock.state == "PLAYING")
    win.on_skip()
    assert pump_until(root, win, lambda: win.tree.item("0", "values")[3] == "übersprungen")
    assert pump_until(root, win, lambda: win.now_var.get().startswith("Titel 2 von 2"))
    assert "angefordert" not in win.now_var.get()  # Anzeige nach neuem Titel zurueckgesetzt
    win.on_stop()
    assert pump_until(root, win, lambda: win.state_var.get() == "Bereit")
    assert win.tree.item("1", "values")[3] == "gestoppt"


def test_profile_load_shows_warnings_and_neutral_resets(gui, tmp_path):
    root, win, c, mock, dlg = gui()
    p = tmp_path / "boost.json"
    p.write_text(json.dumps({"name": "boost", "preamp_db": "auto",
                             "filters": [{"type": "peq", "fc": 3000, "gain_db": 3.0, "q": 2.0}],
                             "channels": {"R": {"gain_db": -0.5}}}))
    dlg.profile = str(p)
    win.on_load_profile()
    assert pump_until(root, win, lambda: win.profile_var.get().startswith("Profil: boost"))
    w = win.warn_text.get("1.0", "end-1c")
    assert "Warnung: Boost +3 dB bei 3000 Hz" in w and "Kanalunterschiede" in w
    assert (
        "Preamp: auto" in win.profile_detail_var.get()
        and "Filter: 1" in win.profile_detail_var.get()
    )
    win.on_neutral()
    assert pump_until(root, win, lambda: win.profile_var.get().startswith("Profil: neutral"))
    assert win.warn_text.get("1.0", "end-1c") == "Keine Warnungen."
    # defektes Profil: Fehler im Protokoll, Anzeige bleibt
    bad = tmp_path / "bad.json"
    bad.write_text("{x")
    dlg.profile = str(bad)
    win.on_load_profile()
    assert pump_until(root, win, lambda: "Profil nicht geladen" in win.log_contents())
    assert win.profile_var.get().startswith("Profil: neutral")


def test_url_connect_validation(gui):
    root, win, c, mock, dlg = gui()
    win.url_var.set("192.168.1.5")
    win.on_connect_url()
    assert "Adresse muss mit http://" in win.log_contents()
    win.on_connect()  # ohne Suche, nichts in der Liste
    assert "Kein Gerät in der Liste" in win.log_contents()
    win.url_var.set(mock.location)
    win.on_connect_url()
    assert pump_until(root, win, lambda: win.device_var.get().startswith("Verbunden"))


def test_close_during_playback_asks_then_shuts_down(gui, tone_factory):
    root, win, c, mock, dlg = gui()
    connect_first(root, win)
    dlg.files = [str(tone_factory("a", seconds=5.0))]
    win.on_add_files()
    settle(root, win)
    win.on_play()
    assert pump_until(root, win, lambda: mock.state == "PLAYING")
    dlg.quit_ok = False
    win.on_close()  # Nutzer lehnt ab: alles laeuft weiter
    assert dlg.quit_asked == 1 and win.shutdown_ok is None and c.state == ctl.STATE_PLAYING
    assert root.winfo_exists()
    dlg.quit_ok = True
    win.on_close()
    assert dlg.quit_asked == 2 and win.shutdown_ok is True
    assert any(a == "Stop" for a, _ in mock.actions)
    assert c.state == ctl.STATE_IDLE
    with pytest.raises(tk.TclError):  # Fenster ist zerstoert
        root.title()


@pytest.mark.parametrize("scaling", [1.333, 1.667, 2.0, 2.667])
def test_layout_keeps_all_sections_visible_from_100_to_200_percent(gui, scaling):
    """Regression (ASUS, 200 %): Warteschlange und Protokoll verschwanden bei fester
    Pixelgroesse.
    """
    # Eine Ansicht pro Interpreter. Ein zweiter Aufbau auf demselben Tk
    # liess den Timer der alten Ansicht auf zerstoerte Widgets zugreifen.
    root, win, _, _, _ = gui(scaling=scaling)
    root.deiconify()
    root.update()
    assert win.ui_scale == pytest.approx(scaling / (96 / 72), rel=0.01)
    for name in ("tree", "log_text", "warn_text", "btn_play", "btn_stop"):
        w = getattr(win, name)
        assert w.winfo_height() > 0 and w.winfo_ismapped(), name
    import tkinter.font as tkfont_

    rowh = int(ttk_style_lookup(root, "Treeview", "rowheight"))
    assert rowh >= tkfont_.nametofont("TkDefaultFont").metrics("linespace"), rowh
    assert win.tree.winfo_height() >= 60 and win.log_text.winfo_height() >= 60
    assert root.winfo_width() <= root.winfo_screenwidth()
    assert root.winfo_height() <= root.winfo_screenheight()


def test_close_when_idle_does_not_ask(gui):
    root, win, c, mock, dlg = gui()
    win.on_close()
    assert dlg.quit_asked == 0 and win.shutdown_ok is True


def test_selftest_option_runs_and_prints_tk_data():
    root = str(Path(__file__).resolve().parents[1])
    code = (
        f"import sys; sys.path.insert(0, {root!r}); from kefplayer.gui.__main__ import main; "
        "sys.exit(main(['--selftest', '--no-dpi']))"
    )
    r = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60
    )
    if r.returncode != 0 and "display" in r.stderr:
        pytest.skip("kein Display")
    assert r.returncode == 0, r.stderr
    assert (
        "Tk 8." in r.stdout and "tk scaling" in r.stdout and "DPI-Aufruf: übersprungen" in r.stdout
    )


def test_dark_light_keyboard_and_saved_choice(gui, monkeypatch, tmp_path):
    from kefplayer.gui import appearance, farben

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(farben, "high_contrast", lambda: False)
    root, win, _, _, _ = gui()
    root.update()
    assert win.log_text.cget("background") == farben.DARK["field"]
    assert ttk_style_lookup(root, "TButton", "focuscolor") == farben.DARK["text"]
    win.theme_button.invoke()
    assert appearance.is_light()
    assert win.warn_text.cget("background") == farben.LIGHT["field"]
    assert ttk_style_lookup(root, "Treeview", "fieldbackground") == farben.LIGHT["field"]


@pytest.mark.parametrize("width,height,scale", [(1024, 768, 1.333), (1280, 720, 2.0)])
def test_small_screen_keeps_readouts_and_scrolls(gui, monkeypatch, width, height, scale):
    monkeypatch.setattr(tk.Toplevel, "winfo_screenwidth", lambda self: width)
    monkeypatch.setattr(tk.Toplevel, "winfo_screenheight", lambda self: height)
    root, win, _, _, _ = gui(scaling=scale)
    root.deiconify()
    root.update()
    for requested in (None, "780x540"):
        if requested:
            root.geometry(requested)
            root.update()
        assert win.tree.winfo_height() >= 60
        assert win.log_text.winfo_height() >= 60
        c = win.viewport.canvas
        if win.viewport.body.winfo_height() > c.winfo_height():
            assert win.viewport.v.winfo_ismapped()
            c.yview_moveto(1)
            root.update()
            bottom = win.theme_button.winfo_rooty() + win.theme_button.winfo_height()
            assert bottom <= c.winfo_rooty() + c.winfo_height()


def test_invisible_layout_at_work_area(gui, monkeypatch):
    from kefplayer.gui import fenster

    monkeypatch.setattr(fenster, "work_area", lambda _: (44, 34, 1024, 650))
    root, win, *_ = gui()
    assert float(root.attributes("-alpha")) == 0
    if sys.platform == "win32":
        assert root.attributes("-disabled")
    root.deiconify()
    root.update()
    assert root.winfo_ismapped() and win.tree.winfo_ismapped()
    assert float(root.attributes("-alpha")) == 0
    assert root.geometry().endswith("+44+34")
    assert root.winfo_rootx() + root.winfo_width() <= 44 + 1024
    assert root.winfo_rooty() + root.winfo_height() <= 34 + 650
    root.geometry("+52+48")
    root.update()
    assert root.geometry().endswith("+52+48")
    assert not root.attributes("-topmost")


def test_comparison_panel(gui, tone_factory):
    from kefplayer import dsp

    root, win, c, mock, dlg = gui()
    connect_first(root, win)
    dlg.files = [str(tone_factory("piece", seconds=1.1))]
    win.on_add_files()
    settle(root, win)
    c.profile = dsp.Profile(filters=[dsp.Filter("PK", 440, -6)])
    panel = win.comparison
    btn = panel.buttons
    btn["prepare"].invoke()
    assert pump_until(root, win, lambda: c.state == "idle")
    settle(root, win)
    assert c.listening and "Absenkung" in panel.info.get(), panel.tip.get()
    assert "piece.flac" in panel.info.get() and not mock.fetched
    assert "Nur digital abgeglichen." in panel.info.get()
    if 0 < c.listening.pair.difference < 0.00001:
        assert "Rest < 0,00001 LU" in panel.info.get()
    btn["blind"].invoke()
    assert "Absenkung" not in panel.info.get()
    assert "disabled" in btn["reveal"].state()
    assert "disabled" in win.btn_play.state()
    btn["pause"].invoke()
    assert c.listening.paused and "disabled" in btn["A"].state()
    btn["pause"].invoke()
    for label in "AB":
        btn[label].invoke()
        assert pump_until(root, win, lambda: c.state == "idle")
        settle(root, win)
    assert len(mock.fetched) == 2, panel.tip.get()
    btn["reveal"].invoke()
    assert "Mit EQ war" in panel.info.get()
    btn["prepare"].invoke()
    assert pump_until(root, win, lambda: c.state == "idle")
    settle(root, win)
    btn["abx"].invoke()
    assert pump_until(root, win, lambda: c.state == "idle")
    settle(root, win)
    assert len(mock.fetched) == 2 and "disabled" in btn["X"].state()
    assert "Runde 1 von 16" in panel.info.get()
    assert "disabled" in btn["answerA"].state()
    for label in "ABX":
        assert "disabled" not in btn[label].state()
        btn[label].invoke()
        assert pump_until(root, win, lambda: c.state == "idle")
        settle(root, win)
    btn["answerA"].invoke()
    assert "Runde 2 von 16" in panel.info.get()
    assert "disabled" in btn["answerB"].state()
    assert all("disabled" not in btn[label].state() for label in "ABX")
    btn["exit"].invoke()
    assert c.listening is None and "disabled" not in win.btn_play.state()


def test_radio_tab_click_import_switch_and_restore(gui,monkeypatch,tmp_path):
    from radio_helpers import FakeStation
    from test_tuner import live_receiver,mp3

    root,win,c,mock,dlg=gui()
    connect_first(root,win)
    live_receiver(mock,monkeypatch)
    c.radio.folder=tmp_path/"local"
    with FakeStation(endless_chunk=mp3(),content_type="audio/mpeg") as st, FakeStation(
        body=mp3(128)*15,content_type="audio/mpeg"
    ) as low:
        f=tmp_path/"liste.dpl"
        f.write_text(f"DAUMPLAYLIST\n1*file*{st.url}\n1*title*Gut\n2*file*{low.url}\n2*title*Klein")
        dlg.open_stations=lambda _:str(f)
        tab=win.radio
        tab.radio.invoke()
        settle(root,win)
        assert tab.visible and not win.url_entry.grid_info()
        tab.load.invoke()
        assert pump_until(root,win,lambda:c.state=="idle")
        settle(root,win)
        assert not mock.fetched and len(c.radio.items)==1,tab.status.get()
        assert "128" in tab.notice.get() and "GEHEIM" not in tab.notice.get()
        tab.reasons.invoke()
        assert len(tab.errors.get_children())==1
        tab.listing.selection_set("0")
        settle(root,win)
        assert not mock.fetched
        from types import SimpleNamespace

        x, y, w, h = tab.listing.bbox("0", "#1")
        point = SimpleNamespace(x=x + w//2, y=y + h//2)
        tab.click(point)
        assert not c.radio.busy
        tab.press(point)
        assert tab.down == "0", (
            point, (x, y, w, h), tab.listing.winfo_width(),
            str(tab.listing.identify_region(point.x, point.y)), tab.listing.identify_row(point.y)
        )
        tab.click(point)
        assert c.radio.busy, c.radio.status
        assert pump_until(root,win,lambda:c.radio.checked),c.radio.status
        settle(root,win)
        assert "Läuft" in tab.listing.item("0","values")[-1]
        assert "disabled" in tab.files.state()
        tab.stop.invoke()
        assert pump_until(root,win,lambda:c.state=="idle")
        tab.files.invoke()
        settle(root,win)
        assert not tab.visible and win.url_entry.grid_info()


def test_unconfirmed_warning_survives_queue_end(gui):
    _, win, c, _, _ = gui()
    c._on_player_event({"event": "stop_failed", "error": "offline"})
    c._on_player_event({"event": "track_end", "index": 0, "end_reason": "stop_unconfirmed"})
    c._on_player_event({"event": "queue_end", "reasons": ["stop_unconfirmed"]})
    win.pump()
    for message in ("Stopp nicht bestätigt", "bitte am Gerät stoppen", "stop at the device"):
        assert message in win.processing_var.get()
        assert message in win.log_text.get("1.0", "end")


@pytest.mark.parametrize(
    "fault,manual_stop,cause",
    [
        (ConnectionRefusedError, False, "Gerät nicht erreichbar"),
        (TimeoutError, False, "Gerät hat nicht rechtzeitig geantwortet"),
        (ConnectionRefusedError, True, "Gerät nicht erreichbar"),
    ],
)
def test_lost_during_playback(gui, tmp_path, monkeypatch, fault, manual_stop, cause):
    from unittest.mock import Mock

    from kefplayer import upnp
    from kefplayer.player import Player, Prepared

    root, win, c, _, _ = gui(host_ip="127.0.0.1")
    c.auto_folder = tmp_path / "discovery"
    c.settings.poll_s = 0
    c.settings.player_extra = {"retry_attempts": 1}
    old, found = Mock(), Mock()
    for device, addr in [(old, "old"), (found, "new")]:
        device.info = upnp.DeviceInfo(
            location=addr, friendly_name="Test", udn="unit", manufacturer="Maker", model_name="M"
        )
    c.renderer = old
    search = Mock(return_value=[{"location": "new"}])
    monkeypatch.setattr(c, "_ssdp", search)
    monkeypatch.setattr(upnp.Renderer, "from_location", Mock(return_value=found))
    # The discovery path builds a fresh Renderer from the returned device information.
    play, set_uri = Mock(), Mock()
    monkeypatch.setattr(upnp.Renderer, "play", play)
    monkeypatch.setattr(upnp.Renderer, "set_uri", set_uri)
    server = Mock()
    server.register.return_value = ("http://invalid.invalid/model.wav", "track")
    server.requests_for.return_value = []
    monkeypatch.setattr(ctl, "MediaServer", Mock(return_value=server))
    monkeypatch.setattr(
        Player, "_prepare", lambda self, i, t: Prepared(t.path, "audio/wav", True, None, None)
    )
    old.sink_protocol_infos.return_value = []
    old.position_s.return_value = 1
    old.transport_state.side_effect = ["PLAYING"] + [fault("offline")] * 5

    def stop_fails():
        if manual_stop:
            c.stop()
        raise TimeoutError("timeout")

    old.stop.side_effect = stop_fails
    song = tmp_path / "model.wav"
    song.write_bytes(b"test")
    c._play_worker([song, song], c.profile, old)
    settle(root, win)
    old.play.assert_called_once()
    old.stop.assert_called_once()
    server.register.assert_called_once()
    assert [r["end_reason"] for r in c.results] == ["stop_unconfirmed"]
    if manual_stop:
        search.assert_not_called()
        assert c.renderer is None
        assert "angehalten" not in win.device_var.get()
    else:
        search.assert_called_once()
        assert c.renderer is c.devices["new"] and c.renderer.info is found.info
        assert "Wieder verbunden" in win.log_text.get("1.0", "end")
    play.assert_not_called()
    set_uri.assert_not_called()
    for text in (cause, "Stopp nicht bestätigt", "stop at the device"):
        assert text in win.processing_var.get()
        assert text in win.log_text.get("1.0", "end")
    c._on_player_event({"event": "queue_start", "tracks": ["test"]})
    win.pump()
    assert not win.processing_var.get()
