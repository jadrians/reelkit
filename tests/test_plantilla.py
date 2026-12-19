import os
import pytest
import yaml

import plantilla as P


def _w(d, nombre, datos):
    (d / f"{nombre}.yaml").write_text(yaml.safe_dump(datos, allow_unicode=True), encoding="utf-8")


@pytest.fixture
def carpeta(tmp_path):
    d = tmp_path / "fuentes"
    d.mkdir()
    _w(d, "base", {"version": 1, "fuente": {"derechos": "publica", "sensible": False},
                   "transcripcion": {"vocab": ["CEPROPIE"]},
                   "job": {"speaker": "largest", "censor": {"words": ["narco\\w*"], "audio": True},
                           "youtube": {"privacy": "private", "category": 25}}})
    _w(d, "hija", {"version": 3, "hereda": "base", "fuente": {"origen": "Gobierno"},
                   "transcripcion": {"vocab": ["Claudia Sheinbaum", "CEPROPIE"]},
                   "job": {"youtube": {"privacy": "unlisted"}}})
    return d


def test_herencia_fusiona_dicts_y_reemplaza_listas(carpeta):
    p = P.cargar("hija", carpeta)
    assert p["linaje"] == ["base", "hija"]
    assert p["version"] == 3
    assert p["fuente"] == {"derechos": "publica", "sensible": False, "origen": "Gobierno"}
    assert p["job"]["youtube"] == {"privacy": "unlisted", "category": 25}
    assert p["transcripcion"]["vocab"] == ["Claudia Sheinbaum", "CEPROPIE"]


def test_job_gana_y_null_anula(carpeta):
    job = {"plantilla": "hija", "source": "programa.mp4",
           "censor": {"words": ["cártel"]}, "youtube": {"category": None, "credit": "Mañanera"},
           "reels": [{"id": 1}]}
    out = P.aplicar(job, carpeta)
    assert out["speaker"] == "largest"
    assert out["censor"] == {"words": ["cártel"], "audio": True}      # lista reemplazada, resto heredado
    assert out["youtube"] == {"privacy": "unlisted", "credit": "Mañanera"}  # category anulada
    assert out["fuente"]["origen"] == "Gobierno"
    assert out["_plantilla"] == {"nombre": "hija", "version": 3, "linaje": ["base", "hija"]}
    assert job["censor"] == {"words": ["cártel"]}  # no muta el original


def test_sin_plantilla_no_cambia(carpeta):
    job = {"source": "x.mp4", "reels": []}
    assert P.aplicar(job, carpeta) is job


def test_errores(carpeta):
    with pytest.raises(P.ErrorPlantilla, match="no existe"):
        P.cargar("nada", carpeta)
    _w(carpeta, "a", {"hereda": "b"})
    _w(carpeta, "b", {"hereda": "a"})
    with pytest.raises(P.ErrorPlantilla, match="circular"):
        P.cargar("a", carpeta)


def test_vocab(carpeta):
    assert P.vocab("hija", carpeta) == "Claudia Sheinbaum, CEPROPIE"


def test_cargar_job_desde_archivo(carpeta, tmp_path):
    j = tmp_path / "job.yaml"
    j.write_text("plantilla: hija\nsource: programa.mp4\nreels: []\n", encoding="utf-8")
    out = P.cargar_job(str(j), carpeta)
    assert out["youtube"]["privacy"] == "unlisted"


def test_plantillas_del_repo_cargan():
    nombres = P.disponibles()
    assert "mananera" in nombres
    for n in nombres:
        p = P.cargar(n)
        assert isinstance(p.get("job", {}), dict)
    m = P.cargar("mananera")
    assert m["fuente"]["derechos"] == "publica"
    assert m["job"]["censor"]["audio"] is True
    assert "Claudia Sheinbaum" in P.vocab("mananera")


def test_idioma(carpeta):
    _w(carpeta, "ingles", {"hereda": "base", "transcripcion": {"idioma": "en"}})
    _w(carpeta, "mixto", {"hereda": "base", "transcripcion": {"idioma": "auto"}})
    assert P.idioma(None, None, carpeta) == "es"            # sin nada: español
    assert P.idioma("base", None, carpeta) == "es"          # plantilla sin idioma
    assert P.idioma("ingles", None, carpeta) == "en"
    assert P.idioma("mixto", None, carpeta) is None         # auto → whisper detecta
    assert P.idioma("ingles", "pt", carpeta) == "pt"        # --lang gana
    assert P.idioma(None, "auto", carpeta) is None
    assert P.idioma("mananera") == "es"
