#!/bin/bash
# Actualiza reelkit desde GitHub: baja los cambios, instala dependencias nuevas y revisa la instalación.
# Uso: doble clic, o  bash ~/reelkit/actualizar.command
set -e
cd "$(dirname "$0")"
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "Tienes cambios locales sin subir:"; git status --short --untracked-files=no
  echo "Súbelos primero (git add -A && git commit -m '...' && git push) o guárdalos con git stash."; exit 1
fi
git pull --ff-only
source .venv/bin/activate
pip install -q -r requirements.txt
python3 doctor.py
echo; echo "reelkit actualizado: $(git log -1 --format='%h %s (%cr)')"
