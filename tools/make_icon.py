"""Erzeugt assets/logo.png, assets/peckverter.ico und Installer-Grafiken.

Flacher Windows-Stil (passend zu Freiraum): abgerundetes Quadrat, zweifarbig geteilt, weiße Pfeile.
"""
import os
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "assets")
os.makedirs(OUT, exist_ok=True)

S = 1024
TOP = (16, 124, 110)      # Petrol
BOTTOM = (12, 106, 94)
LIGHT = (125, 226, 205)   # helle Akzentfarbe
WHITE = (255, 255, 255, 255)


def logo(size=S):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    m = int(size * 0.0625)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([m, m, size - m - 1, size - m - 1], radius=int(size * 0.19), fill=255)
    bg = Image.new("RGBA", (size, size), TOP + (255,))
    ImageDraw.Draw(bg).rectangle([0, size // 2, size, size], fill=BOTTOM + (255,))
    img.paste(bg, (0, 0), mask)

    d = ImageDraw.Draw(img)
    w = int(size * 0.085)
    head = int(size * 0.13)
    # oberer Pfeil →  (weiß)
    y1 = int(size * 0.39)
    x0, x1 = int(size * 0.25), int(size * 0.66)
    d.rectangle([x0, y1 - w // 2, x1, y1 + w // 2], fill=WHITE)
    d.polygon([(x1 + int(head * 0.95), y1), (x1 - int(head * 0.15), y1 - head), (x1 - int(head * 0.15), y1 + head)],
              fill=WHITE)
    # unterer Pfeil ←  (hell)
    y2 = int(size * 0.63)
    x0b, x1b = int(size * 0.34), int(size * 0.75)
    col = LIGHT + (255,)
    d.rectangle([x0b, y2 - w // 2, x1b, y2 + w // 2], fill=col)
    d.polygon([(x0b - int(head * 0.95), y2), (x0b + int(head * 0.15), y2 - head), (x0b + int(head * 0.15), y2 + head)],
              fill=col)
    return img


SRC = os.path.join(OUT, "logo-source.png")
# Eigenes Logo (vom Autor geliefert) hat Vorrang vor dem generierten
big = Image.open(SRC).convert("RGBA") if os.path.exists(SRC) else logo()
big.resize((256, 256), Image.LANCZOS).save(os.path.join(OUT, "logo.png"))
big.resize((256, 256), Image.LANCZOS).save(
    os.path.join(OUT, "peckverter.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

# Installer-Grafiken (Inno Setup WizardImage 164x314 / SmallImage 55x55, jeweils 2x) – hell und schlicht
for scale, suffix in ((1, ""), (2, "@2x")):
    W, H = 164 * scale, 314 * scale
    im = Image.new("RGB", (W, H), (243, 243, 243))
    ImageDraw.Draw(im).rectangle([W - scale, 0, W, H], fill=(229, 229, 229))
    lg = big.resize((88 * scale, 88 * scale), Image.LANCZOS)
    im.paste(lg, ((W - lg.width) // 2, int(H * 0.34)), lg)
    im.save(os.path.join(OUT, f"wizard{suffix}.bmp"))
    sm = Image.new("RGB", (55 * scale, 55 * scale), (255, 255, 255))
    s = big.resize((47 * scale, 47 * scale), Image.LANCZOS)
    sm.paste(s, (4 * scale, 4 * scale), s)
    sm.save(os.path.join(OUT, f"small{suffix}.bmp"))
print("ok")
