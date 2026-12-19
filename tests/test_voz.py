import json
import pytest
import voz
from guion import Frase
from voz import sintetizar, ErrorVoz, cargar_tiempos, duracion


@pytest.fixture
def frases_2_bloques():
    return [Frase("1", 1, 1, "La cifra oficial es doce", "serio"),
            Frase("1", 1, 2, "No cuarenta", "enfatico"),
            Frase("1", 2, 1, "Lo dice su propia encuesta", "neutral")]


def test_sintetiza_con_motor_prueba(tmp_path, frases_2_bloques):
    t = sintetizar(frases_2_bloques, "prueba", None, str(tmp_path))
    assert (tmp_path / "respuesta.wav").exists()
    assert [b["bloque"] for b in t["bloques"]] == [1, 2]
    f = t["frases"]
    assert all(a["end"] <= b["start"] for a, b in zip(f, f[1:]))
    assert t["bloques"][1]["start"] >= t["bloques"][0]["end"] + 0.5 - 1e-3
    assert t["bloques"][0]["end"] == pytest.approx(f[1]["end"] + 0.3, abs=1e-3)
    assert duracion(str(tmp_path / "respuesta.wav")) == pytest.approx(t["bloques"][-1]["end"], abs=0.05)
    assert cargar_tiempos(str(tmp_path / "tiempos.json")) == json.loads(json.dumps(t))


def test_pausa_respetada(tmp_path):
    fs = [Frase("1", 1, 1, "Uno dos", "neutral", 0.8), Frase("1", 1, 2, "Tres", "neutral")]
    t = sintetizar(fs, "prueba", None, str(tmp_path))
    assert t["frases"][1]["start"] - t["frases"][0]["end"] >= 0.8 - 1e-2


def test_sin_venv_voz_da_error_claro(tmp_path, monkeypatch, frases_2_bloques):
    monkeypatch.setattr(voz, "VENV_VOZ", str(tmp_path / "no_existe"))
    with pytest.raises(ErrorVoz, match="install.sh"):
        sintetizar(frases_2_bloques, "chatterbox", "voces/x.wav", str(tmp_path))


def test_motor_desconocido(tmp_path, frases_2_bloques):
    with pytest.raises(ErrorVoz, match="motor"):
        sintetizar(frases_2_bloques, "marciano", None, str(tmp_path))
