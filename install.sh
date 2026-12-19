#!/bin/bash
# reelkit — instalador para macOS (Apple Silicon o Intel).
# Uso:  bash install.sh            (instala todo y descarga el modelo large-v3-turbo)
#       bash install.sh --small    (modelo small: más rápido, menos preciso)
#       bash install.sh --sin-voz  (sin Chatterbox: el perfil verificación sin clon de voz)
set -e
cd "$(dirname "$0")"
MODEL="large-v3-turbo"; VOZ=1
for arg in "$@"; do
  case "$arg" in
    --small) MODEL="small" ;;
    --sin-voz) VOZ=0 ;;
  esac
done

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

# Voz (perfil verificación): Chatterbox en un entorno aparte con Python 3.11, porque torch
# fija versiones que chocarían con faster-whisper/numpy en .venv.
if [ "$VOZ" = "1" ]; then
  PY311=$(command -v python3.11 || true)
  if [ -z "$PY311" ]; then brew install python@3.11; PY311="$(brew --prefix)/bin/python3.11"; fi
  [ -d .venv-voz ] || "$PY311" -m venv .venv-voz
  .venv-voz/bin/python -m pip install -q --upgrade pip
  .venv-voz/bin/python -m pip install -q -r requirements-voz.txt
  echo "Descargando el modelo de voz (Chatterbox Multilingual), solo la primera vez..."
  .venv-voz/bin/python -W ignore -c "import voz_chatterbox as v; v.ckpt_es_mx()"   # español de México/Latam (~3 GB)
fi

mkdir -p secrets voces
python3 doctor.py
echo
echo "Listo. Siguiente paso (una sola vez): conectar tu canal de YouTube, ver README.md → 'YouTube'."
