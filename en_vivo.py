#!/usr/bin/env python3
"""reelkit/en_vivo.py — transcribe la transmisión MIENTRAS sale al aire, sobre la grabación de splitstream.

splitstream graba cada sesión en recordings/sesion-<id>/<hora>-NN.flv (Ajustes → Grabación,
con "Minutos por segmento" en 1 o 2). Este script vigila esa carpeta, transcribe cada
segmento en cuanto se cierra y va reescribiendo la misma salida que transcribe.py:

    <proyecto>/transcripcion/cues.json      frases cortas → render.py
    <proyecto>/transcripcion/cues.txt       un renglón cada ~20 s → elegir reels
    <proyecto>/transcripcion/palabras.json  palabras con tiempo → censura de audio
    <proyecto>/transcripcion/estado.json    avance (permite reanudar si se interrumpe)

Al terminar la sesión une los segmentos en <proyecto>/programa.mp4 (sin recodificar), con
los mismos tiempos que la transcripción, deja <proyecto>/transcripcion/LISTO y avisa con
una notificación de macOS. Ya no hace falta descargar el video de YouTube.

Uso (en la Mac, con la .venv de reelkit):
    python3 en_vivo.py --grabaciones ~/splitstream/recordings --proyecto ~/Movies/mananera_0312
    python3 en_vivo.py --sesion ~/splitstream/recordings/sesion-42 --proyecto ...   (sesión concreta)

Por defecto toma la sesión que esté grabándose ahora; si no hay, espera a que empiece una
nueva (hasta --espera-min). La sesión se da por terminada cuando el último segmento pasa
--fin-sin-datos segundos sin crecer. Se puede cortar con Ctrl-C y volver a correr: reanuda.
"""
import argparse
import glob
import json
import os
import re
import shutil
import ffbin  # noqa: F401  (usa ffmpeg-full si el ffmpeg del PATH no trae libass)
import subprocess
import sys
import time

import numpy as np

SR = 16000
COLA = 2.0  # segundos al final del búfer que no se confirman: la palabra puede seguir en el siguiente segmento


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def aviso(titulo, texto):
    if shutil.which("osascript"):
        t = texto.replace('"', "'")
        subprocess.run(["osascript", "-e", f'display notification "{t}" with title "{titulo}"'],
                       capture_output=True)


# ------------------------------------------------------------------ sesión y segmentos

def num_segmento(path):
    m = re.search(r"-(\d+)\.flv$", path)
    return int(m.group(1)) if m else 0


def segmentos(sesion):
    return sorted(glob.glob(os.path.join(sesion, "*.flv")), key=lambda p: (num_segmento(p), p))


def ultima_actividad(sesion):
    fs = segmentos(sesion)
    return max((os.path.getmtime(f) for f in fs), default=os.path.getmtime(sesion))


def buscar_sesion(raiz, espera_min, activa_seg=180):
    """La sesión que esté grabándose ahora o, si no hay, la primera que empiece."""
    def sesiones():
        return [d for d in glob.glob(os.path.join(raiz, "sesion-*")) if os.path.isdir(d)]

    vivas = [d for d in sesiones() if time.time() - ultima_actividad(d) < activa_seg]
    if vivas:
        return max(vivas, key=lambda d: int(re.sub(r"\D", "", os.path.basename(d)) or 0))
    previas = set(sesiones())
    log(f"Esperando a que splitstream empiece a grabar en {raiz} …")
    limite = time.time() + espera_min * 60
    while time.time() < limite:
        nuevas = [d for d in sesiones() if d not in previas]
        if nuevas:
            return max(nuevas, key=os.path.getmtime)
        time.sleep(5)
    raise SystemExit(f"No empezó ninguna grabación en {espera_min} min. ¿Está encendida la grabación en splitstream?")


def duracion(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", path], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def audio_de(path, dur):
    """Audio mono 16 kHz del segmento, recortado o rellenado a su duración exacta para no desfasar."""
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(SR),
                        "-af", "aresample=async=1:first_pts=0", "-f", "f32le", "-"], capture_output=True)
    a = np.frombuffer(r.stdout, dtype=np.float32)
    n = int(round(dur * SR))
    if len(a) < n:
        a = np.concatenate([a, np.zeros(n - len(a), dtype=np.float32)])
    return a[:n].copy()


# ------------------------------------------------------------------ transcripción

class Transcriptor:
    def __init__(self, model, hilos, lang, vocab):
        from faster_whisper import WhisperModel
        self.m = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=hilos)
        self.lang, self.vocab = lang, vocab or None

    def __call__(self, audio):
        segs, _ = self.m.transcribe(audio, language=self.lang, word_timestamps=True, vad_filter=True,
                                    beam_size=5, condition_on_previous_text=False,
                                    initial_prompt=self.vocab)
        out = []
        for s in segs:
            for w in s.words or []:
                if w.word.strip():
                    out.append({"start": float(w.start), "end": float(w.end), "word": w.word.strip()})
        return out


def escribir_json(path, obj, **kw):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, **kw)
    os.replace(tmp, path)


def escribir_salida(dst, palabras):
    from transcribe import compact_txt, split_cues  # mismas frases que transcribe.py
    cues = split_cues(palabras)
    escribir_json(os.path.join(dst, "cues.json"), cues)
    escribir_json(os.path.join(dst, "palabras.json"), palabras)
    tmp = os.path.join(dst, "cues.txt.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(compact_txt(cues) if cues else "")
    os.replace(tmp, os.path.join(dst, "cues.txt"))


class Incremental:
    """Búfer de audio sin confirmar. Cada segmento nuevo se agrega y se transcribe el búfer
    completo; se confirman las palabras que terminan antes de los últimos COLA segundos y el
    búfer se recorta desde ahí. Así una palabra partida entre dos segmentos no se pierde ni
    se duplica, y cada pasada solo procesa ~1 segmento de audio."""

    def __init__(self, transcribir, t0=0.0):
        self.tr = transcribir
        self.t0 = t0  # tiempo absoluto del inicio del búfer
        self.buf = np.zeros(0, dtype=np.float32)

    def agregar(self, audio, final=False):
        self.buf = np.concatenate([self.buf, audio])
        fin = self.t0 + len(self.buf) / SR
        ws = self.tr(self.buf) if len(self.buf) >= SR // 2 else []
        limite = fin if final else fin - COLA
        ok = [dict(start=round(self.t0 + w["start"], 3), end=round(self.t0 + w["end"], 3), word=w["word"])
              for w in ws if self.t0 + w["end"] <= limite]
        corte = ok[-1]["end"] if ok else (fin if final else max(self.t0, fin - COLA))
        k = int(round((corte - self.t0) * SR))
        self.buf, self.t0 = self.buf[k:], corte
        return ok


# ------------------------------------------------------------------ armado final

def unir(segs, durs, salida):
    """Une los .flv en un mp4 con las mismas duraciones que usó la transcripción."""
    lista = salida + ".lista.txt"
    with open(lista, "w", encoding="utf-8") as f:
        for p, d in zip(segs, durs):
            f.write("file '" + os.path.abspath(p).replace("'", "'\\''") + "'\n")
            f.write(f"duration {d:.6f}\n")
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lista,
                        "-c", "copy", "-movflags", "+faststart", salida], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("ffmpeg no pudo unir los segmentos:\n" + r.stderr[-2000:])
    os.remove(lista)


# ------------------------------------------------------------------ principal

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--grabaciones", help="carpeta recordings/ de splitstream")
    g.add_argument("--sesion", help="carpeta sesion-<id> concreta")
    ap.add_argument("--proyecto", required=True, help="carpeta del programa (se crea)")
    ap.add_argument("--model", default="large-v3-turbo")
    ap.add_argument("--vocab", default="", help="nombres propios separados por coma")
    ap.add_argument("--plantilla", help="plantilla de fuente (plantillas/fuentes/): agrega su vocabulario")
    ap.add_argument("--lang", help='idioma (es, en, pt…) o "auto"; por defecto el de la plantilla, o es')
    ap.add_argument("--hilos", type=int, default=max(2, (os.cpu_count() or 4) // 2),
                    help="núcleos para whisper (por defecto la mitad, para no estorbar a splitstream)")
    ap.add_argument("--espera-min", type=int, default=120, help="cuánto esperar a que empiece la grabación")
    ap.add_argument("--fin-sin-datos", type=int, default=150,
                    help="segundos sin crecer el último segmento para dar la sesión por terminada")
    ap.add_argument("--sin-unir", action="store_true", help="no armar programa.mp4 al final")
    a = ap.parse_args()
    from plantilla import idioma
    if a.plantilla:
        from plantilla import vocab
        a.vocab = ", ".join(x for x in (vocab(a.plantilla), a.vocab) if x)
    a.lang = idioma(a.plantilla, a.lang)

    sesion = a.sesion or buscar_sesion(os.path.expanduser(a.grabaciones), a.espera_min)
    dst = os.path.join(a.proyecto, "transcripcion")
    os.makedirs(dst, exist_ok=True)
    estado_p = os.path.join(dst, "estado.json")
    log(f"Sesión: {sesion}")

    est = {"sesion": sesion, "segmentos": [], "duraciones": [], "palabras": [], "terminado": False}
    if os.path.exists(estado_p):
        prev = json.load(open(estado_p, encoding="utf-8"))
        if prev.get("sesion") == sesion:
            est = prev
            log(f"Reanudando: {len(est['segmentos'])} segmentos y {len(est['palabras'])} palabras ya hechos")
    if est["terminado"]:
        log("Esta sesión ya estaba terminada.")
        return

    log(f"Cargando whisper {a.model} ({a.hilos} hilos)…")
    inc = Incremental(Transcriptor(a.model, a.hilos, a.lang, a.vocab))
    if est["segmentos"]:  # reanudar: el búfer arranca después de la última palabra confirmada
        offs = np.cumsum([0.0] + est["duraciones"])
        corte = est["palabras"][-1]["end"] if est["palabras"] else offs[-1]
        corte = max(corte, offs[-2])  # como mucho, re-procesa el último segmento
        audio = audio_de(est["segmentos"][-1], est["duraciones"][-1])
        inc.buf = audio[int(round((corte - offs[-2]) * SR)):]
        inc.t0 = corte

    t_inicio = time.time()
    while True:
        fs = segmentos(sesion)
        hechos = set(est["segmentos"])
        pend = [f for f in fs if f not in hechos]
        quieto = time.time() - ultima_actividad(sesion) > a.fin_sin_datos
        cerrados = pend if quieto else pend[:-1]  # el último sigue escribiéndose
        for i, f in enumerate(cerrados):
            final = quieto and i == len(cerrados) - 1
            d = duracion(f)
            if d <= 0:
                log(f"  {os.path.basename(f)}: vacío, lo salto")
                est["segmentos"].append(f); est["duraciones"].append(0.0)
                continue
            t = time.time()
            nuevas = inc.agregar(audio_de(f, d), final=final)
            est["segmentos"].append(f); est["duraciones"].append(d)
            est["palabras"].extend(nuevas)
            escribir_salida(dst, est["palabras"])
            escribir_json(estado_p, est)
            total = sum(est["duraciones"])
            log(f"  {os.path.basename(f)}: {d:5.1f} s → +{len(nuevas)} palabras en {time.time() - t:4.1f} s "
                f"· van {int(total // 60)} min, {len(est['palabras'])} palabras")
        if quieto and not [f for f in segmentos(sesion) if f not in set(est["segmentos"])]:
            break
        time.sleep(5)

    if inc.buf.size:  # lo que quedó en la cola
        est["palabras"].extend(inc.agregar(np.zeros(0, dtype=np.float32), final=True))
        escribir_salida(dst, est["palabras"])

    segs = [s for s, d in zip(est["segmentos"], est["duraciones"]) if d > 0]
    durs = [d for d in est["duraciones"] if d > 0]
    if not segs:
        raise SystemExit("La sesión no tenía segmentos con contenido.")
    mp4 = os.path.join(a.proyecto, "programa.mp4")
    if not a.sin_unir:
        log("Uniendo segmentos en programa.mp4 …")
        unir(segs, durs, mp4)
    est["terminado"] = True
    escribir_json(estado_p, est)
    total = sum(durs)
    with open(os.path.join(dst, "LISTO"), "w", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M')} · {total / 60:.1f} min · {len(est['palabras'])} palabras\n")
    log(f"Listo: {total / 60:.1f} min, {len(est['palabras'])} palabras → {dst}")
    aviso("reelkit", f"Transcripción lista: {total / 60:.0f} min. Ya puedes pedir los reels.")


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    main()
