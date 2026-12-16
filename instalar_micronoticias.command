#!/bin/bash
# reelkit — publica solas las micronoticias revisadas (cada 30 min, con launchd).
# Uso: doble clic, o  bash ~/reelkit/instalar_micronoticias.command
#      bash ~/reelkit/instalar_micronoticias.command --quitar     (lo desactiva)
set -e
cd "$(dirname "$0")"
RK="$(pwd)"
LABEL="mx.reelkit.micronoticias"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
WP="/var/www/microfono.mx/htdocs"

if [ "$1" = "--quitar" ]; then
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"; echo "Publicación de micronoticias desactivada."; exit 0
fi

[ -f en_vivo.local ] && source en_vivo.local
PROYECTOS="${PROYECTOS:-/Volumes/data/proyectos}"
echo "== reelkit: micronoticias automáticas =="
[ -f micronoticias.local ] && source micronoticias.local
if [ -z "$MN_SERVIDOR" ]; then
  read -r -p "Servidor de WordPress (usuario@host): " MN_SERVIDOR
  echo "MN_SERVIDOR=\"$MN_SERVIDOR\"" > micronoticias.local
fi
SERVIDOR="$MN_SERVIDOR"
echo "1/3 Probando el acceso al servidor (solo lectura)…"
if ! V=$(ssh -o BatchMode=yes -o ConnectTimeout=20 "$SERVIDOR" "cd $WP && sudo -n -u www-data wp core version"); then
  echo "No se pudo entrar a $SERVIDOR sin contraseña. Autoriza la llave SSH de esta Mac y vuelve a correr esto."; exit 1
fi
echo "    Bien: WordPress $V"
echo "2/3 Notas que publicaría ahora mismo (todavía no publica):"
PROYECTOS="$PROYECTOS" .venv/bin/python micronoticias_auto.py --seco
echo
read -r -p "¿Activar la publicación automática en microfono.mx y Facebook? Las de arriba salen enseguida. [s/N] " R
[ "$R" = "s" ] || [ "$R" = "S" ] || { echo "No se activó nada."; exit 0; }
mkdir -p "$HOME/Library/LaunchAgents"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>-c</string><string>cd "$RK" &amp;&amp; exec .venv/bin/python micronoticias_auto.py</string></array>
  <key>EnvironmentVariables</key><dict><key>PROYECTOS</key><string>$PROYECTOS</string><key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string></dict>
  <key>StartInterval</key><integer>1800</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$RK/micronoticias.launchd.log</string>
  <key>StandardErrorPath</key><string>$RK/micronoticias.launchd.log</string>
</dict></plist>
EOF
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "3/3 Activado: revisa cada 30 minutos. Registro: $RK/micronoticias.launchd.log"
