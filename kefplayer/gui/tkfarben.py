"""Local Tk styling. Native dialogs and Windows high contrast take precedence."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk


def apply(root: tk.Tk, p: dict[str, str]) -> None:
    if p["base"].startswith("System"):
        return
    s = ttk.Style(root)
    if s.theme_use() != "clam":
        s.theme_use("clam")
    base, field, text = p["base"], p["field"], p["text"]
    main, ink, button = p["main"], p["ink"], p["button"]
    root.configure(background=base)
    s.configure(".", background=base, foreground=text, fieldbackground=field,
                bordercolor=p["edge"], lightcolor=base, darkcolor=base,
                troughcolor=field, arrowcolor=text, focuscolor=p["focus"],
                selectbackground=main, selectforeground=ink, insertcolor=text)
    s.map(".", foreground=[("disabled", p["muted"])])
    for name, bg, fg in (("TButton", button, text), ("Treeview.Heading", button, text),
                         ("Main.TButton", main, ink), ("Stop.TButton", p["stop"], p["bright"])):
        s.configure(name, background=bg, foreground=fg, lightcolor=bg, darkcolor=bg,
                    focuscolor=fg, bordercolor=p["edge"])
        s.map(name, background=[("disabled", field), ("pressed", field), ("active", bg)],
              foreground=[("disabled", p["muted"]), ("pressed", text), ("active", fg)],
              bordercolor=[("focus", p["focus"]), ("active", fg)],
              lightcolor=[("focus", fg), ("active", fg)], darkcolor=[("active", fg)])
    for name in ("TCheckbutton", "TRadiobutton"):
        s.configure(name, indicatorbackground=field, indicatorforeground=text)
        s.map(name, background=[("active", field)], indicatorbackground=[("selected", main)],
              indicatorforeground=[("selected", ink)])
    for name in ("TCombobox", "TEntry", "Treeview"):
        s.configure(name, foreground=text, background=field, fieldbackground=field)
        s.map(name, fieldbackground=[("readonly", field), ("disabled", field)],
              background=[("selected", main), ("active", button), ("readonly", field)],
              foreground=[("disabled", p["muted"]), ("selected", ink), ("readonly", text)],
              selectbackground=[("!focus", field), ("focus", main)],
              selectforeground=[("!focus", text), ("focus", ink)],
              bordercolor=[("focus", p["focus"])], arrowcolor=[("disabled", p["muted"])])
    for axis in ("Horizontal", "Vertical"):
        name = axis + ".TScrollbar"
        s.configure(name, background=button, troughcolor=field, arrowcolor=text)
        s.map(name, background=[("pressed", field), ("active", button)])
    options = dict(background=field, foreground=text, selectBackground=main,
                   selectForeground=ink, highlightColor=p["focus"])
    for option, value in options.items():
        root.option_add("*TCombobox*Listbox." + option, value)
