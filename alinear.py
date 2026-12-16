#!/usr/bin/env python3
"""reelkit/alinear.py — tiempos por palabra con faster-whisper, solo en los tramos del job.

Uso (en la Mac, con la .venv de reelkit):
    python3 alinear.py job.yaml [--model small]

Lee `source` y los rangos de `reels` (más los `hook`) del job, transcribe solo esos
tramos con word_timestamps y escribe <proyecto>/transcripcion/palabras.json:
    [{"start": 317.42, "end": 317.80, "word": "narcos"}, ...]
render.py lo usa para cortar el arranque de las palabras censuradas (censor.words_json).
"""
import argparse
import json
import os
import sys
import time

import yaml
from faster_whisper import WhisperModel


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("--model", default="small")
    ap.add_argument("--out", default="transcripcion/palabras.json")
    a = ap.parse_args()
    with open(a.job, encoding="utf-8") as f:
        job = yaml.safe_load(f)
    base = os.path.dirname(os.path.abspath(a.job))
    src = os.path.join(base, job["source"])

    rng = []
    for r in job["reels"]:
        rng.append([max(0.0, r["start"] - 3), r["end"] + 3])
        if r.get("hook"):
            rng.append([max(0.0, r["hook"]["start"] - 2), r["hook"]["end"] + 2])
    rng.sort()
    merged = []
    for s, e in rng:
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    total = sum(e - s for s, e in merged)
    print(f"{len(merged)} tramos, {total / 60:.1f} min de audio. Modelo: {a.model}")

    model = WhisperModel(a.model, device="cpu", compute_type="int8")
    clip = [round(x, 2) for se in merged for x in se]
    prompt = ", ".join(job.get("vocabulary", [])) or None
    t0 = time.time()
    segs, _ = model.transcribe(src, language="es", word_timestamps=True, clip_timestamps=clip,
                               condition_on_previous_text=False, beam_size=5, initial_prompt=prompt)
    words = []
    for s in segs:
        for w in s.words or []:
            words.append({"start": round(w.start, 3), "end": round(w.end, 3), "word": w.word.strip()})
        sys.stdout.write(f"\r  {s.end / 60:5.1f} min · {len(words)} palabras · {time.time() - t0:.0f}s")
        sys.stdout.flush()
    out = os.path.join(base, a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(words, f, ensure_ascii=False)
    print(f"\n{len(words)} palabras -> {out}")


if __name__ == "__main__":
    main()
