#!/usr/bin/env python3
"""reelkit/guion.py — lee guion.md (respuesta del perfil verificación) con intenciones.

Formato:
    ## Reel 1
    ### Bloque 1
    [serio] La cifra oficial del INEGI es doce punto tres por ciento.
    [pausa 0.8]
    [enfático] No cuarenta.

Líneas sin etiqueta = neutral. `[pausa]` sola = 0.6 s y se suma a la frase anterior.
Lo que esté fuera de `## Reel` / `### Bloque` se ignora (notas).
"""
import re
import unicodedata
from dataclasses import dataclass

INTENCIONES = {"neutral": (0.5, 0.5), "serio": (0.4, 0.5), "enfatico": (0.7, 0.3), "ironico": (0.6, 0.4)}
PAUSA_DEFAULT = 0.6

RE_REEL = re.compile(r"^##\s*reel\s+(\S+)", re.I)
RE_BLOQUE = re.compile(r"^###\s*bloque\s+(\d+)", re.I)
RE_PAUSA = re.compile(r"^\[\s*pausa(?:\s+([\d.]+))?\s*\]$", re.I)
RE_TAG = re.compile(r"^\[\s*([^\]]+?)\s*\]\s*(.*)$")


@dataclass
class Frase:
    reel: str
    bloque: int
    idx: int
    texto: str
    intencion: str
    pausa_despues: float = 0.0


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.strip().lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def parametros(intencion: str) -> tuple[float, float]:
    """(exaggeration, cfg_weight) de Chatterbox para una intención; desconocida → neutral."""
    return INTENCIONES.get(norm(intencion), INTENCIONES["neutral"])


def leer_guion(path: str) -> list[Frase]:
    frases, reel, bloque, idx = [], None, None, 0
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if m := RE_REEL.match(line):
                reel, bloque = m.group(1), None
                continue
            if m := RE_BLOQUE.match(line):
                bloque, idx = int(m.group(1)), 0
                continue
            if not line or line.startswith("#") or reel is None or bloque is None:
                continue
            if m := RE_PAUSA.match(line):
                if frases and frases[-1].reel == reel and frases[-1].bloque == bloque:
                    frases[-1].pausa_despues += float(m.group(1)) if m.group(1) else PAUSA_DEFAULT
                continue
            intencion, texto = "neutral", line
            if m := RE_TAG.match(line):
                intencion, texto = norm(m.group(1)), m.group(2).strip()
            if not texto:
                continue
            idx += 1
            frases.append(Frase(reel, bloque, idx, texto, intencion))
    return frases


def frases_de(frases: list[Frase], reel_id) -> list[Frase]:
    return [f for f in frases if f.reel == str(reel_id)]


def texto_limpio(frases: list[Frase]) -> str:
    """Versión para leer en voz alta: un párrafo por bloque, sin etiquetas."""
    out, actual = [], None
    for f in frases:
        if f.bloque != actual:
            out.append(f"\n— Bloque {f.bloque} —")
            actual = f.bloque
        out.append(f.texto)
    return "\n".join(out).strip() + "\n"
