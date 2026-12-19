"""Erzeugt Testdateien und probiert ALLE angebotenen Konvertierungen durch.

python tools/selftest.py <arbeitsordner> [--quick]
"""
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from peckverter import engines, formats as F  # noqa: E402
from peckverter.config import CONFIG  # noqa: E402

work = os.path.abspath(sys.argv[1])
quick = "--quick" in sys.argv
only = [a[7:] for a in sys.argv if a.startswith("--only=")]
CONFIG["overwrite"] = True
CONFIG["output_mode"] = "custom"
src_dir = os.path.join(work, "src")
os.makedirs(src_dir, exist_ok=True)
FF = engines.ffmpeg_exe()
PD = engines.pandoc_exe()
NW = engines.NO_WINDOW


def ff(*a):
    subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y", *a], check=True, creationflags=NW)


def make_samples():
    from PIL import Image, ImageDraw
    s = {}
    img = Image.new("RGBA", (320, 200), (30, 60, 120, 255))
    d = ImageDraw.Draw(img)
    d.ellipse([40, 30, 180, 170], fill=(250, 200, 40, 200))
    d.text((200, 90), "Peckverter", fill="white")
    for e in ("png", "jpg", "webp", "bmp", "gif", "tiff", "ico", "heic", "avif", "tga", "psd_skip"):
        if e == "psd_skip":
            continue
        p = os.path.join(src_dir, f"bild.{e}")
        engines.CONFIG["output_dir"] = src_dir
        tmp = os.path.join(src_dir, "bild_base.png")
        img.save(tmp)
        if e != "png":
            engines.convert_image(tmp, e, lambda *a: None)
            os.replace(os.path.join(src_dir, f"bild_base.{e}"), p)
        else:
            shutil.copy(tmp, p)
        s[f"bild.{e}"] = p
    os.remove(os.path.join(src_dir, "bild_base.png"))
    svg = os.path.join(src_dir, "vektor.svg")
    open(svg, "w").write('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="120">'
                         '<rect width="200" height="120" fill="#7c5cff"/><circle cx="60" cy="60" r="40" fill="#22d3ee"/>'
                         '</svg>')
    s["vektor.svg"] = svg
    # Animiertes GIF
    frames = [Image.new("RGB", (120, 80), (i * 40, 100, 200 - i * 30)) for i in range(5)]
    ag = os.path.join(src_dir, "anim.gif")
    frames[0].save(ag, save_all=True, append_images=frames[1:], duration=120, loop=0)
    s["anim.gif"] = ag
    # Video/Audio
    v = os.path.join(src_dir, "video.mp4")
    ff("-f", "lavfi", "-i", "testsrc=size=320x240:rate=25:duration=3", "-f", "lavfi", "-i",
       "sine=frequency=440:duration=3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", v)
    s["video.mp4"] = v
    for e in ("mkv", "avi", "mov", "webm"):
        p = os.path.join(src_dir, f"video_src.{e}")
        ff("-i", v, "-t", "2", *(["-c:v", "libvpx-vp9", "-c:a", "libopus"] if e == "webm" else []), p)
        s[f"video_src.{e}"] = p
    a = os.path.join(src_dir, "ton.wav")
    ff("-f", "lavfi", "-i", "sine=frequency=330:duration=3", a)
    s["ton.wav"] = a
    for e in ("mp3", "flac", "ogg", "m4a"):
        p = os.path.join(src_dir, f"ton_src.{e}")
        ff("-i", a, p)
        s[f"ton_src.{e}"] = p
    srt = os.path.join(src_dir, "untertitel.srt")
    open(srt, "w", encoding="utf-8").write("1\n00:00:01,000 --> 00:00:02,500\nHallo Welt äöü\n\n2\n00:00:03,000 --> "
                                           "00:00:04,000\nZweite Zeile\n")
    s["untertitel.srt"] = srt
    # Dokumente
    md = os.path.join(src_dir, "dokument.md")
    open(md, "w", encoding="utf-8").write("# Überschrift\n\nEin **fetter** Absatz mit Umlauten äöüß.\n\n"
                                          "- Punkt 1\n- Punkt 2\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n"
                                          "![Bild](bild.png)\n")
    s["dokument.md"] = md
    txt = os.path.join(src_dir, "notiz.txt")
    open(txt, "w", encoding="utf-8").write("Hallo Welt\nZweite Zeile äöü\n\nNeuer Absatz # kein Titel\n")
    s["notiz.txt"] = txt
    for e, fmt in (("docx", "docx"), ("odt", "odt"), ("html", "html"), ("epub", "epub"), ("rtf", "rtf")):
        p = os.path.join(src_dir, f"doc_src.{e}")
        subprocess.run([PD, "-s", md, "-o", p, "--metadata", "title=Test", "--resource-path", src_dir],
                       check=True, creationflags=NW, cwd=src_dir)
        s[f"doc_src.{e}"] = p
    # PDF (2 Seiten)
    import pymupdf
    pdf = os.path.join(src_dir, "zwei_seiten.pdf")
    doc = pymupdf.open()
    for i in range(2):
        pg = doc.new_page()
        pg.insert_text((72, 72), f"Seite {i + 1} – Hallo PDF", fontsize=20)
        pg.insert_image(pymupdf.Rect(72, 100, 272, 225), filename=s["bild.png"])
    doc.save(pdf)
    s["zwei_seiten.pdf"] = pdf
    # Tabellen / Daten
    csvp = os.path.join(src_dir, "tabelle.csv")
    open(csvp, "w", encoding="utf-8").write("Name;Alter;Stadt\nAnna;31;Wien\nBörn;42;Graz\n")
    s["tabelle.csv"] = csvp
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Daten"
    ws.append(["Produkt", "Preis"])
    ws.append(["Apfel", 1.5])
    ws.append(["Birne", 2])
    ws2 = wb.create_sheet("Zweites")
    ws2.append(["x", "y"])
    ws2.append([1, 2])
    xl = os.path.join(src_dir, "mappe.xlsx")
    wb.save(xl)
    s["mappe.xlsx"] = xl
    js = os.path.join(src_dir, "daten.json")
    json.dump({"users": [{"name": "Anna", "age": 31, "tags": ["a", "b"]}, {"name": "Ben", "age": None}]},
              open(js, "w", encoding="utf-8"))
    s["daten.json"] = js
    ym = os.path.join(src_dir, "conf.yaml")
    open(ym, "w").write("server:\n  host: localhost\n  port: 8080\nlist: [1, 2, 3]\n")
    s["conf.yaml"] = ym
    tm = os.path.join(src_dir, "conf2.toml")
    open(tm, "w").write('[app]\nname = "x"\nport = 1\n')
    s["conf2.toml"] = tm
    xm = os.path.join(src_dir, "data.xml")
    open(xm, "w").write('<?xml version="1.0"?><root><item id="1">A</item><item id="2">B</item><n>5</n></root>')
    s["data.xml"] = xm
    # Archive
    zp = os.path.join(src_dir, "archiv.zip")
    with zipfile.ZipFile(zp, "w") as z:
        z.write(md, "ordner/dokument.md")
        z.write(txt, "notiz.txt")
    s["archiv.zip"] = zp
    # Schrift
    fsrc = r"C:\Windows\Fonts\arial.ttf"
    if os.path.exists(fsrc):
        fp = os.path.join(src_dir, "schrift.ttf")
        shutil.copy(fsrc, fp)
        s["schrift.ttf"] = fp
    # Office (über LibreOffice erzeugt)
    if engines.office_available():
        CONFIG["output_dir"] = src_dir
        for srcf, t, name in ((s["doc_src.docx"], "doc", "word_alt.doc"), (xl, "xls", "excel_alt.xls")):
            out = engines.convert_office(srcf, t, lambda *a: None)[0]
            os.replace(out, os.path.join(src_dir, name))
            s[name] = os.path.join(src_dir, name)
        # PowerPoint: odp aus Text via LO ist schwierig -> pptx aus pdf nicht möglich; nutze impress aus odg? -> skip
    return s


t0 = time.time()
samples = make_samples()
print(f"{len(samples)} Testdateien erzeugt in {time.time() - t0:.1f}s")
out_root = os.path.join(work, "out")
results = []
office = engines.office_available()
for name, path in samples.items():
    if only and not any(o in name for o in only):
        continue
    ext = F.ext_of(path)
    for cat, targets in F.groups_for(ext, office):
        for t in targets:
            if quick and cat == "video" and t in ("webm", "wmv", "flv", "mpg", "mov") and not name.startswith("video.mp4"):
                continue
            od = os.path.join(out_root, name.replace(".", "_"))
            os.makedirs(od, exist_ok=True)
            CONFIG["output_dir"] = od
            st = time.time()
            try:
                outs = engines.convert(path, t, lambda *a: None)
                ok = all(os.path.exists(o) and (os.path.isdir(o) or os.path.getsize(o) > 0) for o in outs)
                results.append((ok, name, t, f"{time.time() - st:.1f}s", "" if ok else "leere Ausgabe"))
            except Exception as e:  # noqa: BLE001
                results.append((False, name, t, f"{time.time() - st:.1f}s", str(e).replace("\n", " | ")[:300]))
            r = results[-1]
            print(("OK  " if r[0] else "FAIL"), r[1], "->", r[2], r[3], r[4], flush=True)

fails = [r for r in results if not r[0]]
print(f"\n{len(results) - len(fails)}/{len(results)} erfolgreich")
for r in fails:
    print("FAIL", r[1], "->", r[2], r[4])
