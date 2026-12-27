"""Shared RoomEQ palette. Copy unchanged into each standalone module."""
from __future__ import annotations

import sys

DARK = dict(
    base="#10232c", field="#203944", button="#335867", text="#d5dee3",
    main="#7fbfae", ink="#10232c", stop="#a62d39", bright="#f9eff2",
    focus="#f7ce76", edge="#70909f", muted="#b7c9d0", left="#85caff",
    right="#ffbe65", before="#d4b7f8", after="#6cdbc7",
)
LIGHT = dict(
    base="#e9ecea", field="#f5f6f2", button="#d1dfdf", text="#18323d",
    main="#7fbfae", ink="#10232c", stop="#a62d39", bright="#f9eff2",
    focus="#664093", edge="#54707a", muted="#425b64", left="#00568c",
    right="#8a4300", before="#6e418c", after="#00645c",
)
# Paper is white only for printing. Keep line styles even on monochrome printers.
PAPER = dict(LIGHT, base="#ffffff", field="#ffffff")
LINES = dict(left="-", right="--", before=":", after="-.")


def high_contrast() -> bool:
    """Respect the Windows high-contrast setting. Never change system settings."""
    if sys.platform != "win32":
        return False
    import ctypes as ct

    class HighContrast(ct.Structure):
        _fields_ = [("size", ct.c_uint), ("flags", ct.c_uint), ("scheme", ct.c_void_p)]

    data = HighContrast()
    data.size = ct.sizeof(data)
    if not ct.windll.user32.SystemParametersInfoW(0x0042, data.size, ct.byref(data), 0):
        return True
    return bool(data.flags & 1)


def palette(light: bool = False) -> dict[str, str]:
    if high_contrast():
        return dict(base="SystemButtonFace", field="SystemWindow", text="SystemWindowText",
                    button="SystemButtonFace", main="SystemButtonFace", ink="SystemButtonText",
                    stop="SystemButtonFace", bright="SystemButtonText", focus="SystemHighlight",
                    edge="SystemWindowFrame", muted="SystemGrayText")
    return LIGHT if light else DARK
