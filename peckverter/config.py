"""Einstellungen in %APPDATA%\\Peckverter\\config.json."""
from __future__ import annotations

import json
import os

APP_NAME = "Peckverter"
VERSION = "1.3.0"

DEFAULTS = {
    "output_mode": "same",      # same | custom
    "output_dir": "",
    "overwrite": False,
    "image_quality": 92,
    "audio_bitrate": "320k",
    "video_crf": 20,
    "pdf_dpi": 200,
    "auto_close": True,
    "context_menu": True,
    "auto_update": True,
}


def config_dir() -> str:
    d = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP_NAME)
    os.makedirs(d, exist_ok=True)
    return d


class Config(dict):
    def __init__(self):
        super().__init__(DEFAULTS)
        self.path = os.path.join(config_dir(), "config.json")
        # Einstellungen vom früheren Namen „Konverto“ übernehmen
        old = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Konverto", "config.json")
        if not os.path.exists(self.path) and os.path.exists(old):
            try:
                import shutil
                shutil.copyfile(old, self.path)
            except OSError:
                pass
        try:
            with open(self.path, encoding="utf-8") as f:
                self.update(json.load(f))
        except Exception:
            pass

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(dict(self), f, indent=2, ensure_ascii=False)
        except OSError:
            pass


CONFIG = Config()
