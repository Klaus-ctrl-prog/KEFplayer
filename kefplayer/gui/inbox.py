"""User-local FLAC queue. No network listener, serialized commands or autoplay."""
from __future__ import annotations

from contextlib import contextmanager
import ctypes
from pathlib import Path
import re
import secrets
import stat
import sys


def local(path: Path) -> None:
    # Reject UNC/device names, mapped shares, alternate streams and reparse points
    # before opening the file. Explorer handoff is for locally stored songs only.
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("Absoluter lokaler Pfad erforderlich.")
    if sys.platform == "win32":
        if (not re.fullmatch("[a-zA-Z]:", path.drive) or ":" in str(path)[2:]
                or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3)):
            raise ValueError("Lokales Laufwerk erforderlich.")
    for item in (*reversed(path.parents), path):
        s = item.lstat()
        if stat.S_ISLNK(s.st_mode) or getattr(s, "st_file_attributes", 0) & 1024:
            raise ValueError("Keine Verknüpfungen oder umgeleiteten Ordner.")


def song(value: str) -> Path:
    try:
        return _song(value)
    except OSError as exc:
        raise ValueError("Lokale FLAC-Datei nicht lesbar.") from exc


def _song(value: str) -> Path:
    import soundfile as sf

    if not value or len(value.encode("utf-8")) > 32768 or any(ord(c) < 32 for c in value):
        raise ValueError("Ungültiger Dateiname.")
    p = Path(value)
    if p.suffix.lower() != ".flac":
        raise ValueError("Nur FLAC.")
    local(p)
    if not stat.S_ISREG(p.stat().st_mode):
        raise ValueError("Eine einzelne Datei wählen.")
    with p.open("rb") as f:
        if f.read(4) != b"fLaC":
            raise ValueError("FLAC-Kopf fehlt.")
        f.seek(0)
        try:
            info = sf.info(f)
        except RuntimeError as exc:
            raise ValueError("FLAC nicht lesbar.") from exc
    if info.format != "FLAC" or info.frames < 1:
        raise ValueError("Keine lesbare FLAC-Datei.")
    return p


@contextmanager
def _guard(file):
    # Short critical section across processes, separate from the lifetime lock.
    if sys.platform == "win32":
        import msvcrt

        file.seek(1)
        msvcrt.locking(file.fileno(), msvcrt.LK_LOCK, 1)
        try:
            yield
        finally:
            file.seek(1)
            msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        yield


def _claim(file):
    if sys.platform == "win32":
        import msvcrt

        try:
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            if exc.errno != 13:
                raise
            return False
    else:
        import fcntl

        try:
            fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
    return True


class Inbox:
    """One owner per local Windows profile. Old sessions are never replayed."""

    def __init__(self, folder: Path):
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        local(folder)
        self.folder = folder
        lock = folder / "window.lock"
        if lock.exists():
            local(lock)
        self.file = lock.open("a+b", buffering=0)
        self.token = ""
        try:
            with _guard(self.file):
                self.primary = _claim(self.file)
                if self.primary:
                    self.token = secrets.token_hex(16)
                    self.file.truncate(2)
                    self.file.write(self.token.encode("ascii"))
                else:
                    self.file.seek(2)
                    self.token = self.file.read(33).decode("ascii")
                    if not re.fullmatch("[a-f0-9]{32}", self.token):
                        raise OSError("Übergabe vorübergehend nicht möglich.")
        except BaseException:
            self.file.close()
            raise

    def send(self, item: Path):
        if self.primary:
            raise ValueError("Eigenes Fenster")
        data = str(song(str(item))).encode("utf-8")
        with _guard(self.file):
            self.file.seek(2)
            if self.file.read(33) != self.token.encode("ascii") or _claim(self.file):
                raise OSError("Das erste Fenster wurde geschlossen.")
            # Windows wall-clock timestamps can tie across rapid Explorer clicks.
            numbers = [int(p.name[33:53]) for p in self.folder.glob(self.token + "-*.flacpath")
                       if re.fullmatch(r"[a-f0-9]{32}-[0-9]{20}-[a-f0-9]{16}\.flacpath", p.name)]
            n = max(numbers, default=0) + 1
            name = f"{self.token}-{n:020d}-{secrets.token_hex(8)}.flacpath"
            dest = self.folder / name
            with dest.open("xb") as f:
                f.write(data)

    def poll(self, add, error):
        if not self.primary:
            return
        pattern = self.token + "-*.flacpath"
        for p in sorted(self.folder.glob(pattern))[:16]:
            try:
                with _guard(self.file):
                    local(p)
                    if not stat.S_ISREG(p.stat().st_mode):
                        raise ValueError("Unerwartete Übergabe.")
                    with p.open("rb") as f:
                        raw = f.read(32769)
                    p.unlink()
                if len(raw) > 32768:
                    raise ValueError("Zu lange Übergabe.")
                add([song(raw.decode("utf-8"))])
            except (OSError, ValueError, RuntimeError):
                error("Explorer-Datei abgelehnt. Bitte lokale FLAC-Datei prüfen.")

    def close(self):
        self.file.close()
