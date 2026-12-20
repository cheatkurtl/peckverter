"""Oberfläche im Stil von Windows 11 (Fluent): hell/dunkel nach System, Systemakzentfarbe, Segoe-Symbole."""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog

import customtkinter as ctk

import threading
import webbrowser

from . import engines, shellmenu, updater
from . import formats as F
from .config import APP_NAME, CONFIG, VERSION
from .jobs import Job, Runner

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAS_DND = True
except Exception:  # pragma: no cover
    HAS_DND = False

ctk.set_appearance_mode("system")


# ---------------------------------------------------------------- Systemakzent
def _accent_palette():
    """Akzentfarben aus Windows lesen: (hell-Modus-Farbe, dunkel-Modus-Farbe)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Accent") as k:
            pal, _ = winreg.QueryValueEx(k, "AccentPalette")
        cols = ["#%02x%02x%02x" % (pal[i * 4], pal[i * 4 + 1], pal[i * 4 + 2]) for i in range(8)]
        return cols[4], cols[1]          # AccentDark1 (hell) / AccentLight2 (dunkel)
    except Exception:
        return "#005fb8", "#60cdff"


def _mix(hex_a, hex_b, t):
    a = [int(hex_a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(hex_b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


_AL, _AD = _accent_palette()

# ---------------------------------------------------------------- Design-Tokens (hell, dunkel)
BG = ("#f3f3f3", "#202020")
CONTENT = ("#f9f9f9", "#272727")
CARD = ("#fdfdfd", "#2d2d2d")
CARD_BORDER = ("#e5e5e5", "#1f1f1f")
CTL = ("#fefefe", "#373737")
CTL_HOVER = ("#f6f6f6", "#3d3d3d")
CTL_BORDER = ("#d6d6d6", "#454545")
SUBTLE = ("#eaeaea", "#2d2d2d")
SUBTLE_HOVER = ("#e4e4e4", "#333333")
DIVIDER = ("#e3e3e3", "#333333")
TRACK = ("#d9d9d9", "#454545")
TEXT = ("#1b1b1b", "#ffffff")
TEXT2 = ("#5d5d5d", "#c9c9c9")
TEXT3 = ("#8b8b8b", "#9d9d9d")
ACCENT = (_AL, _AD)
ACCENT_HOVER = (_mix(_AL, "#ffffff", .1), _mix(_AD, "#000000", .1))
ON_ACCENT = ("#ffffff", "#000000")
OK = ("#0f7b0f", "#6ccb5f")
DANGER = ("#c42b1c", "#ff99a4")
WARN = ("#9d5d00", "#fce100")

GLYPH = {
    "convert": "\uE8AB", "settings": "\uE713", "about": "\uE946", "add": "\uE710", "upload": "\uE898",
    "close": "\uE711", "folder": "\uED25", "check": "\uE73E", "warn": "\uE7BA", "shield": "\uEA18",
    "formats": "\uE81E", "menu": "\uE8A7", "quality": "\uE9F9", "delete": "\uE74D",
    "image": "\uE8B9", "video": "\uE714", "audio": "\uE8D6", "doc": "\uEA37", "pdf": "\uE8A5",
    "office": "\uE7C3", "sheet": "\uE80A", "data": "\uE943", "archive": "\uE7B8", "font": "\uE8D2",
    "sub": "\uE7F0", "update": "\uE895", "info": "\uE946",
}

_FAM: dict[str, str] = {}


def _families():
    if not _FAM:
        have = set(tkfont.families())
        _FAM["text"] = "Segoe UI Variable Text" if "Segoe UI Variable Text" in have else "Segoe UI"
        _FAM["display"] = ("Segoe UI Variable Display" if "Segoe UI Variable Display" in have
                           else ("Segoe UI Semibold" if "Segoe UI Semibold" in have else "Segoe UI"))
        _FAM["icons"] = "Segoe Fluent Icons" if "Segoe Fluent Icons" in have else "Segoe MDL2 Assets"
    return _FAM


def f(size=14, weight="normal"):
    return ctk.CTkFont(family=_families()["text"], size=size, weight=weight)


def fd(size=28):
    fam = _families()["display"]
    return ctk.CTkFont(family=fam, size=size, weight="normal" if "Semibold" in fam else "bold")


def fi(size=16):
    return ctk.CTkFont(family=_families()["icons"], size=size)


def resource(*parts):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, *parts)


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}".replace(".", ",")
        n /= 1024
    return ""


def reveal(path: str):
    if os.path.isdir(path):
        subprocess.Popen(["explorer", os.path.normpath(path)])
    else:
        subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')


def category_of(path: str) -> str:
    g = F.groups_for(F.ext_of(path), engines.office_available())
    return g[0][0] if g else "data"


# ---------------------------------------------------------------- Bausteine
def button(master, text, command=None, kind="standard", glyph=None, width=0, height=32):
    styles = {
        "accent": dict(fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color=ON_ACCENT, border_width=0),
        "standard": dict(fg_color=CTL, hover_color=CTL_HOVER, text_color=TEXT, border_width=1,
                         border_color=CTL_BORDER),
        "subtle": dict(fg_color="transparent", hover_color=SUBTLE_HOVER, text_color=TEXT, border_width=0),
    }
    label = (glyph + "   " + text) if glyph and text else (glyph or text)
    b = ctk.CTkButton(master, text=label, command=command, corner_radius=4, height=height, width=width or 0,
                      font=f(14), **styles[kind])
    if glyph and not text:
        b.configure(font=fi(15), width=width or height)
    elif glyph:
        # Symbol + Text mit gemischter Schrift ist in Tk nicht möglich -> Symbol als eigenes Label
        b.configure(text=text)
        b._glyph = glyph
    return b


def icon(master, glyph, size=16, color=TEXT2, width=None):
    return ctk.CTkLabel(master, text=glyph, font=fi(size), text_color=color, width=width or size + 8)


def card(master, **kw):
    return ctk.CTkFrame(master, fg_color=CARD, corner_radius=6, border_width=1, border_color=CARD_BORDER, **kw)


def section(master, text):
    lbl = ctk.CTkLabel(master, text=text, font=f(14, "bold"), text_color=TEXT, anchor="w")
    lbl.pack(fill="x", padx=2, pady=(20, 8))
    return lbl


def setting_row(master, glyph, title, desc=None):
    """Fluent-Einstellungszeile: Symbol · Titel/Beschreibung · Steuerelement rechts (Spalte 2)."""
    c = card(master)
    c.pack(fill="x", pady=(0, 4))
    c.grid_columnconfigure(1, weight=1)
    icon(c, glyph, 18, TEXT, 28).grid(row=0, column=0, rowspan=2, padx=(18, 14), pady=16)
    ctk.CTkLabel(c, text=title, font=f(14), text_color=TEXT, anchor="w", height=20).grid(
        row=0, column=1, sticky="sw", pady=(14 if desc else 18, 0 if desc else 18))
    if desc:
        ctk.CTkLabel(c, text=desc, font=f(12), text_color=TEXT2, anchor="w", justify="left", height=18).grid(
            row=1, column=1, sticky="nw", pady=(1, 14))
    return c


def switch(master, on: bool, command):
    s = ctk.CTkSwitch(master, text="", command=command, progress_color=ACCENT, button_color=("#5d5d5d", "#d0d0d0"),
                      button_hover_color=("#3a3a3a", "#ffffff"), fg_color=CTL, border_width=1,
                      border_color=("#868686", "#9a9a9a"), switch_width=40, switch_height=20, width=48)
    if on:
        s.select()
    return s


def option_menu(master, values, command=None, variable=None, width=200):
    """Fluent-Dropdown: Auswahlmenü mit 1-px-Rahmen. Rückgabe: Rahmen mit .menu und .set()."""
    wrap = ctk.CTkFrame(master, fg_color=CTL_BORDER, corner_radius=5)
    m = ctk.CTkOptionMenu(wrap, values=values, command=command, variable=variable, width=width, height=30,
                          corner_radius=4, font=f(14), dropdown_font=f(14), fg_color=CTL,
                          button_color=CTL, button_hover_color=CTL_HOVER, text_color=TEXT,
                          dropdown_fg_color=CARD, dropdown_hover_color=SUBTLE_HOVER, dropdown_text_color=TEXT)
    m.pack(padx=1, pady=1)
    wrap.menu = m
    wrap.set = m.set
    return wrap


class IconButton(ctk.CTkFrame):
    """Schaltfläche mit Segoe-Symbol + Text (zwei Schriften), wie in Windows-11-Apps."""

    def __init__(self, master, text, glyph, command, kind="standard", height=32):
        accent = kind == "accent"
        super().__init__(master, corner_radius=4, height=height,
                         fg_color=ACCENT if accent else (CTL if kind == "standard" else "transparent"),
                         border_width=0 if kind != "standard" else 1, border_color=CTL_BORDER)
        self._kind, self._cmd, self._enabled = kind, command, True
        col = ON_ACCENT if accent else TEXT
        self.ic = ctk.CTkLabel(self, text=glyph, font=fi(14), text_color=col, width=16, height=24)
        self.ic.pack(side="left", padx=(12, 8), pady=3)
        self.tx = ctk.CTkLabel(self, text=text, font=f(14), text_color=col, height=24)
        self.tx.pack(side="left", padx=(0, 14), pady=3)
        for w in (self, self.ic, self.tx):
            w.bind("<Enter>", lambda e: self._hover(True))
            w.bind("<Leave>", lambda e: self._hover(False))
            w.bind("<Button-1>", lambda e: self._click())
            w.configure(cursor="hand2")

    def _base(self):
        return {"accent": ACCENT, "standard": CTL, "subtle": "transparent"}[self._kind]

    def _hover(self, on):
        if not self._enabled:
            return
        hov = {"accent": ACCENT_HOVER, "standard": CTL_HOVER, "subtle": SUBTLE_HOVER}[self._kind]
        self.configure(fg_color=hov if on else self._base())

    def _click(self):
        if self._enabled and self._cmd:
            self._cmd()

    def set(self, text=None, enabled=None):
        if text is not None:
            self.tx.configure(text=text)
        if enabled is not None and enabled != self._enabled:
            self._enabled = enabled
            if self._kind == "accent":
                self.configure(fg_color=ACCENT if enabled else ("#c5c5c5", "#434343"))
                col = ON_ACCENT if enabled else ("#ffffff", "#a0a0a0")
                self.ic.configure(text_color=col)
                self.tx.configure(text_color=col)


class NavItem(ctk.CTkFrame):
    def __init__(self, master, glyph, text, command):
        super().__init__(master, fg_color="transparent", corner_radius=4, height=38)
        self.pack_propagate(False)
        self._sel = False
        self.pill = ctk.CTkFrame(self, width=3, height=16, corner_radius=2, fg_color=ACCENT)
        self.ic = ctk.CTkLabel(self, text=glyph, font=fi(16), text_color=TEXT, width=20)
        self.ic.pack(side="left", padx=(16, 14))
        self.tx = ctk.CTkLabel(self, text=text, font=f(14), text_color=TEXT, anchor="w")
        self.tx.pack(side="left", fill="x", expand=True)
        for w in (self, self.ic, self.tx):
            w.bind("<Enter>", lambda e: self._hover(True))
            w.bind("<Leave>", lambda e: self._hover(False))
            w.bind("<Button-1>", lambda e: command())

    def _hover(self, on):
        if not self._sel:
            self.configure(fg_color=SUBTLE_HOVER if on else "transparent")

    def select(self, on: bool):
        self._sel = on
        self.configure(fg_color=SUBTLE if on else "transparent")
        if on:
            self.pill.place(x=0, rely=0.5, anchor="w")
        else:
            self.pill.place_forget()


class BaseWindow(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=BG)
        if HAS_DND:
            try:
                self.TkdndVersion = TkinterDnD._require(self)
                self.dnd_ok = True
            except Exception:
                self.dnd_ok = False
        else:
            self.dnd_ok = False
        try:
            self.iconbitmap(resource("assets", "peckverter.ico"))
        except Exception:
            pass
        _families()

    def drop_target(self, widget, handler):
        if not self.dnd_ok:
            return
        try:
            widget.drop_target_register(DND_FILES)
            widget.dnd_bind("<<Drop>>", lambda e: handler(list(self.tk.splitlist(e.data))))
        except Exception:
            pass

    def logo(self, size):
        try:
            from PIL import Image
            return ctk.CTkImage(Image.open(resource("assets", "logo.png")), size=(size, size))
        except Exception:
            return None


# ---------------------------------------------------------------- Job-Zeile
class JobRow(ctk.CTkFrame):
    def __init__(self, master, path: str, job: Job | None = None, on_remove=None, compact=False):
        super().__init__(master, fg_color=CARD, corner_radius=6, border_width=1, border_color=CARD_BORDER)
        self.path = path
        self.job = job
        cat = category_of(path)
        self.grid_columnconfigure(1, weight=1)

        icon(self, GLYPH.get(cat, GLYPH["doc"]), 20, TEXT2, 28).grid(row=0, column=0, rowspan=2,
                                                                    padx=(16, 12), pady=12)
        name = os.path.basename(path)
        limit = 42 if compact else 70
        if len(name) > limit:
            name = name[: limit - 3] + "…"
        ctk.CTkLabel(self, text=name, font=f(14), text_color=TEXT, anchor="w", height=20).grid(
            row=0, column=1, sticky="sw", pady=(12, 0))
        try:
            size = human_size(os.path.getsize(path))
        except OSError:
            size = "?"
        self.sub = ctk.CTkLabel(self, text=f"{F.CATEGORY_NAMES.get(cat, '')} · {F.ext_of(path).upper()} · {size}",
                                font=f(12), text_color=TEXT2, anchor="w", height=18)
        self.sub.grid(row=1, column=1, sticky="nw", pady=(1, 12))

        right = ctk.CTkFrame(self, fg_color="transparent")
        right.grid(row=0, column=2, rowspan=2, padx=(8, 8))
        w = 120 if compact else 160
        self.status = ctk.CTkLabel(right, text="", font=f(12), text_color=TEXT2, width=w, anchor="e", height=18)
        self.status.pack(anchor="e")
        self.bar = ctk.CTkProgressBar(right, width=w, height=3, corner_radius=2, progress_color=ACCENT,
                                      fg_color=TRACK)
        self.bar.set(0)
        self.open_btn = ctk.CTkButton(self, text=GLYPH["folder"], font=fi(15), width=32, height=32, corner_radius=4,
                                      fg_color="transparent", hover_color=SUBTLE_HOVER, text_color=TEXT2,
                                      command=self._reveal)
        if on_remove:
            self.rm = ctk.CTkButton(self, text=GLYPH["close"], font=fi(11), width=32, height=32, corner_radius=4,
                                    fg_color="transparent", hover_color=SUBTLE_HOVER, text_color=TEXT2,
                                    text_color_disabled=TEXT3, command=lambda: on_remove(self))
            self.rm.grid(row=0, column=4, rowspan=2, padx=(0, 10))
        else:
            self.rm = None
        self._last = None

    def _reveal(self):
        if self.job and self.job.outputs:
            reveal(self.job.outputs[0])

    def refresh(self):
        j = self.job
        if not j:
            return
        key = (j.state, round(j.progress or -1, 3), j.text)
        if key == self._last:
            return
        self._last = key
        if j.state in ("wait", "run"):
            self.open_btn.grid_forget()
            if not self.bar.winfo_ismapped():
                self.bar.pack(anchor="e", pady=(6, 0))
            if j.progress is None:
                if self.bar.cget("mode") != "indeterminate":
                    self.bar.configure(mode="indeterminate")
                    self.bar.start()
            else:
                if self.bar.cget("mode") != "determinate":
                    self.bar.stop()
                    self.bar.configure(mode="determinate")
                self.bar.set(j.progress)
            self.status.configure(text=j.text[:40], text_color=TEXT2)
            if self.rm:
                self.rm.configure(state="disabled" if j.state == "run" else "normal")
        elif j.state == "done":
            self.bar.stop()
            self.bar.pack_forget()
            self.status.configure(text="✓  " + j.text, text_color=OK)
            self.open_btn.grid(row=0, column=3, rowspan=2, padx=(0, 2))
            if self.rm:
                self.rm.configure(state="normal")
        elif j.state == "error":
            self.bar.stop()
            self.bar.pack_forget()
            self.status.configure(text="Fehlgeschlagen", text_color=DANGER)
            self.sub.configure(text=j.text, text_color=DANGER)
            if self.rm:
                self.rm.configure(state="normal")


# ================================================================ Hauptfenster
class MainWindow(BaseWindow):
    NAV = (("convert", "convert", "Konvertieren"), ("formats", "formats", "Formate"))
    NAV_BOTTOM = (("about", "about", "Info"), ("settings", "settings", "Einstellungen"))

    def __init__(self, files: list[str] | None = None):
        super().__init__()
        self.title(APP_NAME)
        self.geometry("1100x720")
        self.minsize(920, 600)
        self.runner = Runner(2)
        self.rows: list[JobRow] = []
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self.content = ctk.CTkFrame(self, fg_color=CONTENT, corner_radius=8, border_width=1, border_color=DIVIDER)
        self.content.grid(row=0, column=1, sticky="nsew", padx=(0, 0), pady=(0, 0))
        # rechte/untere Rundung abschneiden: Inhalt reicht über den Fensterrand
        self.content.grid_configure(padx=(0, 0))
        self.content.grid_rowconfigure(1, weight=1)
        self.content.grid_columnconfigure(0, weight=1)
        self.upd_state: dict = {}
        self.upd_info: updater.UpdateInfo | None = None
        self.pages = {
            "convert": self._build_convert(),
            "formats": self._build_formats(),
            "about": self._build_about(),
            "settings": self._build_settings(),
        }
        self.show("convert")
        self.add_files(files or [])
        self.bind_all("<Control-o>", lambda e: self.pick_files())
        self.after(150, self._tick)
        if CONFIG.get("auto_update", True) and not os.environ.get("PECKVERTER_NO_UPDATE"):
            self.after(1500, lambda: self.check_updates(manual=False))

    # ---------------- Updates
    def check_updates(self, manual=True):
        if self.upd_state.get("phase") in ("check", "download", "install"):
            return
        self.upd_state = {"phase": "check", "manual": manual}
        if manual:
            self._about_status("Suche nach Updates …")

        def work():
            try:
                self.upd_state["info"] = updater.check()
                self.upd_state["phase"] = "checked"
            except Exception as e:  # noqa: BLE001
                self.upd_state["error"] = str(e)
                self.upd_state["phase"] = "failed"

        threading.Thread(target=work, daemon=True).start()
        self.after(200, self._upd_poll)

    def _about_status(self, text, color=TEXT2):
        if hasattr(self, "upd_label"):
            self.upd_label.configure(text=text, text_color=color)

    def _upd_poll(self):
        st = self.upd_state
        ph = st.get("phase")
        if ph == "check":
            self.after(200, self._upd_poll)
            return
        if ph == "failed":
            if st.get("manual"):
                self._about_status("Keine Verbindung zu GitHub. Bitte später erneut versuchen.", DANGER)
            return
        if ph == "checked":
            info: updater.UpdateInfo = st["info"]
            self.upd_info = info
            if not info.newer:
                self._about_status(f"Du hast die neueste Version ({VERSION}).", OK)
                return
            n = info.behind
            self._about_status(f"Neue Version {info.latest.version} verfügbar"
                               + (f" ({n} Updates verpasst)." if n > 1 else "."), ACCENT)
            st["phase"] = "offered"
            self._show_banner(info)
            if info.automatic:
                self.start_update()
            return
        if ph == "download":
            done, total = st.get("done", 0), st.get("total", 0)
            if total:
                self.ban_bar.set(done / total)
                self.ban_text.configure(text=f"Update wird geladen … {done / 1048576:.0f} von {total / 1048576:.0f} MB")
            self.after(150, self._upd_poll)
            return
        if ph == "downloaded":
            if self._busy():
                self.ban_text.configure(text="Update ist bereit. Es wird installiert, sobald die laufenden "
                                             "Konvertierungen fertig sind.")
                self.after(1000, self._upd_poll)
                return
            st["phase"] = "install"
            self.ban_bar.set(1)
            self.ban_text.configure(text="Update wird installiert. Peckverter startet danach automatisch neu …")
            self.update_idletasks()
            try:
                quit_now = updater.run_installer(st["path"])
            except OSError as e:
                st["phase"] = "offered"
                self.ban_text.configure(text=f"Installer konnte nicht gestartet werden: {e}")
                self._ban_buttons(retry=True)
                return
            if quit_now:
                self.after(600, self.destroy)
            else:  # Testmodus
                self.ban_text.configure(text=f"Testmodus: Installer liegt bereit unter {st['path']}")
            return
        if ph == "dlfailed":
            self.ban_text.configure(text="Download fehlgeschlagen. Bitte Internetverbindung prüfen.")
            self.ban_bar.grid_remove()
            self._ban_buttons(retry=True)

    def _busy(self):
        return any(r.job and r.job.state in ("wait", "run") for r in self.rows)

    def _show_banner(self, info: updater.UpdateInfo):
        if getattr(self, "banner", None):
            self.banner.destroy()
        rel = info.latest
        b = ctk.CTkFrame(self.content, fg_color=(_mix(_AL, "#ffffff", .88), _mix(_AD, "#272727", .82)),
                         corner_radius=6, border_width=1, border_color=(_mix(_AL, "#ffffff", .6), _mix(_AD, "#272727", .5)))
        b.grid(row=0, column=0, sticky="ew", padx=40, pady=(20, 0))
        b.grid_columnconfigure(1, weight=1)
        icon(b, GLYPH["update"], 18, ACCENT, 28).grid(row=0, column=0, rowspan=3, padx=(16, 12), pady=14, sticky="n")
        title = (f"Peckverter wird auf Version {rel.version} aktualisiert" if info.automatic
                 else f"Neue Version verfügbar: Peckverter {rel.version}")
        ctk.CTkLabel(b, text=title, font=f(14, "bold"), text_color=TEXT, anchor="w").grid(
            row=0, column=1, sticky="w", pady=(12, 0))
        if info.automatic:
            txt = (f"Du hast {info.behind} Updates verpasst, deshalb wird automatisch aktualisiert. "
                   "Deine Einstellungen bleiben erhalten.")
        else:
            txt = f"Du hast Version {info.current}. Das Update ist freiwillig und dauert etwa eine Minute."
        self.ban_text = ctk.CTkLabel(b, text=txt, font=f(12), text_color=TEXT2, anchor="w", justify="left")
        self.ban_text.grid(row=1, column=1, sticky="w", pady=(2, 12))
        self.ban_bar = ctk.CTkProgressBar(b, height=4, corner_radius=2, progress_color=ACCENT, fg_color=TRACK)
        self.ban_bar.set(0)
        self.ban_btns = ctk.CTkFrame(b, fg_color="transparent", width=1, height=1)
        self.ban_btns.grid(row=0, column=2, rowspan=2, padx=16)
        self.banner = b
        if not info.automatic:
            self._ban_buttons()

    def _ban_buttons(self, retry=False):
        for w in self.ban_btns.winfo_children():
            w.destroy()
        rel = self.upd_info.latest
        button(self.ban_btns, "Was ist neu?", lambda: webbrowser.open(rel.page), kind="subtle").pack(side="left", padx=2)
        if rel.asset_url:
            button(self.ban_btns, "Erneut versuchen" if retry else "Jetzt aktualisieren", self.start_update,
                   kind="accent").pack(side="left", padx=2)
        if not self.upd_info.automatic:
            button(self.ban_btns, "", self._hide_banner, kind="subtle", glyph=GLYPH["close"]).pack(side="left", padx=2)

    def _hide_banner(self):
        if getattr(self, "banner", None):
            self.banner.destroy()
            self.banner = None

    def start_update(self):
        info = self.upd_info
        if not info or not info.latest or not info.latest.asset_url:
            return
        if self.upd_state.get("phase") in ("download", "downloaded", "install"):
            return
        if not getattr(self, "banner", None):
            self._show_banner(info)
        for w in self.ban_btns.winfo_children():
            w.destroy()
        self.ban_bar.grid(row=2, column=1, sticky="ew", pady=(0, 14))
        self.ban_bar.set(0)
        self.ban_text.configure(text="Update wird geladen …")
        st = self.upd_state = {"phase": "download"}

        def prog(done, total):
            st["done"], st["total"] = done, total

        def work():
            try:
                st["path"] = updater.download(info.latest, prog)
                st["phase"] = "downloaded"
            except Exception as e:  # noqa: BLE001
                st["error"] = str(e)
                st["phase"] = "dlfailed"

        threading.Thread(target=work, daemon=True).start()
        self.after(150, self._upd_poll)

    # ---------------- Seitenleiste
    def _build_sidebar(self):
        sb = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0, width=280)
        sb.grid(row=0, column=0, sticky="ns")
        sb.grid_propagate(False)
        sb.pack_propagate(False)
        ctk.CTkFrame(sb, fg_color="transparent", height=12).pack()
        self.nav: dict[str, NavItem] = {}
        for key, g, txt in self.NAV:
            it = NavItem(sb, GLYPH[g], txt, lambda k=key: self.show(k))
            it.pack(fill="x", padx=6, pady=2)
            self.nav[key] = it
        for key, g, txt in reversed(self.NAV_BOTTOM):
            it = NavItem(sb, GLYPH[g], txt, lambda k=key: self.show(k))
            it.pack(side="bottom", fill="x", padx=6, pady=2)
            self.nav[key] = it
        ctk.CTkFrame(sb, fg_color="transparent", height=8).pack(side="bottom")

    def show(self, key):
        for k, p in self.pages.items():
            p.grid_forget()
            self.nav[k].select(k == key)
        self.pages[key].grid(row=1, column=0, sticky="nsew", padx=1, pady=1)

    def _page(self, title, desc=None, scroll=True):
        page = ctk.CTkFrame(self.content, fg_color="transparent", corner_radius=0)
        page.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(page, text=title, font=fd(28), text_color=TEXT, anchor="w").grid(
            row=0, column=0, sticky="ew", padx=40, pady=(28, 0 if desc else 12))
        if desc:
            ctk.CTkLabel(page, text=desc, font=f(14), text_color=TEXT2, anchor="w", justify="left").grid(
                row=1, column=0, sticky="ew", padx=40, pady=(6, 12))
        if scroll:
            page.grid_rowconfigure(2, weight=1)
            body = ctk.CTkScrollableFrame(page, fg_color="transparent", corner_radius=0,
                                          scrollbar_button_color=TRACK, scrollbar_button_hover_color=TEXT3)
            body.grid(row=2, column=0, sticky="nsew", padx=(32, 8), pady=(0, 16))
            inner = ctk.CTkFrame(body, fg_color="transparent")
            inner.pack(fill="x", padx=(8, 24))
            return page, inner
        return page, None

    # ---------------- Seite: Konvertieren
    def _build_convert(self):
        page, _ = self._page("Konvertieren",
                             "Bilder, Videos, Musik, Dokumente, PDFs, Tabellen und Archive – alles direkt auf diesem PC.",
                             scroll=False)
        page.grid_rowconfigure(3, weight=1)

        self.drop = card(page, height=150)
        self.drop.grid(row=2, column=0, sticky="ew", padx=40, pady=(4, 0))
        self.drop.grid_propagate(False)
        self.drop.grid_columnconfigure(0, weight=1)
        self.drop.grid_rowconfigure((0, 4), weight=1)
        icon(self.drop, GLYPH["upload"], 28, ACCENT, 40).grid(row=1, column=0, pady=(0, 6))
        ctk.CTkLabel(self.drop, text="Dateien oder Ordner hierher ziehen" if self.dnd_ok else "Dateien hinzufügen",
                     font=f(16, "bold"), text_color=TEXT).grid(row=2, column=0)
        btns = ctk.CTkFrame(self.drop, fg_color="transparent")
        btns.grid(row=3, column=0, pady=(10, 0))
        IconButton(btns, "Dateien auswählen", GLYPH["add"], self.pick_files).pack(side="left", padx=4)
        IconButton(btns, "Ordner auswählen", GLYPH["folder"], self.pick_folder).pack(side="left", padx=4)
        for w in [self.drop] + list(self.drop.winfo_children()):
            self.drop_target(w, self.add_files)

        self.list_head = ctk.CTkLabel(page, text="", font=f(14, "bold"), text_color=TEXT, anchor="w")
        self.list = ctk.CTkScrollableFrame(page, fg_color="transparent", corner_radius=0,
                                           scrollbar_button_color=TRACK, scrollbar_button_hover_color=TEXT3)
        self.list.grid(row=3, column=0, sticky="nsew", padx=(32, 8), pady=(12, 0))
        self.list.grid_columnconfigure(0, weight=1)
        self.drop_target(self.list, self.add_files)
        self.empty = ctk.CTkFrame(self.list, fg_color="transparent")
        ctk.CTkLabel(self.empty, text="Noch keine Dateien in der Liste.", font=f(14), text_color=TEXT2).pack(
            pady=(28, 2))
        ctk.CTkLabel(self.empty, text="Tipp: Rechtsklick auf eine Datei im Explorer → „Convert to“ konvertiert sofort.",
                     font=f(12), text_color=TEXT3).pack()
        self.empty.grid(row=0, column=0)

        # Aktionsleiste unten (wie Freiraum)
        bar = ctk.CTkFrame(page, fg_color=BG, corner_radius=0, height=64)
        bar.grid(row=4, column=0, sticky="ew")
        bar.grid_propagate(False)
        ctk.CTkFrame(bar, fg_color=DIVIDER, height=1, corner_radius=0).place(x=0, y=0, relwidth=1)
        bar.grid_columnconfigure(0, weight=1)
        bar.grid_rowconfigure(0, weight=1)
        self.info = ctk.CTkLabel(bar, text="", font=f(14), text_color=TEXT2, anchor="w")
        self.info.grid(row=0, column=0, sticky="w", padx=40)
        ctk.CTkButton(bar, text="Liste leeren", width=0, height=32, corner_radius=4, font=f(14),
                      fg_color="transparent", hover_color=SUBTLE_HOVER, text_color=TEXT,
                      command=self.clear).grid(row=0, column=1, padx=4)
        ctk.CTkLabel(bar, text="Konvertieren in", font=f(14), text_color=TEXT2).grid(row=0, column=2, padx=(16, 8))
        self.target_var = tk.StringVar(value="—")
        self.target_menu = option_menu(bar, ["—"], variable=self.target_var, width=250)
        self.target_menu.grid(row=0, column=3)
        self.go = IconButton(bar, "Konvertieren", GLYPH["convert"], self.start, kind="accent")
        self.go.grid(row=0, column=4, padx=(8, 24))
        return page

    def pick_files(self):
        files = filedialog.askopenfilenames(title="Dateien auswählen")
        if files:
            self.add_files(list(files))

    def pick_folder(self):
        d = filedialog.askdirectory(title="Ordner auswählen")
        if d:
            self.add_files([d])

    def add_files(self, files):
        known = {r.path for r in self.rows}
        for p in files:
            if os.path.isdir(p):
                for root, _, fs in os.walk(p):
                    for fn in fs:
                        full = os.path.join(root, fn)
                        if F.groups_for(F.ext_of(full)) and full not in known:
                            self._add_row(full)
                            known.add(full)
                continue
            if os.path.isfile(p) and p not in known:
                self._add_row(p)
                known.add(p)
        self._update_targets()

    def _add_row(self, path):
        self.empty.grid_forget()
        row = JobRow(self.list, path, on_remove=self.remove_row)
        row.grid(row=len(self.rows), column=0, sticky="ew", pady=(0, 4), padx=(8, 24))
        self.drop_target(row, self.add_files)
        self.rows.append(row)
        if not F.groups_for(F.ext_of(path), engines.office_available()):
            row.sub.configure(text=f"Format .{F.ext_of(path)} wird nicht unterstützt", text_color=WARN)

    def remove_row(self, row):
        if row.job and row.job.state == "run":
            return
        self.rows.remove(row)
        row.destroy()
        for i, r in enumerate(self.rows):
            r.grid(row=i, column=0, sticky="ew", pady=(0, 4), padx=(8, 24))
        if not self.rows:
            self.empty.grid(row=0, column=0)
        self._update_targets()

    def clear(self):
        for r in list(self.rows):
            if not (r.job and r.job.state == "run"):
                self.remove_row(r)

    def _update_targets(self):
        pending = [r.path for r in self.rows if F.groups_for(F.ext_of(r.path), engines.office_available())]
        opts = F.common_targets(pending, engines.office_available()) if pending else []
        self._label_map = {lbl: t for t, lbl, _ in opts}
        if opts:
            labels = [lbl for _, lbl, _ in opts]
            self.target_menu.menu.configure(values=labels)
            if self.target_var.get() not in labels:
                self.target_var.set(labels[0])
        else:
            self.target_menu.menu.configure(values=["—"])
            self.target_var.set("—")
        n = len(self.rows)
        if n:
            total = 0
            for r in self.rows:
                try:
                    total += os.path.getsize(r.path)
                except OSError:
                    pass
            self.info.configure(text=f"{n} {'Datei' if n == 1 else 'Dateien'} · {human_size(total)}"
                                + ("" if opts else " · Format nicht unterstützt"))
        else:
            self.info.configure(text="Keine Dateien ausgewählt")

    def start(self):
        target = getattr(self, "_label_map", {}).get(self.target_var.get())
        if not target:
            return
        for r in self.rows:
            if r.job and r.job.state in ("wait", "run"):
                continue
            if not F.engine_for(F.ext_of(r.path), target, engines.office_available()):
                continue
            r.job = Job(r.path, target)
            r._last = None
            self.runner.submit(r.job)

    def _tick(self):
        for r in self.rows:
            r.refresh()
        busy = sum(1 for r in self.rows if r.job and r.job.state in ("wait", "run"))
        can = bool(getattr(self, "_label_map", {}))
        self.go.set(text=f"Läuft … ({busy})" if busy else "Konvertieren", enabled=not busy and can)
        self.after(150, self._tick)

    # ---------------- Seite: Formate
    def _build_formats(self):
        page, body = self._page("Formate", "Diese Dateitypen kann Peckverter lesen und erzeugen.")
        office = engines.office_available()
        groups = [
            ("image", "Bilder", F.IMAGE_IN, F.IMAGE_OUT + ["pdf"]),
            ("video", "Video", F.VIDEO_IN, F.VIDEO_OUT + F.VIDEO_AUDIO_OUT),
            ("audio", "Audio", F.AUDIO_IN, F.AUDIO_OUT),
            ("office", "Office (Word, Excel, PowerPoint)", F.OFFICE_WRITER | F.OFFICE_CALC | F.OFFICE_IMPRESS,
             sorted(set(F.OFFICE_WRITER_OUT + F.OFFICE_CALC_OUT + F.OFFICE_IMPRESS_OUT))),
            ("pdf", "PDF", F.PDF_IN, F.PDF_OUT),
            ("doc", "Dokumente und E-Books", F.DOC_IN, F.DOC_OUT),
            ("sheet", "Tabellen", F.SHEET_IN, F.SHEET_OUT),
            ("data", "Daten", F.DATA_IN, F.DATA_OUT),
            ("archive", "Archive", F.ARCHIVE_IN, F.ARCHIVE_OUT),
            ("font", "Schriften", F.FONT_IN, ["ttf", "otf", "woff", "woff2"]),
            ("sub", "Untertitel", F.SUB_IN, F.SUB_OUT),
        ]
        for cat, name, ins, outs in groups:
            if cat == "office" and not office:
                continue
            c = card(body)
            c.pack(fill="x", pady=(0, 4))
            c.grid_columnconfigure(1, weight=1)
            icon(c, GLYPH[cat], 20, TEXT2, 28).grid(row=0, column=0, rowspan=3, padx=(18, 14), pady=14, sticky="n")
            ctk.CTkLabel(c, text=name, font=f(14), text_color=TEXT, anchor="w").grid(
                row=0, column=1, sticky="w", pady=(12, 2))
            ctk.CTkLabel(c, text="Von:  " + ", ".join(sorted(e.upper() for e in ins)), font=f(12), text_color=TEXT2,
                         anchor="w", justify="left", wraplength=640).grid(row=1, column=1, sticky="w", padx=(0, 18))
            ctk.CTkLabel(c, text="Nach:  " + ", ".join(o.upper() for o in outs), font=f(12), text_color=TEXT,
                         anchor="w", justify="left", wraplength=640).grid(row=2, column=1, sticky="w",
                                                                          padx=(0, 18), pady=(0, 12))
        return page

    # ---------------- Seite: Einstellungen
    def _build_settings(self):
        page, body = self._page("Einstellungen")

        section(body, "Allgemein")
        c = setting_row(body, GLYPH["menu"], "Explorer-Rechtsklick „Convert to“",
                        "Rechtsklick auf eine Datei → Convert to → Zielformat. Konvertiert sofort.")
        self.sw_ctx = switch(c, shellmenu.is_registered(), self._toggle_ctx)
        self.sw_ctx.grid(row=0, column=2, rowspan=2, padx=20)

        c = setting_row(body, GLYPH["folder"], "Speicherort", self._out_text())
        self.out_desc = c.grid_slaves(row=1, column=1)[0]
        self.out_mode = option_menu(c, ["Neben der Originaldatei", "Eigener Ordner …"], command=self._out_mode,
                                    width=230)
        self.out_mode.set("Eigener Ordner …" if CONFIG["output_mode"] == "custom" else "Neben der Originaldatei")
        self.out_mode.grid(row=0, column=2, rowspan=2, padx=20)

        c = setting_row(body, GLYPH["warn"], "Vorhandene Dateien überschreiben",
                        "Aus: Es wird automatisch „Name (1).ext“ verwendet.")
        sw = switch(c, CONFIG["overwrite"], lambda: self._set("overwrite", bool(sw.get())))
        sw.grid(row=0, column=2, rowspan=2, padx=20)

        c = setting_row(body, GLYPH["check"], "Fortschrittsfenster automatisch schließen",
                        "Schließt das kleine Fenster nach einer erfolgreichen Rechtsklick-Konvertierung.")
        sw2 = switch(c, CONFIG["auto_close"], lambda: self._set("auto_close", bool(sw2.get())))
        sw2.grid(row=0, column=2, rowspan=2, padx=20)

        c = setting_row(body, GLYPH["update"], "Automatisch nach Updates suchen",
                        "Beim Start nachsehen, ob es eine neue Version gibt. Bei 2 verpassten Updates "
                        "wird automatisch aktualisiert.")
        sw3 = switch(c, CONFIG.get("auto_update", True), lambda: self._set("auto_update", bool(sw3.get())))
        sw3.grid(row=0, column=2, rowspan=2, padx=20)

        section(body, "Qualität")
        c = setting_row(body, GLYPH["image"], "Bildqualität", "Für JPG, WEBP und AVIF")
        qwrap = ctk.CTkFrame(c, fg_color="transparent")
        qwrap.grid(row=0, column=2, rowspan=2, padx=20)
        qlab = ctk.CTkLabel(qwrap, text=str(CONFIG["image_quality"]), font=f(14), text_color=TEXT, width=32)
        sl = ctk.CTkSlider(qwrap, from_=50, to=100, number_of_steps=50, width=180, button_color=ACCENT,
                           button_hover_color=ACCENT_HOVER, progress_color=ACCENT, fg_color=TRACK,
                           command=lambda v: (qlab.configure(text=str(int(v))), self._set("image_quality", int(v))))
        sl.set(CONFIG["image_quality"])
        sl.pack(side="left")
        qlab.pack(side="left", padx=(8, 0))

        def opt(glyph, title, desc, values, key, mapping=None):
            row = setting_row(body, glyph, title, desc)
            inv = {v: k for k, v in (mapping or {}).items()}
            cur = CONFIG[key]
            om = option_menu(row, values, command=lambda v: self._set(key, (mapping or {}).get(v, v)), width=160)
            om.set(inv.get(cur, cur) if mapping else str(cur))
            om.grid(row=0, column=2, rowspan=2, padx=20)

        opt(GLYPH["audio"], "MP3-Bitrate", "Höher klingt besser, wird aber größer",
            ["128k", "192k", "256k", "320k"], "audio_bitrate")
        opt(GLYPH["video"], "Videoqualität", "Gilt für MP4, MKV, WEBM und MOV",
            ["Sehr hoch", "Hoch", "Standard", "Klein"], "video_crf",
            {"Sehr hoch": 16, "Hoch": 20, "Standard": 23, "Klein": 28})
        opt(GLYPH["pdf"], "PDF als Bild", "Auflösung beim Umwandeln von PDF-Seiten in Bilder",
            ["100 DPI", "150 DPI", "200 DPI", "300 DPI"], "pdf_dpi",
            {"100 DPI": 100, "150 DPI": 150, "200 DPI": 200, "300 DPI": 300})

        section(body, "Mitgelieferte Programme")
        for name, ok in engines.engine_status().items():
            c = setting_row(body, GLYPH["check"] if ok else GLYPH["warn"], name)
            ctk.CTkLabel(c, text="Bereit" if ok else "Fehlt", font=f(12), text_color=OK if ok else DANGER).grid(
                row=0, column=2, rowspan=2, padx=20)
        return page

    def _set(self, key, val):
        CONFIG[key] = val
        CONFIG.save()

    def _out_text(self):
        if CONFIG["output_mode"] == "custom" and CONFIG["output_dir"]:
            return CONFIG["output_dir"]
        return "Konvertierte Dateien landen im selben Ordner wie das Original."

    def _out_mode(self, v):
        if v.startswith("Eigener"):
            d = filedialog.askdirectory(title="Zielordner wählen")
            if d:
                self._set("output_dir", d)
                self._set("output_mode", "custom")
            elif CONFIG["output_mode"] != "custom":
                self.out_mode.set("Neben der Originaldatei")
        else:
            self._set("output_mode", "same")
        self.out_desc.configure(text=self._out_text())

    def _toggle_ctx(self):
        if self.sw_ctx.get():
            shellmenu.register()
            self._set("context_menu", True)
        else:
            shellmenu.unregister()
            self._set("context_menu", False)

    # ---------------- Seite: Info
    def _build_about(self):
        page, body = self._page("Info")
        c = card(body)
        c.pack(fill="x", pady=(0, 4))
        img = self.logo(56)
        if img:
            ctk.CTkLabel(c, image=img, text="").grid(row=0, column=0, rowspan=2, padx=(20, 16), pady=18)
        ctk.CTkLabel(c, text=f"{APP_NAME}", font=fd(20), text_color=TEXT, anchor="w").grid(
            row=0, column=1, sticky="sw", pady=(18, 0))
        ctk.CTkLabel(c, text=f"Version {VERSION} · Offline-Datei-Konverter für Windows", font=f(12),
                     text_color=TEXT2, anchor="w").grid(row=1, column=1, sticky="nw", pady=(0, 18))

        section(body, "Updates")
        c = setting_row(body, GLYPH["update"], "Peckverter aktuell halten", " ")
        self.upd_label = c.grid_slaves(row=1, column=1)[0]
        self.upd_label.configure(text="Neue Versionen kommen von github.com/cheatkurtl/peckverter.")
        button(c, "Nach Updates suchen", lambda: self.check_updates(manual=True)).grid(
            row=0, column=2, rowspan=2, padx=20)

        section(body, "Datenschutz")
        setting_row(body, GLYPH["shield"], "Konvertiert 100 % offline",
                    "Deine Dateien verlassen nie diesen PC. Online geht nur die Update-Prüfung.")
        section(body, "Enthaltene Programme und Lizenzen")
        for name, lic in (("FFmpeg", "GPL"), ("Pandoc", "GPL"), ("LibreOffice", "MPL 2.0"), ("PyMuPDF", "AGPL"),
                          ("Pillow", "HPND"), ("fontTools", "MIT"), ("py7zr", "LGPL"), ("customtkinter", "MIT")):
            c = setting_row(body, GLYPH["formats"], name)
            ctk.CTkLabel(c, text=lic, font=f(12), text_color=TEXT2).grid(row=0, column=2, rowspan=2, padx=20)
        return page


# ================================================================ Rechtsklick-Fenster
class QueueWindow(BaseWindow):
    def __init__(self, inbox: "queue.Queue[dict]"):
        super().__init__()
        self.inbox = inbox
        self.runner = Runner(2)
        self.rows: list[JobRow] = []
        self.title(APP_NAME)
        w, h = 540, 260
        self.geometry(f"{w}x{h}+{self.winfo_screenwidth() - w - 40}+{self.winfo_screenheight() - h - 100}")
        self.minsize(480, 220)
        self.attributes("-topmost", True)
        self.after(1500, lambda: self.attributes("-topmost", False))
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))
        img = self.logo(24)
        if img:
            ctk.CTkLabel(head, image=img, text="").pack(side="left")
        self.title_lbl = ctk.CTkLabel(head, text="Konvertiere …", font=fd(18), text_color=TEXT)
        self.title_lbl.pack(side="left", padx=12)

        self.list = ctk.CTkScrollableFrame(self, fg_color="transparent", scrollbar_button_color=TRACK,
                                           scrollbar_button_hover_color=TEXT3)
        self.list.grid(row=1, column=0, sticky="nsew", padx=(12, 4))
        self.list.grid_columnconfigure(0, weight=1)

        foot = ctk.CTkFrame(self, fg_color=CONTENT, corner_radius=0, height=60)
        foot.grid(row=2, column=0, sticky="ew")
        foot.pack_propagate(False)
        ctk.CTkFrame(foot, fg_color=DIVIDER, height=1, corner_radius=0).place(x=0, y=0, relwidth=1)
        self.foot_lbl = ctk.CTkLabel(foot, text="", font=f(12), text_color=TEXT2)
        self.foot_lbl.pack(side="left", padx=20)
        button(foot, "Schließen", self.destroy, width=96).pack(side="right", padx=(6, 16))
        self.open_btn = IconButton(foot, "Ordner öffnen", GLYPH["folder"], self._open_folder, kind="accent")
        self.close_at = None
        self.targets: set[str] = set()
        self.bind("<Enter>", lambda e: self._cancel_close())
        self.after(50, self._tick)

    def _cancel_close(self):
        self.close_at = None

    def _open_folder(self):
        for r in self.rows:
            if r.job and r.job.outputs:
                reveal(r.job.outputs[0])
                return

    def _take(self):
        while True:
            try:
                req = self.inbox.get_nowait()
            except queue.Empty:
                break
            target = req.get("to")
            for p in req.get("files", []):
                if not p:
                    continue
                if any(r.path == p and r.job.target == target for r in self.rows):
                    continue
                job = Job(p, target)
                row = JobRow(self.list, p, job=job, compact=True)
                row.grid(row=len(self.rows), column=0, sticky="ew", pady=(0, 4), padx=(8, 12))
                self.rows.append(row)
                self.runner.submit(job)
                self.targets.add(target)
                self.close_at = None
            n = len(self.rows)
            nh = min(150 + n * 68, 620)
            if self.winfo_height() < nh:
                x, y = self.winfo_x(), self.winfo_y()
                y = max(20, min(y, self.winfo_screenheight() - nh - 80))
                self.geometry(f"{self.winfo_width()}x{nh}+{x}+{y}")

    def _tick(self):
        import time
        self._take()
        for r in self.rows:
            r.refresh()
        tg = ", ".join(sorted(t.upper() for t in self.targets))
        total = len(self.rows)
        done = sum(1 for r in self.rows if r.job.state == "done")
        err = sum(1 for r in self.rows if r.job.state == "error")
        if total and done + err == total:
            self.title_lbl.configure(text=(f"Fertig – {done} von {total} konvertiert" if not err
                                           else f"{done} fertig, {err} fehlgeschlagen"))
            self.foot_lbl.configure(text=f"Ziel: {tg}")
            if done and not self.open_btn.winfo_ismapped():
                self.open_btn.pack(side="right", padx=0)
            if not err and CONFIG.get("auto_close") and self.close_at is None and not getattr(self, "_closed_once", False):
                self.close_at = time.time() + 5
                self._closed_once = True
            if self.close_at:
                left = int(self.close_at - time.time()) + 1
                self.foot_lbl.configure(text=f"Ziel: {tg}  ·  schließt in {left} s")
                if time.time() >= self.close_at:
                    self.destroy()
                    return
        elif total:
            self.title_lbl.configure(text=f"Konvertiere in {tg} …")
            self.foot_lbl.configure(text=f"{done} von {total} fertig")
            self._closed_once = False
        self.after(150, self._tick)
