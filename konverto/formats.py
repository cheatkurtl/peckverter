"""Format-Katalog: welche Eingabe in welche Ausgabe konvertiert werden kann."""
from __future__ import annotations

import os

# ---------------------------------------------------------------- Kategorien
IMAGE_IN = {
    "png", "jpg", "jpeg", "jfif", "jpe", "bmp", "dib", "gif", "tif", "tiff", "webp",
    "ico", "heic", "heif", "avif", "tga", "ppm", "pgm", "pbm", "pnm", "pcx", "psd",
    "dds", "icns", "jp2", "j2k", "sgi", "svg", "qoi",
}
IMAGE_OUT = ["png", "jpg", "webp", "avif", "heic", "bmp", "gif", "tiff", "ico", "tga", "ppm", "qoi"]

AUDIO_IN = {
    "mp3", "wav", "flac", "ogg", "oga", "m4a", "aac", "wma", "opus", "aiff", "aif",
    "amr", "ac3", "mka", "ape", "wv", "mp2", "dts", "caf", "au", "m4b", "spx", "tta",
}
AUDIO_OUT = ["mp3", "wav", "flac", "ogg", "opus", "m4a", "aac", "aiff", "wma", "ac3"]

VIDEO_IN = {
    "mp4", "mkv", "avi", "mov", "wmv", "flv", "webm", "m4v", "mpg", "mpeg", "3gp",
    "3g2", "ts", "mts", "m2ts", "ogv", "vob", "f4v", "asf", "divx", "mxf", "rm", "rmvb",
}
VIDEO_OUT = ["mp4", "mkv", "webm", "mov", "avi", "wmv", "flv", "mpg", "gif"]
VIDEO_AUDIO_OUT = ["mp3", "wav", "flac", "ogg", "m4a", "opus", "aac"]

SUB_IN = {"srt", "vtt", "ass", "ssa"}
SUB_OUT = ["srt", "vtt", "ass"]

# Pandoc (immer verfügbar, gebündelt)
DOC_IN = {"docx", "odt", "rtf", "md", "markdown", "html", "htm", "xhtml", "epub",
          "tex", "rst", "org", "ipynb", "txt", "fb2", "textile", "typ", "docbook", "opml"}
DOC_OUT = ["pdf", "docx", "odt", "rtf", "html", "md", "txt", "epub", "tex", "rst"]

# LibreOffice (gebündelt) – Office-Formate
OFFICE_WRITER = {"doc", "docx", "rtf", "odt", "wpd", "wps", "dot", "dotx", "docm", "pages"}
OFFICE_WRITER_OUT = ["pdf", "docx", "doc", "odt", "rtf", "txt", "html"]
OFFICE_CALC = {"xls", "xlsx", "xlsm", "ods", "xlsb", "numbers"}
OFFICE_CALC_OUT = ["pdf", "xlsx", "xls", "ods", "csv", "html"]
OFFICE_IMPRESS = {"ppt", "pptx", "pps", "ppsx", "odp", "key", "pptm"}
OFFICE_IMPRESS_OUT = ["pdf", "pptx", "ppt", "odp", "png"]

PDF_IN = {"pdf", "xps", "oxps"}
PDF_OUT = ["docx", "txt", "html", "md", "epub", "png", "jpg", "webp", "svg"]

SHEET_IN = {"xlsx", "xlsm", "csv", "tsv"}
SHEET_OUT = ["xlsx", "csv", "tsv", "json", "xml", "html", "md", "pdf"]

DATA_IN = {"json", "yaml", "yml", "toml", "xml", "plist"}
DATA_OUT = ["json", "yaml", "toml", "xml", "csv", "xlsx"]

ARCHIVE_IN = {"zip", "7z", "tar", "gz", "tgz", "bz2", "tbz2", "tbz", "xz", "txz", "cbz", "cb7", "jar"}
ARCHIVE_OUT = ["zip", "7z", "tar", "tar.gz", "tar.bz2", "tar.xz"]

FONT_IN = {"ttf", "otf", "woff", "woff2"}
FONT_OUT = ["ttf", "woff", "woff2"]

DOUBLE_EXT = ("tar.gz", "tar.bz2", "tar.xz")

CATEGORY_NAMES = {
    "image": "Bild", "audio": "Audio", "video": "Video", "sub": "Untertitel",
    "doc": "Dokument", "office": "Office", "pdf": "PDF", "sheet": "Tabelle",
    "data": "Daten", "archive": "Archiv", "font": "Schrift",
}

LABELS = {
    "jpg": "JPG", "md": "Markdown (MD)", "txt": "Text (TXT)", "tex": "LaTeX (TEX)",
    "tar.gz": "TAR.GZ", "tar.bz2": "TAR.BZ2", "tar.xz": "TAR.XZ", "ttf": "TTF / OTF",
    "html": "HTML", "rst": "reStructuredText",
}


def ext_of(path: str) -> str:
    name = os.path.basename(path).lower()
    for d in DOUBLE_EXT:
        if name.endswith("." + d):
            return d
    if name.endswith(".tar.gz"):
        return "tar.gz"
    return os.path.splitext(name)[1].lstrip(".")


def stem_of(path: str) -> str:
    name = os.path.basename(path)
    low = name.lower()
    for d in DOUBLE_EXT:
        if low.endswith("." + d):
            return name[: -(len(d) + 1)]
    return os.path.splitext(name)[0]


def label(target: str, src_cat: str | None = None) -> str:
    base = LABELS.get(target, target.upper())
    if src_cat == "video" and target in VIDEO_AUDIO_OUT and target not in VIDEO_OUT:
        return f"{base} (nur Audio)"
    if src_cat == "pdf" and target in ("png", "jpg", "webp", "svg"):
        return f"{base} (Seiten als Bilder)"
    if src_cat == "office" and target == "png":
        return "PNG (Folien als Bilder)"
    if target == "gif" and src_cat == "video":
        return "GIF (Animation)"
    return base


def groups_for(ext: str, office: bool = True) -> list[tuple[str, list[str]]]:
    """Liste von (Kategorie, [Ziele]) für eine Endung. Reihenfolge = Priorität."""
    ext = ext.lower()
    if ext == "jpeg" or ext == "jfif" or ext == "jpe":
        same = {"jpg"}
    elif ext in ("tif",):
        same = {"tiff"}
    elif ext in ("htm", "xhtml"):
        same = {"html"}
    elif ext in ("markdown",):
        same = {"md"}
    elif ext in ("yml",):
        same = {"yaml"}
    elif ext in ("aif",):
        same = {"aiff"}
    elif ext in ("tgz",):
        same = {"tar.gz"}
    elif ext in ("tbz2", "tbz"):
        same = {"tar.bz2"}
    elif ext in ("txz",):
        same = {"tar.xz"}
    elif ext == "otf":
        same = {"ttf"}
    else:
        same = {ext}

    out: list[tuple[str, list[str]]] = []
    used: set[str] = set(same)

    def add(cat: str, targets: list[str]):
        t = [x for x in targets if x not in used]
        if t:
            used.update(t)
            out.append((cat, t))

    if ext in IMAGE_IN:
        add("image", IMAGE_OUT + ["pdf"])
    if ext in VIDEO_IN:
        add("video", VIDEO_OUT)
        add("video", VIDEO_AUDIO_OUT)
    if ext in AUDIO_IN:
        add("audio", AUDIO_OUT)
    if ext in SUB_IN:
        add("sub", SUB_OUT)
    if ext in ("pdf", "xps", "oxps"):
        add("pdf", PDF_OUT)
    if office and ext in OFFICE_WRITER:
        add("office", OFFICE_WRITER_OUT)
    if office and ext in OFFICE_CALC:
        add("office", OFFICE_CALC_OUT)
    if office and ext in OFFICE_IMPRESS:
        add("office", OFFICE_IMPRESS_OUT)
    if ext in SHEET_IN:
        add("sheet", SHEET_OUT)
    if ext in DOC_IN:
        add("doc", DOC_OUT)
    if ext in DATA_IN:
        add("data", DATA_OUT)
    if ext in ARCHIVE_IN or ext in DOUBLE_EXT:
        add("archive", ARCHIVE_OUT)
    if ext in FONT_IN:
        add("font", FONT_OUT)
    return out


def engine_for(ext: str, target: str, office: bool = True) -> str | None:
    for cat, targets in groups_for(ext, office):
        if target in targets:
            return cat
    return None


def all_input_exts() -> list[str]:
    s = (IMAGE_IN | AUDIO_IN | VIDEO_IN | SUB_IN | DOC_IN | OFFICE_WRITER | OFFICE_CALC
         | OFFICE_IMPRESS | PDF_IN | SHEET_IN | DATA_IN | ARCHIVE_IN | FONT_IN)
    return sorted(s)


def common_targets(paths: list[str], office: bool = True) -> list[tuple[str, str]]:
    """Ziele für mehrere Dateien -> [(target, label, anzahl)], meistunterstützte zuerst."""
    order: list[str] = []
    count: dict[str, int] = {}
    first_cat = None
    for p in paths:
        seen = set()
        for cat, targets in groups_for(ext_of(p), office):
            first_cat = first_cat or cat
            for t in targets:
                if t in seen:
                    continue
                seen.add(t)
                if t not in count:
                    order.append(t)
                    count[t] = 0
                count[t] += 1
    cat = first_cat if len({ext_of(p) for p in paths}) == 1 else None
    order.sort(key=lambda t: -count[t])
    n = len(paths)
    return [(t, label(t, cat) + ("" if count[t] == n else f"  ({count[t]}/{n})"), count[t]) for t in order]
