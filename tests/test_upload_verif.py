import json
import upload
from upload import archivo_a_subir, es_sintetico, description


def _dirs(tmp_path):
    o = tmp_path / "salida_reelkit"; o.mkdir()
    return str(tmp_path), o


def test_final_tiene_prioridad(tmp_path):
    b, o = _dirs(tmp_path)
    assert archivo_a_subir({"file": "V", "final": "export/v.mp4"}, b, str(o)) == str(tmp_path / "export" / "v.mp4")


def test_render_por_defecto_y_nunca_previa(tmp_path):
    b, o = _dirs(tmp_path)
    p = archivo_a_subir({"file": "V"}, b, str(o))
    assert p == str(o / "V.mp4") and "_previa" not in p


def test_sintetico_por_sidecar(tmp_path):
    b, o = _dirs(tmp_path)
    (o / "V.json").write_text(json.dumps({"voz": "clon"}))
    assert es_sintetico({"file": "V"}, str(o)) is True
    (o / "V.json").write_text(json.dumps({"voz": "toma"}))
    assert es_sintetico({"file": "V"}, str(o)) is False


def test_sin_sidecar_no_es_sintetico(tmp_path):
    b, o = _dirs(tmp_path)
    assert es_sintetico({"file": "V"}, str(o)) is False


def test_sintetico_con_final_pregunta(tmp_path):
    b, o = _dirs(tmp_path)
    (o / "V.json").write_text(json.dumps({"voz": "clon"}))
    preguntas = []
    assert es_sintetico({"file": "V", "final": "x.mp4"}, str(o), preguntar=lambda q: preguntas.append(q) or "n") is False
    assert preguntas and "V" in preguntas[0]
    assert es_sintetico({"file": "V", "final": "x.mp4"}, str(o), preguntar=lambda q: "s") is True


def test_explicito_gana(tmp_path):
    b, o = _dirs(tmp_path)
    assert es_sintetico({"file": "V", "synthetic": True}, str(o)) is True
    (o / "V.json").write_text(json.dumps({"voz": "clon"}))
    assert es_sintetico({"file": "V", "synthetic": False}, str(o)) is False


def test_descripcion_con_fuentes(tmp_path):
    job = {"youtube": {"credit": "Crédito"}}
    reel = {"id": 1, "cta": "¿Qué opinas?", "yt_summary": "Resumen",
            "fuentes": [{"nombre": "INEGI", "url": "https://inegi.org.mx", "fecha": "2026"}]}
    d = description(job, reel, str(tmp_path))
    assert "Fuentes:\n• INEGI (2026): https://inegi.org.mx" in d
    assert d.index("Crédito") < d.index("Fuentes:")


def test_descripcion_usa_cta_del_cierre(tmp_path):
    reel = {"id": 1, "cierre": {"veredicto": "Falso", "cta": "¿Te habían dado otra cifra?"},
            "fuentes": [{"nombre": "INEGI", "url": "https://inegi.org.mx", "fecha": "2026"}]}
    assert description({}, reel, str(tmp_path)).startswith("¿Te habían dado otra cifra?")
