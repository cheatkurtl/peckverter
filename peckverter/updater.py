"""Update-Prüfung über die GitHub-Releases von Peckverter.

Ablauf:
  * Beim Start (wenn in den Einstellungen erlaubt) werden die veröffentlichten Versionen abgefragt.
  * 1 neue Version     -> Hinweis mit Knopf „Jetzt aktualisieren“ (freiwillig).
  * 2+ neue Versionen  -> Peckverter aktualisiert sich automatisch.
Das Update ist der normale Installer, still ausgeführt. Er startet Peckverter danach neu.

Es werden keine Dateien und keine persönlichen Daten gesendet, nur eine normale Abfrage der Release-Liste.

Zum Testen:
  PECKVERTER_FAKE_VERSION=1.0.0   so tun, als wäre eine ältere Version installiert
  PECKVERTER_UPDATE_DRYRUN=1      Installer herunterladen, aber nicht starten
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from dataclasses import dataclass, field

from .config import APP_NAME, VERSION

REPO = "cheatkurtl/peckverter"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=50"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
AUTO_THRESHOLD = 2  # ab so vielen verpassten Versionen wird automatisch aktualisiert


def parse_version(s: str) -> tuple[int, ...] | None:
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", s or "")
    if not m:
        return None
    return tuple(int(x or 0) for x in m.groups())


def current_version() -> str:
    return os.environ.get("PECKVERTER_FAKE_VERSION") or VERSION


@dataclass
class Release:
    version: str
    title: str
    notes: str
    page: str
    asset_name: str = ""
    asset_url: str = ""
    asset_size: int = 0


@dataclass
class UpdateInfo:
    current: str
    newer: list[Release] = field(default_factory=list)   # neueste zuerst

    @property
    def latest(self) -> Release | None:
        return self.newer[0] if self.newer else None

    @property
    def behind(self) -> int:
        return len(self.newer)

    @property
    def automatic(self) -> bool:
        return self.behind >= AUTO_THRESHOLD and bool(self.latest and self.latest.asset_url)


def _get(url: str, timeout: float = 10):
    req = urllib.request.Request(url, headers={
        "User-Agent": f"{APP_NAME}/{VERSION}",
        "Accept": "application/vnd.github+json",
    })
    return urllib.request.urlopen(req, timeout=timeout)


def check(timeout: float = 10) -> UpdateInfo:
    """Fragt GitHub ab. Wirft eine Exception, wenn keine Verbindung besteht."""
    cur = current_version()
    cur_t = parse_version(cur) or (0,)
    with _get(API, timeout) as r:
        data = json.load(r)
    newer: list[tuple[tuple[int, ...], Release]] = []
    for rel in data:
        if rel.get("draft") or rel.get("prerelease"):
            continue
        v = parse_version(rel.get("tag_name", ""))
        if not v or v <= cur_t:
            continue
        r_ = Release(version=".".join(map(str, v)), title=rel.get("name") or rel.get("tag_name", ""),
                     notes=rel.get("body") or "", page=rel.get("html_url") or RELEASES_PAGE)
        for a in rel.get("assets", []):
            name = a.get("name", "")
            if name.lower().endswith(".exe") and "setup" in name.lower():
                r_.asset_name, r_.asset_url, r_.asset_size = name, a.get("browser_download_url", ""), a.get("size", 0)
                break
        newer.append((v, r_))
    newer.sort(key=lambda x: x[0], reverse=True)
    return UpdateInfo(current=cur, newer=[r for _, r in newer])


def download(rel: Release, progress=None, cancelled=lambda: False) -> str:
    """Lädt den Installer nach %TEMP%\\Peckverter-Update. Gibt den Pfad zurück."""
    folder = os.path.join(tempfile.gettempdir(), f"{APP_NAME}-Update")
    os.makedirs(folder, exist_ok=True)
    dst = os.path.join(folder, os.path.basename(rel.asset_name) or "Peckverter-Setup.exe")
    if os.path.exists(dst) and rel.asset_size and os.path.getsize(dst) == rel.asset_size:
        if progress:
            progress(rel.asset_size, rel.asset_size)
        return dst
    part = dst + ".part"
    done = 0
    with _get(rel.asset_url, timeout=30) as r, open(part, "wb") as out:
        total = int(r.headers.get("Content-Length") or rel.asset_size or 0)
        while True:
            if cancelled():
                raise InterruptedError("abgebrochen")
            chunk = r.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    if rel.asset_size and done != rel.asset_size:
        os.remove(part)
        raise IOError("Download unvollständig")
    os.replace(part, dst)
    return dst


def is_installed() -> bool:
    """True, wenn Peckverter über den Installer installiert wurde (und nicht als Entwicklerversion läuft)."""
    if not getattr(sys, "frozen", False):
        return False
    import winreg
    key = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{6B7C2E41-5D0A-4F7B-9C2E-7A1F0B3D9E11}_is1"
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (0, winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(root, key, 0, winreg.KEY_READ | view):
                    return True
            except OSError:
                pass
    return False


def run_installer(path: str) -> bool:
    """Startet den Installer. Installiert: still mit Neustart. Sonst: normaler Assistent.
    Gibt True zurück, wenn Peckverter sich jetzt beenden soll."""
    if os.environ.get("PECKVERTER_UPDATE_DRYRUN"):
        return False
    if is_installed():
        args = [path, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/autoupdate=1"]
    else:
        args = [path]
    subprocess.Popen(args, close_fds=True, creationflags=0x00000008)  # DETACHED_PROCESS
    return True
