#!/usr/bin/env python3
"""reelkit/transcribe.py — transcribe un programa completo con faster-whisper (sin Velorn).

Uso:
    python3 transcribe.py <video> <carpeta_salida> [--model large-v3-turbo] [--vocab "Córdova, Taddei"] [--plantilla mananera] [--lang es|en|auto]

Escribe en <carpeta_salida>:
    cues.json     frases cortas {start, end, text, words} → render.py (subtítulos y cortes)
    cues.txt      un renglón cada ~20 s con tiempos, para leer y elegir los reels
    palabras.json todas las palabras {start, end, word} → censura de audio (censor.words_json)

Modelos: large-v3-turbo (mejor, ~10–15 min por hora de programa en una Mac M) o small (rápido).
La primera vez descarga el modelo desde Hugging Face.
"""
import argparse
import json
import os
import sys
import time

from faster_whisper import WhisperModel


def split_cues(words, max_words=7, max_dur=3.6, gap=0.6):
    """Agrupa palabras en frases cortas, como subtítulos."""
    cues, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or w["end"] - cur[0]["start"] > max_dur
                    or w["start"] - cur[-1]["end"] > gap):
            cues.append(cur)
            cur = []
        cur.append(w)
        if w["word"].endswith((".", "?", "!")) and len(cur) >= 3:
            cues.append(cur)
            cur = []
    if cur:
        cues.append(cur)
    return [{"start": c[0]["start"], "end": c[-1]["end"],
             "text": " ".join(x["word"] for x in c), "words": c} for c in cues]


def compact_txt(cues, every=20.0):
    lines, buf, t0 = [], [], None
    for c in cues:
        if t0 is None:
            t0 = c["start"]
        buf.append(c["text"])
        if c["end"] - t0 >= every:
            lines.append(f"[{int(t0 // 60):02d}:{int(t0 % 60):02d} | {t0:.1f}] " + " ".join(buf))
            buf, t0 = [], None
    if buf:
        lines.append(f"[{int(t0 // 60):02d}:{int(t0 % 60):02d} | {t0:.1f}] " + " ".join(buf))
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("out")
    ap.add_argument("--model", default="large-v3-turbo")
    ap.add_argument("--vocab", default="", help="nombres propios separados por coma")
    ap.add_argument("--plantilla", help="plantilla de fuente (plantillas/fuentes/): agrega su vocabulario")
    ap.add_argument("--lang", help='idioma (es, en, pt…) o "auto"; por defecto el de la plantilla, o es')
    a = ap.parse_args()
    from plantilla import idioma
    if a.plantilla:
        from plantilla import vocab
        a.vocab = ", ".join(x for x in (vocab(a.plantilla), a.vocab) if x)
    a.lang = idioma(a.plantilla, a.lang)

    model = WhisperModel(a.model, device="cpu", compute_type="int8")
    t0 = time.time()
    segs, info = model.transcribe(a.video, language=a.lang, word_timestamps=True, vad_filter=True,
                                  beam_size=5, condition_on_previous_text=False,
                                  initial_prompt=a.vocab or None)
    words = []
    for s in segs:
        for w in s.words or []:
            if w.word.strip():
                words.append({"start": round(w.start, 3), "end": round(w.end, 3), "word": w.word.strip()})
        pct = 100 * s.end / max(1, info.duration)
        sys.stdout.write(f"\r  {pct:5.1f}% · {len(words)} palabras · {time.time() - t0:.0f}s")
        sys.stdout.flush()

    os.makedirs(a.out, exist_ok=True)
    cues = split_cues(words)
    with open(os.path.join(a.out, "cues.json"), "w", encoding="utf-8") as f:
        json.dump(cues, f, ensure_ascii=False)
    with open(os.path.join(a.out, "palabras.json"), "w", encoding="utf-8") as f:
        json.dump(words, f, ensure_ascii=False)
    with open(os.path.join(a.out, "cues.txt"), "w", encoding="utf-8") as f:
        f.write(compact_txt(cues))
    with open(os.path.join(a.out, "idioma.json"), "w", encoding="utf-8") as f:
        json.dump({"idioma": info.language, "probabilidad": round(info.language_probability, 3),
                   "detectado": a.lang is None}, f)
    print(f"\n{len(words)} palabras, {len(cues)} frases, idioma {info.language} → {a.out}")


if __name__ == "__main__":
    main()
