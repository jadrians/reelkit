#!/usr/bin/env python3
"""reelkit/miniaturas.py — miniaturas 1080x1920 sin IA, con cuadros reales del programa.

Uso:
    python3 miniaturas.py job.yaml [--only 1 3]

Cada reel necesita en job.yaml:
    thumb:
      face_t: 1842.5               # segundo con el gesto elegido (ver caras.py → hoja_caras.jpg)
      slide_t: 300                 # opcional: segundo con la diapositiva del tema
      slide_crop: [660, 600, 330, 0]   # opcional: ancho, alto, x, y del recorte (sin PIP ni cintilla)

Composición:
    fondo   diapositiva (o la cámara) desenfocada con tinte rojo
    arriba  headline del reel: franja #C8102E, texto blanco Inter Black, línea #FFD400
    centro  tarjeta con la diapositiva real y borde amarillo (si hay slide_t)
    abajo   cara real, recortada por encima de la cintilla del canal (style.thumb_face_bottom)
Salida: miniaturas/Miniatura - <file>.jpg (upload.py la asigna sola).
"""
import argparse
import json
import os
import subprocess
import ffbin  # noqa: F401  (usa ffmpeg-full si el ffmpeg del PATH no trae libass)

import cv2
import numpy as np
import yaml
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, "fonts", "Inter-Black.ttf")
W, H = 1080, 1920
RED, YEL = (200, 16, 46), (255, 212, 0)


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height", "-of", "json", path], capture_output=True, text=True)
    s = json.loads(r.stdout)["streams"][0]
    return s["width"], s["height"]


def frame(src, t, sw, sh):
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "quiet", "-ss", str(t), "-i", src, "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return Image.fromarray(np.frombuffer(raw, np.uint8).reshape(sh, sw, 3))


def biggest_face(im):
    casc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    g = cv2.cvtColor(np.array(im), cv2.COLOR_RGB2GRAY)
    fs = casc.detectMultiScale(g, 1.1, 6, minSize=(im.height // 6, im.height // 6))
    if not len(fs):
        raise SystemExit("no encontré cara en face_t: elige otro segundo con caras.py")
    x, y, w, h = max(fs, key=lambda f: f[2] * f[3])
    return int(x), int(y), int(w), int(h)


def fit_font(dr, lines, maxw, size):
    while size > 40:
        f = ImageFont.truetype(FONT, size)
        if max(dr.textlength(l, font=f) for l in lines) <= maxw:
            return f
        size -= 4
    return ImageFont.truetype(FONT, size)


def make(job, reel, base):
    src = os.path.join(base, job["source"]); sw, sh = probe(src)
    th = reel.get("thumb") or {}
    if "face_t" not in th:
        print(f"[{reel['id']}] sin thumb.face_t: omitido"); return
    cam = frame(src, th["face_t"], sw, sh)
    x, y, w, h = biggest_face(cam)
    slide = None
    if th.get("slide_t") is not None:
        s = frame(src, th["slide_t"], sw, sh)
        cw, ch, cx, cy = th.get("slide_crop", [sw, int(sh * 0.83), 0, 0])
        slide = s.crop((cx, cy, cx + cw, cy + ch))

    bg = ImageOps.fit(slide or cam.crop((0, 0, sw, int(sh * 0.83))), (W, H), Image.LANCZOS)
    bg = Image.blend(bg.filter(ImageFilter.GaussianBlur(26)), Image.new("RGB", (W, H), RED), 0.45)
    cv = Image.eval(bg, lambda v: int(v * 0.62)); dr = ImageDraw.Draw(cv)

    lines = (reel.get("headline") or reel["title"]).split("\n")
    f = fit_font(dr, lines, W - 90, 118); lh = int(f.size * 1.12); top = 70; bh = lh * len(lines) + 56
    dr.rectangle([0, top, W, top + bh], fill=RED); dr.rectangle([0, top + bh, W, top + bh + 14], fill=YEL)
    for i, l in enumerate(lines):
        dr.text(((W - dr.textlength(l, font=f)) / 2, top + 26 + i * lh), l, font=f, fill="white")
    y_card = top + bh + 64

    bottom = int(sh * float(job.get("style", {}).get("thumb_face_bottom", 0.83)))  # arriba de la cintilla
    target = 380 if slide is not None else 640   # alto de la cara en la miniatura (px)
    y0 = max(0, y - 0.85 * h)
    # espacio disponible para la cara: debajo de la tarjeta (o del titular) — fuentes de baja resolución
    avail = H - (y_card + 560) if slide is not None else H - (top + bh + 40)
    s = min(target / h, avail / max(1, bottom - y0)); s = max(s, W / sw); cw = W / s
    bottom = int(min(bottom, y0 + avail / s))
    x0 = max(0, min(sw - cw, x + w / 2 - cw / 2))
    face = cam.crop((int(x0), int(y0), int(x0 + cw), bottom)).resize((W, int((bottom - y0) * s)), Image.LANCZOS)
    fy = H - face.height; head_top = fy + (y - 0.3 * h - y0) * s

    if slide is not None:
        mh = max(200, int(min(head_top, fy + 60) - 30 - y_card))
        k = min((W - 100) / slide.width, mh / slide.height)  # también amplía diapositivas pequeñas
        sl = slide.resize((int(slide.width * k), int(slide.height * k)), Image.LANCZOS)
        bx = (W - sl.width) // 2
        dr.rectangle([bx - 10, y_card - 10, bx + sl.width + 10, y_card + sl.height + 10], fill=YEL)
        cv.paste(sl, (bx, y_card))

    m = Image.new("L", face.size, 255); md = ImageDraw.Draw(m)
    for i in range(140):
        md.line([(0, i), (W, i)], fill=int(255 * i / 140))
    for i in range(60):
        a = int(255 * i / 60)
        md.line([(i, 140), (i, face.height)], fill=a); md.line([(W - 1 - i, 140), (W - 1 - i, face.height)], fill=a)
    cv.paste(face, (0, fy), m)

    os.makedirs(os.path.join(base, "miniaturas"), exist_ok=True)
    out = os.path.join(base, "miniaturas", f"Miniatura - {reel.get('file') or 'Reel ' + str(reel['id'])}.jpg")
    cv.save(out, quality=90)
    print(f"[{reel['id']}] → {out}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("--only", nargs="*", type=str)
    a = ap.parse_args()
    with open(a.job, encoding="utf-8") as f:
        job = yaml.safe_load(f)
    base = os.path.dirname(os.path.abspath(a.job))
    for r in job["reels"]:
        if not a.only or str(r["id"]) in a.only:
            make(job, r, base)


if __name__ == "__main__":
    main()
