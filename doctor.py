#!/usr/bin/env python3
"""reelkit/doctor.py — revisa que todo lo necesario esté instalado y funcionando."""
import importlib
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ok = True


def check(name, cond, fix=""):
    global ok
    print(("  ✓ " if cond else "  ✗ ") + name + ("" if cond or not fix else f"  →  {fix}"))
    ok = ok and cond


print("reelkit doctor")
check(f"Python {sys.version.split()[0]} (≥3.9)", sys.version_info >= (3, 9))
sys.path.insert(0, HERE)
from ffbin import FFMPEG, filtros  # pone ffmpeg-full al frente del PATH si es el que trae libass

check("ffmpeg" + (f" ({FFMPEG})" if FFMPEG else ""), bool(FFMPEG), "brew install ffmpeg")
if FFMPEG:
    f = filtros(FFMPEG)
    check("ffmpeg con libass (subtítulos)", " subtitles " in f,
          "brew install ffmpeg-full  (o brew reinstall ffmpeg)")
    check("ffmpeg con loudnorm", " loudnorm " in f)
    sistema = shutil.which("ffmpeg", path=os.environ["PATH"].split(os.pathsep, 1)[-1]) \
        if "ffmpeg-full" in FFMPEG else None
    if sistema and "ffmpeg-full" not in sistema:
        print(f"  · se usa ffmpeg-full; el ffmpeg del PATH ({sistema}) no trae libass")
for mod, pip in [("yaml", "pyyaml"), ("PIL", "pillow"), ("numpy", "numpy"),
                 ("faster_whisper", "faster-whisper"), ("googleapiclient", "google-api-python-client"),
                 ("google_auth_oauthlib", "google-auth-oauthlib")]:
    try:
        importlib.import_module(mod); check(mod, True)
    except Exception:
        check(mod, False, f"pip install {pip}")
try:
    import cv2
    check(f"OpenCV {cv2.__version__} con CascadeClassifier", hasattr(cv2, "CascadeClassifier"),
          'pip install "opencv-python-headless<5"  (OpenCV 5 quitó los Haar cascades)')
except Exception:
    check("OpenCV", False, 'pip install "opencv-python-headless<5"')
for f in ("Inter-Black.ttf", "Inter-ExtraBold.ttf", "Inter-Bold.ttf"):
    check(f"fuente {f}", os.path.exists(os.path.join(HERE, "fonts", f)))
# Voz (perfil verificación): opcional, no hace fallar al doctor.
pyvoz = os.path.join(HERE, ".venv-voz", "bin", "python")
if os.path.exists(pyvoz):
    r = subprocess.run([pyvoz, "-W", "ignore", "-c",
                        "import chatterbox.mtl_tts, perth, torch; assert perth.PerthImplicitWatermarker; "
                        "print('mps' if torch.backends.mps.is_available() else 'cpu')"],
                       capture_output=True, text=True)
    print(("  ✓ " if r.returncode == 0 else "  ✗ ") + "voz (Chatterbox)"
          + (f" · dispositivo disponible: {r.stdout.strip()}" if r.returncode == 0
             else "  →  bash install.sh  (o --sin-voz si no usarás voz)"))
else:
    print("  · voz (Chatterbox) no instalada: bash install.sh  (opcional, para reels de verificación)")
srv = os.path.join(HERE, "secrets", "servidor.json")
if os.path.exists(srv):
    try:
        sys.path.insert(0, HERE)
        from servidor import Servidor
        st = Servidor(srv).estado()
        check(f"servidor de publicación: canal {st['cuenta']['channel_title']} ({st.get('subidas_hoy', 0)}/{st.get('limite_diario')} hoy)", True)
    except Exception as e:
        check("servidor de publicación (secrets/servidor.json)", False, str(e))
    print("  · con servidor de publicación no hacen falta client_secret.json ni token.json")
check("secrets/client_secret.json (YouTube)", os.path.exists(os.path.join(HERE, "secrets", "client_secret.json")),
      "ver README → YouTube (opcional si no vas a subir)")
check("secrets/token.json (canal autorizado)", os.path.exists(os.path.join(HERE, "secrets", "token.json")),
      "python3 upload.py auth --client secrets/client_secret.json --token secrets/token.json")
print("\nTodo listo." if ok else "\nHay pendientes (✗). Lo de secrets solo hace falta para subir.")
