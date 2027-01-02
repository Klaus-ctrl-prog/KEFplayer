"""Local radio favourites in the existing window. No selection-triggered playback."""

from collections import Counter
from tkinter import ttk
import tkinter as tk

from . import controller as ctl
from .choices import stamp, station_id


class RadioTab:
    def __init__(self, win, nav, parent, file_panels):
        self.win = win
        self.c = win.c
        self.model = win.c.radio
        self.file_panels = file_panels
        self.visible = False
        self.show_reasons = False
        self.rendered = None
        self.files = ttk.Button(nav, text="Dateien", command=lambda: self.switch(False))
        self.radio = ttk.Button(nav, text="Radio", command=lambda: self.switch(True))
        self.files.pack(side="left", padx=(0, 4))
        self.radio.pack(side="left")
        self.box = b = ttk.LabelFrame(parent, text="Meine Sender")
        b.columnconfigure(0, weight=1)
        b.rowconfigure(2, weight=1)
        head = ttk.Frame(b)
        head.grid(row=0, column=0, sticky="ew", padx=8, pady=8)
        head.columnconfigure(1, weight=1)
        self.load = ttk.Button(head, text="Senderliste laden …", command=self.choose)
        self.load.grid(row=0, column=0, sticky="w")
        self.stop = ttk.Button(head, text="Stopp", style="Stop.TButton", command=win.on_stop)
        self.stop.grid(row=0, column=2, sticky="e")
        tools = ttk.Frame(head)
        tools.grid(row=0, column=1)
        self.profile = ttk.Button(tools, text="Profil …", command=win.on_load_profile)
        self.neutral = ttk.Button(tools, text="Neutral", command=win.on_neutral)
        self.decoder = ttk.Button(tools, text="FFmpeg …", command=self.choose_decoder)
        for btn in (self.profile, self.neutral, self.decoder):
            btn.pack(side="left", padx=2)
        self.mode = tk.StringVar()
        ttk.Label(
            b,
            textvariable=self.mode,
            wraplength=win._wrap,
        ).grid(row=1, column=0, sticky="w", padx=8, pady=4)
        self.listing, _ = self._tree(2, ("Sender", "Format und Bitrate", "Wiedergabe"), 7)
        self.down = ""
        self.listing.bind("<ButtonPress-1>", self.press)
        self.listing.bind("<ButtonRelease-1>", self.click)
        self.listing.bind("<Return>", self.keyboard)
        self.listing.bind("<space>", self.keyboard)
        self.status = tk.StringVar()
        self.notice = tk.StringVar()
        ttk.Label(b, textvariable=self.status, wraplength=win._wrap, font="TkHeadingFont").grid(
            row=3, column=0, sticky="w", padx=8, pady=8
        )
        ttk.Label(b, textvariable=self.notice, wraplength=win._wrap).grid(
            row=4, column=0, sticky="w", padx=8, pady=4
        )
        self.reasons = ttk.Button(b, text="Ausgelassene Sender anzeigen", command=self.toggle)
        self.reasons.grid(row=5, column=0, sticky="w", padx=8, pady=6)
        self.errors, self.reason_frame = self._tree(6, ("Sender", "Grund"), 5)
        self.reason_frame.grid_remove()
        self.reasons.grid_remove()

    def _tree(self, row, names, height):
        frame = ttk.Frame(self.box)
        frame.grid(row=row, column=0, sticky="nsew", padx=8, pady=5)
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        table = ttk.Treeview(
            frame, columns=names, show="headings", height=height, selectmode="browse"
        )
        for i, name in enumerate(names):
            table.heading(name, text=name, anchor="w")
            width = (270, 285, 120)[i] if len(names) == 3 else (220, 440)[i]
            table.column(name, width=round(width * self.win.ui_scale), anchor="w")
        table.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
        bar.grid(row=0, column=1, sticky="ns")
        table.configure(yscrollcommand=bar.set)
        return table, frame

    def switch(self, radio):
        if self.c.state != ctl.STATE_IDLE or not self.model.allowed():
            return
        self.visible = radio
        if radio:
            for panel in self.file_panels:
                panel.grid_remove()
            self.box.grid(row=1, column=0, rowspan=4, sticky="new", padx=8, pady=6)
        else:
            self.box.grid_remove()
            for panel in self.file_panels:
                panel.grid()
        self.win.viewport.canvas.yview_moveto(0)
        self.win.refresh_buttons()
        self.win.root.after_idle(self.win.viewport.fit)

    def choose(self):
        path = self.win.dialogs.open_stations(self.win.root)
        if path and self.visible and self.model.load(path):
            self.show_reasons = False
            self.refresh()

    def choose_decoder(self):
        from tkinter import filedialog, messagebox

        path = filedialog.askopenfilename(
            parent=self.win.root, title="Vertrauenswürdiges FFmpeg wählen"
        )
        if not path:
            return
        try:
            identity = stamp(path)
        except (OSError, ValueError, RuntimeError):
            self.model.status = "FFmpeg nicht lesbar."
            return
        if messagebox.askyesno(
            "FFmpeg für Radio verwenden?",
            f"{identity['path']}\nSHA-256 {identity['sha256']}\n\n"
            "Nur eine vertrauenswürdige Datei wählen. Bei Radio mit Filter wird sie gestartet.",
            parent=self.win.root, default="no",
        ):
            self.c.remember(decoder=identity)
            self.model.status = "FFmpeg vorgemerkt. Die Prüfung erfolgt beim Senderstart."
        self.refresh()

    def toggle(self):
        self.show_reasons = not self.show_reasons
        self.refresh()

    def row(self, event):
        key = self.listing.identify_row(event.y)
        bounds = self.listing.bbox(key) if key else ()
        if bounds:
            x, y, w, h = bounds
            if x <= event.x < x + w and y <= event.y < y + h:
                return key
        return ""

    def press(self, event):
        self.down = self.row(event)

    def click(self, event):
        selected, self.down = self.down, ""
        if selected and selected == self.row(event):
            self.play(selected)

    def keyboard(self, event):
        self.play(self.listing.focus())
        return "break"

    def play(self, item):
        if item and self.visible:
            self.model.select(int(item))
            self.refresh()

    def refresh(self):
        m = self.model
        idle = self.c.state == ctl.STATE_IDLE
        for button, enabled in (
            (self.files, idle and self.visible),
            (self.radio, idle and m.allowed() and not self.visible),
            (self.load, idle),
            (self.profile, idle),
            (self.neutral, idle),
            (self.decoder, idle),
            (self.stop, m.busy and not m.cancel.is_set() or m.request is not None),
        ):
            button.state(["!disabled"] if enabled else ["disabled"])
        if not self.visible:
            return
        if self.c.profile_missing:
            mode = "Profil fehlt oder wurde geändert. Start gesperrt."
        elif self.c.profile.is_neutral():
            mode = "Neutral · ohne Raumkorrektur"
        else:
            mode = "Profil für Dateien und Radio · " + self.c.profile.name
            if "decoder" not in self.c.choices.values:
                mode += " · FFmpeg fehlt"
        live = m.live
        hint = live.bass_hint if live else self.c.bass_hint
        self.mode.set(mode + " · " + (hint or "Ein Klick startet oder wechselt den Sender."))
        status = m.status
        if live is not None and live.pipe.guard is not None and live.pipe.guard.gain < 1:
            status += " · Pegelschutz aktiv"
        if self.c.renderer is None and idle and m.items:
            status += " Vor dem Start einen Empfänger verbinden."
        if status != self.status.get():
            self.status.set(status)
        with self.c._lock:
            state = (m.items, m.skipped, m.current, m.checked, m.request, self.show_reasons)
        if state == self.rendered:
            return
        self.rendered = state
        items, skipped, current, checked, request, _ = state
        rows = self.listing
        rows.configure(height=max(3, min(8, len(items))))
        self.errors.configure(height=max(1, min(6, len(skipped))))
        rows.delete(*rows.get_children())
        for index, station in enumerate(items):
            action = "Start"
            if index == current:
                action = "▶ Läuft" if checked else "Prüfung"
            if request is not None and index == current:
                action = "Stopp …"
            rows.insert("", "end", iid=str(index), values=(station.name, station.label, action))
        if current is None:
            last = self.c.choices.values.get("last_station")
            current = next((i for i, s in enumerate(items) if station_id(s) == last), None)
        if current is not None:
            rows.selection_set(str(current))
            rows.see(str(current))
        count = Counter(msg for _, msg in skipped)
        self.notice.set("  ·  ".join(f"{n} × {msg}" for msg, n in count.most_common(2)))
        self.errors.delete(*self.errors.get_children())
        if skipped:
            self.reasons.grid()
            self.reasons.configure(
                text=(
                    "Gründe ausblenden"
                    if self.show_reasons
                    else f"Ausgelassene Sender anzeigen ({len(skipped)})"
                )
            )
            if self.show_reasons:
                for name, reason in skipped:
                    self.errors.insert("", "end", values=(name, reason))
                self.reason_frame.grid()
            else:
                self.reason_frame.grid_remove()
        else:
            self.reasons.grid_remove()
            self.reason_frame.grid_remove()
