"""Optional current-user FLAC action for the portable Windows build."""
from __future__ import annotations

from pathlib import Path, PureWindowsPath
import sys

KEY = r"Software\Classes\SystemFileAssociations\.flac\shell\RoomEQPlayer.Queue"
COMMAND = KEY + r"\command"
TITLE = "Mit RoomEQ Player öffnen"


def argument(value):
    path = Path(value)
    if not path.is_absolute() or path.suffix.lower() != ".flac" or not path.is_file():
        raise ValueError("Bitte eine einzelne FLAC-Datei wählen.")
    return path


def command(exe):
    p = PureWindowsPath(exe)
    if (not p.is_absolute() or p.drive.startswith("\\\\") or p.suffix.lower() != ".exe"
            or any(c in str(p) for c in '"%\n\r')):
        raise ValueError("Der Player braucht einen lokalen, eindeutigen Programmpfad.")
    return f'"{p}" gui --queue "%1"'


def snapshot(reg, path):
    try:
        opened = reg.OpenKey(reg.HKEY_CURRENT_USER, path)
    except FileNotFoundError:
        return None
    with opened as key:
        ns, nv, _ = reg.QueryInfoKey(key)
        return ({reg.EnumKey(key, i) for i in range(ns)},
                {reg.EnumValue(key, i) for i in range(nv)})


def installed(reg, exe):
    tree = snapshot(reg, KEY)
    if tree is None:
        return False
    if (tree != ({"command"}, {("", TITLE, reg.REG_SZ)})
            or snapshot(reg, COMMAND) != (set(), {("", command(exe), reg.REG_SZ)})):
        raise ValueError("Der Eintrag gehört zu einer anderen Installation oder wurde geändert.")
    return True


def change(reg, exe, enable):
    value = command(exe)
    if installed(reg, exe) == enable:
        return
    root = reg.HKEY_CURRENT_USER
    if not enable:
        reg.DeleteKey(root, COMMAND)
        reg.DeleteKey(root, KEY)
        return
    try:
        for name, data in ((KEY, TITLE), (COMMAND, value)):
            with reg.CreateKey(root, name) as key:
                if reg.QueryInfoKey(key)[:2] != (0, 0):
                    raise ValueError("Der Eintrag wurde inzwischen belegt.")
                reg.SetValueEx(key, "", 0, reg.REG_SZ, data)
        if not installed(reg, exe):
            raise OSError("Eintrag fehlt")
    except OSError:
        # Remove only empty keys or values just written here.
        for name, data in ((COMMAND, value), (KEY, TITLE)):
            if snapshot(reg, name) in ((set(), set()), (set(), {("", data, reg.REG_SZ)})):
                reg.DeleteKey(root, name)
        raise


def configure(parent):
    from tkinter import messagebox
    import winreg

    try:
        exe = sys.executable
        enable = not installed(winreg, exe)
        action = "hinzufügen" if enable else "entfernen"
        if messagebox.askyesno(
            "Explorer für FLAC",
            f"„{TITLE}“ für dieses Windows-Konto {action}?\n\n{exe}\n\n"
            "Die Datei kommt in die Warteschlange. Erst Abspielen startet Musik. "
            "Vor einem Umzug oder Löschen des Players hier wieder entfernen.",
            parent=parent, default="no",
        ):
            change(winreg, exe, enable)
            messagebox.showinfo("Explorer für FLAC", "Eintrag hinzugefügt." if enable
                                else "Eintrag entfernt.", parent=parent)
    except (ValueError, OSError) as exc:
        messagebox.showerror("Explorer für FLAC", str(exc), parent=parent)
