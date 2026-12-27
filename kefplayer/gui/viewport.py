"""Keep both readouts visible. Scroll only if the window cannot fit the controls."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk


class Viewport:
    def __init__(self, root):
        root.rowconfigure(0, weight=1)
        root.columnconfigure(0, weight=1)
        self.root = root
        self.canvas = c = tk.Canvas(root, borderwidth=0, highlightthickness=0, takefocus=0)
        c.grid(row=0, column=0, sticky="nsew")
        self.v = ttk.Scrollbar(root, orient="vertical", command=c.yview)
        self.h = ttk.Scrollbar(root, orient="horizontal", command=c.xview)
        c.configure(yscrollcommand=self.v.set, xscrollcommand=self.h.set)
        self.body = ttk.Frame(c)
        self.item = c.create_window(0, 0, anchor="nw", window=self.body)
        self._last = None
        self._pending = False

    def prepare(self, tree, log):
        # The two outer grid rows include the frame title, buttons, labels and padding.
        # Measure this overhead in the actual theme instead of scaling a pixel guess.
        self.rows = ((1, tree.master, tree), (4, log.master.master, log))
        self.root.bind("<Configure>", self._schedule, add="+")
        self.root.bind("<FocusIn>", self._reveal, add="+")

        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.root.bind(event, self._wheel, add="+")

    def _wheel(self, event):
        # Keep native wheel behaviour for lists, the log and the device picker.
        if event.widget.winfo_class() in {"Text", "Treeview", "TCombobox"}:
            return
        if self.canvas.yview() == (0.0, 1.0):
            return
        up = event.num == 4 or event.delta > 0
        self.canvas.yview_scroll(-1 if up else 1, "units")

    def _schedule(self, event):
        if not self._pending:
            self._pending = True
            self.root.after_idle(self.fit)

    def fit(self):
        self._pending = False
        c, frame = self.canvas, self.body
        width, height = self.root.winfo_width(), self.root.winfo_height()
        if min(width, height) < 2:
            return
        # Each readout retains at least 60 pixels including at small screen sizes.
        minimum = 0
        for row, panel, box in self.rows:
            if not panel.grid_info():
                frame.rowconfigure(row, minsize=0)
                continue
            pad = 2 * int(panel.grid_info()["pady"])
            rowheight = int(ttk.Style(box).lookup("Treeview", "rowheight") or 0) if row == 1 else 0
            space = max(60, 2 * rowheight)
            size = panel.winfo_reqheight() - box.winfo_reqheight() + space + pad
            frame.rowconfigure(row, minsize=size)
            minimum += size
        for panel in frame.grid_slaves():
            info = panel.grid_info()
            if all(panel is not container for _, container, _ in self.rows):
                pad = info["pady"]
                minimum += panel.winfo_reqheight() + (
                    sum(map(int, pad)) if isinstance(pad, tuple) else 2 * int(pad)
                )
        need = frame.winfo_reqwidth()
        # Account for the case where one scrollbar makes the other necessary.
        for _ in range(2):
            if height < minimum:
                width = self.root.winfo_width() - self.v.winfo_reqwidth()
            if width < need:
                height = self.root.winfo_height() - self.h.winfo_reqheight()
        area = max(width, need), max(height, minimum)
        state = (area, height < minimum, width < need)
        if state == self._last:
            return
        self._last = state
        if height < minimum:
            self.v.grid(row=0, column=1, sticky="ns")
        else:
            self.v.grid_remove()
            c.yview_moveto(0)
        if width < need:
            self.h.grid(row=1, column=0, sticky="ew")
        else:
            self.h.grid_remove()
            c.xview_moveto(0)
        c.itemconfigure(self.item, width=area[0], height=area[1])
        c.configure(scrollregion=(0, 0, *area))

    def _reveal(self, event):
        widget = event.widget
        if not str(widget).startswith(str(self.body) + "."):
            return
        c, b = self.canvas, self.body
        for start, pos, length, total, view, move in (
            (b.winfo_rootx(), widget.winfo_rootx(), widget.winfo_width(),
             b.winfo_width(), c.xview, c.xview_moveto),
            (b.winfo_rooty(), widget.winfo_rooty(), widget.winfo_height(),
             b.winfo_height(), c.yview, c.yview_moveto),
        ):
            lo, hi = view()
            first = (pos - start) / total
            last = first + length / total
            if first < lo or last > hi:
                move(max(0, min(first, last - (hi - lo))))
