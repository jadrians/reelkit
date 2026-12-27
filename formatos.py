#!/usr/bin/env python3
"""reelkit/formatos.py — diseño Micrófono (paleta A+C) con 6 formatos de reel.

Cada formato acomoda distinto el título fijo, el headline del arranque, las fichas
y los subtítulos. Se elige solo según lo que se dice en el reel, o a mano:

    reels:
    - id: 1
      formato: diagonal        # bandas | marco | diagonal | pie | vertical | banda_baja | auto

    style:
      diseno: ac               # ac (nuevo, por defecto) | clasico (franja roja de antes)

Paleta: tinta #0B0F17, papel #F3EEE3, coral #FF4B2B (cifras, palabra resaltada),
amarillo #FFD60A (ondas, filos y etiquetas). Fuentes: Anton (títulos), Archivo Black
(headline en itálica), Inter (texto y subtítulos).

Marca de cada equipo (no se sube al repositorio): plantillas/marca/logo_blanco.png,
logo_negro.png (PNG con fondo transparente) y marca.yaml con `rotulo: "MI CANAL · PROGRAMA"`
(texto de las franjas verticales). Sin esos archivos los reels salen sin logo ni rótulo.
"""
import math, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "fonts")
MARCA = os.path.join(HERE, "plantillas", "marca")
W, H = 1080, 1920

TINTA, PAPEL, CORAL, AMARILLO = "#0B0F17", "#F3EEE3", "#FF4B2B", "#FFD60A"
CORAL_OSC = "#E0391B"   # coral sobre papel (contraste)
FORMATOS = ["bandas", "marco", "diagonal", "pie", "vertical", "banda_baja"]

# Geometría de cada formato: dónde van la cara, las fichas, el headline y los subtítulos.
LAYOUT = {
    "bandas":     dict(face_center_y=930, fit_center_y=1060, chart_top=560, headline_center_y=1230,
                       sub_center_y=1600, sub_ml=60, sub_mr=60, card_x=50, card_w=980),
    "marco":      dict(face_center_y=930, fit_center_y=1040, chart_top=420, headline_center_y=1260,
                       sub_center_y=1560, sub_ml=110, sub_mr=110, card_x=100, card_w=880),
    "diagonal":   dict(face_center_y=980, fit_center_y=1080, chart_top=520, headline_center_y=1330,
                       sub_center_y=1640, sub_ml=60, sub_mr=60, card_x=50, card_w=980),
    "pie":        dict(face_center_y=760, fit_center_y=820, chart_top=280, headline_center_y=1000,
                       sub_center_y=1230, sub_ml=60, sub_mr=150, card_x=50, card_w=900),
    "vertical":   dict(face_center_y=900, fit_center_y=1000, chart_top=320, headline_center_y=1240,
                       sub_center_y=1600, sub_ml=320, sub_mr=50, card_x=320, card_w=720),
    "banda_baja": dict(face_center_y=760, fit_center_y=820, chart_top=280, headline_center_y=1000,
                       sub_center_y=1230, sub_ml=60, sub_mr=150, card_x=50, card_w=900),
}


# ----------------------------------------------------------------- elegir formato
def _norm(s):
    return (s or "").lower()


def candidatos(reel):
    """Formatos que encajan con lo que se habla, del más al menos adecuado."""
    tit = _norm(reel.get("title")); hl = _norm(reel.get("headline"))
    todo = " ".join([tit, hl, _norm(reel.get("yt_title")), _norm(reel.get("yt_summary"))])
    charts = reel.get("charts") or []
    txt_ch = " ".join(_norm(c.get("title")) + " " + " ".join(map(_norm, c.get("text") or [])) for c in charts)
    años = set(re.findall(r"\b20[2-3]\d\b", tit + " " + hl + " " + txt_ch))
    cand = []
    if re.search(r"[\"“”«»]", (reel.get("headline") or "") + (reel.get("title") or "")):
        cand += ["banda_baja", "marco"]                      # una cita
    if len(años) >= 2 or "calendario" in txt_ch or re.search(r"\bplazo|fecha límite|cronograma", todo):
        cand += ["vertical"]                                 # fechas / línea de tiempo
    if "?" in tit or "?" in hl:
        cand += ["diagonal"]                                 # pregunta
    if re.search(r"libertad|derecho|mujer|salud|seguro|escritor|periodist|víctima|niñ|familia|paisan|jornada", tit + " " + hl):
        cand += ["pie"]                                      # personas, derechos (en el título)
    if re.search(r"\d\s?%|\$\s?\d|\bmillones?\b|\bmil\b|récord", tit + " " + hl):
        cand += ["bandas", "diagonal"]                       # cifra protagonista
    if re.search(r"corte|ministr|congreso|senado|reforma|iniciativa|\bley\b|judicial|constituci", tit + " " + hl):
        cand += ["marco", "banda_baja"]                      # instituciones, leyes
    if re.search(r"libertad|derecho|mujer|salud|seguro|escritor|periodist|víctima|familia", todo):
        cand += ["pie"]
    if re.search(r"corte|ministr|congreso|reforma|iniciativa|\bley\b|judicial", todo):
        cand += ["marco"]
    out = []
    for c in cand + FORMATOS:                                # respaldo: cualquiera
        if c not in out:
            out.append(c)
    return out


def elegir(reel, previo=None, usos=None):
    """Formato según lo que se habla. Respeta reel['formato'] si no es 'auto'.
    Con `usos` (veces que ya salió cada formato en el job) reparte para no repetir tanto."""
    f = reel.get("formato")
    if f and f != "auto":
        if f not in FORMATOS:
            raise SystemExit(f"formato desconocido: {f} (usa {', '.join(FORMATOS)} o auto)")
        return f
    usos = usos or {}
    cand = candidatos(reel)
    puntos = {c: i + 2.5 * usos.get(c, 0) for i, c in enumerate(cand) if c != previo}
    return min(puntos, key=puntos.get)


def asignar(reels):
    """Formato de cada reel del job: el que mejor encaja, sin repetir seguido y repartiendo."""
    out, prev, usos = {}, None, {}
    for r in reels:
        prev = out[str(r["id"])] = elegir(r, prev, usos)
        usos[prev] = usos.get(prev, 0) + 1
    return out


# ----------------------------------------------------------------- utilidades de dibujo
def fuente(nombre, size):
    from PIL import ImageFont
    archivo = {"anton": "Anton-Regular.ttf", "archivo": "ArchivoBlack-Regular.ttf",
               "bold": "Inter-Bold.ttf", "xbold": "Inter-ExtraBold.ttf", "black": "Inter-Black.ttf"}[nombre]
    return ImageFont.truetype(os.path.join(FONTS, archivo), size)


def rgb(h, a=255):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (a,)


def lienzo():
    from PIL import Image
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def ajustar(texto_lineas, nombre, size, ancho, minimo=30):
    """Reduce el tamaño hasta que la línea más ancha quepa en `ancho`."""
    from PIL import Image, ImageDraw
    d = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    while size > minimo and max(d.textlength(l, font=fuente(nombre, size)) for l in texto_lineas) > ancho:
        size -= 2
    return size


def onda(y0, amp, fase=0.0, ondas=1.6, arriba=True, x0=0, x1=W, paso=12):
    """Polígono con un borde ondulado en y0 (arriba=True: relleno hacia arriba)."""
    pts = [(x, y0 + amp * math.sin(fase + ondas * 2 * math.pi * (x - x0) / (x1 - x0))) for x in range(x0, x1 + paso, paso)]
    return ([(x0, 0)] + pts + [(x1, 0)]) if arriba else ([(x0, H)] + pts + [(x1, H)])


def italica(texto, f, color, inclinacion=0.2):
    """Capa con el texto inclinado (itálica sintética para Archivo Black)."""
    from PIL import Image, ImageDraw
    d = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    l, t, r, b = d.textbbox((0, 0), texto, font=f)
    w, h = r - l + 8, b - t + 8
    extra = int(h * inclinacion) + 4
    im = Image.new("RGBA", (w + extra, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((extra - l, 4 - t), texto, font=f, fill=color)
    return im.transform(im.size, Image.AFFINE, (1, inclinacion, -inclinacion * h, 0, 1, 0), resample=Image.BICUBIC)


def pegar(base, capa, x, y):
    base.alpha_composite(capa, (int(x), int(y)))


def marca_cfg():
    """plantillas/marca/marca.yaml del equipo (rotulo, etc.); {} si no existe."""
    p = os.path.join(MARCA, "marca.yaml")
    if not os.path.exists(p):
        return {}
    try:
        import yaml
        with open(p, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def logo(base, color, x, y, size=110):
    from PIL import Image
    p = os.path.join(MARCA, "logo_blanco.png" if color == "blanco" else "logo_negro.png")
    if os.path.exists(p):
        im = Image.open(p).convert("RGBA"); im.thumbnail((size, size), Image.LANCZOS)
        pegar(base, im, x + (size - im.size[0]) // 2, y + (size - im.size[1]) // 2)


def texto_lineas(d, lineas, nombre, size, x, y, colores, interlinea=1.0, anchor="la"):
    f = fuente(nombre, size); lh = int(size * interlinea)
    for i, l in enumerate(lineas):
        d.text((x, y + i * lh), l, font=f, fill=rgb(colores[min(i, len(colores) - 1)]), anchor=anchor)
    return y + lh * len(lineas)


def lineas_titulo(reel):
    return [l.strip() for l in (reel.get("title") or "").split("\n") if l.strip()]


def colores_titulo(n, base, acento=CORAL):
    """La última línea del título va en coral (como en las muestras)."""
    return [base] * (n - 1) + [acento] if n > 1 else [base]


def girada(capa, grados):
    return capa.rotate(grados, resample=3, expand=True)


# ----------------------------------------------------------------- título fijo (todo el reel)
def capa_titulo(path, reel, formato, ctx):
    from PIL import Image, ImageDraw
    img = lienzo(); d = ImageDraw.Draw(img)
    L = lineas_titulo(reel); n = max(1, len(L))
    fecha = ctx.get("fecha", ""); rotulo = ctx.get("rotulo", "")
    if formato == "bandas":
        d.polygon(onda(470, 26, 0.6, arriba=True), fill=rgb(AMARILLO))
        d.polygon(onda(440, 26, 0.6, arriba=True), fill=rgb(TINTA))
        s = ajustar(L, "anton", 118, 830)
        s = min(s, int(330 / n / 1.0))
        texto_lineas(d, L, "anton", s, 64, 70, colores_titulo(n, PAPEL), 1.0)
        logo(img, "blanco", W - 158, 44)
        d.polygon(onda(1840, 14, 2.0, arriba=False), fill=rgb(AMARILLO))
        d.polygon(onda(1860, 14, 2.0, arriba=False), fill=rgb(TINTA))
    elif formato == "marco":
        d.rectangle([0, 0, W, 330], fill=rgb(PAPEL)); d.rectangle([0, 0, 90, H], fill=rgb(PAPEL))
        d.rectangle([W - 90, 0, W, H], fill=rgb(PAPEL)); d.rectangle([0, H - 150, W, H], fill=rgb(PAPEL))
        d.ellipse([-150, -150, 330, 330], fill=rgb(CORAL))
        d.ellipse([W - 300, H - 260, W + 220, H + 260], fill=rgb(TINTA))
        d.rectangle([0, 0, W, 330], outline=None)
        s = ajustar(L, "anton", 96, 760); s = min(s, int(250 / n))
        # caja papel detrás del título para que la mancha coral no lo tape
        y = 330 - 30 - s * n
        d.rectangle([150, y - 14, 150 + 790, 320], fill=rgb(PAPEL))
        texto_lineas(d, L, "anton", s, 170, y, colores_titulo(n, TINTA), 1.0)
        logo(img, "negro", W - 140, 30, 100)
        lado = " · ".join(t for t in (fecha.upper(), rotulo) if t)
        if lado:
            capa = Image.new("RGBA", (1300, 60), (0, 0, 0, 0))
            ImageDraw.Draw(capa).text((0, 8), lado, font=fuente("archivo", 28), fill=rgb(TINTA))
            capa = capa.rotate(90, expand=True)
            pegar(img, capa, 18, 1720 - capa.size[1])
    elif formato == "diagonal":
        s = ajustar(L, "anton", 92, 760); s = min(s, int(300 / n))
        alto = int(s * n + 80)
        banda = Image.new("RGBA", (980, alto), rgb(AMARILLO)); db = ImageDraw.Draw(banda)
        f = fuente("anton", s)
        for i, l in enumerate(L):
            db.text((980 - 130, 40 + i * s), l, font=f, fill=rgb(TINTA if i < n - 1 else CORAL_OSC), anchor="ra")
        banda = girada(banda, 6)
        pegar(img, banda, W - banda.size[0] + 90, 70)
        logo(img, "blanco", 44, 44)
    elif formato == "pie":
        d.polygon(onda(1380, 24, 0.4, arriba=False), fill=rgb(AMARILLO))
        d.polygon(onda(1420, 24, 0.4, arriba=False), fill=rgb(PAPEL))
        d.rectangle([W - 100, 0, W, H], fill=rgb(TINTA))
        s = ajustar(L, "archivo", 96, 820); s = min(s, int(380 / n / 1.0))
        y = 1500
        for i, l in enumerate(L):
            capa = italica(l, fuente("archivo", s), rgb(TINTA if i < n - 1 else CORAL_OSC))
            pegar(img, capa, 56, y); y += int(s * 1.02)
        if rotulo:
            capa = Image.new("RGBA", (1400, 60), (0, 0, 0, 0))
            ImageDraw.Draw(capa).text((0, 4), rotulo, font=fuente("anton", 40), fill=rgb(PAPEL))
            capa = capa.rotate(90, expand=True)
            pegar(img, capa, W - 74, 1000 - capa.size[1] + 600)
        logo(img, "blanco", W - 92, 40, 84)
    elif formato == "vertical":
        d.rectangle([0, 0, 270, H], fill=rgb(TINTA)); d.rectangle([270, 0, 284, H], fill=rgb(AMARILLO))
        t = " ".join(L)
        partes = t.rsplit(" ", 1) if len(L) > 1 else [t]
        s = ajustar([t], "anton", 190, 1560, 90)
        f = fuente("anton", s)
        capa = Image.new("RGBA", (1700, int(s * 1.25)), (0, 0, 0, 0)); dc = ImageDraw.Draw(capa)
        x = 0
        for i, p in enumerate(partes):
            dc.text((x, 0), p + (" " if i < len(partes) - 1 else ""), font=f, fill=rgb(PAPEL if i < len(partes) - 1 else CORAL))
            x += dc.textlength(p + " ", font=f)
        capa = capa.crop((0, 0, int(x) + 10, capa.size[1])).rotate(90, expand=True)
        pegar(img, capa, (270 - capa.size[0]) // 2 + 6, 1850 - capa.size[1])
        logo(img, "blanco", 80, 44)
    elif formato == "banda_baja":
        d.polygon(onda(1380, 22, 1.2, arriba=False), fill=rgb(AMARILLO))
        d.polygon(onda(1420, 22, 1.2, arriba=False), fill=rgb(TINTA))
        s = ajustar(L, "anton", 116, 880); s = min(s, int(360 / n))
        texto_lineas(d, L, "anton", s, 64, 1480, colores_titulo(n, PAPEL), 1.0)
        logo(img, "blanco", 44, 44)
        cita = ctx.get("cita")
        if cita:
            fv = fuente("archivo", ajustar([cita], "archivo", 44, 1150, 26))
            capa = italica(cita, fv, rgb(CORAL))
            fondo = Image.new("RGBA", (capa.size[0] + 40, capa.size[1] + 24), rgb(TINTA))
            pegar(fondo, capa, 20, 12)
            fondo = fondo.rotate(90, expand=True)
            pegar(img, fondo, W - fondo.size[0] - 40, 1340 - fondo.size[1])
    img.save(path)


# ----------------------------------------------------------------- headline (primeros segundos)
def capa_headline(path, texto, formato, ctx=None):
    from PIL import Image, ImageDraw
    img = lienzo()
    L = [l for l in (texto or "").split("\n") if l.strip()]
    if not L:
        img.save(path); return
    lay = LAYOUT[formato]
    ancho = 1240 if formato != "vertical" else 820
    s = ajustar(L, "archivo", 78, ancho - 360 if formato != "vertical" else ancho - 120, 36)
    capas = [italica(l, fuente("archivo", s), rgb(PAPEL if i % 2 == 0 else CORAL)) for i, l in enumerate(L)]
    lh = int(s * 1.12); alto = lh * len(L) + 56
    banda = Image.new("RGBA", (ancho, alto + 12), (0, 0, 0, 0)); db = ImageDraw.Draw(banda)
    db.rectangle([0, 0, ancho, 12], fill=rgb(AMARILLO)); db.rectangle([0, 12, ancho, alto + 12], fill=rgb(TINTA))
    for i, c in enumerate(capas):
        pegar(banda, c, (ancho - c.size[0]) // 2, 12 + 26 + i * lh)
    y = lay["headline_center_y"]
    if formato == "vertical":   # solo a la derecha de la columna del título, sin girar
        pegar(img, banda, 284, y - banda.size[1] // 2)
    else:
        banda = girada(banda, 6 if formato == "diagonal" else 4)
        pegar(img, banda, (W - banda.size[0]) // 2, y - banda.size[1] // 2)
    img.save(path)


# ----------------------------------------------------------------- fichas y pregunta final
def ficha_pngs(prefix, chart, formato, cta=False):
    """Tarjeta papel con etiqueta amarilla (texto o filas con barras). [(png, retraso)]."""
    from PIL import Image, ImageDraw
    lay = LAYOUT[formato]; x0, cw, top = lay["card_x"], lay["card_w"], lay["chart_top"]
    fondo, texto, chip, chip_txt = (rgb(TINTA, 240), rgb(PAPEL), rgb(AMARILLO), rgb(TINTA)) if cta else \
                                   (rgb(PAPEL, 245), rgb(TINTA), rgb(AMARILLO), rgb(TINTA))
    titulo = chart.get("title", "")
    ft = fuente("archivo", 30 if len(titulo) <= 28 else 26)
    base = lienzo(); d = ImageDraw.Draw(base)
    def cabecera(alto):
        d.rounded_rectangle([x0, top, x0 + cw, top + alto], radius=26, fill=fondo)
        tw = d.textlength(titulo, font=ft)
        d.rounded_rectangle([x0 + 36, top + 32, x0 + 36 + tw + 32, top + 32 + 52], radius=8, fill=chip)
        d.text((x0 + 52, top + 58), titulo, font=ft, fill=chip_txt, anchor="lm")
    if chart.get("text"):
        lines = chart["text"]
        fs = ajustar(lines, "xbold", 42, cw - 80, 28)
        alto = 120 + int(fs * 1.35) * len(lines) + 30
        cabecera(alto)
        for i, l in enumerate(lines):
            col = texto
            if l.lower().startswith("fuente"):
                col = rgb("#AEB4C0" if cta else "#5A554C")
            d.text((x0 + 40, top + 118 + i * int(fs * 1.35)), l, font=fuente("xbold", fs), fill=col)
        p = f"{prefix}_card.png"; base.save(p)
        return [(p, 0.0)]
    rows = [list(r) for r in chart["rows"]]; n = len(rows)
    if any(len(r) < 3 for r in rows):   # sin proporción: se calcula del número del valor
        nums = [float(re.sub(r"[^\d.]", "", re.search(r"[\d][\d,.]*", str(r[1])).group(0).replace(",", "")) or 0)
                if re.search(r"\d", str(r[1])) else 0 for r in rows]
        mx = max(nums) or 1
        rows = [r[:2] + [nums[i] / mx] + r[3:] for i, r in enumerate(rows)]
    step = 110 if n <= 2 else 88; bh2 = 30 if n <= 2 else 26
    alto = 150 + step * n
    cabecera(alto)
    lf = fuente("xbold", 34)
    ys = [top + 150 + step * i + step // 2 - 10 for i in range(n)]
    lab_w = int(cw * 0.32)
    for (label, *_), y in zip(rows, ys):
        d.text((x0 + 40, y), label, font=lf, fill=texto, anchor="lm")
    out = [(f"{prefix}_base.png", 0.0)]; base.save(out[0][0])
    vf = fuente("archivo", 38); bar_x = x0 + 40 + lab_w; maxw = cw - lab_w - 260
    for i, ((label, value, ratio, *rest), y) in enumerate(zip(rows, ys)):
        color = rest[0] if rest else (CORAL if ratio >= 0.999 else TINTA)
        im = lienzo(); dd = ImageDraw.Draw(im)
        bw = max(14, int(maxw * ratio))
        dd.rounded_rectangle([bar_x, y - bh2, bar_x + bw, y + bh2], radius=8, fill=rgb(color))
        dd.text((bar_x + bw + 20, y), str(value), font=vf, fill=texto, anchor="lm")
        p = f"{prefix}_row{i}.png"; im.save(p)
        out.append((p, 0.4 + 0.3 * i))
    return out


def fecha_de_carpeta(base_dir):
    """mananera_231226 -> '23 de diciembre'."""
    m = re.search(r"(\d{2})(\d{2})(\d{2})$", os.path.basename(os.path.normpath(base_dir)))
    if not m:
        return ""
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
             "octubre", "noviembre", "diciembre"]
    d, mth = int(m.group(1)), int(m.group(2))
    return f"{d} de {meses[mth - 1]}" if 1 <= mth <= 12 else ""


def cita_de(reel):
    """Texto entre comillas del headline o del título (ya revisados para ir en gráficos), para la
    cita vertical. No se toma del yt_title: ahí pueden ir acusaciones que solo van en subtítulos."""
    for k in ("headline", "title"):
        m = re.search(r"[\"“«]([^\"”»]{6,60})[\"”»]", (reel.get(k) or "").replace("\n", " "))
        if m:
            return f"\u201c{m.group(1).strip().upper()}\u201d"
    return ""
