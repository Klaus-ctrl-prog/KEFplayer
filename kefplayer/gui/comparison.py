"""Click-only comparison panel. The main thread owns all Tk objects."""

import tkinter as tk
from tkinter import ttk

from . import controller as ctl


class Panel:
    def __init__(self, window, parent, padx, pady):
        self.w = window
        self.c = window.c
        self.section = "auto"
        self.tip = tk.StringVar(value="Titel und Profil wählen. Die Vorbereitung bleibt stumm.")
        self.info = tk.StringVar()
        self.box = ttk.LabelFrame(parent, text="Vorher / Nachher")
        self.box.grid(row=3, column=0, sticky="ew", padx=padx, pady=pady)
        self.box.columnconfigure(0, weight=1)
        self.rows = []
        self.buttons = {}
        for i in range(3):
            r = ttk.Frame(self.box)
            r.grid(row=i, column=0, sticky="w", padx=5, pady=2)
            self.rows.append(r)

        def btn(row, key, text, fn):
            self.buttons[key] = ttk.Button(self.rows[row], text=text, command=fn)

        btn(0, "prepare", "Vergleich vorbereiten", self.prepare)
        btn(0, "section", "Ausschnitt · Auto", self.change_section)
        btn(0, "exit", "Beenden", self.clear)
        for name, label in (
            ("ohne", "Ohne EQ"),
            ("mit", "Mit EQ"),
            ("A", "A hören"),
            ("B", "B hören"),
            ("X", "X hören"),
        ):
            btn(1, name, label, lambda n=name: self.listen(n))
        btn(1, "blind", "Blindvergleich", lambda: self.hide(False))
        btn(1, "abx", "Hörtest · 16 Runden", lambda: self.hide(True))
        btn(1, "pause", "Pause", self.pause)
        btn(1, "reveal", "Auflösen", self.reveal)
        for letter in ("A", "B"):
            btn(2, "answer" + letter, "X ist " + letter, lambda n=letter: self.answer(n))
        for label, title in (
            ("A", "A gefällt mir"),
            ("B", "B gefällt mir"),
            ("gleich", "Beide gleich"),
            ("offen", "Auslassen"),
        ):
            btn(2, "prefer" + label, title, lambda n=label: self.reveal(n))
        for i, var in enumerate((self.info, self.tip)):
            ttk.Label(self.box, textvariable=var, wraplength=window._wrap, justify="left").grid(
                row=3 + i, column=0, sticky="w", padx=7, pady=1
            )
        ttk.Label(
            self.box,
            wraplength=window._wrap,
            justify="left",
            text="Am Hörplatz können Lautheit und Startzeit abweichen. "
            "Gerätestatus unbekannt. Dynamic EQ, Loudness und Pegelautomatik ausschalten.",
        ).grid(row=5, column=0, sticky="w", padx=7, pady=(0, 4))
        self.layout = None

    def clear(self):
        if self.c.state != ctl.STATE_IDLE:
            return
        self.c.listening = None
        self.tip.set("Vergleich beendet.")
        self.w.refresh_buttons()

    def prepare(self):
        if self.c.state != ctl.STATE_IDLE:
            return
        self.c.listening = None
        self.tip.set("Beide Fassungen werden geprüft …")
        self.c.prepare_comparison(self.w.selected_index(), self.section)
        self.refresh()

    def change_section(self):
        options = ["auto", "begin", "middle", "end"]
        self.section = options[(options.index(self.section) + 1) % len(options)]
        name = {"auto": "Auto", "begin": "Anfang", "middle": "Mitte", "end": "Ende"}[self.section]
        self.buttons["section"].configure(text="Ausschnitt · " + name)
        self.prepare()

    def action(self, fn):
        s = self.c.listening
        if s is None or self.c.state != ctl.STATE_IDLE:
            return
        try:
            fn(s)
            self.tip.set("")
        except ValueError as exc:
            self.tip.set(str(exc))
        self.w.refresh_buttons()

    def hide(self, abx):
        if self.c.renderer is None:
            self.tip.set("Vor dem Hörtest zuerst einen Empfänger verbinden.")
            return
        if abx:
            if self.c.prepare_abx(self.w.selected_index(), self.section):
                self.tip.set("Kurzer Hörtest wird vorbereitet …")
            self.w.refresh_buttons()
        else:
            self.action(lambda s: s.blind())

    def answer(self, label):
        self.action(lambda s: s.answer(label))

    def reveal(self, label=None):
        self.action(lambda s: s.reveal(label))

    def listen(self, label):
        if self.c.renderer is None:
            self.tip.set("Bitte zuerst einen Empfänger verbinden.")
            return
        if self.c.start_clip(label, self.w.selected_index()):
            self.tip.set("Ausschnitt läuft …")
        self.refresh()

    def pause(self):
        s = self.c.listening
        if not s or s.invalid:
            return
        if self.c.playing_clip:
            self.c.stop()
        self.tip.set("")
        s.paused = not s.paused
        try:
            s.record("pause" if s.paused else "resume")
        except ValueError as exc:
            self.tip.set(str(exc))
        self.refresh()

    def refresh(self):
        s = self.c.listening
        idle = self.c.state == ctl.STATE_IDLE
        enabled = set()
        keys = ["prepare", "section"]
        message = ""
        if idle:
            enabled.update(keys)
        if s and not s.invalid:
            pair = s.pair
            blind = s.mode != "open" and not s.revealed
            keys = ["exit"] if blind else ["prepare", "section", "exit"]
            if idle:
                enabled.add("exit")
            title = "Verdeckter Vergleich" if blind else pair.source.name
            residual = "< 0.00001" if 0 < pair.difference < 0.00001 else f"{pair.difference:.5f}"
            timing = f"ab {pair.start:.1f} s · {pair.duration:.1f} s · Rest {residual} LU"
            message = title + " · " + timing.replace(".", ",") + " · Nur digital abgeglichen."
            if not blind:
                off, on = pair.version(False), pair.version(True)
                message += (
                    f"\nAbsenkung ohne EQ {abs(off.gain_db):.3f} dB"
                    f" · mit EQ {abs(on.gain_db):.3f} dB"
                ).replace(".", ",")
            if s.revealed:
                message += "\nMit EQ war A." if pair.a.eq else "\nMit EQ war B."
                if s.hits is not None:
                    result = "statistisch auffällig" if s.hits >= 12 else "Unterschied offen"
                    message += f" {s.hits}/16 richtig · {result}. Vorliebe · {s.preference}."
                    message += " Beim Raten erreichen rund 3,84 % der Serien mindestens 12 Treffer."
            elif s.paused:
                keys.append("pause")
                if idle:
                    enabled.add("pause")
                message += "\nPause. Nächster Start per Klick."
            else:
                if s.mode == "open":
                    keys += ["ohne", "mit", "blind", "abx"]
                else:
                    keys += ["A", "B"]
                    if s.mode == "blind":
                        keys.append("reveal")
                    elif len(s.answers) < 16:
                        keys += ["X", "answerA", "answerB"]
                        message += f"\nRunde {len(s.answers) + 1} von 16 · " + (
                            "Höre X. Ist es A oder B? A und B kannst du wiederholen."
                            if {"A", "B"} <= s.heard
                            else "Höre A und B einmal ganz an. Danach genügt X je Runde."
                        )
                    else:
                        keys += ["preferA", "preferB", "prefergleich", "preferoffen"]
                        message += "\nWas gefällt dir besser? Deine Vorliebe zählt getrennt."
                if idle:
                    enabled.update(keys)
                if not {"A", "B", "X"} <= s.heard:
                    enabled.difference_update(("answerA", "answerB"))
                if not {"A", "B"} <= s.heard:
                    enabled.difference_update(("reveal", "X"))
                keys.append("pause")
                if idle or self.c.playing_clip:
                    enabled.add("pause")
            self.buttons["pause"].configure(text="Weiter" if s.paused else "Pause")
        if keys != self.layout:
            for b in self.buttons.values():
                b.pack_forget()
            for key in keys:
                self.buttons[key].pack(side="left", padx=2)
            self.layout = keys
        for key, b in self.buttons.items():
            b.state(["!disabled"] if key in enabled and key in keys else ["disabled"])
        if self.info.get() != message:
            self.info.set(message)
