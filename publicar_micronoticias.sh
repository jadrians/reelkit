#!/bin/bash
# reelkit/publicar_micronoticias.sh — publica en WordPress las notas que preparó micronoticias.py.
# Se corre EN EL SERVIDOR de WordPress (necesita wp-cli y python3):
#   scp <proyecto>/micronoticias/* servidor:/tmp/mn/ && scp publicar_micronoticias.sh servidor:/tmp/
#   ssh servidor 'bash /tmp/publicar_micronoticias.sh /tmp/mn 1 2 3'
# Ajustes por variables de entorno:
#   WP_DIR (/var/www/microfono.mx/htdocs) · WP_USER (www-data) · MN_AUTOR (3) · MN_CATEGORIA (930) · MN_ETIQUETA (micronoticias)
# Orden: borrador → imagen destacada y formato video → publicar → fecha de YouTube. La imagen va antes de
# publicar porque los plugins que comparten en redes al publicar (p. ej. Voceador) la usan.
# Si ya existe una nota con el mismo video de YouTube, no se duplica.
set -e
D=${1:?uso: publicar_micronoticias.sh <dir> <id...>}; shift
cd "${WP_DIR:-/var/www/microfono.mx/htdocs}"
W="sudo -u ${WP_USER:-www-data} wp"
AUTOR=${MN_AUTOR:-3}; CAT=${MN_CATEGORIA:-930}; TAG=${MN_ETIQUETA:-micronoticias}
sudo chmod -R a+rX "$D"
campo() { python3 -c "import json,sys;v=json.load(open(sys.argv[1])).get(sys.argv[2]);print(v or '')" "$D/$1.json" "$2"; }
for i in "$@"; do
  T=$(campo $i titulo); X=$(campo $i extracto); FE=$(campo $i fecha); FG=$(campo $i fecha_gmt); YT=$(campo $i youtube)
  VID=${YT##*/}
  BUSCA=$(printf %s "$VID" | sed 's/^-*//')  # un guion inicial significaría "excluir" en la búsqueda de WordPress
  YA=$($W post list --post_type=post --post_status=any --s="$BUSCA" --format=ids 2>/dev/null)
  if [ -n "$YA" ]; then echo "$i ya existe (post $YA), no se duplica"; continue; fi
  python3 -c "import json,sys;open(sys.argv[2],'w').write(json.load(open(sys.argv[1]))['contenido'])" "$D/$i.json" "$D/$i.html"
  N=$(python3 -c "import re,unicodedata,sys;t=unicodedata.normalize('NFKD',sys.argv[1]).encode('ascii','ignore').decode().lower();print(re.sub(r'[^a-z0-9]+','-',t).strip('-')[:70])" "$T")
  cp "$D/$i.jpg" "$D/$N.jpg"; sudo chmod a+r "$D/$i.html" "$D/$N.jpg"
  P=$($W post create "$D/$i.html" --post_type=post --post_status=draft --post_author=$AUTOR --post_title="$T" --post_excerpt="$X" --post_category=$CAT --tags_input=$TAG --porcelain 2>/dev/null)
  M=$($W media import "$D/$N.jpg" --post_id=$P --title="$T" --alt="$T" --featured_image --porcelain 2>/dev/null)
  $W post term set $P post_format post-format-video >/dev/null 2>&1
  $W post update $P --post_status=publish >/dev/null 2>&1
  # La fecha se pone después de publicar: al pasar de borrador a publicada WordPress la reemplaza por la actual.
  [ -n "$FE" ] && $W post update $P --post_date="$FE" --post_date_gmt="$FG" >/dev/null 2>&1
  echo "$i post=$P fecha=$($W post get $P --field=post_date 2>/dev/null) media=$M $($W post get $P --field=url 2>/dev/null)"
done
