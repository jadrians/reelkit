#!/usr/bin/env python3
"""reelkit/voz.py — voz de la respuesta (perfil verificación).

    python3 voz.py job.yaml [--only 1 2] [--motor chatterbox|prueba]
        Sintetiza el guion de cada reel con el clon de voz → voz/<id>/respuesta.wav + tiempos.json
    python3 voz.py referencia <audio> --nombre <n> [--desde 0] [--dur 20]
        Prepara la muestra de voz para el clon → voces/<n>.wav

Motores: chatterbox (local, corre en .venv-voz con voz_chatterbox.py) y prueba (tonos, para
pruebas o si no hay voz instalada). Cada frase se genera por separado y se une con sus pausas,
así los tiempos por frase son exactos.

Contrato de tiempos (rutas relativas a la carpeta del job):
    {"motor": "chatterbox", "audio": "voz/1/respuesta.wav",
     "frases": [{"bloque": 1, "idx": 1, "start": 0.0, "end": 3.21, "texto": "…"}],
     "bloques": [{"bloque": 1, "start": 0.0, "end": 4.9}]}
"""
import argparse, json, os, re, subprocess, sys, tempfile, wave
import ffbin  # noqa: F401  (ffmpeg con libass en el PATH si hace falta)

HERE = os.path.dirname(os.path.abspath(__file__))
VENV_VOZ = os.path.join(HERE, ".venv-voz")
SR = 48000
GAP_FRASE = 0.15     # respiro natural entre frases (además de [pausa n])
COLA_BLOQUE = 0.3    # silencio al final de cada bloque
GAP_BLOQUE = 0.5     # silencio entre bloques
MOTORES = ("chatterbox", "prueba")


class ErrorVoz(Exception):
    pass


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise ErrorVoz(f"falló {cmd[0]}: {r.stderr.strip()[-600:]}")
    return r


def duracion(path: str) -> float:
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path])
    return float(r.stdout.strip())


def a_pcm(src: str, dst: str) -> None:
    """Cualquier audio → WAV mono 48 kHz s16."""
    run(["ffmpeg", "-y", "-nostdin", "-loglevel", "error", "-i", src, "-ac", "1", "-ar", str(SR),
         "-sample_fmt", "s16", dst])


# ------------------------------------------------------------------ motores
def motor_prueba(texto: str, intencion: str, out_wav: str) -> None:
    dur = max(0.35, 0.35 * len(texto.split()))
    run(["ffmpeg", "-y", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
         f"sine=frequency=220:sample_rate={SR}:duration={dur:.3f}", "-af", "volume=0.3",
         "-ac", "1", "-sample_fmt", "s16", out_wav])


def python_voz() -> str:
    return os.path.join(VENV_VOZ, "bin", "python")


def motor_chatterbox(lote: list[dict], referencia: str | None, modelo: str = "es-mx") -> None:
    """lote: [{"texto", "exaggeration", "cfg_weight", "out"}]; una sola carga del modelo."""
    py = python_voz()
    if not os.path.exists(py):
        raise ErrorVoz("Chatterbox no está instalado: corre `bash ~/reelkit/install.sh` o usa --motor prueba")
    if not referencia or not os.path.exists(referencia):
        raise ErrorVoz(f"no encuentro la muestra de voz {referencia!r}: prepárala con "
                       "`voz.py referencia <audio> --nombre <n>` y ponla en voz.referencia del job")
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(lote, f, ensure_ascii=False)
    cola = []
    try:  # muestra el progreso ("voz: …") y guarda el final del log por si falla
        p = subprocess.Popen([py, "-W", "ignore", os.path.join(HERE, "voz_chatterbox.py"), f.name, referencia, modelo],
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        for line in p.stderr:
            cola = (cola + [line.rstrip()])[-15:]
            if line.startswith("voz:"):
                print(line.rstrip(), flush=True)
        p.wait()
    finally:
        os.unlink(f.name)
    if p.returncode:
        raise ErrorVoz("Chatterbox falló: " + "\n".join(cola)[-800:])


# ------------------------------------------------------------------ síntesis
def unir(piezas: list, destino: str) -> None:
    """piezas: rutas WAV (mono 48k s16) o floats (segundos de silencio)."""
    with wave.open(destino, "wb") as out:
        out.setnchannels(1); out.setsampwidth(2); out.setframerate(SR)
        for p in piezas:
            if isinstance(p, (int, float)):
                out.writeframes(b"\x00\x00" * int(round(p * SR)))
            else:
                with wave.open(p, "rb") as w:
                    out.writeframes(w.readframes(w.getnframes()))


def frames(path: str) -> int:
    with wave.open(path, "rb") as w:
        return w.getnframes()


def sintetizar(frases: list, motor: str, referencia: str | None, destino_dir: str,
               modelo: str = "es-mx") -> dict:
    if motor not in MOTORES:
        raise ErrorVoz(f"motor de voz desconocido: {motor!r} (opciones: {', '.join(MOTORES)})")
    if not frases:
        raise ErrorVoz("el guion no tiene frases para este reel")
    os.makedirs(destino_dir, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="voz_")
    crudos = [os.path.join(tmp, f"f{i:03d}_crudo.wav") for i in range(len(frases))]
    if motor == "prueba":
        for fr, out in zip(frases, crudos):
            motor_prueba(fr.texto, fr.intencion, out)
    else:
        from guion import parametros
        lote = []
        for fr, out in zip(frases, crudos):
            ex, cfg = parametros(fr.intencion)
            lote.append({"texto": fr.texto, "exaggeration": ex, "cfg_weight": cfg, "out": out})
        motor_chatterbox(lote, referencia, modelo)
    pcm = []
    for i, c in enumerate(crudos):
        p = os.path.join(tmp, f"f{i:03d}.wav"); a_pcm(c, p); pcm.append(p)

    piezas, t = [], 0.0
    tf, tb = [], []
    for i, (fr, p) in enumerate(zip(frases, pcm)):
        nuevo_bloque = i == 0 or fr.bloque != frases[i - 1].bloque
        if nuevo_bloque:
            if i:
                piezas.append(COLA_BLOQUE + GAP_BLOQUE); t += COLA_BLOQUE + GAP_BLOQUE
            tb.append({"bloque": fr.bloque, "start": round(t, 3)})
        elif i:
            gap = GAP_FRASE + frases[i - 1].pausa_despues
            piezas.append(gap); t += gap
        d = frames(p) / SR
        piezas.append(p)
        tf.append({"bloque": fr.bloque, "idx": fr.idx, "start": round(t, 3), "end": round(t + d, 3),
                   "texto": fr.texto})
        t += d
        tb[-1]["end"] = round(t + COLA_BLOQUE, 3)
    piezas.append(COLA_BLOQUE)
    audio = os.path.join(destino_dir, "respuesta.wav")
    unir(piezas, audio)
    tiempos = {"motor": motor, "audio": audio, "frases": tf, "bloques": tb}
    with open(os.path.join(destino_dir, "tiempos.json"), "w", encoding="utf-8") as f:
        json.dump(tiempos, f, ensure_ascii=False, indent=1)
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    return tiempos


# ------------------------------------------------------------------ toma real
UMBRAL = 0.6


_U = "cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis " \
     "diecisiete dieciocho diecinueve veinte veintiuno veintidos veintitres veinticuatro veinticinco " \
     "veintiseis veintisiete veintiocho veintinueve".split()
_D = {3: "treinta", 4: "cuarenta", 5: "cincuenta", 6: "sesenta", 7: "setenta", 8: "ochenta", 9: "noventa"}
_C = {1: "ciento", 2: "doscientos", 3: "trescientos", 4: "cuatrocientos", 5: "quinientos", 6: "seiscientos",
      7: "setecientos", 8: "ochocientos", 9: "novecientos"}


def _entero(n: int) -> str:
    if n < 30:
        return _U[n]
    if n < 100:
        return _D[n // 10] + ("" if n % 10 == 0 else " y " + _U[n % 10])
    if n == 100:
        return "cien"
    if n < 1000:
        return _C[n // 100] + ("" if n % 100 == 0 else " " + _entero(n % 100))
    if n < 1_000_000:
        miles = "mil" if n // 1000 == 1 else _entero(n // 1000) + " mil"
        return miles + ("" if n % 1000 == 0 else " " + _entero(n % 1000))
    return str(n)


def numero_a_palabras(s: str) -> str:
    """'40' → 'cuarenta', '2.6' → 'dos punto seis' (sin acentos, como norm)."""
    s = s.replace(",", "") if s.count(",") and "." in s else s.replace(",", ".")
    ent, _, dec = s.partition(".")
    out = _entero(int(ent)) if ent else "cero"
    if dec:
        out += " punto " + (" ".join(_U[int(c)] for c in dec) if dec.startswith("0") or len(dec) > 2
                            else _entero(int(dec)))
    return out


def _tokens(s: str) -> list[str]:
    from guion import norm
    import re
    t = norm(s).replace("%", " por ciento ")
    t = re.sub(r"\d+(?:[.,]\d+)?", lambda m: " " + numero_a_palabras(m.group(0)) + " ", t)
    return [w for w in re.sub(r"[^\w\s]", " ", t).split() if w]


def emparejar(palabras: list[dict], frases: list, gap_bloque: float = GAP_BLOQUE) -> tuple[dict, list[str]]:
    """Ubica cada frase del guion en las palabras de la toma (faster-whisper: word/start/end).

    Va en orden; si una frase se leyó dos veces (tropiezo), se queda con la última lectura.
    Frases que no aparecen → aviso y tiempos interpolados entre sus vecinas.
    """
    from difflib import SequenceMatcher
    ws, idx = [], []
    for i, p in enumerate(palabras):
        for tk in _tokens(p["word"]):
            ws.append(tk); idx.append(i)
    toks = [_tokens(f.texto) for f in frases]

    def ventanas(k, desde, hasta):
        n = len(toks[k])
        for s in range(desde, max(desde, hasta - n + 1)):
            yield s, SequenceMatcher(None, toks[k], ws[s:s + n]).ratio()

    cursor, ubic, avisos = 0, [], []
    for k, f in enumerate(frases):
        limite = len(ws)
        if k + 1 < len(frases):
            # la frase siguiente empieza donde mejor coincide (la primera con la razón máxima)
            sig = None
            for s, r in ventanas(k + 1, cursor + 1, len(ws)):
                if r >= UMBRAL and (sig is None or r > sig[1]):
                    sig = (s, r)
            if sig is not None:
                limite = sig[0]
        mejor = None
        for s, r in ventanas(k, cursor, limite):
            if r >= UMBRAL and (mejor is None or r >= mejor[1]):  # empate → la lectura más tardía
                mejor = (s, r)
        if mejor is None:
            avisos.append(f"frase B{f.bloque}.{f.idx} no encontrada en la toma")
            ubic.append(None)
            continue
        s, n = mejor[0], len(toks[k])
        e = min(s + n, len(ws)) - 1
        ubic.append((palabras[idx[s]]["start"], palabras[idx[e]]["end"]))
        cursor = s + n
    # interpolar las que faltan
    for k, u in enumerate(ubic):
        if u is None:
            ini = next((ubic[j][1] for j in range(k - 1, -1, -1) if ubic[j]), 0.0)
            fin = next((ubic[j][0] for j in range(k + 1, len(ubic)) if ubic[j]), None)
            if fin is None:
                fin = ini + 0.35 * max(1, len(toks[k]))
            ubic[k] = (ini, fin)
    tf, tb = [], []
    for f, (a, b) in zip(frases, ubic):
        tf.append({"bloque": f.bloque, "idx": f.idx, "start": round(a, 3), "end": round(b, 3), "texto": f.texto})
        if not tb or tb[-1]["bloque"] != f.bloque:
            tb.append({"bloque": f.bloque, "start": round(a, 3)})
        tb[-1]["end"] = round(b + COLA_BLOQUE, 3)
    return {"motor": "toma", "audio": None, "frases": tf, "bloques": tb}, avisos


def alinear_toma(wav: str, frases: list, destino_dir: str, modelo: str = "small") -> dict:
    """Transcribe la toma, la empareja con el guion y escribe toma.wav + toma_tiempos.json."""
    from faster_whisper import WhisperModel
    os.makedirs(destino_dir, exist_ok=True)
    audio = os.path.join(destino_dir, "toma.wav")
    a_pcm(wav, audio)
    segs, _ = WhisperModel(modelo, device="cpu", compute_type="int8").transcribe(
        audio, language="es", word_timestamps=True, vad_filter=False,
        initial_prompt=" ".join(f.texto for f in frases)[:800])
    palabras = [{"word": w.word, "start": w.start, "end": w.end} for s in segs for w in (s.words or [])]
    t, avisos = emparejar(palabras, frases)
    t["audio"] = audio
    t["avisos"] = avisos
    for a in avisos:
        print(f"voz: ⚠ {a}")
    with open(os.path.join(destino_dir, "toma_tiempos.json"), "w", encoding="utf-8") as f:
        json.dump(t, f, ensure_ascii=False, indent=1)
    return t


def compactar(audio: str, tiempos: dict, frases: list, destino: str) -> dict:
    """Une solo el tramo de cada frase de la toma (sin tropiezos ni relecturas) con los mismos
    silencios que `sintetizar`; devuelve los tiempos sobre la línea compactada."""
    pausa = {(f.bloque, f.idx): f.pausa_despues for f in frases}
    with wave.open(audio, "rb") as w:
        sr, nch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        datos = w.readframes(w.getnframes())
    paso = nch * sw
    trozos, t, tf, tb, prev = [], 0.0, [], [], None

    def silencio(d):
        return b"\x00" * (int(round(d * sr)) * paso)

    for fr in tiempos["frases"]:
        if prev is None or fr["bloque"] != prev["bloque"]:
            if prev is not None:
                trozos.append(silencio(COLA_BLOQUE + GAP_BLOQUE)); t += COLA_BLOQUE + GAP_BLOQUE
            tb.append({"bloque": fr["bloque"], "start": round(t, 3)})
        else:
            gap = GAP_FRASE + pausa.get((prev["bloque"], prev["idx"]), 0.0)
            trozos.append(silencio(gap)); t += gap
        a, b = int(round(fr["start"] * sr)), int(round(fr["end"] * sr))
        trozo = datos[a * paso:b * paso]
        d = len(trozo) / paso / sr
        trozos.append(trozo)
        tf.append(dict(fr, start=round(t, 3), end=round(t + d, 3)))
        t += d
        tb[-1]["end"] = round(t + COLA_BLOQUE, 3)
        prev = fr
    trozos.append(silencio(COLA_BLOQUE))
    with wave.open(destino, "wb") as out:
        out.setnchannels(nch); out.setsampwidth(sw); out.setframerate(sr)
        out.writeframes(b"".join(trozos))
    return dict(tiempos, audio=destino, frases=tf, bloques=tb)


def censuradas_en_guion(job: dict, frases: list) -> list[str]:
    """Frases del guion con palabras de la lista de censura (la voz las diría completas)."""
    ws = (job.get("censor") or {}).get("words") or []
    if not ws:
        return []
    rx = re.compile(r"\b(?:" + "|".join(ws) + r")\b", re.I)
    return [f"B{f.bloque}.{f.idx}: {m.group(0)}" for f in frases for m in rx.finditer(f.texto)]


def cargar_tiempos(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------------ CLI
def preparar_referencia(audio: str, nombre: str, desde: float = 0.0, dur: float = 20.0) -> str:
    """Recorta (≤30 s), mono 24 kHz, normaliza → voces/<nombre>.wav."""
    dur = min(30.0, dur)
    os.makedirs(os.path.join(HERE, "voces"), exist_ok=True)
    out = os.path.join(HERE, "voces", f"{nombre}.wav")
    run(["ffmpeg", "-y", "-nostdin", "-loglevel", "error", "-ss", str(desde), "-t", str(dur), "-i", audio,
         "-af", "silenceremove=start_periods=1:start_threshold=-45dB,loudnorm=I=-18:TP=-2",
         "-ac", "1", "-ar", "24000", out])
    return out


def ruta_referencia(ref: str | None, base: str) -> str | None:
    if not ref:
        return None
    for c in (ref, os.path.join(base, ref), os.path.join(HERE, ref)):
        if os.path.exists(c):
            return os.path.abspath(c)
    return ref


def cmd_job(a) -> None:
    import yaml
    from guion import leer_guion, frases_de
    from plantilla import cargar_job
    job = cargar_job(a.job)
    base = os.path.dirname(os.path.abspath(a.job))
    cfg = job.get("voz") or {}
    motor = a.motor or cfg.get("motor", "chatterbox")
    ref = ruta_referencia(cfg.get("referencia"), base)
    todas = leer_guion(os.path.join(base, job.get("guion", "guion.md")))
    for reel in job["reels"]:
        rid = str(reel["id"])
        if a.only and rid not in a.only:
            continue
        frs = frases_de(todas, rid)
        for c in censuradas_en_guion(job, frs):
            print(f"[reel {rid}] ⚠ el guion dice una palabra censurada ({c}): la voz la pronunciará")
        print(f"[reel {rid}] {len(frs)} frase(s) con {motor}…", flush=True)
        t = sintetizar(frs, motor, ref, os.path.join(base, "voz", rid), modelo=cfg.get("modelo", "es-mx"))
        t["audio"] = os.path.relpath(t["audio"], base)
        with open(os.path.join(base, "voz", rid, "tiempos.json"), "w", encoding="utf-8") as f:
            json.dump(t, f, ensure_ascii=False, indent=1)
        print(f"[reel {rid}] -> voz/{rid}/respuesta.wav ({t['bloques'][-1]['end']:.1f} s)")


def main(argv=None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    try:
        if argv and argv[0] == "referencia":
            ap = argparse.ArgumentParser(prog="voz.py referencia")
            ap.add_argument("audio"); ap.add_argument("--nombre", required=True)
            ap.add_argument("--desde", type=float, default=0.0); ap.add_argument("--dur", type=float, default=20.0)
            a = ap.parse_args(argv[1:])
            print(preparar_referencia(a.audio, a.nombre, a.desde, a.dur))
            return
        ap = argparse.ArgumentParser(prog="voz.py")
        ap.add_argument("job"); ap.add_argument("--only", nargs="*"); ap.add_argument("--motor", choices=MOTORES)
        cmd_job(ap.parse_args(argv))
    except ErrorVoz as e:
        sys.exit(f"voz: {e}")


if __name__ == "__main__":
    main()
