#!/bin/bash
# reelkit — transcribe en vivo la sesión que está grabando splitstream.
# Uso: doble clic, o  bash ~/reelkit/en_vivo.command [carpeta_grabaciones] [carpeta_proyectos]
# Sin argumentos usa lo que guardó instalar_en_vivo.command en en_vivo.local.
# Crea <proyectos>/mananera_DDMMAA/ con transcripcion/ y, al terminar, programa.mp4.
cd "$(dirname "$0")"
[ -f en_vivo.local ] && source en_vivo.local
GRABACIONES="${1:-$GRABACIONES}"
PROYECTOS="${2:-${PROYECTOS:-$HOME/Movies}}"
PLANTILLA="${PLANTILLA:-mananera}"   # plantillas/fuentes/<nombre>.yaml: aporta el vocabulario
VOCAB="${VOCAB:-}"                   # nombres extra, además de los de la plantilla
if [ -z "$GRABACIONES" ]; then
  echo "Falta la carpeta de grabaciones de splitstream. Corre primero: bash ~/reelkit/instalar_en_vivo.command"; exit 1
fi
# Si los proyectos están en un disco de /Volumes, revisa que esté montado:
# sin esto, mkdir -p crearía la carpeta en el disco interno.
case "$PROYECTOS" in
  /Volumes/*)
    VOL="/Volumes/$(echo "$PROYECTOS" | cut -d/ -f3)"
    if ! /sbin/mount | grep -q " on $VOL ("; then
      echo "$(date +%H:%M:%S) ERROR: el disco $VOL no está montado; no se transcribe hoy."
      /usr/bin/osascript -e "display notification \"El disco $VOL no está montado\" with title \"reelkit: transcripción en vivo detenida\"" 2>/dev/null
      exit 1
    fi ;;
esac
PROY="$PROYECTOS/mananera_$(date +%d%m%y)"
mkdir -p "$PROY/transcripcion"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
source .venv/bin/activate
python3 en_vivo.py --grabaciones "$GRABACIONES" --proyecto "$PROY" --plantilla "$PLANTILLA" --vocab "$VOCAB" 2>&1 | tee -a "$PROY/transcripcion/log.txt"
