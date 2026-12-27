"""Initial window placement. Never move the window after the initial layout."""
from __future__ import annotations

import sys


def work_area(win):
    width, height = win.winfo_screenwidth(), win.winfo_screenheight()
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        rect = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(rect), 0):
            # SPI_GETWORKAREA returns the primary monitor excluding the taskbar.
            return (rect.left, rect.top, min(rect.right - rect.left, width),
                    min(rect.bottom - rect.top, height))
    return 0, 0, width, height


def place(win, width, height, min_width, min_height):
    x, y, w, h = work_area(win)
    # Geometry uses client dimensions but the offset refers to the outer frame.
    scale = max(1.0, float(win.tk.call("tk", "scaling")) * 0.75)
    mw, mh = max(1, w - round(24 * scale)), max(1, h - round(62 * scale))
    win.minsize(min(min_width, mw), min(min_height, mh))
    win.geometry(f"{min(width, mw)}x{min(height, mh)}+{x}+{y}")


def hide_test_window(win):
    """Map only transparent, non-interactive test windows. Fail before mapping."""
    win.withdraw()
    win.attributes("-alpha", 0.0)
    if sys.platform == "win32":
        block_test_activation(win)
        win.attributes("-disabled", True)
        win.attributes("-toolwindow", True)
    if float(win.attributes("-alpha")) != 0.0:
        raise RuntimeError("Transparent test window required")


def block_test_activation(win):
    """Veto activation only on this test thread, up to destruction of the test window."""
    import ctypes as ct
    from ctypes import wintypes as w

    api = ct.WinDLL("user32", use_last_error=True)
    proc = ct.WINFUNCTYPE(ct.c_ssize_t, ct.c_int, w.WPARAM, w.LPARAM)
    api.SetWindowsHookExW.argtypes = [ct.c_int, proc, w.HINSTANCE, w.DWORD]
    api.SetWindowsHookExW.restype = w.HANDLE
    api.CallNextHookEx.argtypes = [w.HANDLE, ct.c_int, w.WPARAM, w.LPARAM]
    api.CallNextHookEx.restype = ct.c_ssize_t
    api.UnhookWindowsHookEx.argtypes = [w.HANDLE]

    @proc
    def guard(code, arg, data):
        if code in (5, 9):  # HCBT_ACTIVATE and HCBT_SETFOCUS
            return 1
        return api.CallNextHookEx(None, code, arg, data)

    thread = ct.windll.kernel32.GetCurrentThreadId()
    if not thread:
        raise RuntimeError("Missing GUI test thread")
    handle = api.SetWindowsHookExW(5, guard, None, thread)  # WH_CBT, this thread only
    if not handle:
        raise ct.WinError(ct.get_last_error())

    def release(event, callback=guard):
        if event.widget is win:
            api.UnhookWindowsHookEx(handle)

    win.bind("<Destroy>", release, add="+")
