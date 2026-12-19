from velorn import plan_velorn

TIEMPOS = {"duracion": 20.0, "fps": 30, "pistas": {
    "V1": [{"archivo": "01_gancho.mp4", "inicio": 0.0, "dur": 2.0},
           {"archivo": "06_fondo_respuesta_b1.mp4", "inicio": 2.0, "dur": 4.0}],
    "V2": [{"archivo": "04_ficha_b1_1.png", "inicio": 2.5, "dur": 3.0}],
    "A1": [{"archivo": "01_gancho.mp4", "inicio": 0.0, "dur": 2.0}],
    "A2": [{"archivo": "05_voz_b1.wav", "inicio": 2.0, "dur": 4.0}]}}


def test_plan_importa_cada_archivo_una_vez():
    p = plan_velorn(TIEMPOS)
    assert p["importar"] == ["01_gancho.mp4", "06_fondo_respuesta_b1.mp4", "04_ficha_b1_1.png", "05_voz_b1.wav"]


def test_plan_coloca_v1_con_audio_solo_si_esta_en_a1():
    p = plan_velorn(TIEMPOS)["colocar"]
    g = next(c for c in p if c["archivo"] == "01_gancho.mp4")
    f = next(c for c in p if c["archivo"] == "06_fondo_respuesta_b1.mp4")
    assert (g["pista"], g["audio"], f["audio"]) == ("V1", True, False)
    assert not any(c["pista"] == "A1" for c in p)


def test_plan_graficos_y_voz():
    p = plan_velorn(TIEMPOS)["colocar"]
    assert {"archivo": "04_ficha_b1_1.png", "pista": "V2", "inicio": 2.5, "dur": 3.0, "audio": False} in p
    assert {"archivo": "05_voz_b1.wav", "pista": "A2", "inicio": 2.0, "dur": 4.0, "audio": True} in p
