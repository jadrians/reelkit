import copy, os
import pytest
import yaml
import render
from guion import leer_guion, frases_de
from voz import sintetizar
from render_verif import render_verificacion
from conftest import probe_info

pytestmark = pytest.mark.lento
STYLE = dict(render.DEFAULT_STYLE, preset="ultrafast")


def _clon(base, rid=1):
    sintetizar(frases_de(leer_guion(str(base / "guion.md")), rid), "prueba", None, str(base / "voz" / str(rid)))


def test_previa_con_clon(job_video):
    base, job = job_video
    _clon(base)
    r = render_verificacion(job, job["reels"][0], str(base), STYLE, voz=None)
    assert f"{os.sep}_previa{os.sep}" in r["mp4"] and r["voz"] == "clon"
    tipos = [s.tipo for s in r["segmentos"]]
    assert tipos == ["gancho", "cita", "respuesta", "cita", "respuesta", "cierre"]
    w, h, fps, dur = probe_info(r["mp4"])
    fin = r["segmentos"][-1].inicio + r["segmentos"][-1].dur
    assert (w, h, fps) == (1080, 1920, 30) and abs(dur - fin) < 0.25
    assert "para_editar" not in r
    assert not os.path.exists(os.path.join(base, "salida_reelkit", job["reels"][0]["file"] + ".json"))


def test_sin_voz_usa_silencio(job_video):
    base, job = job_video
    r = render_verificacion(job, job["reels"][0], str(base), STYLE, voz=None)
    assert r["voz"] == "silencio"
    resp = [s for s in r["segmentos"] if s.tipo == "respuesta"]
    assert [s.dur for s in resp] == [12, 4]


def test_cita_de_otra_fuente_sale_uniforme(job_video):
    base, job = job_video
    job["reels"][0]["bloques"][1]["citas"][0]["source"] = "marzo.mp4"
    r = render_verificacion(job, job["reels"][0], str(base), STYLE, voz=None)
    assert probe_info(r["mp4"])[:3] == (1080, 1920, 30)


def test_clon_definitivo_escribe_sidecar(job_video):
    base, job = job_video
    _clon(base)
    r = render_verificacion(job, job["reels"][0], str(base), STYLE, voz="clon")
    assert "_previa" not in r["mp4"]
    side = yaml.safe_load(open(os.path.join(base, "salida_reelkit", job["reels"][0]["file"] + ".json")))
    assert side["voz"] == "clon"


def test_voz_toma_con_varios_reels_se_niega(job_video):
    base, job = job_video
    job["reels"].append(dict(copy.deepcopy(job["reels"][0]), id=2))
    (base / "job.yaml").write_text(yaml.safe_dump(job, allow_unicode=True), encoding="utf-8")
    with pytest.raises(SystemExit, match="--only"):
        render.main([str(base / "job.yaml"), "--voz", "toma.wav"])


def test_job_invalido_no_renderiza(job_video):
    base, job = job_video
    del job["reels"][0]["fuentes"]
    (base / "job.yaml").write_text(yaml.safe_dump(job, allow_unicode=True), encoding="utf-8")
    with pytest.raises(SystemExit, match="fuentes"):
        render.main([str(base / "job.yaml")])
