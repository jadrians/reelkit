#!/usr/bin/env python3
"""reelkit/graficos_verif.py — gráficos del perfil verificación (1080x1920, transparentes).

- marca_png: sello «✗ DATO FALSO» que se ve mientras habla el personaje.
- ficha_refutacion_png: tarjeta DICHO (tachado) → REAL, con la fuente al pie.
"""
from PIL import Image, ImageDraw

from render import W, H, font, hex2rgb, censor_text


def marca_png(path: str, style: dict, texto: str = "✗ DATO FALSO") -> None:
    rojo = hex2rgb(style["title_color"])
    size = int(style.get("marca_size", 78))
    f = font("black", size)
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    tw = int(probe.textlength(texto, font=f))
    pad_x, pad_y, borde = 44, 26, 10
    sw, sh = tw + 2 * pad_x, size + 2 * pad_y
    sello = Image.new("RGBA", (sw + 2 * borde, sh + 2 * borde), (0, 0, 0, 0))
    d = ImageDraw.Draw(sello)
    d.rounded_rectangle([0, 0, sw + 2 * borde - 1, sh + 2 * borde - 1], radius=22, fill=rojo)
    d.rounded_rectangle([borde, borde, borde + sw - 1, borde + sh - 1], radius=16,
                        fill=(255, 255, 255, 255))
    d.rounded_rectangle([borde + 8, borde + 8, borde + sw - 9, borde + sh - 9], radius=12, fill=rojo)
    d.text((borde + sw / 2, borde + sh / 2), texto, font=f, fill=(255, 255, 255, 255), anchor="mm")
    sello = sello.rotate(float(style.get("marca_giro", 4)), expand=True, resample=Image.BICUBIC)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cy = int(style.get("marca_y", 560))
    img.alpha_composite(sello, ((W - sello.width) // 2, max(0, cy - sello.height // 2)))
    img.save(path)


def ficha_refutacion_png(path: str, ficha: dict, style: dict) -> None:
    accent, rojo = hex2rgb(style["accent"]), hex2rgb(style["title_color"])
    top, cw = style["chart_top"], 980
    x0 = (W - cw) // 2
    tiene_fuente = bool(ficha.get("fuente"))
    chh = 120 + 130 + 130 + (80 if tiene_fuente else 20)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x0, top, x0 + cw, top + chh], radius=28, fill=(16, 16, 16, 225),
                        outline=accent, width=4)
    titulo = ficha.get("title") or "VERIFICACIÓN"
    d.text((W / 2, top + 60), titulo, font=font("xbold", 40), fill=accent, anchor="mm")

    def fila(y, etiqueta, valor, color, tachar=False):
        ef, vf = font("bold", 36), font("black", 72)
        d.text((x0 + 60, y), etiqueta, font=ef, fill=(200, 200, 200, 255), anchor="lm")
        vx = x0 + 300
        d.text((vx, y), valor, font=vf, fill=color, anchor="lm")
        if tachar:
            vw = d.textlength(valor, font=vf)
            d.line([vx - 8, y + 4, vx + vw + 8, y - 4], fill=rojo, width=12)

    fila(top + 175, "DICHO", str(ficha.get("dicho", "")), (150, 150, 150, 255), tachar=True)
    fila(top + 305, "REAL", str(ficha.get("real", "")), accent)
    if tiene_fuente:
        d.text((W / 2, top + chh - 50), f"Fuente: {ficha['fuente']}", font=font("bold", 30),
               fill=(255, 255, 255, 255), anchor="mm")
    img.save(path)


def censurar_ficha(ficha: dict, rx) -> dict:
    f = dict(ficha)
    for k in ("dicho", "real", "fuente", "title"):
        if k in f:
            f[k] = censor_text(f[k], rx)
    if f.get("text"):
        f["text"] = [censor_text(t, rx) for t in f["text"]]
    return f
