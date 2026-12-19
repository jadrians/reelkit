import json
from pathlib import Path
import pytest
import render
from guion import leer_guion, frases_de
from voz import sintetizar
from render_verif import render_verificacion

pytestmark = pytest.mark.lento
STYLE = dict(render.DEFAULT_STYLE, preset="ultrafast")


def test_para_editar_completo(job_video):
    base, job = job_video
    sintetizar(frases_de(leer_guion(str(base / "guion.md")), 1), "prueba", None, str(base / "voz" / "1"))
    r = render_verificacion(job, job["reels"][0], str(base), STYLE, voz="clon")
    d = Path(r["para_editar"])
    assert d == base / "para_editar" / job["reels"][0]["file"]
    for n in ["01_gancho.mp4", "02_cita_b1.mp4", "02_cita_b1_limpia.mp4", "03_marca_b1.png", "04_ficha_b1_1.png",
              "05_voz_b1.wav", "05_voz_b2.wav", "06_fondo_respuesta_b1.mp4", "07_cierre.mp4",
              "subtitulos.srt", "tiempos.json", "corte_referencia.mp4", "fuentes.md", "guion.md"]:
        assert (d / n).exists(), n
    t = json.loads((d / "tiempos.json").read_text())
    assert set(t["pistas"]) == {"V1", "V2", "A1", "A2"}
    assert all((d / c["archivo"]).exists() for p in t["pistas"].values() for c in p)
    assert abs(t["duracion"] - (r["segmentos"][-1].inicio + r["segmentos"][-1].dur)) < 0.01
    marca = t["pistas"]["V2"][0]
    cita1 = next(s for s in r["segmentos"] if s.tipo == "cita")
    assert marca["archivo"] == "03_marca_b1.png" and marca["inicio"] == pytest.approx(cita1.inicio, abs=0.05)
    assert marca["dur"] == pytest.approx(cita1.dur, abs=0.05)   # el sello dura toda la cita
    resp = {s.bloque: s for s in r["segmentos"] if s.tipo == "respuesta"}
    for c in t["pistas"]["V2"]:
        if c["archivo"].startswith("04_ficha_b"):
            seg = resp[int(c["archivo"].split("_b")[1].split("_")[0])]
            assert c["inicio"] + c["dur"] <= seg.inicio + seg.dur + 0.01, c
    assert "https://inegi.org.mx" in (d / "fuentes.md").read_text()
    srt = (d / "subtitulos.srt").read_text()
    assert srt.startswith("1\n") and "-->" in srt and "No cuarenta." in srt


def test_previa_no_genera_para_editar(job_video):
    base, job = job_video
    r = render_verificacion(job, job["reels"][0], str(base), STYLE, voz=None)
    assert "para_editar" not in r and not (base / "para_editar").exists()
