import json, re, wave
import pytest
from guion import Frase
import voz
from verificacion import validar
from upload import es_sintetico, description


def _wav(path, segs, sr=48000):
    """segs: [(dur, amplitud)] → WAV mono s16 (tonos cuadrados o silencio)."""
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        for d, a in segs:
            n = int(d * sr)
            w.writeframes(b"".join(int(a * (1 if (i // 50) % 2 else -1)).to_bytes(2, "little", signed=True)
                                   for i in range(n)))


def test_compactar_quita_tropiezos(tmp_path):
    # toma: frase1 (0-1), tropiezo (1-2.5), frase2 (2.5-3.5), bloque 2 (4-5)
    toma = tmp_path / "toma.wav"
    _wav(toma, [(1, 8000), (1.5, 3000), (1, 8000), (0.5, 0), (1, 8000)])
    fs = [Frase("1", 1, 1, "uno", "neutral"), Frase("1", 1, 2, "dos", "neutral"), Frase("1", 2, 1, "tres", "neutral")]
    t = {"motor": "toma", "audio": str(toma), "frases": [
        {"bloque": 1, "idx": 1, "start": 0.0, "end": 1.0, "texto": "uno"},
        {"bloque": 1, "idx": 2, "start": 2.5, "end": 3.5, "texto": "dos"},
        {"bloque": 2, "idx": 1, "start": 4.0, "end": 5.0, "texto": "tres"}], "bloques": []}
    c = voz.compactar(str(toma), t, fs, str(tmp_path / "toma_limpia.wav"))
    f = c["frases"]
    assert f[1]["start"] - f[0]["end"] < 0.5          # el tropiezo de 1.5 s ya no está
    assert c["bloques"][1]["start"] >= c["bloques"][0]["end"] + 0.5 - 1e-3
    assert voz.duracion(str(tmp_path / "toma_limpia.wav")) == pytest.approx(c["bloques"][-1]["end"], abs=0.05)
    assert c["audio"].endswith("toma_limpia.wav")


def test_validar_exige_file(job_min):
    del job_min["reels"][0]["file"]
    assert any("file" in e for e in validar(job_min))


def test_pregunta_sin_terminal_pide_synthetic(tmp_path):
    o = tmp_path / "salida"; o.mkdir()
    (o / "V.json").write_text(json.dumps({"voz": "clon"}))
    def sin_stdin(_):
        raise EOFError
    with pytest.raises(SystemExit, match="synthetic"):
        es_sintetico({"file": "V", "final": "x.mp4"}, str(o), preguntar=sin_stdin)


def test_cta_vacio_sigue_suprimiendo_la_del_job(tmp_path):
    d = description({"cta": "¿Pregunta del job?"}, {"id": 1, "cta": None, "yt_summary": "R"}, str(tmp_path))
    assert "Pregunta del job" not in d


def test_guion_con_palabras_censuradas_avisa():
    job = {"censor": {"words": [r"narco\w*"]}}
    fs = [Frase("1", 1, 1, "Los narcos no son el tema", "serio"), Frase("1", 1, 2, "Otra cosa", "serio")]
    assert voz.censuradas_en_guion(job, fs) == ["B1.1: narcos"]
