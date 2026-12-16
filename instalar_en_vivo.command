#!/bin/bash
# reelkit — deja la transcripción en vivo programada de lunes a viernes con launchd.
# Uso: doble clic, o  bash ~/reelkit/instalar_en_vivo.command
#      bash ~/reelkit/instalar_en_vivo.command --quitar     (la desprograma)
set -e
cd "$(dirname "$0")"
RK="$(pwd)"
LABEL="mx.reelkit.envivo"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

if [ "$1" = "--quitar" ]; then
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"; echo "Transcripción en vivo desprogramada."; exit 0
fi

[ -f en_vivo.local ] && source en_vivo.local
echo "== reelkit: transcripción en vivo =="
echo "En splitstream: Ajustes → Grabación → encendida, con 'Minutos por segmento' en 1."
echo
read -r -p "Carpeta de grabaciones de splitstream [${GRABACIONES:-recordings/ junto a su base de datos}]: " G
GRABACIONES="${G:-$GRABACIONES}"
GRABACIONES="${GRABACIONES/#\~/$HOME}"
[ -d "$GRABACIONES" ] || { echo "No existe: $GRABACIONES"; exit 1; }
read -r -p "Carpeta donde crear los proyectos [${PROYECTOS:-$HOME/Movies}]: " P
PROYECTOS="${P:-${PROYECTOS:-$HOME/Movies}}"
PROYECTOS="${PROYECTOS/#\~/$HOME}"
read -r -p "Hora de arranque (HH:MM) [${HORA:-07:20}]: " H
HORA="${H:-${HORA:-07:20}}"
mkdir -p "$PROYECTOS"

cat > en_vivo.local <<EOF
GRABACIONES="$GRABACIONES"
PROYECTOS="$PROYECTOS"
HORA="$HORA"
EOF

HH=$((10#${HORA%%:*})); MM=$((10#${HORA##*:}))
DIAS=""
for d in 1 2 3 4 5; do
  DIAS="$DIAS<dict><key>Weekday</key><integer>$d</integer><key>Hour</key><integer>$HH</integer><key>Minute</key><integer>$MM</integer></dict>"
done
mkdir -p "$HOME/Library/LaunchAgents"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$RK/en_vivo.command</string></array>
  <key>StartCalendarInterval</key><array>$DIAS</array>
  <key>StandardOutPath</key><string>$RK/en_vivo.launchd.log</string>
  <key>StandardErrorPath</key><string>$RK/en_vivo.launchd.log</string>
</dict></plist>
EOF
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo
echo "Listo: de lunes a viernes a las $HORA espera la grabación de splitstream y transcribe mientras sale al aire."
echo "Cada día crea $PROYECTOS/mananera_DDMMAA/ (transcripcion/ y, al terminar, programa.mp4)."
echo "Para probarlo ahora:  launchctl kickstart gui/$(id -u)/$LABEL"
