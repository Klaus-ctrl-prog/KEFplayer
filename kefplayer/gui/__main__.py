"""Start per ``python -m kefplayer.gui`` (Entwurf).

Optionen nur fuer die Sichtpruefung unter Windows:
  --no-dpi    keinen DPI-Awareness-Aufruf (zum Vergleich der Darstellung)
  --selftest  Fenster unsichtbar pruefen, Tk-/Bildschirmdaten ausgeben, beenden
"""

from __future__ import annotations

import argparse
import sys


def _set_dpi_awareness() -> str:
    """Unter Windows vor dem ersten Tk-Fenster aufrufen. Wirkung am ASUS noch zu pruefen.
    Rueckgabe: Beschreibung.
    """
    if sys.platform != "win32":
        return "nicht Windows: kein Aufruf"
    try:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # system DPI aware
            return "shcore.SetProcessDpiAwareness(1)"
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()
            return "user32.SetProcessDPIAware()"
    except Exception as e:  # noqa: BLE001 - nie am Start scheitern
        return f"fehlgeschlagen: {type(e).__name__}: {e}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="RoomEQ-Player", description="RoomEQ-Player GUI")
    ap.add_argument(
        "--no-dpi", action="store_true", help="keinen DPI-Awareness-Aufruf (nur Windows)"
    )
    ap.add_argument(
        "--selftest", action="store_true", help="Fenster unsichtbar prüfen, Daten ausgeben, beenden"
    )
    from .inbox import Inbox, song
    from .appearance import preference

    ap.add_argument("--queue", type=song, metavar="FLAC",
                    help="Eine lokale FLAC-Datei laden, ohne Wiedergabe")
    args = ap.parse_args(argv)
    inbox = None
    args.handoff_note = ''
    try:
        if sys.platform == "win32" and not args.selftest:
            try:
                inbox = Inbox(preference().parent / "Explorer")
            except (OSError, ValueError):
                args.handoff_note = "Explorer-Übergabe aus. Lokaler Ordner nicht verfügbar."
            if inbox is not None and not inbox.primary:
                if args.queue is not None:
                    inbox.send(args.queue)
                    print("Datei an das offene Fenster übergeben.")
                else:
                    from tkinter import messagebox

                    messagebox.showinfo("RoomEQ-Player", "RoomEQ-Player ist schon offen.")
                return 0
        return _window(args, inbox)
    except (OSError, ValueError) as exc:
        print(f"Kein Start. {exc}", file=sys.stderr)
        return 2
    finally:
        if inbox is not None:
            inbox.close()


def _window(args, inbox):
    try:
        import tkinter as tk
    except ImportError as e:
        print(
            f"tkinter nicht verfügbar ({e}). Bei python.org-Installationen ist es enthalten; "
            "bei Linux Paket python3-tk installieren.",
            file=sys.stderr,
        )
        return 2
    from .appearance import preference
    from .controller import Controller
    from .fenster import hide_test_window
    from .view_main import MainWindow

    dpi = "übersprungen (--no-dpi)" if args.no_dpi else _set_dpi_awareness()
    root = tk.Tk()
    root.withdraw()
    if args.selftest:
        hide_test_window(root)
    folder = None if args.selftest else preference().parent / "discovery"
    win = MainWindow(root, Controller(auto_folder=folder))
    if args.handoff_note:
        win._log(args.handoff_note)
    if args.queue is not None:
        if args.selftest:
            from .offline_test import queue_check
            queue_check(win.c, args.queue)
        else:
            win.c.add_paths([args.queue])
    if inbox is not None:
        def consume():
            if win.shutdown_ok is not None:
                return
            inbox.poll(win.c.add_paths, win._log)
            root.after(250, consume)

        root.after_idle(consume)
    root.deiconify()
    if not args.selftest:
        root.after_idle(win.on_search)
    if args.selftest:
        from .offline_test import radio_check
        radio_check()
        root.update()
        print(f"Python {sys.version.split()[0]} auf {sys.platform}")
        print(
            f"Tk {root.tk.call('info', 'patchlevel')}; tk scaling "
            f"{float(root.tk.call('tk', 'scaling')):.3f} "
            f"(96 dpi = 1.333)"
        )
        print(f"DPI-Aufruf: {dpi}")
        print(
            f"Bildschirm {root.winfo_screenwidth()}x{root.winfo_screenheight()} Pixel; "
            f"Fenster {root.winfo_width()}x{root.winfo_height()} bei "
            f"+{root.winfo_x()}+{root.winfo_y()}"
        )
        root.after(1500, win.on_close)
    root.mainloop()
    if win.shutdown_ok is False:
        print("Hinweis: Nicht alle Vorgänge endeten rechtzeitig.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
