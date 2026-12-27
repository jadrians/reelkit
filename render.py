#!/usr/bin/env python3
"""reelkit/render.py — convierte rangos de un programa horizontal en reels verticales.

Uso:
    python3 render.py job.yaml            # renderiza todos los reels
    python3 render.py job.yaml --only 2 4 # solo algunos
    python3 render.py job.yaml --shots    # solo detecta tomas y escribe shots_<id>.json

Diseño (1080x1920): fondo desenfocado, frente con zoom a la cara del conductor
(detección automática por toma), título en franja roja, subtítulos con la palabra
actual resaltada y gráficas comparativas opcionales.
"""
import argparse, json, math, os, re, shutil, subprocess, sys, tempfile
import ffbin  # noqa: F401  (usa ffmpeg-full si el ffmpeg del PATH no trae libass)

try:  # la VM puede reiniciarse sin paquetes: instalarlos al vuelo
    import yaml, PIL, cv2  # noqa: F401
    assert hasattr(cv2, "CascadeClassifier")
except Exception:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pillow",
                    "opencv-python-headless<5", "pyyaml", "numpy"], check=True)
    import yaml
from plantilla import cargar_job  # noqa: E402
import formatos  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "fonts")
W, H = 1080, 1920

DEFAULT_STYLE = {
    "fps": 30,
    "face_out_h": 280,        # alto deseado de la cara (detector) en px de salida
    "face_center_y": 900,     # y del centro de la cara (debajo de la gráfica)
    "k_min": 1.6,             # zoom mínimo y máximo sobre la fuente
    "k_max": 3.3,
    "title_color": "#C8102E",
    "title_size": 62,
    "title_y": 70,
    "accent": "#FFD400",
    "sub_size": 84,
    "sub_center_y": 1600,
    "sub_words": 3,
    "chart_top": 400,
    "crf": 20,
    "preset": "veryfast",
    "loudness": -14,
    "vfx": "",                # filtro extra para la imagen del conductor (p. ej. eq/unsharp)
    "afx": "",                # filtro extra de audio antes de loudnorm (p. ej. acompressor)
    "diseno": "ac",           # ac: diseño Micrófono con 6 formatos (formatos.py) | clasico: franja roja
    "sub_ml": 60, "sub_mr": 60,
}


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        sys.stderr.write(f"rc={r.returncode}\n" + r.stderr[-4000:])
        raise SystemExit(f"falló: {' '.join(cmd[:4])} ...")
    return r


def probe(path):
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=width,height", "-of", "json", path])
    s = json.loads(r.stdout)["streams"][0]
    return s["width"], s["height"]


# ----------------------------------------------------------------- transcripción
def load_cues(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return [c for c in data if c.get("text", "").strip()]


def snap_range(cues, start, end):
    """Ajusta inicio/fin a límites de cue (frase) para no cortar palabras."""
    s, e = start, end
    for c in cues:
        if c["start"] <= start < c["end"]:
            s = c["start"] if start - c["start"] < 1.2 else c["end"]
        if c["start"] < end <= c["end"]:
            e = c["end"] if c["end"] - end < 1.2 else c["start"]
    return round(s, 2), round(e, 2)


def apply_fixes(text, fixes):
    for k, v in (fixes or {}).items():
        text = re.sub(k, v, text)
    return text


# ----------------------------------------------------------------- censura
# job.yaml -> censor: {words: [regex...], words_json: transcripcion/palabras.json,
#                      cut: [-0.03, 0.10], cut_vowel: [-0.03, 0.16], audio: true}
# Texto: cambia a/á->4 y o/ó->0 en las palabras censuradas (N4RC0).
# Audio: silencia el arranque de cada palabra (narco -> "arco") con tiempos por palabra.
LEET = str.maketrans({"a": "4", "á": "4", "A": "4", "Á": "4", "o": "0", "ó": "0", "O": "0", "Ó": "0"})
_WB = "A-Za-z0-9ÁÉÍÓÚÜáéíóúüñÑ"


def censor_re(job):
    ws = (job.get("censor") or {}).get("words") or []
    if not ws:
        return None
    return re.compile(f"(?<![{_WB}])(?:" + "|".join(ws) + f")(?![{_WB}])", re.I)


def censor_text(text, rx):
    if not rx or not isinstance(text, str):
        return text
    return rx.sub(lambda m: m.group(0).translate(LEET), text)


def censor_chart(ch, rx):
    ch = dict(ch)
    for k in ("title",):
        ch[k] = censor_text(ch.get(k), rx)
    if ch.get("text"):
        ch["text"] = [censor_text(t, rx) for t in ch["text"]]
    if ch.get("rows"):
        ch["rows"] = [[censor_text(r[0], rx)] + list(r[1:]) for r in ch["rows"]]
    return ch


def censor_mutes(job, base_dir, rx, start, end):
    c = job.get("censor") or {}
    if not rx or not c.get("words_json") or not c.get("audio", True):
        return []
    p = os.path.join(base_dir, c["words_json"])
    if not os.path.exists(p):
        print(f"  aviso: no existe {p}; el audio va sin cortes")
        return []
    a0, a1 = c.get("cut", [-0.03, 0.10])
    v0, v1 = c.get("cut_vowel", [-0.03, 0.16])
    out = []
    with open(p, encoding="utf-8") as f:
        words = json.load(f)
    for w in words:
        if w["end"] <= start or w["start"] >= end:
            continue
        t = re.sub(f"[^{_WB}]", "", w["word"])
        if t and rx.fullmatch(t):
            b0, b1 = (v0, v1) if t[0].lower() in "aeiouáéíóúh" else (a0, a1)
            out.append((max(0.0, w["start"] + b0 - start), min(end - start, w["start"] + b1 - start), t))
    return out


# ----------------------------------------------------------------- tomas / caras
def detect_shots(src, start, dur, speaker, sw, sh, style, log=None):
    import cv2
    cascade = cv2.CascadeClassifier(os.path.join(cv2.data.haarcascades,
                                                 "haarcascade_frontalface_default.xml"))
    cap = cv2.VideoCapture(src)
    step = 0.5
    samples = []
    t = 0.0
    while t < dur:
        cap.set(cv2.CAP_PROP_POS_MSEC, (start + t) * 1000)
        ok, frame = cap.read()
        if not ok:
            break
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(gray, 1.1, 6, minSize=(int(sh * 0.06),) * 2)
        pick = None
        # descartar caras del lado contrario al conductor elegido
        if speaker == "right":
            faces = [f for f in faces if f[0] + f[2] / 2 >= 0.4 * sw]
        elif speaker == "left":
            faces = [f for f in faces if f[0] + f[2] / 2 <= 0.6 * sw]
        if len(faces):
            big = max(f[3] for f in faces)
            cand = [f for f in faces if f[3] >= 0.6 * big]
            if speaker == "left":
                pick = min(cand, key=lambda f: f[0])
            elif speaker == "largest":
                pick = max(cand, key=lambda f: f[3])
            else:
                pick = max(cand, key=lambda f: f[0] + f[2] / 2)
        if pick is not None:
            x, y, w, h = map(float, pick)
            samples.append((t, x + w / 2, y + h / 2, h))
        else:
            samples.append((t, None, None, None))
        t += step
    cap.release()

    # Segmentar por cambios persistentes de tamaño/posición de la cara
    shots, cur = [], []
    def med(vals):
        v = sorted(vals); return v[len(v) // 2]
    pending = []  # muestras sin cara (p. ej. durante una disolvencia)
    for idx, s in enumerate(samples):
        if s[1] is None:
            pending.append(s)
            continue
        good = [c for c in cur if c[1] is not None]
        jump = False
        if good:
            mh = med([c[3] for c in good]); mx = med([c[1] for c in good])
            jump = abs(s[3] - mh) / mh > 0.35 or abs(s[1] - mx) > 0.15 * sw
            if jump:  # confirmar con la siguiente muestra con cara
                nxt = next((n for n in samples[idx + 1: idx + 4] if n[1] is not None), None)
                jump = nxt is not None and abs(nxt[3] - s[3]) / s[3] < 0.3
        if jump:
            shots.append(cur)
            # el corte cae al inicio del hueco sin cara, o a medio paso antes
            cur = pending if pending else []
            if not pending:
                cur = [(max(0.0, s[0] - step / 2), None, None, None)]
        else:
            cur += pending
        pending = []
        cur.append(s)
    cur += pending
    if cur:
        shots.append(cur)

    out = []
    for i, sh_ in enumerate(shots):
        good = [c for c in sh_ if c[1] is not None]
        t0 = 0.0 if i == 0 else sh_[0][0]
        if not good:
            continue
        out.append({"from": round(t0, 2),
                    "cx": med([c[1] for c in good]),
                    "cy": med([c[2] for c in good]),
                    "fh": med([c[3] for c in good])})
    # fusionar tomas muy cortas (<1.5 s) con la anterior
    merged = []
    for s in out:
        if merged and (s["from"] - merged[-1]["from"]) < 1.5:
            continue
        merged.append(s)
    if not merged:
        merged = [{"from": 0.0, "cx": sw * 0.5, "cy": sh * 0.4, "fh": sh * 0.12}]
    merged[0]["from"] = 0.0
    for s in merged:
        s.update(crop_for_face(s, sw, sh, style))
    # unir tomas consecutivas con el mismo encuadre
    final = []
    for s in merged:
        if final and all(abs(final[-1][k] - s[k]) <= 12 for k in ("cw", "ch", "x0", "y0")):
            continue
        final.append(s)
    for i, s in enumerate(final):
        s["to"] = final[i + 1]["from"] if i + 1 < len(final) else round(dur, 3)
    return final


def crop_for_face(s, sw, sh, style):
    """Escala k para que la cara mida face_out_h px; recorta el ancho a 1080/k y
    usa toda la altura de la fuente. Devuelve recorte y posición en el lienzo."""
    k = style["face_out_h"] / max(1.0, s["fh"])
    k = max(style["k_min"], min(style["k_max"], k))
    if sw * k < W:          # la fuente no llena el ancho: escalar lo mínimo necesario
        k = W / sw
    cw = W / k
    x0 = min(max(0, s["cx"] - cw / 2), sw - cw)
    out_h = sh * k
    top = style["face_center_y"] - s["cy"] * k
    ev = lambda v: int(round(v / 2) * 2)
    return {"k": round(k, 3), "cw": ev(cw), "ch": ev(sh), "x0": ev(x0), "y0": 0,
            "out_h": ev(out_h), "top": int(round(top))}


# ----------------------------------------------------------------- gráficos PNG
def font(weight, size):
    from PIL import ImageFont
    name = {"bold": "Inter-Bold.ttf", "xbold": "Inter-ExtraBold.ttf",
            "black": "Inter-Black.ttf"}[weight]
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def hex2rgb(h, a=255):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (a,)


def title_png(path, text, style):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = font("xbold", style["title_size"])
    lines = text.split("\n")
    lh = int(style["title_size"] * 1.18)
    widths = [d.textlength(l, font=f) for l in lines]
    bw = min(W - 40, int(max(widths)) + 60)
    bh = lh * len(lines) + 36
    x0 = (W - bw) // 2; y0 = style["title_y"]
    d.rectangle([x0, y0, x0 + bw, y0 + bh], fill=hex2rgb(style["title_color"]))
    for i, l in enumerate(lines):
        d.text((W / 2, y0 + 18 + i * lh + lh / 2), l, font=f, fill="white", anchor="mm")
    img.save(path)
    return y0 + bh


def chart_pngs(prefix, chart, style):
    """Devuelve [(png, aparece_en_segundos_relativos_al_chart)]: base + una por fila."""
    from PIL import Image, ImageDraw
    if chart.get("text"):  # ficha de texto (ley, fecha, dato) sin barras
        lines = chart["text"]; top = style["chart_top"]; cw = 980
        chh = 120 + 62 * len(lines) + 40; x0 = (W - cw) // 2
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
        d.rounded_rectangle([x0, top, x0 + cw, top + chh], radius=28,
                            fill=(16, 16, 16, 225), outline=hex2rgb(style["accent"]), width=4)
        tf = font("xbold", 40 if len(chart["title"]) <= 30 else 34)
        d.text((W / 2, top + 60), chart["title"], font=tf, fill=hex2rgb(style["accent"]), anchor="mm")
        lf = font("bold", 44 if max(len(l) for l in lines) <= 34 else 38)
        for i, l in enumerate(lines):
            d.text((W / 2, top + 140 + i * 62), l, font=lf, fill="white", anchor="mm")
        p = f"{prefix}_card.png"; img.save(p)
        return [(p, 0.0)]
    n = len(chart["rows"]); step = 120 if n <= 2 else 92; bh2 = 35 if n <= 2 else 30
    top = style["chart_top"]; cw, chh = 980, 175 + step * (n - 1) + 85
    x0 = (W - cw) // 2
    base = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(base)
    d.rounded_rectangle([x0, top, x0 + cw, top + chh], radius=28,
                        fill=(16, 16, 16, 225), outline=hex2rgb(style["accent"]), width=4)
    tf = font("xbold", 40 if len(chart["title"]) <= 30 else 34)
    d.text((W / 2, top + 60), chart["title"], font=tf, fill=hex2rgb(style["accent"]), anchor="mm")
    lf = font("bold", 34)
    rows = chart["rows"]
    ys = [top + 175 + i * step for i in range(len(rows))]
    for (label, _v, _r, *_), y in zip(rows, ys):
        d.text((x0 + 140, y), label, font=lf, fill="white", anchor="mm")
    out = [(f"{prefix}_base.png", 0.0)]
    base.save(out[0][0])
    vf = font("xbold", 40)
    bar_x = x0 + 290; maxw = 360
    for i, ((label, value, ratio, *rest), y) in enumerate(zip(rows, ys)):
        color = rest[0] if rest else (style["accent"] if ratio >= 0.999 else "#9AA0A6")
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dd = ImageDraw.Draw(img)
        bw = max(14, int(maxw * ratio))
        dd.rounded_rectangle([bar_x, y - bh2, bar_x + bw, y + bh2], radius=10, fill=hex2rgb(color))
        dd.text((bar_x + bw + 22, y), value, font=vf, fill="white", anchor="lm")
        p = f"{prefix}_row{i}.png"; img.save(p)
        out.append((p, 0.4 + 0.3 * i))
    return out


# ----------------------------------------------------------------- subtítulos ASS
def ass_color(h, alpha=0):
    h = h.lstrip("#"); r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def ass_time(t):
    t = max(0, t); h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass(path, cues, start, end, fixes, style, rx=None, marcar=None):
    """marcar: palabras (texto literal) que van siempre en title_color (p. ej. la cifra imprecisa)."""
    mrx = re.compile("|".join(re.escape(m) for m in marcar), re.I) if marcar else None
    size = style["sub_size"]; margin_v = H - style["sub_center_y"] - size // 2
    caja = "&H300F0B0B" if style.get("diseno") == "ac" else "&H40101010"
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,Inter ExtraBold,{size},&H00FFFFFF,&H00FFFFFF,{caja},{caja},-1,0,0,0,100,100,0,0,3,20,0,2,{style.get("sub_ml", 60)},{style.get("sub_mr", 60)},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    hi = ass_color(style["accent"])
    rojo = ass_color(style["title_color"])
    lines = []
    for c in cues:
        if c["end"] <= start or c["start"] >= end:
            continue
        cs, ce = max(c["start"], start), min(c["end"], end)
        words = censor_text(apply_fixes(c["text"], fixes), rx).split()
        if not words:
            continue
        total = sum(len(w) + 1 for w in words)
        t = c["start"]
        times = []
        for w_ in words:
            d = (c["end"] - c["start"]) * (len(w_) + 1) / total
            times.append((t, t + d)); t += d
        n = style["sub_words"]
        for g in range(0, len(words), n):
            grp = words[g:g + n]; gt = times[g:g + n]
            for k, (ws, we) in enumerate(gt):
                a, b = max(ws, cs), min(we, ce)
                if b - a < 0.04:
                    continue
                def pinta(j, w_):
                    if mrx and mrx.search(w_):
                        return "{\\c" + rojo + "}" + w_ + "{\\c&H00FFFFFF&}"
                    return ("{\\c" + hi + "}" + w_ + "{\\c&H00FFFFFF&}") if j == k else w_
                txt = " ".join(pinta(j, w_) for j, w_ in enumerate(grp))
                lines.append(f"Dialogue: 0,{ass_time(a - start)},{ass_time(b - start)},Sub,,0,0,0,,{txt}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(hdr + "\n".join(lines) + "\n")


def headline_png(path, text, style):
    """Titular grande (gancho visual) centrado sobre la imagen, primeros segundos."""
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    lines = text.split("\n"); size = int(style.get("headline_size", 104))
    while max(d.textlength(l, font=font("black", size)) for l in lines) > W - 120:
        size -= 4
    f = font("black", size); lh = int(size * 1.15)
    bh = lh * len(lines) + 70; y0 = int(style.get("headline_center_y", 600) - bh / 2)
    d.rectangle([0, y0, W, y0 + bh], fill=(10, 10, 10, 215))
    d.rectangle([0, y0, W, y0 + 10], fill=hex2rgb(style["accent"]))
    d.rectangle([0, y0 + bh - 10, W, y0 + bh], fill=hex2rgb(style["accent"]))
    for i, l in enumerate(lines):
        d.text((W / 2, y0 + 35 + i * lh + lh / 2), l, font=f,
               fill=hex2rgb(style["accent"]) if i % 2 else (255, 255, 255, 255), anchor="mm")
    img.save(path)


def render_with_hook(job, reel, base_dir, style):
    """Gancho: unos segundos de la frase más fuerte (con titular) y luego el reel completo."""
    out_dir = os.path.join(base_dir, job.get("output_dir", "salida"))
    os.makedirs(out_dir, exist_ok=True)
    tmpd = tempfile.mkdtemp(prefix=f"hook{reel['id']}_")
    h = reel["hook"]
    hook = {k: v for k, v in reel.items() if k not in ("hook", "charts", "headline", "cta", "shots")}
    hook.update({"start": h["start"], "end": h["end"], "file": "hook", "headline": reel.get("headline"),
                 "snap": h.get("snap", True)})
    if h.get("shots"):  # tomas propias del gancho (p. ej. si está fuera del tramo del reel)
        hook["shots"] = h["shots"]
    elif reel.get("shots"):
        rel = h["start"] - reel["start"]  # toma del reel que cubre el inicio del gancho
        base = next((s for s in reel["shots"] if s.get("from", 0) <= rel < s.get("to", 1e9)), reel["shots"][0])
        base = {k: v for k, v in base.items() if k not in ("cw", "ch", "x0", "y0", "out_h", "top", "k")} if base.get("fit") or "cx" in base else base
        hook["shots"] = [dict(base, **{"from": 0, "to": round(h["end"] - h["start"] + 1, 2)})]
    main = {k: v for k, v in reel.items() if k not in ("hook", "headline")}
    main["file"] = "main"
    a = render_reel(job, hook, base_dir, style, out_override=tmpd)
    b = render_reel(job, main, base_dir, style, out_override=tmpd)
    lst = os.path.join(tmpd, "list.txt")
    with open(lst, "w") as f:
        f.write(f"file '{a}'\nfile '{b}'\n")
    out = os.path.join(out_dir, f"{reel.get('file') or 'Reel ' + str(reel['id'])}.mp4")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
         "-c", "copy", "-movflags", "+faststart", out])
    shutil.rmtree(tmpd, ignore_errors=True)
    print(f"[reel {reel['id']}] con gancho -> {out}")
    return out


# ----------------------------------------------------------------- render
def recortar_capa(png, k, W, H):
    """Recorta la capa a su área visible (overlays pequeños = render mucho más rápido) en un archivo
    aparte, para que la misma imagen pueda usarse en varias capas. → (ruta, caja)"""
    from PIL import Image
    im = Image.open(png); bx = im.getbbox() or (0, 0, 2, 2)
    bx = (bx[0] // 2 * 2, bx[1] // 2 * 2, min(W, (bx[2] + 1) // 2 * 2), min(H, (bx[3] + 1) // 2 * 2))
    out = f"{os.path.splitext(png)[0]}_capa{k}.png"
    im.crop(bx).save(out)
    return out, bx


def render_reel(job, reel, base_dir, style, shots_only=False, out_override=None):
    if reel.get("hook") and not shots_only:
        return render_with_hook(job, reel, base_dir, style)
    src = os.path.join(base_dir, job["source"])
    out_dir = out_override or os.path.join(base_dir, job.get("output_dir", "salida"))
    os.makedirs(out_dir, exist_ok=True)
    cues = load_cues(os.path.join(base_dir, job["transcript"])) if job.get("transcript") else []
    start, end = reel["start"], reel["end"]
    if cues and reel.get("snap", job.get("snap", True)):
        start, end = snap_range(cues, start, end)
    dur = round(end - start, 3)
    sw, sh = probe(src)
    rid = reel["id"]
    tmp = tempfile.mkdtemp(prefix=f"reel{rid}_")

    shots_path = os.path.join(out_dir, f"shots_{rid}.json")
    if reel.get("shots") and reel["shots"] != "auto":
        shots = reel["shots"]
        for s in shots:
            if s.get("fit"):
                oh = int(round(sh * W / sw / 2) * 2)
                s.update({"cw": sw, "ch": sh, "x0": 0, "y0": 0, "out_h": oh,
                          "top": int(style.get("fit_center_y", 1010) - oh / 2)})
            elif "cw" not in s:
                s.update(crop_for_face(s, sw, sh, style))
    else:
        shots = detect_shots(src, start, dur, reel.get("speaker", job.get("speaker", "right")),
                             sw, sh, style)
    with open(shots_path, "w") as f:
        json.dump({"start": start, "end": end, "shots": shots}, f, indent=1)
    print(f"[reel {rid}] {start:.2f}-{end:.2f} ({dur:.1f}s), {len(shots)} toma(s)")
    if shots_only:
        return None

    rx = censor_re(job)
    reel = dict(reel, title=censor_text(reel["title"], rx), headline=censor_text(reel.get("headline"), rx),
                cta=censor_text(reel.get("cta", job.get("cta")), rx),
                charts=[censor_chart(c, rx) for c in reel.get("charts", [])])
    # gráficos
    ac = style.get("diseno") == "ac"
    fmt = reel.get("_formato") or (formatos.elegir(reel) if ac else None)
    if ac:
        ctx = {"fecha": formatos.fecha_de_carpeta(base_dir), "cita": formatos.cita_de(reel),
               "rotulo": style.get("rotulo", formatos.marca_cfg().get("rotulo", ""))}
        formatos.capa_titulo(os.path.join(tmp, "title.png"), reel, fmt, ctx)
        print(f"[reel {rid}] formato: {fmt}")
    else:
        title_png(os.path.join(tmp, "title.png"), reel["title"], style)
    overlays = [(os.path.join(tmp, "title.png"), 0.0, dur)]
    if reel.get("headline"):
        if ac:
            formatos.capa_headline(os.path.join(tmp, "headline.png"), reel["headline"], fmt)
        else:
            headline_png(os.path.join(tmp, "headline.png"), reel["headline"], style)
        overlays.append((os.path.join(tmp, "headline.png"), 0.0, float(style.get("headline_dur", 3.0))))
    charts = list(reel.get("charts", []))
    cta = reel.get("cta", job.get("cta"))  # pregunta final para detonar comentarios
    if cta:
        import textwrap
        cd = float(style.get("cta_dur", 4.5))
        charts.append({"at": max(0, dur - cd), "dur": cd + 1, "title": style.get("cta_title", "¿TÚ QUÉ OPINAS?"),
                       "text": textwrap.wrap(cta, 30) + [style.get("cta_footer", "Déjalo en los comentarios")],
                       "_cta": True})
    overlays += [tuple(o) for o in reel.get("overlays_extra", [])]  # p. ej. la marca del perfil verificación
    if style.get("solo_imagen"):  # versión limpia (para editar a mano): sin textos ni subtítulos
        overlays, charts = [], []
    for ci, ch in enumerate(charts):
        pngs = formatos.ficha_pngs(os.path.join(tmp, f"chart{ci}"), ch, fmt, cta=ch.get("_cta", False)) if ac \
            else chart_pngs(os.path.join(tmp, f"chart{ci}"), ch, style)
        for png, delay in pngs:
            overlays.append((png, ch["at"] + delay, ch["dur"] - delay))
    ass = os.path.join(tmp, "subs.ass")
    build_ass(ass, cues, start, end, {**job.get("fixes", {}), **reel.get("fixes", {})}, style, rx,
              marcar=reel.get("marcar"))
    mutes = censor_mutes(job, base_dir, rx, start, end)
    if mutes:
        print(f"[reel {rid}] {len(mutes)} corte(s) de audio: " + ", ".join(f"{m[2]}@{m[0]:.1f}" for m in mutes))

    # filtro
    fps = style["fps"]
    parts = [f"[0:v]fps={fps},split={len(shots) + 1}[bgsrc]" + "".join(f"[s{i}]" for i in range(len(shots))),
             f"[bgsrc]scale=-2:480,crop=270:480,gblur=sigma=7,eq=brightness=-0.13,scale={W}:{H},setsar=1[bg]"]
    # capa frontal: cada toma recortada, escalada y colocada en un lienzo 1080x1920
    # transparente; luego se concatenan (evita acumular cuadros en memoria)
    ev = lambda v: int(round(v / 2) * 2)
    for i, s in enumerate(shots):
        py = max(0, s["top"]); cy0 = max(0, -s["top"])
        vis = ev(min(H, s["top"] + s["out_h"]) - py)
        vfx = f",{style['vfx']}" if style.get("vfx") else ""
        parts.append(f"[s{i}]trim=start={s['from']}:end={s['to']},setpts=PTS-STARTPTS,"
                     f"crop={s['cw']}:{s['ch']}:{s['x0']}:{s['y0']},scale={W}:{s['out_h']}:flags=lanczos,"
                     f"setsar=1{vfx},crop={W}:{vis}:0:{ev(cy0)},format=yuva420p,"
                     f"pad={W}:{H}:0:{ev(py)}:color=black@0[f{i}]")
    parts.append("".join(f"[f{i}]" for i in range(len(shots))) + f"concat=n={len(shots)}:v=1:a=0[front]")
    parts.append("[bg][front]overlay=0:0:eof_action=pass[g0]")
    last = "g0"
    inputs = ["-ss", f"{start}", "-t", f"{dur}", "-i", src]
    from PIL import Image
    for k, (png, t0, d) in enumerate(overlays):
        png, bx = recortar_capa(png, k, W, H)
        t1 = min(dur, t0 + d)
        inputs += ["-loop", "1", "-framerate", str(fps), "-t", f"{t1 - t0:.3f}", "-i", png]
        idx = k + 1
        fade = "fade=t=in:st=0:d=0.35:alpha=1"
        if t1 < dur - 0.1:
            fade += f",fade=t=out:st={max(0, t1 - t0 - 0.35):.3f}:d=0.35:alpha=1"
        parts.append(f"[{idx}:v]format=rgba,{fade},setpts=PTS+{t0:.3f}/TB[o{k}]")
        parts.append(f"[{last}][o{k}]overlay={bx[0]}:{bx[1]}:eof_action=pass:"
                     f"enable='between(t,{t0:.3f},{t1:.3f})'[v{k + 1}]")
        last = f"v{k + 1}"
    assp = ass.replace("\\", "/").replace(":", "\\:")
    if style.get("solo_imagen"):
        parts.append(f"[{last}]null[vout]")
    else:
        parts.append(f"[{last}]subtitles='{assp}':fontsdir='{FONTS}'[vout]")
    mute = ("volume=volume=0:enable='" + "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b, _ in mutes) + "',") if mutes else ""
    parts.append(f"[0:a]{mute}" + (f"{style['afx']}," if style.get('afx') else "") + f"loudnorm=I={style['loudness']}:TP=-1.5:LRA=11,aresample=48000[aout]")

    name = reel.get("file") or f"Reel {rid}"
    out = os.path.join(out_dir, f"{name}.mp4")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *inputs,
           "-filter_complex", ";".join(parts), "-map", "[vout]", "-map", "[aout]",
           "-t", f"{dur}", "-c:v", "libx264", "-preset", style["preset"], "-crf", str(style["crf"]),
           "-pix_fmt", "yuv420p", "-r", str(fps), "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", out]
    run(cmd)
    # hoja de contacto para revisión rápida
    sheet = os.path.join(out_dir, f"contact_{rid}.jpg")
    n = max(1, int(dur // 6))
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", out, "-vf",
         f"fps=1/6,scale=135:240,tile={min(n, 17)}x{math.ceil(n / 17)}", "-frames:v", "1", sheet])
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"[reel {rid}] -> {out}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("--only", nargs="*", type=str)
    ap.add_argument("--shots", action="store_true", help="solo detectar tomas")
    ap.add_argument("--voz", help="perfil verificación: toma.wav (tu grabación) o 'clon' (clon como definitivo)")
    a = ap.parse_args(argv)
    job = cargar_job(a.job)
    base = os.path.dirname(os.path.abspath(a.job))
    style = {**DEFAULT_STYLE, **job.get("style", {})}
    if job.get("perfil") == "verificacion":
        from verificacion import validar
        from render_verif import render_verificacion
        errores = validar(job)
        if errores:
            raise SystemExit("job inválido:\n  " + "\n  ".join(errores))
        reels = [r for r in job["reels"] if not a.only or str(r["id"]) in a.only]
        if a.voz and a.voz != "clon" and len(reels) != 1:
            raise SystemExit("--voz con una toma necesita un solo reel: usa --only <id>")
        if a.voz and a.voz != "clon" and not os.path.exists(a.voz):
            raise SystemExit(f"--voz: no existe {a.voz}")
        from voz import ErrorVoz
        try:
            for reel in reels:
                render_verificacion(job, reel, base, {**style, **reel.get("style", {})}, voz=a.voz)
        except (ErrorVoz, ImportError) as e:
            raise SystemExit(f"voz: {e}")
        return
    if a.voz:
        raise SystemExit("--voz solo aplica a jobs con perfil: verificacion")
    fmts = formatos.asignar(job["reels"]) if style.get("diseno") == "ac" else {}
    for reel in job["reels"]:
        if a.only and str(reel["id"]) not in a.only:
            continue
        st = dict(style)
        if fmts:
            f = fmts[str(reel["id"])]
            reel = dict(reel, _formato=f)
            st.update(formatos.LAYOUT[f])
            st.update({"accent": formatos.CORAL, "title_color": formatos.AMARILLO})
        render_reel(job, reel, base, {**st, **reel.get("style", {})}, shots_only=a.shots)


if __name__ == "__main__":
    main()
