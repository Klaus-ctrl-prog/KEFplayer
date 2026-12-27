"""Keep the colour preference separate from profiles and playback logs."""
from __future__ import annotations

import os
import tkinter as tk
from pathlib import Path

from . import farben, tkfarben


def preference() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CONFIG_HOME")
    return (Path(base) if base else Path.home() / ".config") / "RoomEQ Player" / "theme.txt"


def is_light() -> bool:
    try:
        return preference().read_bytes().strip() == b"light"
    except (OSError, RuntimeError):
        return False


def remember(light: bool) -> bool:
    try:
        path = preference()
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(b"light" if light else b"dark")
        return True
    except (OSError, RuntimeError):
        return False


def apply(win) -> None:
    p = farben.palette(win.light)
    system = p["base"].startswith("System")
    tkfarben.apply(win.root, p)
    if not hasattr(win, "theme_button"):
        return
    win.theme_button.configure(text="Windows-Kontrast" if system else
                               ("Dunkel / Hell (hell)" if win.light else "Dunkel / Hell (dunkel)"))
    if system:
        win.theme_button.state(["disabled"])
        return
    for w in (win.log_text, win.warn_text):
        w.configure(background=p["field"], foreground=p["text"], insertbackground=p["text"],
                    highlightcolor=p["focus"], highlightbackground=p["base"],
                    selectbackground=p["main"], selectforeground=p["ink"])
    # Windows can cache a combobox popdown after it has been opened once.
    try:
        popup = win.combo.tk.call("ttk::combobox::PopdownWindow", str(win.combo))
        win.combo.tk.call(str(popup) + ".f.l", "configure", "-background", p["field"],
                          "-foreground", p["text"], "-selectbackground", p["main"],
                          "-selectforeground", p["ink"])
    except tk.TclError:
        # Some native themes have no Tk listbox in the popdown.
        pass
