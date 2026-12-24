"""D2 Reparaturausfuehrung (opt-in). R5: Diagnose-Monitor neu starten; R1: Medienserver; R3: Renderer-Objekt.

R5 ist harmlos und umkehrbar: Der Monitor liest nur. Es wird nie am Renderer
gearbeitet, nie RENDERER_LOCK erworben und nie waehrend einer Wiedergabesitzung
eingegriffen. Ein Versuch pro Aufruf, keine Schleife. Abhaengigkeiten werden
injiziert, damit die Logik ohne Netzwerk testbar ist.
"""
from __future__ import annotations

import contextlib
import threading
import time
from collections import deque
from typing import Any, Callable

from .repair_budget import RepairBudget

ACTION_R5 = "R5_restart_monitor"
TRIGGER_R5 = "monitor_stalled"


def should_restart_monitor(snapshot: Any) -> tuple[bool, str]:
    """Ausloeser fuer R5. Nur ein Monitor, der nachweislich nicht mehr arbeitet."""
    if not isinstance(snapshot, dict):
        return False, "snapshot_unknown"
    if snapshot.get("state") == "stalled":
        return True, TRIGGER_R5
    return False, "not_triggered"


def restart_monitor(
    old: Any,
    make_monitor: Callable[[], Any],
    *,
    busy: Callable[[], bool],
    budget: Any,
    emit: Callable[..., None],
    clock: Callable[[], float],
    sleep: Callable[[float], None],
    verify_timeout_s: float = 3.0,
) -> tuple[Any, str]:
    """Gibt (aktiver_monitor, ergebnis) zurueck. Ergebnis: success | failed | blocked | busy | not_triggered.

    ``busy`` meldet eine aktive Wiedergabesitzung (Player.track_active). Dann
    passiert nichts: kein Budgetverbrauch, kein Ereignis, kein Eingriff.
    """
    try:
        if busy():
            return old, "busy"
    except Exception:  # noqa: BLE001 - unbekannt gilt als beschaeftigt, nie als frei
        return old, "busy"
    trigger_ok, trigger = should_restart_monitor(old.snapshot() if old is not None else None)
    if not trigger_ok:
        return old, "not_triggered"

    allowed, reason = budget.check(ACTION_R5)
    if not allowed:
        emit("repair_blocked", action=ACTION_R5, reason=reason)
        return old, "blocked"

    emit("repair_start", action=ACTION_R5, trigger=trigger)
    # F-11: Der alte Monitor wird erst gestoppt, wenn der Ersatz gestartet UND verifiziert ist. Scheitert der Neustart,
    # bleibt der alte Monitor unberuehrt aktiv (nie ein gestoppter Monitor als "aktiv"). Die Ueberlappung ist auf die
    # Verifikationszeit begrenzt; beide Monitore lesen nur.
    new = None
    try:
        new = make_monitor().start()
    except Exception as exc:  # noqa: BLE001
        budget.record_attempt(ACTION_R5, succeeded=False)
        emit("repair_result", action=ACTION_R5, result="failed", reason="start_error", error=str(exc))
        return old, "failed"

    deadline = clock() + verify_timeout_s
    verified = False
    snapshot_error: str | None = None
    while True:
        try:
            snap = new.snapshot()
        except Exception as exc:  # noqa: BLE001 - defekter neuer Monitor gilt als nicht verifiziert
            snapshot_error = str(exc)
            break
        # HealthMonitor zählt ganze Takte. Auch True ist kein Nachweis für einen Takt.
        ticks = snap.get("ticks") if isinstance(snap, dict) else None
        if type(ticks) is int and ticks >= 1 and snap.get("state") == "running":
            verified = True
            break
        if clock() >= deadline:
            break
        sleep(0.05)

    budget.record_attempt(ACTION_R5, succeeded=verified, trigger=trigger)
    if verified:
        old_stopped = _stop_confirmed(old)
        if old_stopped:
            emit("repair_result", action=ACTION_R5, result="success")
        else:  # alter Monitor haengt noch in einem blockierenden Aufruf: Stop-Flag ist gesetzt, Thread endet danach von selbst
            emit("repair_result", action=ACTION_R5, result="success", old_monitor_stopped=False)
        return new, "success"

    new_stopped = _stop_confirmed(new)
    emit("repair_result", action=ACTION_R5, result="failed",
         reason="snapshot_error" if snapshot_error is not None else "not_verified",
         **({} if snapshot_error is None else {"error": snapshot_error}),
         **({} if new_stopped else {"new_monitor_stopped": False}))
    return old, "failed"


def _stop_confirmed(mon: Any) -> bool:
    """stop() aufrufen und pruefen, ob der Monitor tatsaechlich gestoppt ist (Fehler und Haenger werden nicht verschluckt)."""
    try:
        mon.stop()
    except Exception:  # noqa: BLE001
        pass
    try:
        return mon.snapshot().get("state") == "stopped"
    except Exception:  # noqa: BLE001
        return False


class RepairSupervisor:
    """Eigener Thread (der Monitor selbst kann haengen). Haelt den aktiven Monitor.

    ``on_swap(neuer_monitor)`` wird nach erfolgreichem Neustart aufgerufen, damit die
    Status-API den neuen Monitor sieht. Ohne Opt-in wird diese Klasse nie erzeugt.
    """

    def __init__(self, monitor: Any, make_monitor: Callable[[], Any], *, busy: Callable[[], bool],
                 emit: Callable[..., None], on_swap: Callable[[Any], None] | None = None,
                 budget: RepairBudget | None = None, interval_s: float = 5.0,
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep):
        self.monitor = monitor
        self._make, self._busy, self._emit, self._on_swap = make_monitor, busy, emit, on_swap
        self.budget = budget or RepairBudget(clock=clock)
        self.interval_s, self._clock, self._sleep = interval_s, clock, sleep
        self._history: deque = deque(maxlen=20)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _record(self, name: str, **kw) -> None:
        self._history.append({"event": name, **kw})
        self._emit(name, **kw)

    def tick(self) -> str:
        self.monitor, result = restart_monitor(
            self.monitor, self._make, busy=self._busy, budget=self.budget, emit=self._record,
            clock=self._clock, sleep=self._sleep)
        if result == "success" and self._on_swap is not None:
            try:
                self._on_swap(self.monitor)
            except Exception:  # noqa: BLE001 - API-Anbindung darf die Reparatur nie kippen
                pass
        return result

    def start(self) -> "RepairSupervisor":
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="repair-supervisor", daemon=True)
            self._thread.start()
        return self

    def _run(self) -> None:
        while not self._stop.wait(self.interval_s):
            try:
                self.tick()
            except Exception:  # noqa: BLE001 - Supervisor darf nie die Wiedergabe beeinflussen
                pass

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)

    def status(self) -> dict:
        return {"enabled": True, "actions": [ACTION_R5], "recent": list(self._history)}


# --------------------------------------------------------------------------
# R1: Medienserver am selben Port neu starten
# --------------------------------------------------------------------------
ACTION_R1 = "R1_restart_media_server"
TRIGGER_R1 = "media_server_error"


def should_restart_server(statuses: Any) -> tuple[bool, str]:
    """Ausloeser fuer R1: die letzten zwei Gesundheitsrunden 'media_server' waren 'error'."""
    if not isinstance(statuses, (list, tuple)) or len(statuses) < 2:
        return False, "not_triggered"
    if all(s == "error" for s in list(statuses)[-2:]):
        return True, TRIGGER_R1
    return False, "not_triggered"


def _stop_with_timeout(server: Any, timeout_s: float) -> bool:
    """server.stop() in einem Hilfsthread. False, wenn es nicht rechtzeitig zurueckkehrt."""
    err: list[BaseException] = []

    def run() -> None:
        try:
            server.stop()
        except Exception as exc:  # noqa: BLE001
            err.append(exc)

    t = threading.Thread(target=run, daemon=True)
    t.start()
    try:
        server._repair_stop_thread = t  # damit ein spaeterer Versuch einen noch haengenden Stop erkennt
    except AttributeError:
        pass
    t.join(timeout_s)
    return not t.is_alive()


def restart_media_server(server: Any, statuses: Any, *, guard: Any = None, **kwargs: Any) -> str:
    """Wie _restart_media_server, aber Busy-Pruefung, Stop und Start laufen unter `guard`.

    `guard` ist ein Kontextmanager (im Player `upnp.RENDERER_LOCK`): Ein Titel kann so nicht zwischen
    der Busy-Pruefung und dem Stoppen des Servers beginnen. Ohne guard keine Atomaritaet (nur Tests).
    """
    with guard if guard is not None else contextlib.nullcontext():
        return _restart_media_server(server, statuses, **kwargs)


def _restart_media_server(
    server: Any,
    statuses: Any,
    *,
    busy: Callable[[], bool],
    budget: Any,
    emit: Callable[..., None],
    clock: Callable[[], float],
    sleep: Callable[[float], None],
    verify: Callable[[Any], dict],
    stop_timeout_s: float = 5.0,
    verify_timeout_s: float = 3.0,
) -> str:
    """Startet den Medienserver an demselben Port neu. Ergebnis: success | failed | blocked | not_triggered.

    Nur bei festem Port (requested_port != 0): sonst aendern sich bereits ausgegebene URLs.
    Nie waehrend eines laufenden Titels. Bei Fehlschlag bleibt der Server gegebenenfalls gestoppt;
    ein sicherer Zustand ist Sache des Aufrufers. Ein Versuch pro Aufruf.
    """
    triggered, trigger = should_restart_server(statuses)
    if not triggered:
        return "not_triggered"

    if busy():
        emit("repair_blocked", action=ACTION_R1, reason="track_active")
        return "blocked"
    if not getattr(server, "requested_port", 0):
        emit("repair_blocked", action=ACTION_R1, reason="dynamic_port")
        return "blocked"
    prev_stop = getattr(server, "_repair_stop_thread", None)
    if prev_stop is not None and prev_stop.is_alive():
        # Ein frueherer Stop haengt noch: kein neuer Versuch, bis er zurueckgekehrt ist.
        emit("repair_blocked", action=ACTION_R1, reason="stop_hung")
        return "blocked"
    allowed, reason = budget.check(ACTION_R1)
    if not allowed:
        emit("repair_blocked", action=ACTION_R1, reason=reason)
        return "blocked"

    port_before = server.port
    entries_before = set(server.entries)
    emit("repair_start", action=ACTION_R1, trigger=trigger, port=port_before, entries=len(entries_before))

    def fail(why: str, **extra: Any) -> str:
        budget.record_attempt(ACTION_R1, succeeded=False)
        emit("repair_result", action=ACTION_R1, result="failed", reason=why, **extra)
        return "failed"

    if not _stop_with_timeout(server, stop_timeout_s):
        return fail("stop_timeout")
    try:
        server.start()
    except Exception as exc:  # noqa: BLE001
        return fail("start_error", error=str(exc))

    deadline = clock() + verify_timeout_s
    verified = False
    while True:
        res = verify(server)
        if (isinstance(res, dict) and res.get("status") == "ok"
                and server.port == port_before and set(server.entries) == entries_before):
            verified = True
            break
        if clock() >= deadline:
            break
        sleep(0.05)

    if not verified:
        _stop_with_timeout(server, stop_timeout_s)
        return fail("not_verified")

    budget.record_attempt(ACTION_R1, succeeded=True, trigger=trigger)
    emit("repair_result", action=ACTION_R1, result="success", port=port_before)
    return "success"


# --------------------------------------------------------------------------
# R3: UPnP-Dienst haengt (HTTP ok, UPnP error): frisches Renderer-Objekt
# --------------------------------------------------------------------------
ACTION_R3 = "R3_refresh_renderer"
TRIGGER_R3 = "upnp_error_http_ok"


def should_refresh_renderer(rounds: Any) -> tuple[bool, str]:
    """Ausloeser fuer R3: in den letzten zwei Runden HTTP 'ok' und UPnP 'error'.

    rounds: Liste von (http_status, upnp_status), neueste zuletzt.
    """
    if not isinstance(rounds, (list, tuple)) or len(rounds) < 2:
        return False, "not_triggered"
    last = list(rounds)[-2:]
    if all(isinstance(r, (list, tuple)) and len(r) == 2 and r[0] == "ok" and r[1] == "error" for r in last):
        return True, TRIGGER_R3
    return False, "not_triggered"


def refresh_renderer(
    player: Any,
    rounds: Any,
    *,
    budget: Any,
    emit: Callable[..., None],
    make_renderer: Callable[[str], Any],
    verify: Callable[[Any], dict],
) -> str:
    """Liest die Gerätebeschreibung neu, prueft das neue Renderer-Objekt und tauscht es erst dann aus.

    Der alte Renderer bleibt bis zur bestandenen Pruefung unveraendert (Rollback = nichts tauschen).
    Ein anderes Geraet (UDN verschieden) wird nie uebernommen. Ein Versuch pro Aufruf.
    Ergebnis: success | failed | blocked | not_triggered.
    """
    triggered, trigger = should_refresh_renderer(rounds)
    if not triggered:
        return "not_triggered"
    if player.track_active.is_set():
        emit("repair_blocked", action=ACTION_R3, reason="track_active")
        return "blocked"
    allowed, reason = budget.check(ACTION_R3)
    if not allowed:
        emit("repair_blocked", action=ACTION_R3, reason=reason)
        return "blocked"

    old_info = player.renderer.info
    emit("repair_start", action=ACTION_R3, trigger=trigger)

    def fail(why: str, **extra: Any) -> str:
        budget.record_attempt(ACTION_R3, succeeded=False)
        emit("repair_result", action=ACTION_R3, result="failed", reason=why, **extra)
        return "failed"

    try:
        new = make_renderer(old_info.location)
    except Exception as exc:  # noqa: BLE001
        return fail("description_error", error=str(exc))
    if getattr(new.info, "udn", None) != getattr(old_info, "udn", None):
        return fail("udn_mismatch")
    res = verify(new.info)
    if not (isinstance(res, dict) and res.get("status") == "ok"):
        return fail("not_verified")

    outcome = player.request_renderer_swap(new)
    budget.record_attempt(ACTION_R3, succeeded=True, trigger=trigger)
    emit("repair_result", action=ACTION_R3, result="success", applied=outcome)
    return "success"
