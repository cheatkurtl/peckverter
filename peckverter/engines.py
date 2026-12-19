"""Konvertierungs-Engines. Alles läuft lokal – keine Netzwerkzugriffe."""
from __future__ import annotations

import csv
import html as html_mod
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import zipfile
from typing import Callable

from . import formats as F
from .config import CONFIG

Progress = Callable[[float | None, str], None]
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class ConvertError(Exception):
    pass


# ---------------------------------------------------------------- Pfade
def app_dir() -> str:
    if os.environ.get("PECKVERTER_HOME"):
        return os.environ["PECKVERTER_HOME"]
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def engine_path(*parts: str) -> str:
    return os.path.join(app_dir(), "engines", *parts)


def ffmpeg_exe() -> str:
    return engine_path("ffmpeg.exe")


def pandoc_exe() -> str:
    return engine_path("pandoc.exe")


def soffice_exe() -> str | None:
    cands = [
        engine_path("libreoffice", "program", "soffice.com"),
        engine_path("libreoffice", "program", "soffice.exe"),
        r"C:\Program Files\LibreOffice\program\soffice.com",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.com",
    ]
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def office_available() -> bool:
    return soffice_exe() is not None


def engine_status() -> dict[str, bool]:
    return {
        "FFmpeg (Audio & Video)": os.path.isfile(ffmpeg_exe()),
        "Pandoc (Dokumente)": os.path.isfile(pandoc_exe()),
        "LibreOffice (Word, Excel, PowerPoint)": office_available(),
        "Bilder, PDF, Daten, Archive, Schriften": True,
    }


# ---------------------------------------------------------------- Helfer
def unique_path(path: str) -> str:
    if CONFIG.get("overwrite") or not os.path.exists(path):
        return path
    base, ext = path, ""
    for d in F.DOUBLE_EXT:
        if path.lower().endswith("." + d):
            base, ext = path[: -(len(d) + 1)], "." + d
            break
    else:
        base, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(f"{base} ({i}){ext}"):
        i += 1
    return f"{base} ({i}){ext}"


def output_dir_for(src: str) -> str:
    d = CONFIG.get("output_dir") or ""
    if CONFIG.get("output_mode") == "custom" and d and os.path.isdir(d):
        return d
    return os.path.dirname(os.path.abspath(src))


def output_path(src: str, target: str) -> str:
    return unique_path(os.path.join(output_dir_for(src), f"{F.stem_of(src)}.{target}"))


def run(cmd: list[str], err_hint: str = "", cwd: str | None = None, timeout: int | None = None) -> str:
    p = subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW, cwd=cwd, timeout=timeout,
                       stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        msg = (p.stderr or p.stdout or b"").decode("utf-8", "replace").strip().splitlines()
        tail = "\n".join(msg[-6:])
        raise ConvertError(f"{err_hint}\n{tail}".strip())
    return p.stdout.decode("utf-8", "replace")


def read_text(path: str) -> str:
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


# ================================================================ BILDER
_heif_ok = False


def _pil():
    global _heif_ok
    from PIL import Image
    if not _heif_ok:
        try:
            import pillow_heif
            pillow_heif.register_heif_opener()
        except Exception:
            pass
        _heif_ok = True
    Image.MAX_IMAGE_PIXELS = None
    return Image


def open_image(src: str):
    Image = _pil()
    if F.ext_of(src) == "svg":
        import pymupdf
        doc = pymupdf.open(src)
        page = doc[0]
        zoom = max(1.0, 2048 / max(page.rect.width, page.rect.height, 1))
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=True)
        return Image.open(io.BytesIO(pix.tobytes("png")))
    return Image.open(src)


def _flatten(img, bg=(255, 255, 255)):
    Image = _pil()
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        img = img.convert("RGBA")
        canvas = Image.new("RGB", img.size, bg)
        canvas.paste(img, mask=img.split()[-1])
        return canvas
    return img.convert("RGB")


def convert_image(src: str, target: str, prog: Progress) -> list[str]:
    Image = _pil()
    from PIL import ImageOps
    dst = output_path(src, target)
    q = int(CONFIG.get("image_quality", 92))
    prog(0.1, "Bild wird geladen …")
    img = open_image(src)
    n_frames = getattr(img, "n_frames", 1)
    animated = n_frames > 1 and target in ("gif", "webp", "png", "avif")
    if target == "pdf" and n_frames > 1:
        frames = []
        for i in range(n_frames):
            img.seek(i)
            frames.append(_flatten(ImageOps.exif_transpose(img.copy())))
        frames[0].save(dst, "PDF", save_all=True, append_images=frames[1:], resolution=150)
        return [dst]
    if not animated:
        try:
            img.seek(0)
        except Exception:
            pass
        img = ImageOps.exif_transpose(img)
        if img.mode in ("I;16", "I", "F"):
            img = ImageOps.autocontrast(img.convert("I").point(lambda v: v / 256)).convert("L")
        elif img.mode == "CMYK" and target not in ("jpg", "tiff"):
            img = img.convert("RGB")
    prog(0.5, "Bild wird gespeichert …")
    exif = img.info.get("exif") if hasattr(img, "info") else None

    if target == "jpg":
        kw = {"quality": q, "optimize": True, "subsampling": 0 if q >= 90 else 2}
        if exif:
            kw["exif"] = exif
        img = img if img.mode == "CMYK" else _flatten(img)
        img.save(dst, "JPEG", **kw)
    elif target == "png":
        if animated:
            img.save(dst, "PNG", save_all=True)
        else:
            if img.mode not in ("RGB", "RGBA", "L", "LA", "P", "1", "I;16"):
                img = img.convert("RGBA")
            img.save(dst, "PNG", optimize=True)
    elif target == "webp":
        img = img if animated else (img.convert("RGBA") if img.mode not in ("RGB", "RGBA") else img)
        img.save(dst, "WEBP", quality=q, method=6, save_all=animated, lossless=q >= 100)
    elif target == "avif":
        img = img if animated else (img.convert("RGBA") if img.mode not in ("RGB", "RGBA") else img)
        img.save(dst, "AVIF", quality=q, save_all=animated)
    elif target == "heic":
        img = img.convert("RGBA") if img.mode not in ("RGB", "RGBA") else img
        img.save(dst, "HEIF", quality=q)
    elif target == "gif":
        if animated:
            img.save(dst, "GIF", save_all=True, loop=img.info.get("loop", 0),
                     duration=img.info.get("duration", 100), disposal=2)
        else:
            if img.mode == "RGBA":
                alpha = img.split()[-1]
                p = img.convert("RGB").convert("P", palette=Image.ADAPTIVE, colors=255)
                mask = Image.eval(alpha, lambda a: 255 if a <= 128 else 0)
                p.paste(255, mask)
                p.save(dst, "GIF", transparency=255)
            else:
                img.convert("RGB").convert("P", palette=Image.ADAPTIVE, colors=256).save(dst, "GIF")
    elif target == "bmp":
        _flatten(img).save(dst, "BMP")
    elif target == "tiff":
        if img.mode not in ("RGB", "RGBA", "L", "CMYK", "1"):
            img = img.convert("RGBA")
        img.save(dst, "TIFF", compression="tiff_lzw")
    elif target == "ico":
        img = img.convert("RGBA")
        side = max(img.size)
        sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        sq.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
        sizes = [s for s in (16, 24, 32, 48, 64, 128, 256) if s <= max(side, 16)]
        sq.resize((256, 256), Image.LANCZOS).save(dst, "ICO", sizes=[(s, s) for s in sizes])
    elif target == "tga":
        img = img.convert("RGBA") if img.mode not in ("RGB", "RGBA", "L") else img
        img.save(dst, "TGA")
    elif target == "ppm":
        _flatten(img).save(dst, "PPM")
    elif target == "qoi":
        img = img.convert("RGBA") if img.mode not in ("RGB", "RGBA") else img
        img.save(dst, "QOI")
    elif target == "pdf":
        _flatten(img).save(dst, "PDF", resolution=150)
    else:
        raise ConvertError(f"Bildformat {target} nicht unterstützt")
    return [dst]


# ================================================================ AUDIO / VIDEO
def _media_duration(src: str) -> float | None:
    p = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", src], capture_output=True,
                       creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    m = re.search(rb"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", p.stderr)
    if not m:
        return None
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])


def _has_video(src: str) -> bool:
    p = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", src], capture_output=True,
                       creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    return bool(re.search(rb"Stream #.*Video:(?!.*(attached pic|mjpeg|png))", p.stderr))


def _audio_args(target: str) -> list[str]:
    br = CONFIG.get("audio_bitrate", "320k")
    return {
        "mp3": ["-c:a", "libmp3lame", "-b:a", br],
        "wav": ["-c:a", "pcm_s16le"],
        "flac": ["-c:a", "flac", "-compression_level", "8"],
        "ogg": ["-c:a", "libvorbis", "-q:a", "7"],
        "opus": ["-c:a", "libopus", "-b:a", "192k"],
        "m4a": ["-c:a", "aac", "-b:a", "256k"],
        "aac": ["-c:a", "aac", "-b:a", "256k", "-f", "adts"],
        "aiff": ["-c:a", "pcm_s16be"],
        "wma": ["-c:a", "wmav2", "-b:a", "192k"],
        "ac3": ["-c:a", "ac3", "-b:a", "448k"],
    }[target]


def _video_args(target: str) -> list[str]:
    crf = str(CONFIG.get("video_crf", 20))
    even = ["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2"]
    h264 = ["-c:v", "libx264", "-preset", "medium", "-crf", crf, "-pix_fmt", "yuv420p"] + even
    return {
        "mp4": ["-map", "0:v:0?", "-map", "0:a?"] + h264 + ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"],
        "mov": ["-map", "0:v:0?", "-map", "0:a?"] + h264 + ["-c:a", "aac", "-b:a", "192k"],
        "mkv": ["-map", "0:v:0?", "-map", "0:a?", "-map", "0:s?"] + h264 + ["-c:a", "aac", "-b:a", "192k", "-c:s", "srt"],
        "flv": ["-map", "0:v:0?", "-map", "0:a:0?"] + h264 + ["-c:a", "aac", "-b:a", "160k", "-ar", "44100"],
        "webm": ["-map", "0:v:0?", "-map", "0:a?", "-c:v", "libvpx-vp9", "-crf", str(int(crf) + 12), "-b:v", "0",
                 "-row-mt", "1", "-deadline", "good", "-cpu-used", "2", "-c:a", "libopus", "-b:a", "160k"],
        "avi": ["-map", "0:v:0?", "-map", "0:a:0?", "-c:v", "mpeg4", "-vtag", "xvid", "-q:v", "3",
                "-c:a", "libmp3lame", "-b:a", "192k"] + even,
        "wmv": ["-map", "0:v:0?", "-map", "0:a:0?", "-c:v", "wmv2", "-q:v", "3", "-b:v", "6M",
                "-c:a", "wmav2", "-b:a", "192k"] + even,
        "mpg": ["-map", "0:v:0?", "-map", "0:a:0?", "-c:v", "mpeg2video", "-q:v", "3", "-b:v", "8M",
                "-c:a", "mp2", "-b:a", "256k", "-f", "mpeg"] + even,
    }[target]


def _ffmpeg(args: list[str], src: str, dst: str, prog: Progress, label: str):
    dur = _media_duration(src)
    cmd = [ffmpeg_exe(), "-hide_banner", "-nostdin", "-y", "-i", src] + args + \
          ["-progress", "pipe:1", "-nostats", "-loglevel", "error", dst]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    err_lines: list[str] = []

    def drain():
        for line in proc.stderr:
            err_lines.append(line.decode("utf-8", "replace").rstrip())
    t = threading.Thread(target=drain, daemon=True)
    t.start()
    for raw in proc.stdout:
        line = raw.decode("utf-8", "replace").strip()
        if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
            try:
                us = int(line.split("=", 1)[1])
                if dur:
                    prog(min(0.99, us / 1e6 / dur), label)
            except ValueError:
                pass
    proc.wait()
    t.join(2)
    if proc.returncode != 0:
        try:
            os.remove(dst)
        except OSError:
            pass
        raise ConvertError("FFmpeg-Fehler:\n" + "\n".join(err_lines[-5:]))


def convert_media(src: str, target: str, prog: Progress, cat: str) -> list[str]:
    if not os.path.isfile(ffmpeg_exe()):
        raise ConvertError("FFmpeg fehlt im Programmordner.")
    dst = output_path(src, target)
    src_ext = F.ext_of(src)
    if cat == "sub":
        _ffmpeg([], src, dst, prog, "Untertitel …")
        return [dst]
    if target == "gif":
        fps = 15
        vf = (f"fps={fps},scale='min(720,iw)':-2:flags=lanczos,split[a][b];"
              "[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=sierra2_4a")
        _ffmpeg(["-an", "-vf", vf, "-loop", "0"], src, dst, prog, "GIF wird erstellt …")
        return [dst]
    if target in F.AUDIO_OUT and (cat == "audio" or target not in F.VIDEO_OUT):
        args = ["-vn", "-map", "0:a:0?"] + _audio_args(target)
        if target in ("mp3", "flac", "m4a", "ogg", "opus"):
            args += ["-map_metadata", "0"]
        _ffmpeg(args, src, dst, prog, "Audio wird konvertiert …")
        return [dst]
    # Video: zuerst verlustfrei umpacken versuchen (blitzschnell), sonst neu kodieren
    if target in ("mkv", "mp4", "mov") and src_ext in ("mp4", "mkv", "mov", "m4v", "ts", "mts", "m2ts", "webm", "flv", "3gp"):
        copy_args = ["-map", "0:v:0?", "-map", "0:a?", "-c", "copy"]
        if target == "mkv":
            copy_args = ["-map", "0", "-c", "copy"]
        if target in ("mp4", "mov"):
            copy_args += ["-movflags", "+faststart"]
        try:
            if _codecs_ok_for(src, target):
                _ffmpeg(copy_args, src, dst, prog, "Wird verlustfrei umgepackt …")
                return [dst]
        except ConvertError:
            pass
    _ffmpeg(_video_args(target), src, dst, prog, "Video wird konvertiert …")
    return [dst]


def _codecs_ok_for(src: str, target: str) -> bool:
    p = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", src], capture_output=True,
                       creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    info = p.stderr.decode("utf-8", "replace")
    vcodecs = re.findall(r"Video:\s*(\w+)", info)
    acodecs = re.findall(r"Audio:\s*(\w+)", info)
    if target == "mkv":
        return True
    ok_v = {"h264", "hevc", "mpeg4", "av1"}
    ok_a = {"aac", "mp3", "ac3", "eac3", "alac", "opus", "flac"}
    return bool(vcodecs) and all(v in ok_v for v in vcodecs[:1]) and all(a in ok_a for a in acodecs)


# ================================================================ PANDOC
PANDOC_FROM = {
    "docx": "docx", "odt": "odt", "rtf": "rtf", "md": "markdown", "markdown": "markdown",
    "html": "html", "htm": "html", "xhtml": "html", "epub": "epub", "tex": "latex", "rst": "rst",
    "org": "org", "ipynb": "ipynb", "fb2": "fb2", "textile": "textile", "typ": "typst",
    "docbook": "docbook", "opml": "opml",
}
PANDOC_TO = {
    "docx": "docx", "odt": "odt", "rtf": "rtf", "html": "html", "md": "gfm", "txt": "plain",
    "epub": "epub3", "tex": "latex", "rst": "rst",
}

PDF_CSS = """
body { font-family: sans-serif; font-size: 11pt; line-height: 1.4; }
h1 { font-size: 20pt; } h2 { font-size: 16pt; } h3 { font-size: 13pt; }
pre, code { font-family: monospace; font-size: 9.5pt; }
table { border-collapse: collapse; } td, th { border: 1px solid #999; padding: 3px 6px; }
img { max-width: 100%; }
"""


def _txt_to_html(src: str, dst_html: str):
    text = read_text(src)
    paras = re.split(r"\n\s*\n", text)
    body = "\n".join("<p>" + html_mod.escape(p).replace("\n", "<br/>") + "</p>" for p in paras)
    with open(dst_html, "w", encoding="utf-8") as f:
        f.write(f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{html_mod.escape(F.stem_of(src))}"
                f"</title></head><body>{body}</body></html>")


def html_to_pdf(html_path: str, dst: str, base_dir: str | None = None, extra_dirs: list[str] | None = None):
    import pymupdf
    html_text = read_text(html_path)
    m = re.search(r"<body[^>]*>(.*)</body>", html_text, re.S | re.I)
    body = m.group(1) if m else html_text
    archive = pymupdf.Archive(base_dir or os.path.dirname(html_path))
    for d in extra_dirs or []:
        try:
            archive.add(d)
        except Exception:
            pass
    story = pymupdf.Story(html=body, user_css=PDF_CSS, archive=archive)
    writer = pymupdf.DocumentWriter(dst)
    mediabox = pymupdf.paper_rect("a4")
    where = mediabox + (50, 56, -50, -56)
    more = True
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()


def convert_pandoc(src: str, target: str, prog: Progress) -> list[str]:
    if not os.path.isfile(pandoc_exe()):
        raise ConvertError("Pandoc fehlt im Programmordner.")
    dst = output_path(src, target)
    ext = F.ext_of(src)
    with tempfile.TemporaryDirectory(prefix="peckverter_") as tmp:
        if ext == "txt":
            src_in = os.path.join(tmp, "in.html")
            _txt_to_html(src, src_in)
            fmt = "html"
        else:
            src_in, fmt = src, PANDOC_FROM.get(ext, "markdown")
        prog(0.3, "Dokument wird konvertiert …")
        src_dir = os.path.dirname(os.path.abspath(src))
        if target == "pdf" and office_available():
            mid = os.path.join(tmp, F.stem_of(src) + ".docx")
            run([pandoc_exe(), "-f", fmt, "-t", "docx", "-s", "--resource-path", src_dir, src_in, "-o", mid],
                "Pandoc-Fehler:", cwd=src_dir)
            prog(0.6, "PDF wird erstellt …")
            out = convert_office(mid, "pdf", prog, dst_override=dst)
            return out
        if target == "pdf":
            out_html = os.path.join(tmp, "out.html")
            run([pandoc_exe(), "-f", fmt, "-t", "html", "-s", "--extract-media", tmp,
                 "--resource-path", src_dir, "--metadata", "pagetitle=" + F.stem_of(src),
                 src_in, "-o", out_html], "Pandoc-Fehler:", cwd=src_dir)
            prog(0.7, "PDF wird erstellt …")
            html_to_pdf(out_html, dst, tmp, extra_dirs=[src_dir])
            return [dst]
        args = [pandoc_exe(), "-f", fmt, "-t", PANDOC_TO[target], "--resource-path", src_dir,
                src_in, "-o", dst]
        if target in ("html",):
            args[1:1] = ["-s", "--embed-resources", "--metadata", "pagetitle=" + F.stem_of(src)]
        if target in ("tex", "rst", "md", "txt") or target in ("docx", "odt", "rtf", "epub"):
            args[1:1] = ["-s"]
        if target == "md":
            args[1:1] = ["--wrap=none"]
        run(args, "Pandoc-Fehler:", cwd=src_dir)
    return [dst]


# ================================================================ PDF
def _open_pdf(src: str):
    import pymupdf
    return pymupdf.open(src)


def convert_pdf(src: str, target: str, prog: Progress) -> list[str]:
    import pymupdf
    doc = _open_pdf(src)
    n = doc.page_count
    if target in ("png", "jpg", "webp", "svg"):
        dpi = int(CONFIG.get("pdf_dpi", 200))
        outs = []
        if n == 1:
            paths = [output_path(src, target)]
        else:
            folder = unique_path(os.path.join(output_dir_for(src), F.stem_of(src) + f" ({target.upper()})"))
            os.makedirs(folder, exist_ok=True)
            paths = [os.path.join(folder, f"{F.stem_of(src)} - Seite {i + 1:03d}.{target}") for i in range(n)]
        for i, page in enumerate(doc):
            prog(i / n, f"Seite {i + 1} von {n} …")
            if target == "svg":
                open(paths[i], "w", encoding="utf-8").write(page.get_svg_image(text_as_path=False))
                continue
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            if target == "png":
                pix.save(paths[i])
            else:
                Image = _pil()
                im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                if target == "jpg":
                    im.save(paths[i], "JPEG", quality=int(CONFIG.get("image_quality", 92)))
                else:
                    im.save(paths[i], "WEBP", quality=int(CONFIG.get("image_quality", 92)))
        outs = [os.path.dirname(paths[0])] if n > 1 else paths
        return outs
    dst = output_path(src, target)
    if target == "txt":
        with open(dst, "w", encoding="utf-8") as f:
            for i, page in enumerate(doc):
                prog(i / n, f"Seite {i + 1} von {n} …")
                f.write(page.get_text("text", sort=True))
                f.write("\n\f\n")
        return [dst]
    if target == "docx":
        prog(0.05, "PDF wird analysiert …")
        doc.close()
        from pdf2docx import Converter
        import logging
        logging.disable(logging.CRITICAL)
        cv = Converter(src)
        try:
            cv.convert(dst, multi_processing=False)
        finally:
            cv.close()
        return [dst]
    # html / md / epub: über XHTML mit eingebetteten Bildern
    parts = []
    for i, page in enumerate(doc):
        prog(i / n * 0.7, f"Seite {i + 1} von {n} …")
        x = page.get_text("xhtml")
        parts.append(x)
    title = html_mod.escape(F.stem_of(src))
    full = (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{title}</title>"
            "<style>body{max-width:900px;margin:2em auto;font-family:sans-serif;line-height:1.45}"
            "img{max-width:100%}</style></head><body>" + "\n<hr/>\n".join(parts) + "</body></html>")
    if target == "html":
        open(dst, "w", encoding="utf-8").write(full)
        return [dst]
    with tempfile.TemporaryDirectory(prefix="peckverter_") as tmp:
        h = os.path.join(tmp, "in.html")
        open(h, "w", encoding="utf-8").write(full)
        prog(0.8, "Wird umgewandelt …")
        to = "gfm" if target == "md" else "epub3"
        args = [pandoc_exe(), "-f", "html", "-t", to, "-s", h, "-o", dst, "--metadata", "title=" + F.stem_of(src)]
        if target == "md":
            args += ["--wrap=none"]
        run(args, "Pandoc-Fehler:")
    return [dst]


# ================================================================ LIBREOFFICE
_lo_lock = threading.Lock()
LO_FILTERS = {
    "doc": "doc:MS Word 97", "xls": "xls:MS Excel 97", "ppt": "ppt:MS PowerPoint 97",
    "txt": "txt:Text (encoded):UTF8", "csv": "csv:Text - txt - csv (StarCalc):44,34,76,1",
    "pptx": "pptx:Impress MS PowerPoint 2007 XML", "xlsx": "xlsx:Calc MS Excel 2007 XML",
    "docx": "docx:MS Word 2007 XML",
}


def convert_office(src: str, target: str, prog: Progress, dst_override: str | None = None) -> list[str]:
    exe = soffice_exe()
    if not exe:
        raise ConvertError("LibreOffice-Engine fehlt.")
    want_png = target == "png"
    lo_target = "pdf" if want_png else target
    profile = os.path.join(tempfile.gettempdir(), "PeckverterLOProfile")
    prof_url = "file:///" + profile.replace("\\", "/")
    with tempfile.TemporaryDirectory(prefix="peckverter_") as tmp:
        prog(None, "Office-Engine startet …")
        with _lo_lock:
            run([exe, f"-env:UserInstallation={prof_url}", "--headless", "--norestore", "--nolockcheck",
                 "--nodefault", "--nofirststartwizard", "--convert-to", LO_FILTERS.get(lo_target, lo_target),
                 "--outdir", tmp, os.path.abspath(src)], "LibreOffice-Fehler:", timeout=900)
        produced = [f for f in os.listdir(tmp) if not f.startswith(".")]
        if not produced:
            raise ConvertError("LibreOffice hat keine Datei erzeugt (Format nicht unterstützt?).")
        out = os.path.join(tmp, produced[0])
        if want_png:
            pdf_copy = os.path.join(tmp, "slides.pdf")
            os.replace(out, pdf_copy)
            doc = _open_pdf(pdf_copy)
            n = doc.page_count
            folder = unique_path(os.path.join(output_dir_for(src), F.stem_of(src) + " (PNG)"))
            os.makedirs(folder, exist_ok=True)
            for i, page in enumerate(doc):
                prog(i / n, f"Folie {i + 1} von {n} …")
                page.get_pixmap(dpi=150).save(os.path.join(folder, f"{F.stem_of(src)} - Folie {i + 1:03d}.png"))
            doc.close()
            return [folder]
        dst = dst_override or output_path(src, target)
        shutil.move(out, dst)
        return [dst]


# ================================================================ TABELLEN
def _read_csv(path: str, delim: str | None = None) -> list[list[str]]:
    text = read_text(path)
    if delim is None:
        try:
            delim = csv.Sniffer().sniff(text[:20000], delimiters=",;\t|").delimiter
        except csv.Error:
            delim = ","
    return [row for row in csv.reader(io.StringIO(text), delimiter=delim)]


def read_sheets(src: str) -> dict[str, list[list]]:
    ext = F.ext_of(src)
    if ext in ("csv", "tsv"):
        return {F.stem_of(src): _read_csv(src, "\t" if ext == "tsv" else None)}
    import openpyxl
    wb = openpyxl.load_workbook(src, data_only=True, read_only=True)
    sheets = {}
    for ws in wb.worksheets:
        rows = [["" if v is None else v for v in r] for r in ws.iter_rows(values_only=True)]
        while rows and all(v == "" for v in rows[-1]):
            rows.pop()
        sheets[ws.title] = rows
    wb.close()
    return sheets


def _cell(v):
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return v


def _records(rows: list[list]) -> list[dict]:
    if not rows:
        return []
    head = [str(h) if h != "" else f"Spalte{i + 1}" for i, h in enumerate(rows[0])]
    return [{head[i]: _cell(r[i]) if i < len(r) else "" for i in range(len(head))} for r in rows[1:]]


def _sheets_html(sheets: dict[str, list[list]], title: str, for_pdf=False) -> str:
    out = [f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{html_mod.escape(title)}</title>"
           "<style>body{font-family:sans-serif}table{border-collapse:collapse;margin-bottom:2em}"
           "td,th{border:1px solid #bbb;padding:3px 8px;font-size:10pt}th{background:#eee}</style></head><body>"]
    for name, rows in sheets.items():
        if len(sheets) > 1:
            out.append(f"<h2>{html_mod.escape(name)}</h2>")
        out.append("<table>")
        for i, r in enumerate(rows):
            tag = "th" if i == 0 else "td"
            out.append("<tr>" + "".join(f"<{tag}>{html_mod.escape(str(_cell(v)))}</{tag}>" for v in r) + "</tr>")
        out.append("</table>")
    out.append("</body></html>")
    return "".join(out)


def _md_table(rows: list[list]) -> str:
    if not rows:
        return ""
    w = max(len(r) for r in rows)
    esc = lambda v: str(_cell(v)).replace("|", "\\|").replace("\n", " ")
    lines = ["| " + " | ".join(esc(r[i]) if i < len(r) else "" for i in range(w)) + " |" for r in rows]
    lines.insert(1, "|" + "---|" * w)
    return "\n".join(lines)


def write_rows_xlsx(sheets: dict[str, list[list]], dst: str):
    import openpyxl
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(re.sub(r"[\[\]\*\?/\\:]", "_", str(name))[:31] or "Tabelle")
        for r in rows:
            ws.append([_num(v) for v in r])
    wb.save(dst)


def _num(v):
    if isinstance(v, str):
        s = v.strip()
        if re.fullmatch(r"-?\d+", s) and len(s) < 16 and not (s.startswith("0") and len(s) > 1):
            return int(s)
        if re.fullmatch(r"-?\d+\.\d+", s):
            try:
                return float(s)
            except ValueError:
                pass
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return v


def convert_sheet(src: str, target: str, prog: Progress) -> list[str]:
    prog(0.2, "Tabelle wird gelesen …")
    sheets = read_sheets(src)
    return write_sheets(sheets, src, target, prog)


def write_sheets(sheets: dict[str, list[list]], src: str, target: str, prog: Progress) -> list[str]:
    prog(0.6, "Wird geschrieben …")
    if target in ("csv", "tsv"):
        outs = []
        for name, rows in sheets.items():
            if len(sheets) > 1:
                dst = unique_path(os.path.join(output_dir_for(src), f"{F.stem_of(src)} - {name}.{target}"))
            else:
                dst = output_path(src, target)
            with open(dst, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter="\t" if target == "tsv" else ",")
                for r in rows:
                    w.writerow([_cell(v) for v in r])
            outs.append(dst)
        return outs
    dst = output_path(src, target)
    if target == "xlsx":
        write_rows_xlsx(sheets, dst)
    elif target == "json":
        data = {k: _records(v) for k, v in sheets.items()}
        if len(data) == 1:
            data = next(iter(data.values()))
        json.dump(data, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
    elif target == "xml":
        import xml.etree.ElementTree as ET
        root = ET.Element("workbook")
        for name, rows in sheets.items():
            sh = ET.SubElement(root, "sheet", name=str(name))
            for rec in _records(rows):
                row = ET.SubElement(sh, "row")
                for k, v in rec.items():
                    c = ET.SubElement(row, _xml_tag(k))
                    c.text = "" if v is None else str(v)
        ET.indent(root)
        ET.ElementTree(root).write(dst, encoding="utf-8", xml_declaration=True)
    elif target == "html":
        open(dst, "w", encoding="utf-8").write(_sheets_html(sheets, F.stem_of(src)))
    elif target == "md":
        parts = []
        for name, rows in sheets.items():
            if len(sheets) > 1:
                parts.append(f"## {name}\n")
            parts.append(_md_table(rows) + "\n")
        open(dst, "w", encoding="utf-8").write("\n".join(parts))
    elif target == "pdf":
        with tempfile.TemporaryDirectory(prefix="peckverter_") as tmp:
            h = os.path.join(tmp, "t.html")
            open(h, "w", encoding="utf-8").write(_sheets_html(sheets, F.stem_of(src)))
            html_to_pdf(h, dst, tmp)
    else:
        raise ConvertError(f"Ziel {target} nicht unterstützt")
    return [dst]


# ================================================================ DATEN
def _xml_tag(k: str) -> str:
    t = re.sub(r"[^\w.-]", "_", str(k)) or "item"
    if not re.match(r"[A-Za-z_]", t):
        t = "_" + t
    return t


def _xml_to_obj(el):
    d: dict = {}
    if el.attrib:
        d.update({"@" + k: v for k, v in el.attrib.items()})
    children = list(el)
    if children:
        for c in children:
            v = _xml_to_obj(c)
            tag = c.tag.split("}")[-1]
            if tag in d:
                if not isinstance(d[tag], list):
                    d[tag] = [d[tag]]
                d[tag].append(v)
            else:
                d[tag] = v
        if el.text and el.text.strip():
            d["#text"] = el.text.strip()
        return d
    text = (el.text or "").strip()
    if d:
        if text:
            d["#text"] = text
        return d
    return text


def _obj_to_xml(parent, key, value):
    import xml.etree.ElementTree as ET
    if isinstance(value, list):
        for v in value:
            _obj_to_xml(parent, key, v)
        return
    el = ET.SubElement(parent, _xml_tag(key))
    if isinstance(value, dict):
        for k, v in value.items():
            if k.startswith("@"):
                el.set(_xml_tag(k[1:]), str(v))
            elif k == "#text":
                el.text = str(v)
            else:
                _obj_to_xml(el, k, v)
    elif value is not None:
        el.text = str(value).lower() if isinstance(value, bool) else str(value)


def load_data(src: str):
    ext = F.ext_of(src)
    text = read_text(src) if ext != "plist" else None
    if ext == "json":
        return json.loads(text)
    if ext in ("yaml", "yml"):
        import yaml
        docs = list(yaml.safe_load_all(text))
        return docs[0] if len(docs) == 1 else docs
    if ext == "toml":
        import tomllib
        return tomllib.loads(text)
    if ext == "xml":
        import xml.etree.ElementTree as ET
        root = ET.fromstring(text.encode("utf-8") if text.lstrip().startswith("<?xml") is False else text.encode("utf-8"))
        return {root.tag.split("}")[-1]: _xml_to_obj(root)}
    if ext == "plist":
        import plistlib
        return plistlib.load(open(src, "rb"))
    raise ConvertError("Unbekanntes Datenformat")


def _jsonable(o):
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, bytes):
        import base64
        return base64.b64encode(o).decode()
    if hasattr(o, "isoformat"):
        return o.isoformat()
    return o


def _strip_none(o):
    if isinstance(o, dict):
        return {k: _strip_none(v) for k, v in o.items() if v is not None}
    if isinstance(o, list):
        return [_strip_none(v) for v in o if v is not None]
    return o


def _as_table(data) -> list[list]:
    if isinstance(data, dict):
        lists = [v for v in data.values() if isinstance(v, list)]
        if len(data) == 1 and isinstance(next(iter(data.values())), (list, dict)):
            return _as_table(next(iter(data.values())))
        if len(lists) == 1:
            data = lists[0]
        else:
            return [["Schlüssel", "Wert"]] + [[k, json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v]
                                              for k, v in data.items()]
    if isinstance(data, list):
        if all(isinstance(x, dict) for x in data):
            keys: list[str] = []
            for x in data:
                for k in x:
                    if k not in keys:
                        keys.append(k)
            return [keys] + [[_flat(x.get(k, "")) for k in keys] for x in data]
        if all(isinstance(x, list) for x in data):
            return [[_flat(v) for v in r] for r in data]
        return [["Wert"]] + [[_flat(x)] for x in data]
    return [["Wert"], [data]]


def _flat(v):
    return json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else ("" if v is None else v)


def convert_data(src: str, target: str, prog: Progress) -> list[str]:
    prog(0.2, "Daten werden gelesen …")
    data = _jsonable(load_data(src))
    if target in ("csv", "xlsx"):
        return write_sheets({F.stem_of(src): _as_table(data)}, src, target, prog)
    dst = output_path(src, target)
    prog(0.6, "Wird geschrieben …")
    if target == "json":
        json.dump(data, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    elif target == "yaml":
        import yaml
        yaml.safe_dump(data, open(dst, "w", encoding="utf-8"), allow_unicode=True, sort_keys=False)
    elif target == "toml":
        import tomli_w
        d = _strip_none(data)
        if not isinstance(d, dict):
            d = {"items": d}
        if isinstance(d, dict) and any(isinstance(v, list) and v and not all(isinstance(x, dict) for x in v) and
                                       any(isinstance(x, (dict, list)) for x in v) for v in d.values()):
            d = json.loads(json.dumps(d))
        open(dst, "wb").write(tomli_w.dumps(d).encode("utf-8"))
    elif target == "xml":
        import xml.etree.ElementTree as ET
        if isinstance(data, dict) and len(data) == 1 and not isinstance(next(iter(data.values())), list):
            k, v = next(iter(data.items()))
            holder = ET.Element("tmp")
            _obj_to_xml(holder, k, v)
            root = holder[0]
        else:
            root = ET.Element("root")
            if isinstance(data, dict):
                for k, v in data.items():
                    _obj_to_xml(root, k, v)
            else:
                _obj_to_xml(root, "item", data)
        ET.indent(root)
        ET.ElementTree(root).write(dst, encoding="utf-8", xml_declaration=True)
    return [dst]


# ================================================================ ARCHIVE
def _extract(src: str, dest: str, prog: Progress):
    ext = F.ext_of(src)
    if zipfile.is_zipfile(src):
        with zipfile.ZipFile(src) as z:
            for info in z.infolist():
                name = info.filename
                try:  # alte ZIPs mit cp437/cp850-Namen reparieren
                    if not info.flag_bits & 0x800:
                        name = name.encode("cp437").decode("cp850")
                except Exception:
                    pass
                target = os.path.normpath(os.path.join(dest, name))
                if not target.startswith(os.path.abspath(dest)):
                    continue
                if info.is_dir():
                    os.makedirs(target, exist_ok=True)
                else:
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    with z.open(info) as s, open(target, "wb") as d:
                        shutil.copyfileobj(s, d)
        return
    if ext in ("7z", "cb7") or open(src, "rb").read(6) == b"7z\xbc\xaf\x27\x1c":
        import py7zr
        with py7zr.SevenZipFile(src, "r") as z:
            z.extractall(dest)
        return
    if tarfile.is_tarfile(src):
        with tarfile.open(src) as t:
            t.extractall(dest, filter="data")
        return
    # einzelne komprimierte Datei (.gz/.bz2/.xz)
    import bz2, gzip, lzma
    opener = {"gz": gzip.open, "bz2": bz2.open, "xz": lzma.open}.get(ext)
    if not opener:
        raise ConvertError("Archivformat nicht erkannt.")
    with opener(src, "rb") as s, open(os.path.join(dest, F.stem_of(src)), "wb") as d:
        shutil.copyfileobj(s, d)


def convert_archive(src: str, target: str, prog: Progress) -> list[str]:
    dst = output_path(src, target)
    with tempfile.TemporaryDirectory(prefix="peckverter_") as tmp:
        prog(0.1, "Archiv wird entpackt …")
        _extract(src, tmp, prog)
        prog(0.5, "Neues Archiv wird erstellt …")
        files = []
        for root, dirs, fs in os.walk(tmp):
            for f in fs:
                full = os.path.join(root, f)
                files.append((full, os.path.relpath(full, tmp)))
        if target == "zip":
            with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
                for full, rel in files:
                    z.write(full, rel)
        elif target == "7z":
            import py7zr
            with py7zr.SevenZipFile(dst, "w") as z:
                for full, rel in files:
                    z.write(full, rel)
        else:
            mode = {"tar": "w", "tar.gz": "w:gz", "tar.bz2": "w:bz2", "tar.xz": "w:xz"}[target]
            with tarfile.open(dst, mode) as t:
                for full, rel in files:
                    t.add(full, rel.replace("\\", "/"))
    return [dst]


# ================================================================ SCHRIFTEN
def convert_font(src: str, target: str, prog: Progress) -> list[str]:
    from fontTools.ttLib import TTFont
    prog(0.3, "Schrift wird gelesen …")
    font = TTFont(src)
    if target == "ttf":
        real = "otf" if "CFF " in font or "CFF2" in font else "ttf"
        font.flavor = None
    else:
        real = target
        font.flavor = target
    dst = output_path(src, real)
    prog(0.7, "Schrift wird gespeichert …")
    font.save(dst)
    return [dst]


# ================================================================ Dispatcher
def convert(src: str, target: str, prog: Progress | None = None) -> list[str]:
    prog = prog or (lambda f, t: None)
    if not os.path.isfile(src):
        raise ConvertError("Datei nicht gefunden.")
    ext = F.ext_of(src)
    cat = F.engine_for(ext, target, office_available())
    if cat is None:
        raise ConvertError(f".{ext} kann nicht in {target.upper()} umgewandelt werden.")
    if cat == "image":
        return convert_image(src, target, prog)
    if cat in ("audio", "video", "sub"):
        return convert_media(src, target, prog, cat)
    if cat == "doc":
        return convert_pandoc(src, target, prog)
    if cat == "pdf":
        return convert_pdf(src, target, prog)
    if cat == "office":
        return convert_office(src, target, prog)
    if cat == "sheet":
        return convert_sheet(src, target, prog)
    if cat == "data":
        return convert_data(src, target, prog)
    if cat == "archive":
        return convert_archive(src, target, prog)
    if cat == "font":
        return convert_font(src, target, prog)
    raise ConvertError("Keine Engine gefunden.")
