#!/bin/bash
# reelkit — instalador para macOS (Apple Silicon o Intel).
# Uso:  bash install.sh            (instala todo y descarga el modelo large-v3-turbo)
#       bash install.sh --small    (modelo small: más rápido, menos preciso)
set -e
cd "$(dirname "$0")"
MODEL="large-v3-turbo"; [ "$1" = "--small" ] && MODEL="small"

echo "== reelkit: instalación =="
if ! command -v brew >/dev/null; then
  echo "Falta Homebrew. Instálalo con:"
  echo '  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"'
  exit 1
fi
command -v ffmpeg >/dev/null || brew install ffmpeg
# Los scripts usan ffmpeg-full (keg-only, fuera del PATH) si el ffmpeg normal no trae libass: ver ffbin.py
FULL="$(brew --prefix)/opt/ffmpeg-full/bin/ffmpeg"
if ! ffmpeg -hide_banner -filters 2>/dev/null | grep -q " subtitles " \
   && ! "$FULL" -hide_banner -filters 2>/dev/null | grep -q " subtitles "; then
  echo "Tu ffmpeg no trae libass (subtítulos). Instalando ffmpeg-full..."; brew install ffmpeg-full
fi
PY=$(command -v python3.12 || command -v python3.11 || command -v python3)
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || { brew install python@3.12; PY=$(brew --prefix)/bin/python3.12; }

[ -d .venv ] || "$PY" -m venv .venv
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt

echo "Descargando el modelo de whisper ($MODEL), solo la primera vez..."
python3 -c "from faster_whisper import WhisperModel; WhisperModel('$MODEL', device='cpu', compute_type='int8')"

mkdir -p secrets
python3 doctor.py
echo
echo "Listo. Siguiente paso (una sola vez): conectar tu canal de YouTube, ver README.md → 'YouTube'."
