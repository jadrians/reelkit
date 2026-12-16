"""reelkit/ffbin.py — elige el ffmpeg con libass (subtítulos).

Homebrew instala `ffmpeg-full` como keg-only: no lo enlaza en el PATH, así que `ffmpeg` sigue
siendo el de la fórmula `ffmpeg`, que puede no traer libass. Al importar este módulo, si el ffmpeg
del PATH no tiene el filtro `subtitles` y hay un ffmpeg-full que sí, su carpeta se pone al frente
del PATH de este proceso; los subprocess que llaman a "ffmpeg"/"ffprobe" usan entonces ese.
"""
import os
import shutil
import subprocess

CANDIDATOS = ["/opt/homebrew/opt/ffmpeg-full/bin", "/usr/local/opt/ffmpeg-full/bin"]


def filtros(ffmpeg):
    try:
        return subprocess.run([ffmpeg, "-hide_banner", "-filters"], capture_output=True,
                              text=True, timeout=20).stdout
    except Exception:
        return ""


def tiene_libass(ffmpeg):
    return " subtitles " in filtros(ffmpeg)


def elegir():
    """Devuelve la ruta del ffmpeg que usarán los scripts (o None) y ajusta el PATH si hace falta."""
    actual = shutil.which("ffmpeg")
    if actual and tiene_libass(actual):
        return actual
    for d in CANDIDATOS:
        exe = os.path.join(d, "ffmpeg")
        if os.access(exe, os.X_OK) and tiene_libass(exe):
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
            return exe
    return actual


FFMPEG = elegir()
