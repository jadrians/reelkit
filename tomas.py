#!/usr/bin/env python3
"""reelkit/tomas.py — mapa de cámara a cuadro vs. pantalla compartida.

Uso:
    python3 tomas.py <video> [--step 15]

Muestrea un cuadro cada --step segundos y mide la cara más grande:
    C = cámara a cuadro (render automático)
    p = pantalla compartida con cara pequeña (PIP)  → shot manual
    . = sin cara detectable (pantalla)              → shot manual
Imprime una barra por renglón y escribe tomas.json junto al video.
Ojo: una foto grande en la diapositiva (p. ej. un retrato) puede marcarse como C;
confirma con una hoja de cuadros antes de renderizar.
"""
import argparse
import json
import os
import subprocess
import ffbin  # noqa: F401  (usa ffmpeg-full si el ffmpeg del PATH no trae libass)

import cv2
import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--step", type=int, default=15)
    a = ap.parse_args()
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                "csv=p=0", a.video], capture_output=True, text=True).stdout)
    casc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    rows = []
    for t in range(0, int(dur), a.step):
        raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "quiet", "-ss", str(t), "-i", a.video, "-frames:v", "1",
                              "-vf", "scale=640:360", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                             capture_output=True).stdout
        if len(raw) < 640 * 360:
            continue
        g = np.frombuffer(raw, np.uint8).reshape(360, 640)
        fs = casc.detectMultiScale(g, 1.1, 5, minSize=(12, 12))
        h = max([w for (_, _, w, _) in fs], default=0)
        rows.append({"t": t, "face": int(h), "tipo": "C" if h >= 60 else ("p" if h > 0 else ".")})
    line = ""
    for i, r in enumerate(rows, 1):
        line += r["tipo"]
        if i % 20 == 0:
            print(f"{line}  {r['t']}")
            line = ""
    if line:
        print(f"{line}  {rows[-1]['t']}")
    out = os.path.splitext(a.video)[0] + "_tomas.json"
    with open(out, "w") as f:
        json.dump(rows, f)
    print(f"→ {out}")


if __name__ == "__main__":
    main()
