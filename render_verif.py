#!/usr/bin/env python3
"""reelkit/render_verif.py — render del perfil «verificación» (lo llama render.py).

Reel = [gancho] + por bloque (citas con la marca del dato impreciso → respuesta con voz y
fichas) + cierre (veredicto y pregunta). Cada segmento se renderiza aparte (las citas con
render.render_reel) y se unen re-codificando, para tolerar citas de otra fuente.

Voz:
  None     → vista previa con el clon (voz/<id>/tiempos.json) o, si no hay, hueco en silencio;
             sale en <output_dir>/_previa/ y nunca se sube.
  "clon"   → el clon como versión definitiva → <output_dir>/<file>.mp4 + sidecar .json
  toma.wav → tu grabación: se alinea con el guion y se re-calculan tiempos → <output_dir>/<file>.mp4
"""
import copy, json, os, shutil, subprocess, tempfile, textwrap

import render
from render import (W, H, run, load_cues, snap_range, censor_re, censor_text, censor_chart,
                    chart_pngs, title_png, build_ass, FONTS)
from verificacion import bloques_de, fuente_de_cita, linea_de_tiempo
from graficos_verif import marca_png, ficha_refutacion_png, censurar_ficha


def dur_de(path: str) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


# ------------------------------------------------------------------ voz
def resolver_voz(job, reel, base_dir, voz):
    """→ (modo, tiempos|None): modo ∈ clon | toma | silencio."""
    from voz import cargar_tiempos, alinear_toma, compactar
    from guion import leer_guion, frases_de
    rid = str(reel["id"])
    vdir = os.path.join(base_dir, "voz", rid)
    clon = os.path.join(vdir, "tiempos.json")
    if voz is None or voz == "clon":
        if os.path.exists(clon):
            return "clon", cargar_tiempos(clon)
        if voz == "clon":
            raise SystemExit(f"[reel {rid}] no hay voz clonada: corre primero `voz.py job.yaml --only {rid}`")
        print(f"[reel {rid}] ⚠ sin voz clonada (voz/{rid}/tiempos.json): la respuesta va en silencio")
        return "silencio", None
    frases = frases_de(leer_guion(os.path.join(base_dir, job.get("guion", "guion.md"))), rid)
    if not frases:
        raise SystemExit(f"[reel {rid}] el guion no tiene frases para este reel")
    t = alinear_toma(os.path.abspath(voz), frases, vdir)
    # solo los tramos de cada frase: los tropiezos y relecturas no llegan al corte
    return "toma", compactar(t["audio"], t, frases, os.path.join(vdir, "toma_limpia.wav"))


def avisar_censura(job, reel, base_dir, modo, rx):
    """La censura en pantalla no silencia la voz: avisa cuando una palabra censurada se oirá."""
    if not rx:
        return
    rid = str(reel["id"])
    if modo in ("clon", "toma"):
        from voz import censuradas_en_guion
        from guion import leer_guion, frases_de
        g = os.path.join(base_dir, job.get("guion", "guion.md"))
        if os.path.exists(g):
            for c in censuradas_en_guion(job, frases_de(leer_guion(g), rid)):
                print(f"[reel {rid}] ⚠ el guion dice una palabra censurada ({c}): se oirá en la voz")
    for b in bloques_de(reel):
        for c in b["citas"]:
            if not c.get("source"):
                continue
            src, tr = fuente_de_cita(job, c)
            if not tr or not os.path.exists(os.path.join(base_dir, tr)):
                continue
            s, e = float(c["start"]), float(c["end"])
            texto = " ".join(q["text"] for q in load_cues(os.path.join(base_dir, tr))
                             if q["end"] > s and q["start"] < e)
            if rx.search(texto):
                print(f"[reel {rid}] ⚠ la cita de {src} ({s:.0f}–{e:.0f} s) tiene palabras censuradas: "
                      "se tachan en pantalla pero se oyen (otra fuente, sin palabras.json)")


def audio_de(tiempos, base_dir):
    a = tiempos["audio"]
    return a if os.path.isabs(a) else os.path.join(base_dir, a)


# ------------------------------------------------------------------ segmentos
def fondo_png(src: str, t: float, path: str, style: dict) -> None:
    """Cuadro de la fuente en t, cubriendo 1080x1920, desenfocado y oscurecido (o placa)."""
    if style.get("respuesta_fondo") == "placa":
        run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=0x101010:s={W}x{H}",
             "-frames:v", "1", path])
        return
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{max(0, t):.3f}", "-i", src, "-frames:v", "1",
         "-vf", f"scale=-2:{H},crop={W}:{H},gblur=sigma=18,eq=brightness=-0.25", path])


def render_placa(out: str, fondo: str, dur: float, overlays: list, ass: str | None,
                 audio: tuple | None, style: dict) -> str:
    """Video de fondo fijo + capas PNG (png, t0, d) + subtítulos opcionales + audio (wav, desde) o silencio."""
    fps = style["fps"]
    inputs = ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", fondo]
    parts, last = [f"[0:v]scale={W}:{H},setsar=1,format=yuva420p[g0]"], "g0"
    for k, (png, t0, d) in enumerate(overlays):
        t1 = min(dur, t0 + d)
        if t1 <= t0:
            continue
        inputs += ["-loop", "1", "-framerate", str(fps), "-t", f"{t1 - t0:.3f}", "-i", png]
        idx = sum(1 for x in inputs if x == "-i") - 1
        fade = "fade=t=in:st=0:d=0.35:alpha=1"
        if t1 < dur - 0.1:
            fade += f",fade=t=out:st={max(0, t1 - t0 - 0.35):.3f}:d=0.35:alpha=1"
        parts.append(f"[{idx}:v]format=rgba,{fade},setpts=PTS+{t0:.3f}/TB[o{k}]")
        parts.append(f"[{last}][o{k}]overlay=0:0:eof_action=pass:enable='between(t,{t0:.3f},{t1:.3f})'[v{k}]")
        last = f"v{k}"
    if ass:
        assp = ass.replace("\\", "/").replace(":", "\\:")
        parts.append(f"[{last}]subtitles='{assp}':fontsdir='{FONTS}',format=yuv420p[vout]")
    else:
        parts.append(f"[{last}]format=yuv420p[vout]")
    if audio:
        wav, desde = audio
        inputs += ["-ss", f"{desde:.3f}", "-t", f"{dur:.3f}", "-i", wav]
        ai = sum(1 for x in inputs if x == "-i") - 1
        parts.append(f"[{ai}:a]aresample=48000,apad,atrim=0:{dur:.3f},"
                     f"loudnorm=I={style['loudness']}:TP=-1.5:LRA=11,aresample=48000[aout]")
    else:
        inputs += ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        ai = sum(1 for x in inputs if x == "-i") - 1
        parts.append(f"[{ai}:a]anull[aout]")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *inputs, "-filter_complex", ";".join(parts),
         "-map", "[vout]", "-map", "[aout]", "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", style["preset"],
         "-crf", str(style["crf"]), "-pix_fmt", "yuv420p", "-r", str(fps), "-c:a", "aac", "-b:a", "192k", out])
    return out


def unir(segmentos: list[str], out: str, style: dict) -> None:
    inputs, parts = [], []
    for i, p in enumerate(segmentos):
        inputs += ["-i", p]
        parts.append(f"[{i}:v]scale={W}:{H},setsar=1,fps={style['fps']},format=yuv420p[v{i}]")
        parts.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo[a{i}]")
    parts.append("".join(f"[v{i}][a{i}]" for i in range(len(segmentos)))
                 + f"concat=n={len(segmentos)}:v=1:a=1[vout][aout]")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *inputs, "-filter_complex", ";".join(parts),
         "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-preset", style["preset"],
         "-crf", str(style["crf"]), "-pix_fmt", "yuv420p", "-r", str(style["fps"]),
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])


def tramo_cita(job, cita, base_dir, snap):
    src, tr = fuente_de_cita(job, cita)
    s, e = float(cita["start"]), float(cita["end"])
    if snap and tr and os.path.exists(os.path.join(base_dir, tr)):
        s, e = snap_range(load_cues(os.path.join(base_dir, tr)), s, e)
    return src, tr, s, e


def job_para(job, src, tr, propia):
    j = dict(job, source=src, transcript=tr)
    if propia and job.get("censor"):  # palabras.json del programa no sirve para otra fuente
        j["censor"] = {k: v for k, v in job["censor"].items() if k != "words_json"}
    return j


def tramo_marca(cita, s, e):
    """[(inicio relativo, duración)] del sello «✗ DATO FALSO»: toda la cita, o solo los marca_tramos
    (segundos del original) en que habla el personaje. None si la cita no lleva marca_at."""
    if cita.get("marca_at") is None:
        return None
    out = []
    for a, b in cita.get("marca_tramos") or [[s, e]]:
        a, b = max(a, s), min(b, e)
        if b > a:
            out.append((round(a - s, 3), round(b - a, 3)))
    return out or None


def render_cita(job, reel, cita, nombre, base_dir, style, tmp, limpia=False):
    """Una cita con subtítulos, palabras marcadas y el sello en marca_at. → (mp4, start, end, marca_png|None)."""
    src, tr, s, e = tramo_cita(job, cita, base_dir, cita.get("snap", reel.get("snap", job.get("snap", True))))
    sub = {"id": nombre, "file": nombre + ("_limpia" if limpia else ""), "start": s, "end": e, "snap": False,
           "title": reel["title"], "cta": None, "charts": [], "marcar": cita.get("palabras"),
           "shots": copy.deepcopy(cita.get("shots") or reel.get("shots") or "auto"),
           "speaker": cita.get("speaker", reel.get("speaker", job.get("speaker", "right")))}
    marca = None
    tm = tramo_marca(cita, s, e)
    if tm and not limpia:
        marca = os.path.join(tmp, f"marca_{nombre}.png")
        marca_png(marca, style, cita.get("marca_texto", "✗ DATO FALSO"))
        sub["overlays_extra"] = [(marca, *t) for t in tm]
    st = dict(style, solo_imagen=True) if limpia else style
    mp4 = render.render_reel(job_para(job, src, tr, bool(cita.get("source"))), sub, base_dir, st,
                             out_override=tmp)
    return mp4, s, e, marca


def fichas_respuesta(bloque, frases_bloque, b_ini, tmp, nombre, style, rx):
    """→ [(png, t0, d)] con t0 relativo al inicio de la respuesta."""
    capas = []
    for fi, f in enumerate(bloque["fichas"], 1):
        if "frase" in f:
            fr = next((x for x in frases_bloque if x["idx"] == int(f["frase"])), None)
            at = (fr["start"] - b_ini) if fr else 0.0
        else:
            at = float(f.get("at", 0.0))
        d = float(f.get("dur", 9))
        if "dicho" in f or "real" in f:
            png = os.path.join(tmp, f"ficha_{nombre}_{fi}.png")
            ficha_refutacion_png(png, censurar_ficha(f, rx), style)
            capas.append((png, at, d, fi))
        else:
            for png, delay in chart_pngs(os.path.join(tmp, f"ficha_{nombre}_{fi}"), censor_chart(f, rx), style):
                capas.append((png, at + delay, d - delay, fi))
    return capas


def ass_respuesta(path, frases_bloque, b_ini, dur, job, style, rx):
    cues = [{"start": f["start"] - b_ini, "end": f["end"] - b_ini, "text": f["texto"]} for f in frases_bloque]
    build_ass(path, cues, 0.0, dur, job.get("fixes", {}), style, rx)


# ------------------------------------------------------------------ para editar
def srt_time(t: float) -> str:
    t = max(0.0, t); ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def exportar_para_editar(job: dict, reel: dict, base_dir: str, res: dict, style: dict) -> str:
    """Piezas sueltas + tiempos.json (pistas V1 imagen, V2 gráficos, A1 personaje, A2 voz) para Velorn."""
    from PIL import Image
    name = reel.get("file") or f"Verif {reel['id']}"
    d = os.path.join(base_dir, "para_editar", name)
    if os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(d)
    ex, tmp, segs = res["_extra"], res["_tmp"], res["segmentos"]
    rx = censor_re(job)
    fixes = job.get("fixes", {})
    pistas = {"V1": [], "V2": [], "A1": [], "A2": []}
    subs = []

    def pon(pista, archivo, inicio, dur):
        pistas[pista].append({"archivo": archivo, "inicio": round(inicio, 3), "dur": round(dur, 3)})

    citas = iter(ex["citas"]); resps = iter(ex["respuestas"])
    for seg in segs:
        if seg.tipo == "gancho":
            shutil.copy(seg.archivo, os.path.join(d, "01_gancho.mp4"))
            pon("V1", "01_gancho.mp4", seg.inicio, seg.dur); pon("A1", "01_gancho.mp4", seg.inicio, seg.dur)
        elif seg.tipo == "cita":
            c = next(citas)
            base_n = "02_" + c["nombre"]
            shutil.copy(c["mp4"], os.path.join(d, base_n + ".mp4"))
            limpia, _, _, _ = render_cita(job, reel, c["cita_def"], c["nombre"], base_dir, style, tmp, limpia=True)
            shutil.copy(limpia, os.path.join(d, base_n + "_limpia.mp4"))
            pon("V1", base_n + "_limpia.mp4", seg.inicio, seg.dur); pon("A1", base_n + "_limpia.mp4", seg.inicio, seg.dur)
            if c["marca"]:
                mn = "03_" + c["nombre"].replace("cita_", "marca_") + ".png"
                shutil.copy(c["marca"], os.path.join(d, mn))
                for a, dd in c["marca_tramos"]:
                    pon("V2", mn, seg.inicio + a, dd)
            _, tr = fuente_de_cita(job, c["cita_def"])
            if tr and os.path.exists(os.path.join(base_dir, tr)):
                for q in load_cues(os.path.join(base_dir, tr)):
                    if q["end"] > c["start"] and q["start"] < c["end"]:
                        subs.append((seg.inicio + max(0, q["start"] - c["start"]),
                                     seg.inicio + min(c["end"], q["end"]) - c["start"],
                                     censor_text(render.apply_fixes(q["text"], fixes), rx)))
        elif seg.tipo == "respuesta":
            r = next(resps); bi = r["bloque"]
            fn = f"06_fondo_respuesta_b{bi}.mp4"
            render_placa(os.path.join(d, fn), r["fondo"], seg.dur, [], None, None, style)
            pon("V1", fn, seg.inicio, seg.dur)
            if r["audio"]:
                vn = f"05_voz_b{bi}.wav"
                run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{r['audio'][1]:.3f}", "-t", f"{seg.dur:.3f}",
                     "-i", r["audio"][0], "-ac", "1", "-ar", "48000", os.path.join(d, vn)])
                pon("A2", vn, seg.inicio, seg.dur)
            for f in r["frases"]:
                subs.append((seg.inicio + f["start"] - r["b_ini"], seg.inicio + f["end"] - r["b_ini"],
                             censor_text(render.apply_fixes(f["texto"], fixes), rx)))
            grupos = {}
            for f in ex["fichas"]:
                if f["bloque"] == bi:
                    grupos.setdefault(f["ficha"], []).append(f)
            for fi, capas in sorted(grupos.items()):
                img = Image.open(capas[0]["png"]).convert("RGBA")
                for extra_capa in capas[1:]:
                    img.alpha_composite(Image.open(extra_capa["png"]).convert("RGBA"))
                fn = f"04_ficha_b{bi}_{fi}.png"
                img.save(os.path.join(d, fn))
                at = max(0.0, capas[0]["at"])
                pon("V2", fn, seg.inicio + at, max(0.1, min(capas[0]["dur"], seg.dur - at)))
        elif seg.tipo == "cierre":
            shutil.copy(seg.archivo, os.path.join(d, "07_cierre.mp4"))
            pon("V1", "07_cierre.mp4", seg.inicio, seg.dur)
    title = os.path.join(d, "08_titulo.png")
    title_png(title, reel["title"], style)
    with open(os.path.join(d, "subtitulos.srt"), "w", encoding="utf-8") as f:
        for i, (a, b, txt) in enumerate(sorted(subs), 1):
            f.write(f"{i}\n{srt_time(a)} --> {srt_time(b)}\n{txt}\n\n")
    fin = segs[-1].inicio + segs[-1].dur if segs else 0.0
    with open(os.path.join(d, "tiempos.json"), "w", encoding="utf-8") as f:
        json.dump({"duracion": round(fin, 3), "fps": style["fps"], "ancho": W, "alto": H,
                   "titulo": "08_titulo.png", "pistas": pistas}, f, ensure_ascii=False, indent=1)
    shutil.copy(res["mp4"], os.path.join(d, "corte_referencia.mp4"))
    for n in ("analisis.md", "fuentes.md"):
        if os.path.exists(os.path.join(base_dir, n)):
            shutil.copy(os.path.join(base_dir, n), os.path.join(d, n))
    g = os.path.join(base_dir, job.get("guion", "guion.md"))
    if os.path.exists(g):
        shutil.copy(g, os.path.join(d, "guion.md"))
    if not os.path.exists(os.path.join(d, "fuentes.md")):
        with open(os.path.join(d, "fuentes.md"), "w", encoding="utf-8") as f:
            f.write(f"# Fuentes · {name}\n\n")
            for x in reel.get("fuentes", []):
                f.write(f"- {x.get('nombre', '')} ({x.get('fecha', 's/f')}): {x.get('url', '')}\n")
    print(f"[reel {reel['id']}] para editar -> {d}")
    return d


# ------------------------------------------------------------------ principal
def render_verificacion(job: dict, reel: dict, base_dir: str, style: dict, voz: str | None) -> dict:
    rid = str(reel["id"])
    name = reel.get("file") or f"Verif {rid}"
    out_dir = os.path.join(base_dir, job.get("output_dir", "salida"))
    destino = os.path.join(out_dir, "_previa") if voz is None else out_dir
    os.makedirs(destino, exist_ok=True)
    modo, tiempos = resolver_voz(job, reel, base_dir, voz)
    rx = censor_re(job)
    avisar_censura(job, reel, base_dir, modo, rx)
    reel = dict(reel, title=censor_text(reel["title"], rx))
    tmp = tempfile.mkdtemp(prefix=f"verif{rid}_")
    bloques = bloques_de(reel)
    piezas, extra = [], {"citas": [], "respuestas": [], "fichas": [], "marcas": []}

    # gancho
    dur_gancho = 0.0
    if reel.get("gancho"):
        g = reel["gancho"]
        c0 = bloques[0]["citas"][0]
        src, tr = fuente_de_cita(job, c0)
        sub = {"id": f"{rid}_gancho", "file": "gancho", "start": g["start"], "end": g["end"],
               "snap": g.get("snap", False), "title": reel["title"], "cta": None, "charts": [],
               "headline": censor_text(reel.get("headline"), rx),
               "marcar": c0.get("palabras"),
               "shots": copy.deepcopy(g.get("shots") or c0.get("shots") or reel.get("shots") or "auto")}
        mp4 = render.render_reel(job_para(job, src, tr, bool(c0.get("source"))), sub, base_dir, style,
                                 out_override=tmp)
        piezas.append(mp4); dur_gancho = dur_de(mp4)

    dur_citas, dur_resp, ultimo_fondo = [], [], None
    for bi, b in enumerate(bloques, 1):
        dcs = []
        for ci, c in enumerate(b["citas"], 1):
            nombre = f"cita_b{bi}" + (f"_{ci}" if len(b["citas"]) > 1 else "")
            mp4, s, e, marca = render_cita(job, reel, c, nombre, base_dir, style, tmp)
            piezas.append(mp4); dcs.append(dur_de(mp4))
            extra["citas"].append({"bloque": bi, "cita": ci, "nombre": nombre, "mp4": mp4, "start": s, "end": e,
                                   "marca": marca, "marca_at": (c["marca_at"] - s) if marca else None,
                                   "marca_tramos": tramo_marca(c, s, e) if marca else None, "cita_def": c})
            src, _, _, _ = tramo_cita(job, c, base_dir, False)
            ultimo_fondo = (os.path.join(base_dir, src), e - 0.05)
        dur_citas.append(dcs)
        # respuesta
        fondo = os.path.join(tmp, f"fondo_b{bi}.png")
        fondo_png(ultimo_fondo[0], ultimo_fondo[1], fondo, style)
        if tiempos:
            tb = next((x for x in tiempos["bloques"] if int(x["bloque"]) == bi), None)
            if tb is None:
                raise SystemExit(f"[reel {rid}] la voz no tiene el bloque {bi}: revisa guion.md")
            frs = [f for f in tiempos["frases"] if int(f["bloque"]) == bi]
            b_ini, dur = tb["start"], tb["end"] - tb["start"]
            audio = (audio_de(tiempos, base_dir), b_ini)
        else:
            frs, b_ini, dur, audio = [], 0.0, float(b["respuesta"].get("dur", 10)), None
        title = os.path.join(tmp, f"title_b{bi}.png")
        title_png(title, reel["title"], style)
        capas = fichas_respuesta(b, frs, b_ini, tmp, f"b{bi}", style, rx)
        ass = None
        if frs:
            ass = os.path.join(tmp, f"resp_b{bi}.ass")
            ass_respuesta(ass, frs, b_ini, dur, job, style, rx)
        out = os.path.join(tmp, f"respuesta_b{bi}.mp4")
        render_placa(out, fondo, dur, [(title, 0.0, dur)] + [(p, t0, d) for p, t0, d, _ in capas], ass, audio, style)
        piezas.append(out); dur_resp.append(dur_de(out))
        extra["respuestas"].append({"bloque": bi, "mp4": out, "fondo": fondo, "audio": audio, "dur": dur,
                                    "frases": frs, "b_ini": b_ini, "title": title})
        extra["fichas"] += [{"bloque": bi, "ficha": fi, "png": p, "at": t0, "dur": d} for p, t0, d, fi in capas]

    # cierre
    cierre = reel.get("cierre") or {}
    dur_cierre = 0.0
    if cierre.get("veredicto") or cierre.get("cta"):
        dur_cierre = float(style.get("cierre_dur", 5.0))
        capas = [(os.path.join(tmp, "title_cierre.png"), 0.0, dur_cierre)]
        title_png(capas[0][0], reel["title"], style)
        if cierre.get("veredicto"):
            ch = censor_chart({"title": "VEREDICTO", "text": textwrap.wrap(cierre["veredicto"], 30)}, rx)
            capas += [(p, d, dur_cierre - d) for p, d in chart_pngs(os.path.join(tmp, "veredicto"), ch, style)]
        if cierre.get("cta"):
            ch = censor_chart({"title": style.get("cta_title", "¿TÚ QUÉ OPINAS?"),
                               "text": textwrap.wrap(cierre["cta"], 30) + [style.get("cta_footer", "Déjalo en los comentarios")]}, rx)
            st = dict(style, chart_top=int(style.get("cta_top", 1080)))
            capas += [(p, 0.6 + d, dur_cierre - 0.6 - d) for p, d in chart_pngs(os.path.join(tmp, "cta"), ch, st)]
        out = os.path.join(tmp, "cierre.mp4")
        render_placa(out, os.path.join(tmp, f"fondo_b{len(bloques)}.png"), dur_cierre, capas,
                     None, None, style)
        piezas.append(out); dur_cierre = dur_de(out)
        extra["cierre"] = [out]

    final = os.path.join(destino, f"{name}.mp4")
    unir(piezas, final, style)
    segs = linea_de_tiempo(reel, dur_gancho, dur_citas, dur_resp, dur_cierre)
    for seg, p in zip(segs, piezas):
        seg.archivo = p
    res = {"mp4": final, "voz": modo, "segmentos": segs, "tiempos_voz": tiempos, "_tmp": tmp, "_extra": extra}
    if voz is not None:
        with open(os.path.join(out_dir, f"{name}.json"), "w", encoding="utf-8") as f:
            json.dump({"voz": modo, "segmentos": [{**s.dict(), "archivo": os.path.basename(s.archivo or "")}
                                                  for s in segs]}, f, ensure_ascii=False, indent=1)
        res["para_editar"] = exportar_para_editar(job, reel, base_dir, res, style)
    shutil.rmtree(tmp, ignore_errors=True)
    res.pop("_tmp"); res.pop("_extra")
    print(f"[reel {rid}] {modo} -> {final}")
    return res
