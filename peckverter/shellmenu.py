"""Rechtsklick-Menü "Convert to" im Windows Explorer (pro Benutzer, ohne Adminrechte)."""
from __future__ import annotations

import ctypes
import os
import sys
import winreg

from . import formats as F
from .engines import office_available

ROOT = r"Software\Classes\SystemFileAssociations"
VERB = "Peckverter.ConvertTo"
LEGACY_VERBS = ("Konverto.ConvertTo",)   # früherer Programmname – wird beim Ein-/Austragen mit entfernt
SEPARATOR_BEFORE = 0x20


def exe_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    main = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")
    return f'"{pyw}" "{main}"'


def icon_path() -> str:
    if getattr(sys, "frozen", False):
        return sys.executable
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "peckverter.ico")


def _delete_tree(root, path):
    try:
        with winreg.OpenKey(root, path, 0, winreg.KEY_ALL_ACCESS) as k:
            while True:
                try:
                    sub = winreg.EnumKey(k, 0)
                except OSError:
                    break
                _delete_tree(root, path + "\\" + sub)
        winreg.DeleteKey(root, path)
    except FileNotFoundError:
        pass


def _set(key, name, value, kind=winreg.REG_SZ):
    winreg.SetValueEx(key, name, 0, kind, value)


def register() -> int:
    unregister(notify=False)
    cmd = exe_command()
    ico = icon_path()
    office = office_available()
    count = 0
    for ext in F.all_input_exts():
        groups = F.groups_for(ext, office)
        if not groups:
            continue
        base = f"{ROOT}\\.{ext}\\shell\\{VERB}"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base) as k:
            _set(k, "MUIVerb", "Convert to")
            _set(k, "Icon", ico)
            _set(k, "SubCommands", "")
            _set(k, "MultiSelectModel", "Player")
        i = 0
        for gi, (cat, targets) in enumerate(groups):
            for ti, t in enumerate(targets):
                i += 1
                sub = f"{base}\\shell\\{i:03d}_{t.replace('.', '_')}"
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, sub) as k:
                    _set(k, "MUIVerb", F.label(t, cat))
                    if gi > 0 and ti == 0:
                        _set(k, "CommandFlags", SEPARATOR_BEFORE, winreg.REG_DWORD)
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, sub + "\\command") as k:
                    _set(k, "", f'{cmd} --to {t} "%1"')
        sub = f"{base}\\shell\\999_open"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, sub) as k:
            _set(k, "MUIVerb", "Mehr Optionen … (Peckverter öffnen)")
            _set(k, "CommandFlags", SEPARATOR_BEFORE, winreg.REG_DWORD)
            _set(k, "Icon", ico)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, sub + "\\command") as k:
            _set(k, "", f'{cmd} --open "%1"')
        count += 1
    _notify()
    return count


def unregister(notify=True):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ROOT) as k:
            exts = []
            i = 0
            while True:
                try:
                    exts.append(winreg.EnumKey(k, i))
                    i += 1
                except OSError:
                    break
    except FileNotFoundError:
        exts = []
    for e in exts:
        for verb in (VERB,) + LEGACY_VERBS:
            _delete_tree(winreg.HKEY_CURRENT_USER, f"{ROOT}\\{e}\\shell\\{verb}")
    if notify:
        _notify()


def is_registered() -> bool:
    try:
        winreg.OpenKey(winreg.HKEY_CURRENT_USER, f"{ROOT}\\.png\\shell\\{VERB}").Close()
        return True
    except OSError:
        return False


def _notify():
    try:
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    except Exception:
        pass
