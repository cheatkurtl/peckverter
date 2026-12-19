"""Erzeugt Bildschirmfotos aller Seiten (für Test und GitHub-README).

python tools/screenshots.py <ausgabeordner> [light|dark]
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import customtkinter as ctk  # noqa: E402
from PIL import Image, ImageGrab  # noqa: E402

out = os.path.abspath(sys.argv[1])
mode = sys.argv[2] if len(sys.argv) > 2 else "light"
os.makedirs(out, exist_ok=True)
try:
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass
ctk.set_appearance_mode(mode)

from peckverter.ui import MainWindow  # noqa: E402
from peckverter.jobs import Job  # noqa: E402

ctk.set_appearance_mode(mode)

samples = os.path.join(out, "_beispiele")
os.makedirs(samples, exist_ok=True)
files = []
for name, size in (("Urlaubsfoto.heic", 2_400_000), ("Präsentation.pptx", 5_100_000), ("Interview.wav", 31_000_000),
                   ("Rechnung März.pdf", 180_000), ("Bewerbung.docx", 64_000), ("Konzert.mov", 412_000_000)):
    p = os.path.join(samples, name)
    with open(p, "wb") as fh:
        fh.truncate(size)
    files.append(p)

win = MainWindow(files)
win.geometry("1100x720+60+60")


def shot(name):
    win.update()
    time.sleep(0.4)
    win.update()
    x, y = win.winfo_rootx(), win.winfo_rooty()
    w, h = win.winfo_width(), win.winfo_height()
    ImageGrab.grab((x, y, x + w, y + h), all_screens=True).save(os.path.join(out, f"{name}-{mode}.png"))


def run():
    win.lift()
    win.attributes("-topmost", True)
    shot("1-konvertieren")
    # Fortschritt simulieren (ohne echte Konvertierung)
    states = [("done", 1.0, "Fertig in 1,2 s"), ("run", 0.62, "62 % · 00:41 verbleibend"), ("wait", 0.0, "Wartet …"),
              ("done", 1.0, "Fertig in 0,4 s"), ("error", 0.0, "Datei ist beschädigt oder leer"), ("run", None, "Startet …")]
    for r, (st, pr, tx) in zip(win.rows, states):
        j = Job(r.path, "png")
        j.state, j.progress, j.text = st, pr, tx
        if st == "done":
            j.outputs = [r.path]
        r.job = j
    win.after(400, lambda: (shot("2-fortschritt"), win.show("settings"), win.after(500, step2)))


def step2():
    shot("3-einstellungen")
    win.show("formats")
    win.after(500, lambda: (shot("4-formate"), win.show("about"), win.after(500, step3)))


def step3():
    shot("5-info")
    for r in win.rows:
        r.job = None
    win.destroy()


win.after(1200, run)
win.mainloop()
print("ok", out)
