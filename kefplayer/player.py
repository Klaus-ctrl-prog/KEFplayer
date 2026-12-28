"""Wiedergabe-Warteschlange: vorbereiten (optional filtern), bereitstellen, Renderer steuern,
protokollieren.

Gemessen und protokolliert wird pro Titel: gesendetes Format, Startverzoegerung (Play -> PLAYING),
Luecke zum Vorgaenger (Ende erkannt -> naechster PLAYING), Anfragen des Renderers an den
Medienserver.
Aufloesung dieser Zeiten = Abfrageintervall (poll_s).
"""

from __future__ import annotations

import re
import socket
import tempfile
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import soundfile as sf

from . import audio, dsp, upnp
from .processing import describe
from .mediaserver import MediaServer
from .runlog import RunLog

# Hochaufloesende, monotone Uhr fuer alle Laufzeitmessungen dieses Moduls (t_play, t_playing, now,
# t_end).
# time.monotonic() hat unter Windows mit CPython <= 3.12 nur 15,6 ms Aufloesung (GetTickCount64).
_clock = time.perf_counter

# F-14: Frist, die ein Renderer nach dem endgueltigen Ende der Radioquelle noch bekommt (Puffer
# ausspielen),
# bevor der Player ihn stoppt, wenn er weiter PLAYING meldet. Arbeitswert, nicht aus Messungen an
# der KEF.
EOF_GRACE_S = 15.0

AUDIO_EXTS = {".flac", ".wav", ".ogg", ".aif", ".aiff", ".mp3"}


def classify_error(exc: BaseException) -> str:
    """Grobe Fehlerkategorie fuer Renderer-Kommunikation (nur Einordnung des Symptoms, keine
    Ursachenbehauptung).
    """
    if isinstance(exc, upnp.UpnpError):
        if exc.code is not None:
            return "renderer_soap_fault"
        if exc.description.startswith("HTTP "):
            return "renderer_http_error"
        return "renderer_bad_response"
    reason = getattr(exc, "reason", None)
    if isinstance(exc, (TimeoutError, socket.timeout)) or isinstance(
        reason, (TimeoutError, socket.timeout)
    ):
        return "renderer_timeout"
    if isinstance(exc, OSError):
        return "renderer_unreachable"
    return "unknown"


TRANSIENT_CATEGORIES = ("renderer_timeout", "renderer_unreachable")


def classify_prepare_error(exc: BaseException) -> str:
    """Fehlerkategorie fuer das Vorbereiten einer Datei (Lesen, Filtern, Schreiben)."""
    if isinstance(exc, audio.AudioProcessError):
        return exc.category
    if isinstance(exc, (FileNotFoundError, PermissionError)):
        return "source_file_access"
    if isinstance(exc, sf.LibsndfileError):
        return "source_format"
    if isinstance(exc, OSError):
        return "file_io"
    return "processing_error"


def collect_files(paths) -> list[Path]:
    """Dateien und Ordner (rekursiv, nach Pfad sortiert) einsammeln."""
    out: list[Path] = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            out += sorted(
                (f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in AUDIO_EXTS),
                key=lambda f: str(f).lower(),
            )
        elif p.is_file():
            out.append(p)
        else:
            raise FileNotFoundError(f"Datei oder Ordner nicht gefunden: {p}")
    return out


def _safe(stem: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", stem)[:60] or "track"


@dataclass
class Track:
    path: Path
    title: str
    artist: str | None = None


def read_track(path: Path) -> Track:
    title, artist = path.stem, None
    try:
        with sf.SoundFile(str(path)) as f:
            title = f.title or title
            artist = f.artist or None
    except Exception:
        pass
    return Track(path, title, artist)


@dataclass
class Prepared:
    path: Path
    mime: str
    in_sink: bool | None
    info: audio.AudioInfo | None
    report: dict | None
    processing: str = "EQ unbekannt"


class Player:
    def __init__(
        self,
        renderer: upnp.Renderer,
        server: MediaServer,
        profile: dsp.Profile | None = None,
        *,
        fmt: str | None = None,
        bits: int | None = None,
        dither: bool = True,
        cache_dir: str | Path | None = None,
        log: RunLog | None = None,
        on_event=None,
        poll_s: float = 0.5,
        start_timeout_s: float = 20.0,
        serve_original_if_neutral: bool = True,
        plain_protocolinfo: bool = False,
        mime_override: str | None = None,
        end_tolerance_s: float = 2.0,
        fast_poll_s: float = 0.05,
        end_window_s: float = 3.0,
        retry_attempts: int = 3,
        retry_backoff_s: float = 0.5,
    ):
        self.renderer = renderer
        self.server = server
        self.profile = profile or dsp.Profile()
        self.fmt = fmt or "FLAC"
        self.bits = bits
        # Wer Format oder Bittiefe ausdruecklich verlangt, will eine Umwandlung, auch bei neutralem
        # Profil
        self.convert_requested = fmt is not None or bits is not None
        self.dither = dither
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.log = log or RunLog(None)
        self.on_event = on_event
        self.poll_s = poll_s
        self.start_timeout_s = start_timeout_s
        self.serve_original = serve_original_if_neutral
        self.plain = plain_protocolinfo
        self.mime_override = mime_override
        self.end_tolerance_s = end_tolerance_s
        # Schnell abfragen, solange auf den Start gewartet wird und kurz vor dem Titelende:
        # kleinere Luecke,
        # genauere Messwerte. Sonst genuegt das langsamere poll_s.
        self.fast_poll_s = min(fast_poll_s, poll_s)
        self.end_window_s = end_window_s
        # Begrenzte Wiederholung nur bei voruebergehenden Verbindungsfehlern (Timeout, nicht
        # erreichbar)
        self.retry_attempts = max(1, int(retry_attempts))
        self.retry_backoff_s = max(0.0, float(retry_backoff_s))
        self.sink_mimes: list[str] = []
        self.stop_on_disconnect = False
        self._stop = threading.Event()
        self.track_active = (
            threading.Event()
        )  # gesetzt waehrend der gesamten Renderer-Wiedergabesitzung
        self._skip = threading.Event()
        self._pause = threading.Event()
        self._cache: Path | None = None
        self._own_cache = False

    # ---- Steuerung (aus anderen Threads aufrufbar) -------------------------
    def skip(self) -> None:
        self._skip.set()

    def stop(self) -> None:
        self._stop.set()

    def toggle_pause(self) -> None:
        self._pause.set()

    def _call(self, action: str, fn, *args, attempts: int | None = None):
        """Renderer-Aufruf mit begrenzter Wiederholung (Backoff 1x, 2x, 4x ...) nur bei
        Timeout/Nichterreichbarkeit.
        SOAP-Fehler und HTTP-Fehler des Renderers werden nicht wiederholt (deterministisch).
        Waehrend ein Stopp
        angefordert ist, wird nicht wiederholt (ausser beim Stop selbst). Der letzte Fehler wird
        unveraendert gereicht."""
        n = max(1, attempts if attempts is not None else self.retry_attempts)
        for k in range(1, n + 1):
            try:
                result = fn(*args)
            except (upnp.UpnpError, OSError) as e:
                cat = classify_error(e)
                if (
                    k >= n
                    or cat not in TRANSIENT_CATEGORIES
                    or (action != "stop" and (self._stop.is_set() or self._skip.is_set()))
                ):
                    raise
                wait = self.retry_backoff_s * 2 ** (k - 1)
                self._emit(
                    "renderer_retry",
                    action=action,
                    attempt=k,
                    of=n,
                    category=cat,
                    error=str(e),
                    wait_s=wait,
                )
                if action == "stop":
                    time.sleep(wait)
                elif self._stop.wait(wait) or self._skip.is_set():
                    raise
                continue
            if k > 1:
                self._emit("renderer_recovered", action=action, attempts=k)
            return result

    def emit(self, event: str, **kw) -> None:
        """Ereignis ueber denselben Weg senden wie der Player selbst (RunLog und Rueckruf)."""
        self._emit(event, **kw)

    def _emit(self, event: str, **kw) -> None:
        rec = self.log.write(event, **kw)
        if self.on_event:
            self.on_event(rec)

    # ---- Ablauf -------------------------------------------------------------
    def play_queue(self, paths) -> list[dict]:
        tracks = [read_track(Path(p)) for p in paths]
        results: list[dict] = []
        tmp = None
        if self.cache_dir is None:
            tmp = tempfile.TemporaryDirectory(prefix="kefplayer_", ignore_cleanup_errors=True)
            self._cache, self._own_cache = Path(tmp.name), True
        else:
            self._cache, self._own_cache = self.cache_dir, False
        # Wiedergabestart mit HealthMonitor/LiveProbe synchronisieren.
        with upnp.RENDERER_LOCK:
            self.track_active.set()
        try:
            self._emit(
                "queue_start",
                tracks=[str(t.path) for t in tracks],
                profile=self.profile.to_dict(),
                profile_neutral=self.profile.is_neutral(),
                renderer=self.renderer.info.friendly_name,
                poll_s=self.poll_s,
            )
            self._load_sink()
            with ThreadPoolExecutor(max_workers=1) as pool:
                futs: dict[int, Future[Prepared]] = {}

                def submit(k: int) -> None:
                    if k < len(tracks) and k not in futs:
                        futs[k] = pool.submit(self._prepare, k, tracks[k])

                submit(0)
                prev_end = None
                for i, tr in enumerate(tracks):
                    if self._stop.is_set():
                        break
                    submit(i + 1)  # naechsten Titel waehrend der Wiedergabe vorbereiten
                    try:
                        prep = futs[i].result()
                    except Exception as e:  # noqa: BLE001 - jede Ursache protokollieren, Warteschlange laeuft weiter
                        res: dict = {
                            "index": i,
                            "path": str(tr.path),
                            "end_reason": "prepare_error",
                            "error": str(e),
                            "error_category": classify_prepare_error(e),
                        }
                        self._emit("track_end", **res)
                        results.append(res)
                        continue
                    if (
                        self._stop.is_set()
                    ):  # F-08: Stopp waehrend der Vorbereitung: den Renderer gar nicht erst starten
                        if self._own_cache and prep.report is not None:
                            self._remove(prep.path)
                        break
                    res = self._play_one(i, tr, prep, prev_end)
                    prev_end = res.pop("_t_end", None)
                    results.append(res)
                    if self._own_cache and prep.report is not None:
                        self._remove(prep.path)
                    if (self.stop_on_disconnect
                            and res.get("error_category") in TRANSIENT_CATEGORIES):
                        break
        finally:
            with upnp.RENDERER_LOCK:
                self.track_active.clear()
            try:
                self._emit(
                    "queue_end", played=len(results), reasons=[r.get("end_reason") for r in results]
                )
            finally:
                if tmp:
                    tmp.cleanup()
        return results

    def _load_sink(self) -> None:
        self.sink_mimes = []
        try:
            infos = self.renderer.sink_protocol_infos()
        except (upnp.UpnpError, OSError) as e:
            self._emit("sink_unavailable", error=str(e))
            return
        mimes: list[str] = []
        for entry in infos:
            parts = entry.split(":", 3)
            if len(parts) != 4 or parts[0].strip().lower() not in ("http-get", "*"):
                continue
            mime = parts[2].strip()
            if mime and (mime == "*" or "/" in mime) and mime not in mimes:
                mimes.append(mime)
        self.sink_mimes = mimes
        self._emit("sink", protocol_infos=infos, mimes=mimes)

    def _prepare(self, i: int, track: Track) -> Prepared:
        profile = self.profile
        if profile.is_neutral() and self.serve_original and not self.convert_requested:
            path, report = track.path, None
            processing = "ohne EQ · Datei unverändert"
        else:
            if self._cache is None:
                raise RuntimeError("Kein Arbeitsordner für die Audiokonvertierung")
            report = audio.process_file(
                track.path,
                self._cache,
                profile,
                fmt=self.fmt,
                bits=self.bits,
                dither=self.dither,
                stem=f"{i:03d}_{_safe(track.path.stem)}",
                classify_errors=True,
            )
            path = Path(report["dst"])
            processing = describe(
                profile, report["preamp_db"], report["delay_samples"], report["guard_gain_db"]
            )
            self._emit(
                "track_processed",
                index=i,
                true_peak=report.get("true_peak"),
                **{
                    k: report[k]
                    for k in (
                        "src",
                        "preamp_db",
                        "peak_in_dbfs",
                        "peak_out_dbfs",
                        "guard_gain_db",
                        "warnings",
                        "elapsed_s",
                    )
                },
            )
        try:
            info = audio.probe(path)
        except audio.InvalidWave as exc:
            raise audio.AudioProcessError("source_format", str(exc)) from exc
        except Exception:  # noqa: BLE001 - z. B. Format, das libsndfile nicht liest; wird dann unveraendert gereicht
            info = None
        if report is None and info is not None and info.subtype in ("FLOAT", "DOUBLE"):
            audio.check_float_original(path)
        if self.mime_override:
            mime, in_sink = self.mime_override, None
        else:
            mime, in_sink = upnp.pick_mime(
                path.suffix, self.sink_mimes, info.format if info else None
            )
        return Prepared(path, mime, in_sink, info, report, processing)

    def _remove(self, path: Path) -> None:
        """Temporaere Datei loeschen. Schlaegt das fehl (unter Windows z. B. durch Virenscanner
        oder noch
        offene Verbindung), bleibt die Datei bis zum Aufraeumen am Ende liegen und die
        Warteschlange laeuft weiter."""
        try:
            Path(path).unlink(missing_ok=True)
        except OSError as e:
            self._emit("cleanup_failed", path=str(path), error=str(e))

    def _safe_stop(self) -> dict:
        """Fehlschläge haben Vorrang vor dem ursprünglich angeforderten Ende."""
        try:
            self._call("stop", self.renderer.stop, attempts=min(2, self.retry_attempts))
        except (upnp.UpnpError, OSError) as e:
            self._stop.set()  # Auch nach Skip, Zeitablauf oder Fehler keinen Folgetitel starten.
            self._emit("stop_failed", error=str(e))
            return {"end_reason": "stop_unconfirmed", "stop_error": str(e)}
        return {}

    def _cancel_start(self) -> str | None:
        if self._stop.is_set():
            return "stopped"
        if self._skip.is_set():
            self._skip.clear()
            return "skipped"
        return None

    def _start_and_wait(
        self, url: str, didl: str, duration: float | None, processing: str,
        *, live: bool = False, source_done=None,
    ) -> dict:
        with upnp.RENDERER_LOCK:
            if reason := self._cancel_start():
                return {"end_reason": reason}
            try:
                self._call("set_uri", self.renderer.set_uri, url, didl)
                if reason := self._cancel_start():
                    return {"end_reason": reason, **self._safe_stop()}
                t_play = _clock()
                self._call("play", self.renderer.play)
            except (upnp.UpnpError, OSError):
                # Ein Überspringen während der Wiederholung gilt nur für diesen Titel.
                self._skip.clear()
                raise
        if live:
            return self._wait(t_play, duration, processing, live=True, source_done=source_done)
        return self._wait(t_play, duration, processing)

    def play_stream(
        self, opener, mime: str, ext: str, title: str, source: str, *, source_done=None,
        processing: str = "EQ unbekannt",
    ) -> dict:
        """Live-Stream (Radio) ueber den Medienserver abspielen. ``source`` ist bereits maskiert.

        Kein Titelende und keine Zeitgrenze: Ende durch stop(), Fehler oder Stopp des Renderers.
        ``source_done``: optionaler Rueckruf, der True liefert, wenn die Quelle endgueltig beendet
        und leer ist. Meldet
        der Renderer danach laenger als ``EOF_GRACE_S`` weiter PLAYING, stoppt der Player ihn
        (end_reason "source_ended").
        """
        with upnp.RENDERER_LOCK:
            self.track_active.set()
        try:
            url, token = self.server.register_stream(opener, mime, name=f"{_safe(title)}{ext}")
            try:  # F-01: ab hier muss jeder Fehler die Registrierung wieder entfernen
                didl = upnp.build_didl(title, url, mime, plain=self.plain, live=True)
                res: dict = {"title": title, "source": source, "mime": mime, "live": True}
                self._emit("stream_start", **res)
            except BaseException:
                self.server.unregister_stream(token)
                raise
            try:
                res.update(self._start_and_wait(
                    url, didl, None, processing, live=True, source_done=source_done
                ))
            except (upnp.UpnpError, OSError) as e:
                res.update(
                    {"end_reason": "error", "error": str(e), "error_category": classify_error(e)}
                )
                res.update(self._safe_stop())
            except BaseException:
                self._safe_stop()
                self.server.unregister_stream(token)
                raise
            res.pop("_t_playing", None)
            res.pop("_t_end", None)
            res["requests"] = [
                {k: r[k] for k in ("client", "method", "range", "status", "bytes_sent")}
                for r in self.server.requests_for(token)
            ]
            self.server.unregister_stream(token)
            if res.get("end_reason") == "never_started":
                res["error_category"] = (
                    "renderer_fetched_no_play" if res["requests"] else "renderer_never_fetched"
                )
            self._emit("stream_end", **res)
            return res
        finally:
            with upnp.RENDERER_LOCK:
                self.track_active.clear()

    def _play_one(self, i: int, track: Track, prep: Prepared, prev_end: float | None) -> dict:
        info = prep.info
        duration = info.duration_s if info else None
        ext = (upnp.ext_for_format(info.format) if info else None) or prep.path.suffix.lower()
        name = f"{i:03d}_{_safe(track.path.stem)}{ext}"
        url, token = self.server.register(prep.path, prep.mime, name=name)
        # F-01: DIDL, Dateigroesse und Start-Rueckruf duerfen die Registrierung nicht zurueckhalten
        try:
            didl = upnp.build_didl(
                track.title, url, prep.mime,
                artist=track.artist,
                duration_s=duration,
                samplerate=info.samplerate if info else None,
                channels=info.channels if info else None,
                bits=info.bits if info else None,
                size=prep.path.stat().st_size,
                plain=self.plain,
            )
            res: dict = {
                "index": i,
                "path": str(track.path),
                "served": str(prep.path),
                "processed": prep.report is not None,
                "mime": prep.mime,
                "mime_in_sink": prep.in_sink,
                "served_format": info.to_dict() if info else None,
            }
            if prep.in_sink is False:
                res["format_advice"] = upnp.format_advice(prep.mime, self.sink_mimes)
            self._emit("track_start", **res)
        except BaseException:
            self.server.unregister(token)
            raise
        try:
            res.update(self._start_and_wait(url, didl, duration, prep.processing))
        except (upnp.UpnpError, OSError) as e:
            res.update(
                {"end_reason": "error", "error": str(e), "error_category": classify_error(e)}
            )
            res.update(self._safe_stop())
        except BaseException:
            self._safe_stop()
            self.server.unregister(token)
            raise
        t_playing = res.pop("_t_playing", None)
        if t_playing is not None and prev_end is not None:
            res["gap_before_s"] = round(t_playing - prev_end, 3)
        res["requests"] = [
            {k: r[k] for k in ("client", "method", "range", "status", "bytes_sent")}
            for r in self.server.requests_for(token)
        ]
        self.server.unregister(token)
        if res.get("end_reason") == "never_started":
            # Einordnung aus vorhandenen Daten: hat der Renderer die Datei beim Medienserver
            # ueberhaupt angefragt?
            res["error_category"] = (
                "renderer_fetched_no_play" if res["requests"] else "renderer_never_fetched"
            )
        elif res.get("end_reason") == "timeout":
            res["error_category"] = "playback_timeout"
        self._emit("track_end", **{k: v for k, v in res.items() if k != "_t_end"})
        return res

    def _wait(
        self, t_play: float, duration: float | None, processing: str = "EQ unbekannt",
        *, live: bool = False, source_done=None
    ) -> dict:
        r = self.renderer
        eof_since: float | None = None
        t_playing: float | None = None
        last_pos: float | None = None
        paused_total = 0.0
        paused_since: float | None = None
        displayed_state = ""
        progress_at = 0.0
        start_at = 0.0
        reserve = max(10.0, 4 * self.poll_s)
        errors = 0
        max_wall = float("inf") if live else (duration * 2 + 60 if duration else 3600.0)

        def finish(reason: str, **extra) -> dict:
            # Nur beim regulären Ende meldet das Gerät selbst den Stillstand.
            if reason != "ended":
                extra.update(self._safe_stop())
            t_end = _clock()
            out = {
                "end_reason": reason,
                "startup_delay_s": round(t_playing - t_play, 3) if t_playing is not None else None,
                "wall_s": round(t_end - t_play, 3),
                "last_position_s": last_pos,
                "ended_early": bool(
                    reason == "ended" and duration and last_pos is not None
                    and last_pos < duration - max(self.end_tolerance_s, 3 * self.poll_s)
                ),
                "_t_playing": t_playing,
                "_t_end": t_end,
            }
            out.update(extra)
            return out

        while True:
            now = _clock()
            if self._stop.is_set():
                return finish("stopped")
            if self._skip.is_set():
                self._skip.clear()
                return finish("skipped")
            state = ""
            pos = None
            try:
                # Die zwei Statusabfragen gehoeren zusammen; LiveProbe darf zwischen
                # Poll-Runden zugreifen, aber nicht zwischen Position und Transportstatus.
                with upnp.RENDERER_LOCK:
                    if self._stop.is_set() or self._skip.is_set():
                        continue
                    if self._pause.is_set():
                        self._pause.clear()
                        state = r.transport_state()
                        if self._stop.is_set() or self._skip.is_set():
                            continue
                        if state == "PLAYING":
                            r.pause()
                        elif state == "PAUSED_PLAYBACK":
                            r.play()
                    # Erst Position, dann Status: Nur wenn der Status danach noch PLAYING ist, war
                    # die Position
                    # gueltig. Umgekehrt liefert ein Renderer, der zwischen den zwei Abfragen
                    # stoppt, Position 0
                    # und das Titelende wuerde faelschlich als "zu frueh" gemeldet.
                    try:
                        pos = r.position_s()
                    except upnp.UpnpError:
                        pos = None  # manche Renderer melden ausserhalb von PLAYING einen Fehler
                    state = r.transport_state()
                    if self._stop.is_set() or self._skip.is_set():
                        continue
                    if state == "PAUSED_PLAYBACK" and t_playing is not None:
                        if paused_since is None:
                            paused_since = now
                    elif paused_since is not None:
                        paused_total += now - paused_since
                        paused_since = None
                    if state == "PLAYING":
                        if t_playing is None:
                            t_playing = _clock()
                            start_at = progress_at = t_playing
                        if pos is not None:
                            if pos != last_pos:
                                progress_at = now - paused_total
                            last_pos = pos
                    elif state in ("STOPPED", "NO_MEDIA_PRESENT") and t_playing is not None:
                        return finish("ended")
                errors = 0
            except (upnp.UpnpError, OSError) as e:
                errors += 1
                if errors >= 5:
                    return finish("error", error=str(e), error_category=classify_error(e))
            else:
                if state in ("PLAYING", "PAUSED_PLAYBACK") and state != displayed_state:
                    displayed_state = state
                    prefix = "Spielt" if state == "PLAYING" else "Pausiert"
                    sep = " · " if processing == "EQ unbekannt" else " "
                    self._emit("processing", text=prefix + sep + processing)
            if source_done is not None and live:
                try:
                    done = bool(source_done())
                except Exception:  # noqa: BLE001 - ein fehlerhafter Rueckruf darf die Wiedergabe nicht beenden
                    done = False
                if not done:
                    eof_since = None
                elif eof_since is None:
                    eof_since = now
                elif now - eof_since >= EOF_GRACE_S:
                    return finish("source_ended")
            elapsed = (
                now
                - t_play
                - paused_total
                - ((now - paused_since) if paused_since is not None else 0.0)
            )
            if t_playing is None and elapsed > self.start_timeout_s:
                return finish("never_started")
            if elapsed > max_wall:
                return finish("timeout")
            # Nur bestätigter Stillstand am bekannten Ende einer Datei. Pausen zählen nicht.
            active = now - paused_total
            if (
                not live and duration and duration > 0 and t_playing is not None
                and not errors and state == "PLAYING" and pos is not None
                and pos >= duration - self.end_window_s
                and active - start_at >= duration + reserve
                and active - progress_at >= reserve
            ):
                return finish("timeout", error=(
                    "Gerät meldet am Titelende weiter Wiedergabe ohne Fortschritt. "
                    "Wiedergabe dieses Titels abgebrochen."
                ))
            near_end = (
                duration is not None
                and last_pos is not None
                and last_pos >= duration - self.end_window_s
            )
            time.sleep(self.fast_poll_s if (t_playing is None or near_end) else self.poll_s)
