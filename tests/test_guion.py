from guion import leer_guion, frases_de, parametros, texto_limpio

EJEMPLO = """# Guion (notas que se ignoran)
## Reel 1
### Bloque 1
[serio] La cifra oficial del INEGI es doce punto tres por ciento.
[pausa 0.8]
[enfático] No cuarenta.
### Bloque 2
Y eso lo dice su propia encuesta.
[pausa]
## Reel 2
### Bloque 1
[irónico] Otra vez.
"""


def _g(tmp_path, txt=EJEMPLO):
    p = tmp_path / "guion.md"
    p.write_text(txt, encoding="utf-8")
    return leer_guion(str(p))


def test_lee_bloques_e_intenciones(tmp_path):
    fs = frases_de(_g(tmp_path), 1)
    assert [(f.bloque, f.idx, f.intencion) for f in fs] == [(1, 1, "serio"), (1, 2, "enfatico"), (2, 1, "neutral")]
    assert fs[0].pausa_despues == 0.8 and fs[0].reel == "1"
    assert fs[1].texto == "No cuarenta."


def test_pausa_default(tmp_path):
    fs = frases_de(_g(tmp_path), 1)
    assert fs[2].pausa_despues == 0.6


def test_reels_separados(tmp_path):
    assert [f.texto for f in frases_de(_g(tmp_path), "2")] == ["Otra vez."]


def test_parametros():
    assert parametros("Enfático") == (0.7, 0.3)
    assert parametros("??") == (0.5, 0.5)


def test_texto_limpio(tmp_path):
    t = texto_limpio(frases_de(_g(tmp_path), 1))
    assert "[" not in t and "No cuarenta." in t
