#!/usr/bin/env python3
"""reelkit/verificacion.py — modelo del job del perfil «verificación».

Un reel de verificación se arma por bloques: cada bloque tiene 1–2 citas del personaje
(con la marca del dato impreciso), una respuesta con voz y fichas, y el reel termina con
un cierre (veredicto + pregunta). Aquí viven la validación y la línea de tiempo; el render
está en render_verif.py.
"""
from dataclasses import dataclass, asdict

MAX_BLOQUES = 3
MAX_CITAS = 2


@dataclass
class Segmento:
    tipo: str                 # gancho | cita | respuesta | cierre
    bloque: int | None
    inicio: float             # segundos en el reel final
    dur: float
    archivo: str | None = None
    cita: int | None = None   # índice de la cita dentro del bloque (1-based)

    def dict(self):
        return asdict(self)


def bloques_de(reel: dict) -> list[dict]:
    """Normaliza los bloques: `cita:` singular → `citas: [..]`; respuesta y fichas por defecto."""
    out = []
    for b in reel.get("bloques") or []:
        citas = b.get("citas")
        if citas is None:
            citas = [b["cita"]] if b.get("cita") else []
        out.append({**b, "citas": list(citas), "respuesta": dict(b.get("respuesta") or {}),
                    "fichas": list(b.get("fichas") or [])})
    return out


def fuente_de_cita(job: dict, cita: dict) -> tuple[str, str | None]:
    """(source, transcript) de la cita; si no trae los suyos, los del job."""
    if cita.get("source"):
        return cita["source"], cita.get("transcript")
    return job["source"], job.get("transcript")


def es_refutacion(ficha: dict) -> bool:
    return "dicho" in ficha or "real" in ficha


def validar(job: dict) -> list[str]:
    """Errores legibles; lista vacía = válido. Solo aplica a `perfil: verificacion`."""
    if job.get("perfil") != "verificacion":
        return []
    errores = []
    for reel in job.get("reels") or []:
        rid = f"reel {reel.get('id')}"
        if not str(reel.get("file") or "").strip():
            errores.append(f"{rid}: falta file (nombre del archivo; render y subida lo comparten)")
        bloques = bloques_de(reel)
        if not bloques:
            errores.append(f"{rid}: necesita al menos un bloque (bloques:)")
        if len(bloques) > MAX_BLOQUES:
            errores.append(f"{rid}: máximo {MAX_BLOQUES} bloques, tiene {len(bloques)}")
        for bi, b in enumerate(bloques, 1):
            bid = f"{rid}, bloque {bi}"
            if not 1 <= len(b["citas"]) <= MAX_CITAS:
                errores.append(f"{bid}: necesita de 1 a {MAX_CITAS} citas, tiene {len(b['citas'])}")
            for ci, c in enumerate(b["citas"], 1):
                s, e = c.get("start"), c.get("end")
                if s is None or e is None or s >= e:
                    errores.append(f"{bid}, cita {ci}: start debe ser menor que end")
                elif c.get("marca_at") is not None and not s <= c["marca_at"] <= e:
                    errores.append(f"{bid}, cita {ci}: marca_at ({c['marca_at']}) fuera de la cita ({s}–{e})")
                if not c.get("source") and not job.get("source"):
                    errores.append(f"{bid}, cita {ci}: sin source (ni en la cita ni en el job)")
            for fi, f in enumerate(b["fichas"], 1):
                if es_refutacion(f) and not str(f.get("fuente") or "").strip():
                    errores.append(f"{bid}, ficha {fi}: una ficha que refuta necesita fuente")
        fuentes = reel.get("fuentes") or []
        if not fuentes:
            errores.append(f"{rid}: faltan fuentes (lista con nombre, url, fecha)")
        for i, f in enumerate(fuentes, 1):
            if not str(f.get("url", "")).startswith(("http://", "https://")):
                errores.append(f"{rid}, fuente {i}: url inválida ({f.get('url')!r})")
    return errores


def linea_de_tiempo(reel: dict, dur_gancho: float, dur_citas: list[list[float]],
                    dur_respuestas: list[float], dur_cierre: float) -> list[Segmento]:
    """Orden: gancho (si dura algo), por bloque citas → respuesta, cierre."""
    segs, t = [], 0.0

    def add(tipo, bloque, dur, cita=None):
        nonlocal t
        segs.append(Segmento(tipo, bloque, round(t, 3), round(dur, 3), cita=cita))
        t += dur

    if dur_gancho > 0:
        add("gancho", None, dur_gancho)
    for bi, (citas, resp) in enumerate(zip(dur_citas, dur_respuestas), 1):
        for ci, d in enumerate(citas, 1):
            add("cita", bi, d, cita=ci)
        add("respuesta", bi, resp)
    if dur_cierre > 0:
        add("cierre", None, dur_cierre)
    return segs
