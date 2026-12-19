import pytest
from guion import Frase
from voz import emparejar


@pytest.fixture
def frases():
    return [Frase("1", 1, 1, "La cifra oficial es doce", "serio"),
            Frase("1", 1, 2, "No cuarenta", "enfatico"),
            Frase("1", 2, 1, "Lo dice su propia encuesta", "neutral")]


def _w(seq, t0=0.0, d=0.4):
    out, t = [], t0
    for w in seq.split():
        out.append({"word": w, "start": round(t, 2), "end": round(t + d - 0.05, 2)})
        t += d
    return out


LIMPIAS = _w("La cifra oficial es doce,") + _w("no cuarenta.", 2.5) + _w("Lo dice su propia encuesta.", 5.0)


def test_empareja_en_orden(frases):
    t, av = emparejar(LIMPIAS, frases)
    assert av == [] and t["motor"] == "toma"
    f = t["frases"]
    assert (f[0]["start"], f[0]["end"]) == (0.0, 1.95)
    assert (f[1]["start"], f[1]["end"]) == (2.5, 3.25)
    assert f[2]["start"] == 5.0
    assert [b["bloque"] for b in t["bloques"]] == [1, 2]
    assert t["bloques"][0]["end"] == pytest.approx(3.25 + 0.3)


def test_repeticion_se_queda_con_la_ultima(frases):
    palabras = _w("La cifra oficial es") + _w("La cifra oficial es doce", 2.0) + _w("no cuarenta", 4.5) \
        + _w("Lo dice su propia encuesta", 6.0)
    t, av = emparejar(palabras, frases)
    assert t["frases"][0]["start"] == 2.0 and av == []


def test_frase_repetida_completa_se_queda_con_la_ultima(frases):
    palabras = _w("La cifra oficial es doce") + _w("La cifra oficial es doce", 2.5) + _w("no cuarenta", 5.0) \
        + _w("Lo dice su propia encuesta", 6.5)
    t, _ = emparejar(palabras, frases)
    assert t["frases"][0]["start"] == 2.5


def test_frase_faltante_avisa(frases):
    palabras = _w("La cifra oficial es doce") + _w("Lo dice su propia encuesta", 4.0)
    t, av = emparejar(palabras, frases)
    assert av == ["frase B1.2 no encontrada en la toma"]
    assert len(t["frases"]) == 3
    f = t["frases"]
    assert f[0]["end"] <= f[1]["start"] <= f[1]["end"] <= f[2]["start"]


def test_cifras_en_digitos_coinciden_con_palabras():
    fs = [Frase("1", 1, 1, "La tasa es de dos punto seis por ciento", "serio"),
          Frase("1", 1, 2, "No cuarenta", "enfatico")]
    palabras = _w("La tasa es de 2.6%") + _w("No 40.", 3.0)
    t, av = emparejar(palabras, fs)
    assert av == [] and t["frases"][1]["start"] == 3.0


def test_numeros_a_palabras():
    from voz import numero_a_palabras
    assert numero_a_palabras("40") == "cuarenta"
    assert numero_a_palabras("2.6") == "dos punto seis"
    assert numero_a_palabras("12.3") == "doce punto tres"
    assert numero_a_palabras("1500") == "mil quinientos"
    assert numero_a_palabras("21") == "veintiuno"
    assert numero_a_palabras("100") == "cien"
    assert numero_a_palabras("2026") == "dos mil veintiseis"
