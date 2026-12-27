---
name: reels-programa-youtube
description: Convierte un programa largo (radio, TV, mañanera o transmisión en video) en reels verticales para YouTube Shorts con reelkit — transcripción local, encuadre al ponente, subtítulos, fichas, censura y miniaturas — y deja la subida programada.
---

# Reels verticales desde un programa largo (reelkit)

## 0. Arranque (cada sesión)
- **Dónde corre:** en la computadora del usuario. Si la conversación está enlazada a su Mac, usa `device_bash` (cada llamada ≤180 s: renderiza 2–3 reels por llamada; los de cámara tardan ~60 s cada uno). Si estás en Claude Code, usa el shell local.
- **Dónde está reelkit:** por defecto `~/reelkit`. Si no está, búscalo (`ls ~/reelkit ~/*/reelkit 2>/dev/null`). Si no existe, indica: `git clone https://github.com/jadrians/reelkit.git ~/reelkit && bash ~/reelkit/install.sh`.
- **Revisa la instalación:** `~/reelkit/.venv/bin/python ~/reelkit/doctor.py`. Usa siempre el Python de `.venv`. Si falla OpenCV: `pip install "opencv-python-headless<5"`.
- **Canal del usuario:** busca un job anterior suyo y reutiliza su bloque `youtube`, `fixes` y `censor`. Si es la primera vez, pregunta en un solo mensaje:
  - nombre del canal y plantilla de descripción (o créala en `plantillas/<canal>.txt` desde `ejemplos/descripcion.txt`);
  - crédito del programa, hashtags y palabras a censurar;
  - cómo sube: si existe `secrets/servidor.json` (servidor de publicación, p. ej. reels.julioperez.mx) usa `--servidor`; si existe `secrets/token.json`, el proyecto de Google propio. Si no tiene ninguno, lo más simple es conectar su canal en https://reels.julioperez.mx/consentimiento, descargar las credenciales y correr `upload.py servidor <archivo>`. Puedes hacer todo lo demás mientras.

## 1. Transcribir y proponer
0. **¿Ya hay transcripción en vivo?** Si la transmisión pasó por splitstream con `en_vivo.py` (ver README → "Transcripción en vivo"), el proyecto es `<proyectos>/mananera_DDMMAA/` y ya trae `programa.mp4` y `transcripcion/` con `cues.json`, `cues.txt` y `palabras.json`. Si existe `transcripcion/LISTO`, no transcribas ni descargues nada: usa `programa.mp4` como `source` y salta al paso 2. Si `en_vivo.py` sigue corriendo (no hay `LISTO`), puedes ir leyendo `cues.txt`, que se actualiza cada minuto, y proponer reels de lo que ya salió. No renderices hasta que exista `programa.mp4`.
1. `transcribe.py <video> <proyecto>/transcripcion/ --vocab "<nombres propios>"`: escribe `cues.json`, `cues.txt` y `palabras.json`. Tarda ~10–15 min por hora de video con large-v3-turbo. Si pasa de 180 s, córrelo en segundo plano con `nohup … > transcripcion/log.txt &` y revisa el log. No lo repitas si ya terminó.
2. `tomas.py <video>`: C = cámara (automático), p/. = pantalla compartida (shot manual). Confírmalo con una hoja de cuadros (ffmpeg + tile, `-nostdin` en bucles), porque un retrato en una diapositiva puede marcarse como C.
3. Si hay varias personas (mañanera, mesa), identifica quién habla con los cintillos de nombre en cuadros. No inventes nombres.
4. Lee `cues.txt` y propone de 6 a 10 reels de 60–100 s en una tabla. Para cada uno: título (3 líneas ≤22 caracteres), tramo, quién habla, gancho (4–12 s), headline (2 líneas con la cifra), fichas (`text:` para leyes y fechas, `rows:` para comparar), cta (pregunta abierta que pida postura), yt_title y yt_summary.
5. Señala cifras dudosas (verifícalas en la web; atribuye las oficiales a su fuente), errores del ponente, nombres mal transcritos y acusaciones contra personas. Las acusaciones van solo en subtítulos y atribuidas, nunca en fichas ni headlines. Espera el visto bueno.

## 2. job.yaml y render
- **Plantilla de fuente:** si el programa es de un tipo con plantilla en `plantillas/fuentes/` (p. ej. `mananera`), empieza el job con `plantilla: <nombre>` y escribe solo lo del día (reels, `youtube.credit`, `youtube.related`, hashtags); la plantilla pone encuadre, estilo, censura, correcciones y la configuración de subida. Lee sus bloques `editorial` y `derivados` antes de proponer reels. `python3 ~/reelkit/plantilla.py job.yaml` muestra el job resuelto. Al transcribir, usa `--plantilla <nombre>` para su vocabulario. Ejemplo: `ejemplos/job_mananera.yaml`.
- Parte del job anterior del usuario o de `ejemplos/job_ejemplo.yaml`. El `at` de las fichas son los segundos relativos al inicio del reel (sin gancho), en el momento en que se dice la cifra; `dur` de 9 a 14.
- **Pantalla compartida:** shot manual de la diapositiva, p. ej. en 1280x720 `{cw: 1200, ch: 600, x0: 40, y0: 0, out_h: 540, top: 860}`. Diapositiva completa: `{fit: true}`.
- **Cámara con cintilla del canal abajo:** recorte fijo arriba de la cintilla, p. ej. `{cw: 640, ch: 520, x0: 340, y0: 80, out_h: 878, top: 640}`. Sin cintilla, automático (`speaker: largest`).
- **Censura** (`censor:` con `words_json: transcripcion/palabras.json`): texto con 4/0 y silencio en el arranque de cada palabra. Escribe yt_title, yt_summary y cta ya con 4/0, y hashtags sin palabras censuradas.
- **Formato visual** (README → "Diseño de los reels"): cada reel recibe uno de 6 formatos (`bandas`, `marco`, `diagonal`, `pie`, `vertical`, `banda_baja`) según lo que se dice; el render imprime `formato: …`. Escribe título y headline pensando en eso: una cifra, una pregunta o una cita entre comillas cambian el formato. Fíjalo con `formato:` en el reel si el automático no encaja; `style: {diseno: clasico}` vuelve al diseño anterior. El logo y el rótulo del canal van en `plantillas/marca/`. Las comillas del headline o del título salen como cita vertical: nunca pongas ahí una acusación.
- `render.py job.yaml --only 1 2 3`. Antes de reexportar, mueve las versiones viejas a `salida_reelkit/_revision/anteriores/`.
- **Verifica** con una sola hoja: 2 cuadros por reel (titular inicial y pregunta final) → mírala. Mide el LUFS solo con audio: `ffmpeg -nostats -vn -i reel.mp4 -af ebur128 -f null - 2>&1 | grep ' I:'` (objetivo −14). Revisa que el headline no tape cifras, caras ni cintillos. Comprueba la energía del audio alrededor de un corte de censura.

## 3. Miniaturas (sin IA)
- `caras.py <video> <proyecto>/salida_reelkit/_check --ranges <tramos de cámara>` → mira `hoja_caras.jpg` y elige un gesto acorde al tema. Usa gestos serios en temas graves, nada de risas ni muecas a media palabra.
- Agrega a cada reel `thumb: {face_t, slide_t, slide_crop: [w, h, x, y]}`, con un recorte sin PIP ni cintilla. Corre `miniaturas.py job.yaml` y revisa la hoja de miniaturas.

## 4. Subida
- Deja `subir_<proyecto>.command`: respalda `uploads.json`, activa `~/reelkit/.venv` y corre `upload.py upload job.yaml --servidor` (o `--token ~/reelkit/secrets/token.json` si usa proyecto propio). Da también la variante `bash <ruta>`.
- Con servidor: el video se sube en partes y se reanuda solo; `schedule` no está disponible (programa con `youtube.schedule` antes de subir). Nunca muestres ni copies el contenido de `secrets/servidor.json`.
- Horas: `schedule {start: auto, every_hours: 2, window: [8, 22]}` publica el primero 2 h después de la hora en punto en que se corra; luego uno cada 2 h dentro de la ventana.
- **Video completo:** si ya existe el video largo del mismo día (p. ej. «Mañanera del Pueblo <fecha>: resumen»), pon su ID en `youtube.related` antes de subir: la descripción lleva «▶ Video completo: <enlace>». La API no fija el campo «Video relacionado» del Short; recuérdale al usuario que lo elija en Studio (o pídelo a Claude con Claude in Chrome).
- Recuerda al usuario: fijar a mano el comentario con la pregunta y revisar Content ID.

## Entrega
Resumen corto: reels con su ruta, miniaturas, comando de subida con las horas de publicación, y lo que el usuario hace a mano.

## Gotchas
- OpenCV 5 rompe la detección (sin CascadeClassifier): `pip install "opencv-python-headless<5"`.
- En bucles `while read` con ffmpeg usa `-nostdin`; si no, ffmpeg se come la lista.
- `ebur128=framelog=quiet` falla en algunas versiones: usa `ebur128` solo y filtra ` I:`.
- La API de Google suele estar bloqueada en sandboxes: la subida la corre el usuario en su Terminal (también con `--servidor` si el sandbox no llega a reels.julioperez.mx).
- Al copiar archivos desde un contenedor a la Mac, espera ~4 s y confirma con grep.
- En la VM de `device_bash` no se puede borrar sin permiso: para limpiar, mueve archivos a `_revision/` en lugar de borrarlos.
