"""Bounded polling for one local resource. No actions on audio or devices."""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import stat
import time


class Warten(Exception):
    """Expected incomplete input. No result has been committed."""


class Halt(Exception):
    pass


def aktiv(stopp):
    if stopp.is_set():
        raise Halt("Stopp / Stopped")


def lokal_datei(p):
    p = Path(p).absolute()
    for part in (*reversed(p.parents), p):
        try:
            st = part.lstat()
        except FileNotFoundError:
            break
        if (
            stat.S_ISLNK(st.st_mode)
            or getattr(st, "st_file_attributes", 0) & 1024
            or (
                not stat.S_ISDIR(st.st_mode)
                and (part != p or st.st_nlink != 1 or not stat.S_ISREG(st.st_mode))
            )
        ):
            raise ValueError("Pfad umgeleitet / Redirected path")
    return p


@contextmanager
def exklusiv(ablage, name):
    """OS releases the lock on process exit. A leftover file never authorizes a run."""
    basis = lokal_datei(ablage)
    basis.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(name.encode("utf8")).hexdigest()
    with lokal_datei(basis / (key + ".lock")).open("a+b") as f:
        try:
            if os.name == "nt":
                import msvcrt

                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            raise RuntimeError("Bereits aktiv oder gesperrt / Already in use") from e
        yield key


def lauf(
    ablage,
    name,
    arbeit,
    stopp,
    melden,
    *,
    anzahl=360,
    pause=10,
    uhr=time.monotonic,
    warte=None,
    einmal=False,
):
    """One log record per check. A second consecutive identical error stops the run."""
    if not 1 <= anzahl <= 360 or not 1 <= pause <= 60:
        raise ValueError("Grenzen / Limits")
    start = uhr()
    ende = start + (60 if einmal else min(3600, anzahl * pause))
    davor = fehler = None
    aktiv(stopp)
    with exklusiv(ablage, name) as key:
        log = lokal_datei(ablage / (key + ".jsonl"))
        with log.open("a", encoding="utf-8", newline="\n") as f:
            for nr in range(1, anzahl + 1):
                if uhr() >= ende:
                    break
                try:
                    aktiv(stopp)
                    grund = arbeit(stopp)
                    code, fehler = "ok", None
                except Halt as e:
                    code, grund = "stopp", str(e)
                except Warten as e:
                    code, grund, fehler = "offen", str(e), None
                except Exception as e:
                    grund = (
                        str(e) if isinstance(e, (ValueError, RuntimeError)) else type(e).__name__
                    )
                    typ = (type(e).__name__, str(e))
                    code = "abbruch" if fehler == typ else "fehler"
                    fehler = typ
                eintrag = dict(
                    zeit=datetime.now(timezone.utc).isoformat(), nr=nr, status=code, grund=grund
                )
                f.write(json.dumps(eintrag, ensure_ascii=False) + "\n")
                f.flush()
                if (code, grund) != davor:
                    melden(code, grund)
                    davor = code, grund
                if code in ("abbruch", "stopp") or (code == "ok" and einmal):
                    return code
                if stopp.is_set():
                    return "stopp"
                if nr < anzahl and (warte or stopp.wait)(min(pause, max(0, ende - uhr()))):
                    return "stopp"
    melden("ende", "Zeitlimit erreicht / Time limit reached")
    return "ende"
