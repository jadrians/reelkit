#!/usr/bin/env python3
"""reelkit/micronoticias.py — prepara notas de WordPress («micronoticias») de reels ya subidos a YouTube.

Uso: micronoticias.py <proyecto> [--only 1 2]
Escribe <proyecto>/micronoticias/<id>.json (título, extracto, contenido en bloques de Gutenberg,
fecha de publicación en YouTube) y <id>.jpg (imagen destacada horizontal 1200x675 con el headline).
Se publican con publicar_micronoticias.sh en el servidor de WordPress.
"""
import argparse, html, json, re, shutil, subprocess, tempfile, urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import yaml
from PIL import Image, ImageDraw, ImageFont
import ffbin  # noqa: F401  (usa ffmpeg-full si el ffmpeg del PATH no trae libass)

FF = "ffmpeg"
FONT = str(Path(__file__).resolve().parent / "fonts/Inter-Black.ttf")


def fecha_youtube(vid, tz):
    """Fecha y hora de publicación del video (local y GMT) leídas de su página, o (None, None) si aún no es público."""
    req = urllib.request.Request(f"https://www.youtube.com/watch?v={vid}", headers={"User-Agent": "Mozilla/5.0"})
    for _ in range(3):
        try:
            h = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
        except Exception:
            continue
        m = re.search(r'"publishDate":"([^"]+)"', h)
        if m:
            d = datetime.fromisoformat(m.group(1))
            loc = d.astimezone(ZoneInfo(tz)).replace(tzinfo=None)
            gmt = d.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
            return str(loc), str(gmt)
    return None, None


FUNCION = ("El|La|Los|Las|Que|De|Y|En|Entonces|Por|Para|Pero|Es|Son|Se|No|Un|Una|Con|A|O|Al|Esto|Esta|Este|Ahí|Hay|Cada|"
           "Como|Su|Porque|Cuando|Si|Todo|Todos")
NEXO = set("de en o y e que a un una la el los las por para con del al se su ya lo como pero porque si sin desde hasta entre".split())


def limpiar(t):
    """Corrige artefactos típicos de whisper al unir segmentos, sin cambiar lo que se dijo."""
    # «porque Porque», «es una Es una» → una sola vez
    t = re.sub(r"\b(\w+(?: \w+){0,4}),? (?=[A-ZÁÉÍÓÚÑ])((?i:\1))\b",
               lambda m: m.group(0) if m.group(1)[0].isupper() else m.group(1), t)
    # palabra repetida sin coma: «para para» (se respetan las repeticiones enfáticas)
    t = re.sub(r"\b([a-záéíóúñ]+) \1\b", lambda m: m.group(0) if m.group(1) in ("muy", "no", "nunca", "nos") else m.group(1), t)
    # mayúscula a media frase: tras un nexo es minúscula; si no, faltaba el punto. «La Jornada» o «El Mayo» no se tocan
    t = re.sub(rf"\b([a-záéíóúñ]+) ({FUNCION})(?= [a-záéíóúñ])",
               lambda m: f"{m[1]} {m[2].lower()}" if m[1] in NEXO else f"{m[1]}. {m[2]}", t)
    t = re.sub(r"(?<=\w) -(?=\w)", "-", t)                       # «Puebla -Veracruz»
    t = re.sub(r"\b(\d{1,3})\.(\d{3})\b(?![.\d])", r"\1,\2", t)  # miles: «13.664 millones»
    t = re.sub(r"(?<=\w\.) ([a-záéíóúñ])", lambda m: " " + m.group(1).upper(), t)  # mayúscula después de punto
    return re.sub(r"^([¿¡«\"]*)([a-záéíóúñ])", lambda m: m[1] + m[2].upper(), t)


def texto_reel(cues, a, b, fixes):
    todas = [w for c in cues for w in c.get("words", [])]
    idx = [i for i, w in enumerate(todas) if a - 0.05 <= w["start"] < b]
    if not idx:
        return []
    i0, i1 = idx[0], idx[-1]
    fin = lambda w: w["word"].rstrip().endswith((".", "?", "!"))
    # Inicio: retroceder al comienzo de la frase si está cerca; si no, saltar a la siguiente frase.
    # Si la frase más cercana queda a más de 20 palabras (transcripción sin puntos), se deja el corte con «…».
    # Una pausa de más de 1 s también cuenta como inicio de frase (whisper a veces no pone el punto).
    ini = lambda n: n == 0 or fin(todas[n - 1]) or todas[n]["start"] - todas[n - 1].get("end", todas[n]["start"]) > 1.0
    pre = suf = ""
    k = i0
    while not ini(k) and i0 - k < 5:
        k -= 1
    if not ini(k):
        j = i0
        while j < i1 and not fin(todas[j]):
            j += 1
        if j - i0 <= 20:
            i0 = j + 1
        else:
            pre = "…"
    else:
        i0 = k
    # Final: completar la frase si faltan pocas palabras; si no, cortar en la última frase completa.
    k = i1
    while k < len(todas) - 1 and not fin(todas[k]) and k - i1 < 6:
        k += 1
    if fin(todas[k]):
        i1 = k
    else:
        j = i1
        while j > i0 and not fin(todas[j]):
            j -= 1
        if i1 - j <= 20:
            i1 = j
        else:
            suf = "…"
    t = pre + " ".join(w["word"] for w in todas[i0:i1 + 1]) + suf
    for k, v in (fixes or {}).items():
        t = re.sub(k, v, t)
    t = re.sub(r"\s+", " ", t).strip()
    t = t[0].upper() + t[1:] if t else t
    t = limpiar(t)
    frases = re.split(r"(?<=[.?!])\s+", t)
    pars, cur = [], []
    for f in frases:
        cur.append(f)
        if sum(len(x) for x in cur) > 380:
            pars.append(" ".join(cur)); cur = []
    if cur:
        pars.append(" ".join(cur))
    return pars


def imagen(src, t, titular, out):
    tmp = Path(tempfile.mkdtemp(prefix="mn_")) / "cuadro.png"  # fuera del proyecto: ahí puede no haber permiso de borrar
    subprocess.run([FF, "-nostdin", "-loglevel", "error", "-y", "-ss", str(t), "-i", src, "-frames:v", "1",
                    "-vf", "scale=1200:675:force_original_aspect_ratio=increase:flags=lanczos,crop=1200:675,"
                    "eq=contrast=1.06:saturation=1.12,unsharp=5:5:0.6", str(tmp)], check=True)
    im = Image.open(tmp).convert("RGB")
    d = ImageDraw.Draw(im)
    lineas = titular.split("\n")
    size = 54
    f = ImageFont.truetype(FONT, size)
    while max(d.textlength(l, font=f) for l in lineas) > 1120 and size > 30:
        size -= 2; f = ImageFont.truetype(FONT, size)
    lh = int(size * 1.18)
    h = lh * len(lineas) + 40
    y0 = 675 - h
    d.rectangle([0, y0, 1200, 675], fill=(200, 16, 46))
    d.rectangle([0, y0 - 6, 1200, y0], fill=(255, 204, 0))
    for i, l in enumerate(lineas):
        w = d.textlength(l, font=f)
        d.text(((1200 - w) / 2, y0 + 20 + i * lh), l, font=f, fill="white")
    im.save(out, quality=90)
    shutil.rmtree(tmp.parent, ignore_errors=True)


def p(t):
    return f"<!-- wp:paragraph -->\n<p>{t}</p>\n<!-- /wp:paragraph -->"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("proyecto"); ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    pr = Path(a.proyecto).expanduser()
    job = yaml.safe_load(open(pr / "job.yaml"))
    ups = json.load(open(pr / "uploads.json"))
    cues = json.load(open(pr / job["transcript"]))
    if not any(c.get("words") for c in cues):  # transcript sin tiempos por palabra: usar palabras.json
        pal = pr / "transcripcion" / "palabras.json"
        if pal.exists():
            cues = [{"words": json.load(open(pal))}]
    out = pr / "micronoticias"; out.mkdir(exist_ok=True)
    yt = job["youtube"]
    for r in job["reels"]:
        rid = str(r["id"])
        if a.only and rid not in a.only:
            continue
        vid = ups[rid]
        url = f"https://youtu.be/{vid}"
        titulo = re.sub(r"\s*#Shorts\s*$", "", r["yt_title"]).strip()
        pars = texto_reel(cues, r["start"], r["end"], {**(job.get("fixes") or {}), **(job.get("fixes_texto") or {})})
        if not pars:
            raise SystemExit(f"[{rid}] sin transcripción: revisa {job['transcript']} y transcripcion/palabras.json")
        e = html.escape
        bloques = [
            p(e(r["yt_summary"])),
            f'<!-- wp:embed {{"url":"{url}","type":"video","providerNameSlug":"youtube","responsive":true}} -->\n'
            f'<figure class="wp-block-embed is-type-video is-provider-youtube wp-block-embed-youtube"><div class="wp-block-embed__wrapper">\n{url}\n</div></figure>\n<!-- /wp:embed -->',
            p(f'▶ <a href="{url}">Ver en YouTube</a>'),
            '<!-- wp:heading -->\n<h2 class="wp-block-heading">Transcripción</h2>\n<!-- /wp:heading -->',
            *[p(e(x)) for x in pars],
            p(f"<em>{e(yt['credit'])}</em>"),
        ]
        fecha, fecha_gmt = fecha_youtube(vid, (yt.get("schedule") or {}).get("tz", "America/Mexico_City"))
        if not fecha:
            print(f"[{rid}] aviso: no encontré la fecha de publicación de {url} (¿sigue privado?)")
        json.dump({"titulo": titulo, "extracto": r["yt_summary"], "contenido": "\n\n".join(bloques), "youtube": url,
                   "fecha": fecha, "fecha_gmt": fecha_gmt},
                  open(out / f"{rid}.json", "w"), ensure_ascii=False, indent=1)
        imagen(str(pr / job["source"]), r["thumb"]["face_t"], r["headline"], out / f"{rid}.jpg")
        print(f"[{rid}] {titulo} · {sum(len(x) for x in pars)} car. · {fecha} · {url}")


if __name__ == "__main__":
    main()
