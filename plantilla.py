"""reelkit/plantilla.py — plantillas de fuente: contexto reutilizable para los jobs.

Una plantilla describe un tipo de fuente (p. ej. la mañanera): cómo se transcribe
(vocabulario), cómo se encuadra, qué se censura, cómo se sube. El job.yaml de cada
programa la nombra con `plantilla: <nombre>` y solo escribe lo propio del día
(reels, crédito, video relacionado). Lo que diga el job gana sobre la plantilla.

    plantillas/fuentes/<nombre>.yaml

Claves de la plantilla:
    nombre, version, descripcion   metadatos (no pasan al job)
    hereda: <otra>                 parte de otra plantilla y la extiende
    fuente: {...}                  tipo, origen, derechos, sensible (informativo; se conserva en el job)
    transcripcion: {idioma, vocab} lo usan transcribe.py y en_vivo.py (--plantilla);
                                   idioma: es | en | pt | … | auto
    job: {...}                     valores por defecto del job (speaker, snap, style, censor,
                                   fixes, youtube…)

Fusión: los diccionarios se combinan en profundidad; listas y valores sueltos se
reemplazan completos (una lista de censura en el job sustituye a la de la plantilla).
Para quitar un valor heredado, ponlo en null en el job.
"""
import copy
import os

import yaml

RAIZ = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(RAIZ, "plantillas", "fuentes")
META = ("nombre", "version", "descripcion", "hereda")


class ErrorPlantilla(Exception):
    pass


def fusionar(base, encima):
    """Copia de `base` con `encima` aplicado: dicts en profundidad, lo demás se reemplaza."""
    out = copy.deepcopy(base)
    for k, v in (encima or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = fusionar(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _sin_nulos(d):
    """Quita las claves en null (sirven para anular un valor heredado)."""
    if not isinstance(d, dict):
        return d
    return {k: _sin_nulos(v) for k, v in d.items() if v is not None}


def ruta(nombre, carpeta=None):
    return os.path.join(carpeta or CARPETA, f"{nombre}.yaml")


def disponibles(carpeta=None):
    c = carpeta or CARPETA
    if not os.path.isdir(c):
        return []
    return sorted(f[:-5] for f in os.listdir(c) if f.endswith(".yaml"))


def cargar(nombre, carpeta=None, _cadena=()):
    """Plantilla ya resuelta (con su herencia aplicada)."""
    if nombre in _cadena:
        raise ErrorPlantilla("herencia circular: " + " → ".join((*_cadena, nombre)))
    p = ruta(nombre, carpeta)
    if not os.path.exists(p):
        hay = ", ".join(disponibles(carpeta)) or "ninguna"
        raise ErrorPlantilla(f"no existe la plantilla «{nombre}» ({p}). Disponibles: {hay}")
    with open(p, encoding="utf-8") as f:
        datos = yaml.safe_load(f) or {}
    if not isinstance(datos, dict):
        raise ErrorPlantilla(f"{p}: debe ser un diccionario YAML")
    padre = datos.get("hereda")
    if padre:
        base = cargar(padre, carpeta, (*_cadena, nombre))
        datos = fusionar({k: v for k, v in base.items() if k not in META + ("linaje",)}, datos)
        datos["linaje"] = base["linaje"] + [nombre]
    else:
        datos["linaje"] = [nombre]
    datos.setdefault("nombre", nombre)
    datos.setdefault("version", 1)
    return datos


def vocab(nombre, carpeta=None):
    """Vocabulario de la plantilla como texto para initial_prompt de whisper."""
    t = cargar(nombre, carpeta).get("transcripcion") or {}
    v = t.get("vocab") or []
    return ", ".join(v) if isinstance(v, list) else str(v)


def idioma(nombre=None, explicito=None, carpeta=None):
    """Idioma para whisper: el explícito (--lang), si no el de la plantilla, si no "es".
    "auto" devuelve None: whisper lo detecta con los primeros 30 s de cada archivo o segmento."""
    v = explicito
    if not v and nombre:
        v = (cargar(nombre, carpeta).get("transcripcion") or {}).get("idioma")
    v = v or "es"
    return None if v == "auto" else v


def aplicar(job, carpeta=None):
    """Job con su plantilla aplicada. Sin `plantilla:` lo devuelve tal cual."""
    nombre = job.get("plantilla")
    if not nombre:
        return job
    p = cargar(nombre, carpeta)
    base = copy.deepcopy(p.get("job") or {})
    if p.get("fuente"):
        base["fuente"] = p["fuente"]
    out = _sin_nulos(fusionar(base, job))
    # Trazabilidad: con qué versión de la plantilla se procesó este programa.
    out["_plantilla"] = {"nombre": p["nombre"], "version": p["version"], "linaje": p["linaje"]}
    return out


def cargar_job(path, carpeta=None):
    """Lee un job.yaml y le aplica su plantilla. Úsalo en lugar de yaml.safe_load."""
    with open(path, encoding="utf-8") as f:
        job = yaml.safe_load(f) or {}
    try:
        return aplicar(job, carpeta)
    except ErrorPlantilla as e:
        raise SystemExit(f"plantilla: {e}")


if __name__ == "__main__":
    import argparse
    import json
    ap = argparse.ArgumentParser(description="Muestra plantillas o el job ya resuelto.")
    ap.add_argument("objetivo", nargs="?", help="nombre de plantilla o ruta a job.yaml")
    a = ap.parse_args()
    if not a.objetivo:
        print("\n".join(disponibles()) or "(sin plantillas)")
    elif a.objetivo.endswith((".yaml", ".yml")) and os.path.exists(a.objetivo):
        print(yaml.safe_dump(cargar_job(a.objetivo), allow_unicode=True, sort_keys=False))
    else:
        print(json.dumps(cargar(a.objetivo), ensure_ascii=False, indent=2))
