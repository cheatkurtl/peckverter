"""Konverto – Einstiegspunkt.

  Konverto.exe                     Hauptfenster
  Konverto.exe datei1 datei2       Hauptfenster mit Dateien
  Konverto.exe --open datei        Hauptfenster mit Datei
  Konverto.exe --to mp3 datei      Sofort konvertieren (Rechtsklick-Menü)
  Konverto.exe --register          Explorer-Menü eintragen
  Konverto.exe --unregister        Explorer-Menü entfernen
  Konverto.exe --cli --to png a b  Ohne Fenster konvertieren (Konsole)
"""
from __future__ import annotations

import ctypes
import os
import queue
import sys


def _app_id():
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Konverto.FileConverter")
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass


def main(argv: list[str]) -> int:
    args = argv[1:]
    if "--register" in args:
        from konverto import shellmenu
        shellmenu.register()
        return 0
    if "--unregister" in args:
        from konverto import shellmenu
        shellmenu.unregister()
        return 0

    target = None
    if "--to" in args:
        i = args.index("--to")
        target = args[i + 1].lower() if i + 1 < len(args) else None
        del args[i:i + 2]
    cli = "--cli" in args
    files = [os.path.abspath(a) for a in args if not a.startswith("--")]

    if cli and target:
        from konverto import engines
        rc = 0
        for p in files:
            try:
                out = engines.convert(p, target, lambda fr, t: None)
                print("OK  ", p, "->", ", ".join(out))
            except Exception as e:  # noqa: BLE001
                rc = 1
                print("FAIL", p, "->", str(e).replace("\n", " | "))
        return rc

    _app_id()
    if target:
        from konverto import jobs
        inbox: "queue.Queue[dict]" = queue.Queue()
        req = {"to": target, "files": files}
        server = jobs.try_become_server(inbox.put)
        if server is None:
            if jobs.send_to_server(req):
                return 0
        inbox.put(req)
        from konverto.ui import QueueWindow
        QueueWindow(inbox).mainloop()
        if server:
            server.close()
        return 0

    from konverto.ui import MainWindow
    MainWindow(files).mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
