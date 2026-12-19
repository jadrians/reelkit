import copy, os, sys
import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

JOB_MIN = {
    "perfil": "verificacion",
    "source": "programa.mp4",
    "transcript": "transcripcion/cues.json",
    "output_dir": "salida_reelkit",
    "reels": [{
        "id": 1,
        "file": "Verif 1 - Prueba",
        "title": "LA CIFRA\nNO ES\n40%",
        "bloques": [{
            "citas": [{"start": 10, "end": 20, "marca_at": 15, "palabras": ["40%"]}],
            "respuesta": {"dur": 12},
            "fichas": [{"frase": 1, "dur": 9, "dicho": "40%", "real": "12.3%",
                        "fuente": "INEGI · ENOE 3T 2026"}],
        }],
        "cierre": {"veredicto": "La cifra oficial es 12.3%, no 40%.", "cta": "¿Tú qué cifra conocías?"},
        "fuentes": [{"nombre": "INEGI", "url": "https://inegi.org.mx", "fecha": "2026"}],
    }],
}


@pytest.fixture
def job_min():
    return copy.deepcopy(JOB_MIN)


# ------------------------------------------------------------ video de prueba (Task 7+)
import json, subprocess, yaml


def _ff(*args):
    subprocess.run(["ffmpeg", "-y", "-nostdin", "-loglevel", "error", *args], check=True)


GUION = """## Reel 1
### Bloque 1
[serio] La cifra oficial es doce punto tres.
[pausa 0.4]
[enfático] No cuarenta.
### Bloque 2
Lo dice su propia encuesta.
## Reel 2
### Bloque 1
Otra respuesta.
"""


@pytest.fixture
def job_video(tmp_path):
    """Carpeta de proyecto con programa.mp4 (1280x720@30), marzo.mp4 (640x360@25), cues, guion y job."""
    _ff("-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=30", "-f", "lavfi",
        "-i", "sine=frequency=440:duration=30", "-shortest", "-c:v", "libx264", "-preset", "ultrafast",
        "-c:a", "aac", str(tmp_path / "programa.mp4"))
    _ff("-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=20", "-f", "lavfi",
        "-i", "sine=frequency=330:duration=20", "-shortest", "-c:v", "libx264", "-preset", "ultrafast",
        "-c:a", "aac", str(tmp_path / "marzo.mp4"))
    (tmp_path / "transcripcion").mkdir()
    cues = [{"start": 2.0, "end": 5.0, "text": "esto es una prueba de cita"},
            {"start": 5.0, "end": 8.0, "text": "el desempleo subió un 40% este año"},
            {"start": 8.0, "end": 12.0, "text": "y lo digo con toda claridad"}]
    (tmp_path / "transcripcion" / "cues.json").write_text(json.dumps(cues), encoding="utf-8")
    (tmp_path / "guion.md").write_text(GUION, encoding="utf-8")
    job = copy.deepcopy(JOB_MIN)
    job.update({"guion": "guion.md", "voz": {"motor": "prueba"}, "snap": False})
    r = job["reels"][0]
    r["shots"] = [{"from": 0, "to": 60, "fit": True}]
    r["gancho"] = {"start": 6.0, "end": 8.0}
    b1 = r["bloques"][0]
    b1["citas"] = [{"start": 4.0, "end": 9.0, "marca_at": 6.5, "palabras": ["40%"]}]
    r["bloques"].append({"citas": [{"start": 2.0, "end": 5.0}], "respuesta": {"dur": 4},
                         "fichas": [{"frase": 1, "dur": 3, "title": "DATO", "text": ["Línea"]}]})
    (tmp_path / "job.yaml").write_text(yaml.safe_dump(job, allow_unicode=True), encoding="utf-8")
    return tmp_path, job


def probe_info(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate:format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    s = d["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    return s["width"], s["height"], round(int(num) / int(den)), float(d["format"]["duration"])
