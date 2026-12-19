from verificacion import validar, bloques_de, fuente_de_cita, linea_de_tiempo


def test_job_valido(job_min):
    assert validar(job_min) == []


def test_falta_fuentes(job_min):
    del job_min["reels"][0]["fuentes"]
    assert any("fuentes" in e for e in validar(job_min))


def test_fuente_sin_url(job_min):
    job_min["reels"][0]["fuentes"][0]["url"] = "inegi"
    assert any("url" in e for e in validar(job_min))


def test_ficha_refutacion_sin_fuente(job_min):
    del job_min["reels"][0]["bloques"][0]["fichas"][0]["fuente"]
    assert any("fuente" in e for e in validar(job_min))


def test_marca_fuera_de_cita(job_min):
    job_min["reels"][0]["bloques"][0]["citas"][0]["marca_at"] = 25
    assert any("marca_at" in e for e in validar(job_min))


def test_limites_bloques_y_citas(job_min):
    b = job_min["reels"][0]["bloques"][0]
    b["citas"] = [b["citas"][0]] * 3
    assert any("citas" in e for e in validar(job_min))
    job_min["reels"][0]["bloques"] = [dict(b, citas=b["citas"][:1])] * 4
    assert any("bloques" in e for e in validar(job_min))


def test_cita_singular_y_fuente_propia(job_min):
    b = job_min["reels"][0]["bloques"][0]
    b["cita"] = dict(b.pop("citas")[0], source="marzo.mp4")
    (blq,) = bloques_de(job_min["reels"][0])
    assert fuente_de_cita(job_min, blq["citas"][0])[0] == "marzo.mp4"
    assert validar(job_min) == []


def test_linea_de_tiempo(job_min):
    segs = linea_de_tiempo(job_min["reels"][0], 3.0, [[10.0]], [12.5], 5.0)
    assert [s.tipo for s in segs] == ["gancho", "cita", "respuesta", "cierre"]
    assert [s.inicio for s in segs] == [0.0, 3.0, 13.0, 25.5]


def test_otro_perfil_no_se_valida():
    assert validar({"reels": [{"id": 1}]}) == []
