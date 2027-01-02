"""Single-owner radio worker. Only an explicit button press can queue a station."""

from __future__ import annotations

from dataclasses import replace
import threading

from .. import decoder, dsp, radio, tuner, upnp
from .choices import station_id
from .filtered import Filtered
from ..player import Player
from ..mediaserver import MediaServer, local_ip_for
from . import stations, schleife, texts


class Radio:
    def __init__(self, controller):
        self.c = controller
        self.profile = dsp.Profile()
        self.live = None
        self.folder = (
            None if controller.auto_folder is None else controller.auto_folder.parent / "Radio"
        )
        self.items: tuple[stations.Station, ...] = ()
        self.skipped: tuple[tuple[str, str], ...] = ()
        self.status = "Senderliste laden. Beim Prüfen bleibt es still."
        self.current = None
        self.request = None
        self.checked = False
        self.loading = False
        self.cancel = threading.Event()
        if self.folder is not None:
            try:
                self.items = stations.load(self.folder)
                self.status = "Gespeicherte Sender. Beim Start wird erneut geprüft."
            except FileNotFoundError:
                pass
            except (OSError, ValueError, radio.RadioError, RecursionError):
                self.status = "Favoriten nicht lesbar. Bitte die Liste neu laden."

    @property
    def busy(self):
        return self.loading or self.current is not None

    def allowed(self):
        s = self.c.listening
        return not s or s.invalid or s.revealed

    def stop(self):
        self.request = None
        self.cancel.set()

    def load(self, path):
        from .controller import STATE_PROCESSING

        with self.c._lock:
            if self.busy or not self.allowed() or not self.c._begin(STATE_PROCESSING):
                return False
            self.loading = True
            self.cancel = threading.Event()
            self.status = "Prüfe Senderliste …"
            self.c._spawn("stations", self._load, path)
            return True

    def _load(self, path):
        def progress(number, total):
            self.status = f"Prüfe Sender {number} von {total} …"

        try:
            items, skipped = stations.import_list(path, self.cancel, progress)
            with self.c._lock:
                schleife.aktiv(self.cancel)
                self.skipped = skipped
                if not items:
                    self.status = "Nichts übernommen. Die bisherigen Favoriten bleiben erhalten."
                    return
                if self.folder is not None:
                    stations.save(self.folder, items)
                self.items = items
                self.status = f"{len(items)} von {len(items) + len(skipped)} übernommen."
                if self.folder is None:
                    self.status += " Nur für diese Sitzung."
        except schleife.Halt:
            self.status = "Prüfung gestoppt. Favoriten unverändert."
        except Exception:
            self.status = "Senderliste nicht übernommen. Datei oder Ablage prüfen."
        finally:
            self.loading = False

    def select(self, index):
        from .controller import STATE_PLAYING

        c = self.c
        with c._lock:
            if (
                type(index) is not int
                or not 0 <= index < len(self.items)
                or c.renderer is None
                or self.loading
                or not self.allowed()
            ):
                return False
            if self.current is not None:
                if (
                    c.state != STATE_PLAYING
                    or c._stop_requested
                    or self.request is not None
                    or self.current == index
                    or not self.checked
                ):
                    return False
                self.request = index
                self.status = "Wechsle Sender …"
                self.cancel.set()
                if c._player is not None:
                    c._player.stop()
                return True
            if c.profile_missing:
                self.status = "Bitte das Profil erneut laden oder bewusst neutral wählen."
                return False
            if not c.profile.is_neutral() and not c.choices.values.get("decoder"):
                self.status = "Für Radio mit Filter bitte FFmpeg auswählen."
                return False
            self.profile = c.profile
            if not c._begin(STATE_PLAYING):
                return False
            self._prepare(index)
            c._spawn("radio", self._run, c.renderer)
            return True

    def _prepare(self, index):
        self.current = index
        self.request = None
        self.cancel = threading.Event()
        self.checked = False
        self.status = "Prüfe Sender …"

    def _run(self, target):
        c = self.c
        try:
            while True:
                safe = self._play(self.current, target)
                with c._lock:
                    if self.request is None or c._stop_requested:
                        if self.cancel.is_set() and safe:
                            self.status = "Radio gestoppt."
                        return
                    if not safe or c.renderer is not target:
                        self.status = texts.STOP_UNCONFIRMED
                        return
                    self._prepare(self.request)
        except radio.RadioError as exc:
            self.status = (
                "Radio gestoppt."
                if self.cancel.is_set()
                else (
                    str(exc)
                    if exc.category == "stream_format_unsupported"
                    else "Sender nicht erreichbar oder Adresse unzulässig."
                )
            )
        except Exception:
            self.status = (
                texts.STOP_UNCONFIRMED
                if self.request is not None or self.cancel.is_set()
                else "Radio unterbrochen. Verbindung und Empfänger prüfen."
            )
        finally:
            with c._lock:
                self.checked = False
                self.current = self.request = None
                c._player = None

    def _play(self, index, target):
        c = self.c
        station = self.items[index]
        cancel = self.cancel

        def report(message):
            if self.cancel is cancel and not cancel.is_set():
                self.status = message + " · " + station.name

        filtered = not self.profile.is_neutral()
        if filtered:
            ref = c.choices.values["decoder"]
            try:
                ff = decoder.check_ffmpeg(ref["path"], pin_sha256=ref["sha256"])
            except radio.RadioError:
                report("FFmpeg fehlt, wurde geändert oder ist nicht startbar. Bitte erneut wählen")
                return False
            if cancel.is_set():
                return True
            try:
                session = Filtered(station.url, cancel, self.profile, ff, report)
            except ValueError:
                report("Kein Start. Profil, Pegelreserve und Senderrate prüfen")
                return False
        else:
            session = tuner.ReceiverSession(station.url, cancel)
        stream = session.first
        failed = threading.Event()

        def on_event(rec):
            if rec.get("event") == "stop_failed":
                failed.set()
            if rec.get("event") == "processing" and not self.cancel.is_set():
                self.checked = True
                report(rec["text"])
                c.remember(last_station=station_id(station))

        try:
            if filtered:
                self.live = session
                session.prepare()
            if self.cancel.is_set():
                return True
            s = c.settings
            server = MediaServer(
                bind=s.bind, port=s.port, advertise_host=s.host_ip or local_ip_for(target.info.host)
            )
            server.start()
            try:
                player = Player(
                    target,
                    server,
                    dsp.Profile(),
                    poll_s=s.poll_s,
                    on_event=on_event,
                    plain_protocolinfo=s.plain_protocolinfo,
                    **{**s.player_extra, "retry_attempts": 1},
                )
                with c._lock:
                    if self.cancel.is_set() or c._stop_requested or target is not c.renderer:
                        return True
                    c._player = player
                    self.items = tuple(
                        replace(station, label=stream.format.label) if i == index else item
                        for i, item in enumerate(self.items)
                    )
                    self.status = "Starte " + station.name + " …"
                row = player.play_stream(
                    session.take,
                    session.mime if filtered else stream.mime,
                    session.ext if filtered else stream.ext,
                    station.name,
                    "Radio",
                    processing=session.processing if filtered else "ohne EQ",
                    source_done=session.done,
                )
                if failed.is_set() or row.get("end_reason") == "stop_unconfirmed":
                    self.status = texts.STOP_UNCONFIRMED
                    return False
                if self.cancel.is_set():
                    with upnp.RENDERER_LOCK:
                        stopped = target.transport_state() in ("STOPPED", "NO_MEDIA_PRESENT")
                    if not stopped:
                        self.status = texts.STOP_UNCONFIRMED
                    return stopped
                self.status = (
                    "Der Sender liefert keine gültigen Daten mehr."
                    if session.failed
                    else "Radio beendet."
                    if row.get("end_reason") == "ended"
                    else "Radio unterbrochen. Empfang und Format prüfen."
                )
                return False
            finally:
                with c._lock:
                    c._player = None
                    self.checked = False
                server.stop()
        finally:
            self.live = None
            session.close()
