#!/usr/bin/env python3
"""reelkit/caras.py — busca cuadros de cámara buenos para miniaturas y arma una hoja de caras.

Uso:
    python3 caras.py <video> <salida_dir> [--ranges 10-130,1580-1945] [--step 2.5] [--n 40]

Criterio: exactamente una cara, dos ojos detectados y nitidez (varianza del Laplaciano).
Elige las --n más nítidas separadas al menos 15 s y escribe:
    caras.json       [{t, x, y, w, h, sharp}] en píxeles de la fuente
    hoja_caras.jpg   mosaico con el segundo de cada cuadro, para elegir el gesto
Sin --ranges recorre todo el video (lento: ~2–3 min por hora con --step 2.5).
"""
import argparse
import json
import os
import subprocess
import ffbin  # noqa: F401  (usa ffmpeg-full si el ffmpeg del PATH no trae libass)

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height:format=duration", "-of", "json", path],
                       capture_output=True, text=True)
    j = json.loads(r.stdout)
    return j["streams"][0]["width"], j["streams"][0]["height"], float(j["format"]["duration"])


def grab(src, t, w, h):
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "quiet", "-ss", f"{t:.2f}", "-i", src, "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    if len(raw) < w * h * 3:
        return None
    return np.frombuffer(raw, np.uint8).reshape(h, w, 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("out")
    ap.add_argument("--ranges", default="")
    ap.add_argument("--step", type=float, default=2.5)
    ap.add_argument("--n", type=int, default=40)
    a = ap.parse_args()
    W, H, dur = probe(a.video)
    ranges = [tuple(map(float, r.split("-"))) for r in a.ranges.split(",") if r] or [(0, dur)]
    fc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    ec = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_eye.xml")
    minf = int(H / 6)
    found = []
    for a0, a1 in ranges:
        for t in np.arange(a0, a1, a.step):
            im = grab(a.video, t, W, H)
            if im is None:
                continue
            g = cv2.cvtColor(im, cv2.COLOR_RGB2GRAY)
            fs = fc.detectMultiScale(g, 1.1, 6, minSize=(minf, minf))
            if len(fs) != 1:
                continue
            x, y, w, h = map(int, fs[0])
            if len(ec.detectMultiScale(g[y:y + h // 2 + 10, x:x + w], 1.1, 6, minSize=(18, 18))) < 2:
                continue
            sharp = cv2.Laplacian(g[y:y + h, x:x + w], cv2.CV_64F).var()
            found.append({"t": round(float(t), 1), "x": x, "y": y, "w": w, "h": h, "sharp": round(sharp, 1)})
    found.sort(key=lambda d: -d["sharp"])
    pick = []
    for d in found:
        if all(abs(d["t"] - p["t"]) >= 15 for p in pick):
            pick.append(d)
        if len(pick) == a.n:
            break
    pick.sort(key=lambda d: d["t"])
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "caras.json"), "w") as f:
        json.dump(pick, f)
    try:
        font = ImageFont.truetype(os.path.join(HERE, "fonts", "Inter-Black.ttf"), 22)
    except OSError:
        font = ImageFont.load_default()
    cols = 8
    sheet = Image.new("RGB", (cols * 240, max(1, -(-len(pick) // cols)) * 240), "black")
    for i, d in enumerate(pick):
        im = Image.fromarray(grab(a.video, d["t"], W, H))
        side = int(d["h"] * 2.4)
        cx, cy = d["x"] + d["w"] // 2, d["y"] + d["h"] // 2
        x0 = max(0, min(W - side, cx - side // 2)); y0 = max(0, min(H - side, cy - side // 2))
        tile = im.crop((x0, y0, x0 + side, y0 + side)).resize((240, 240))
        ImageDraw.Draw(tile).text((4, 2), str(d["t"]), font=font, fill="yellow", stroke_width=3, stroke_fill="black")
        sheet.paste(tile, ((i % cols) * 240, (i // cols) * 240))
    sheet.save(os.path.join(a.out, "hoja_caras.jpg"), quality=88)
    print(f"{len(found)} cuadros válidos, {len(pick)} en la hoja → {a.out}")


if __name__ == "__main__":
    main()
