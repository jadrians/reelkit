#!/usr/bin/env python3
"""reelkit/cues.py — convierte la transcripción de Velorn (get_caption_status con cues)
en cues.json (para render.py) y cues.txt (texto compacto con tiempos para leer/elegir).

Uso:
    python3 cues.py <salida_de_get_caption_status.json|txt> <carpeta_destino>

Acepta el JSON tal cual lo devuelve la herramienta (incluido el envoltorio
[{"type":"text","text":"..."}]) o una lista simple [{start,end,text}].
"""
import json, sys, os


def extract(obj):
    if isinstance(obj, list) and obj and isinstance(obj[0], dict) and "type" in obj[0] and "text" in obj[0]:
        return extract(json.loads(obj[0]["text"]))
    if isinstance(obj, list):
        return obj
    for path in (("result", "draft", "cues"), ("draft", "cues"), ("cues",)):
        cur = obj
        for k in path:
            cur = cur.get(k) if isinstance(cur, dict) else None
        if isinstance(cur, list):
            return cur
    raise SystemExit("no encontré cues en el archivo")


def main():
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, encoding="utf-8") as f:
        cues = extract(json.load(f))
    out = [{"start": round(float(c.get("start", c.get("startTime", 0))), 2),
            "end": round(float(c.get("end", c.get("endTime", 0))), 2),
            "text": c.get("text", "").strip()} for c in cues if c.get("text", "").strip()]
    os.makedirs(dst, exist_ok=True)
    with open(os.path.join(dst, "cues.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    # texto compacto: un renglón cada ~20 s para leer rápido
    lines, buf, t0 = [], [], None
    for c in out:
        if t0 is None:
            t0 = c["start"]
        buf.append(c["text"])
        if c["end"] - t0 >= 20:
            m, s = divmod(int(t0), 60)
            lines.append(f"[{m:02d}:{s:02d} | {t0:.1f}] " + " ".join(buf))
            buf, t0 = [], None
    if buf:
        m, s = divmod(int(t0), 60)
        lines.append(f"[{m:02d}:{s:02d} | {t0:.1f}] " + " ".join(buf))
    with open(os.path.join(dst, "cues.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"{len(out)} cues -> {dst}/cues.json, {len(lines)} renglones -> cues.txt")


if __name__ == "__main__":
    main()
