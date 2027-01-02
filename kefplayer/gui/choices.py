"""Local choices only. Never persist a stream address or playback command."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile


def stamp(path):
    p = Path(path).resolve(strict=True)
    if not p.is_file():
        raise ValueError("Keine Datei.")
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(262144), b""):
            h.update(chunk)
    return {"path": str(p), "sha256": h.hexdigest()}


def station_id(station):
    return hashlib.sha256(station.url.encode("utf-8")).hexdigest()


class Choices:
    def __init__(self, folder):
        self.file = folder.parent / "wiedergabe.json" if folder is not None else None
        self.values = {}
        self.error = False
        if self.file is None:
            return
        try:
            saved = json.loads(self.file.read_bytes())
            if not isinstance(saved, dict) or saved.get("version") != 1:
                raise ValueError
            for key in ("decoder", "profile"):
                if key in saved:
                    ref = saved[key]
                    if (not isinstance(ref, dict) or not isinstance(ref.get("path"), str)
                            or not Path(ref["path"]).is_absolute()
                            or not isinstance(ref.get("sha256"), str)
                            or len(ref["sha256"]) != 64):
                        raise ValueError
            self.values = saved
        except FileNotFoundError:
            pass
        except (ValueError, OSError, RecursionError):
            self.error = True

    def remember(self, **fields):
        self.values.update(fields, version=1)
        self.values = {k: v for k, v in self.values.items() if v is not None}
        if self.file is None:
            return True
        tmp = None
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.file.parent, delete=False) as f:
                tmp = Path(f.name)
                f.write(json.dumps(self.values).encode("utf-8"))
            os.replace(tmp, self.file)
            return True
        except OSError:
            return False
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
