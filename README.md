# reelkit

Convierte un programa horizontal (radio, TV, transmisión en vivo) en reels verticales 1080x1920 listos para YouTube Shorts: zoom al ponente, subtítulos con la palabra actual resaltada, fichas y gráficas, gancho inicial, pregunta final, censura de palabras sensibles, miniaturas y subida programada.

Todo corre local con Python + ffmpeg + faster-whisper. No necesita editor de video ni servicios de pago.

## Para equipos: alta en 3 pasos

1. **Código abierto:** licencia MIT (ver `LICENSE`). Úsalo, cámbialo y despliégalo donde quieras.
2. **Instalar** (macOS, Apple Silicon o Intel):
   ```bash
   git clone https://github.com/jadrians/reelkit.git ~/reelkit
   bash ~/reelkit/install.sh          # o --small (whisper ligero) / --sin-voz (sin clon de voz)
   ```
   Revisa Homebrew, ffmpeg con libass, crea `.venv`, instala dependencias, descarga el modelo de whisper y corre `doctor.py`.
3. **Claude:** instala el skill para que Claude haga el flujo por ti.
   - **Claude Code:**
     ```
     /plugin marketplace add jadrians/reelkit
     /plugin install reelkit@jadrians
     ```
   - **Claude (app o web):** comprime la carpeta `skills/reels-programa-youtube/` en un .zip y súbela en Configuración → Capacidades → Skills. Para que Claude trabaje en tus archivos, conecta tu computadora desde la app de escritorio con las carpetas `~/reelkit` y la de tus videos.

### Cada equipo configura su canal
- **YouTube:** dos opciones, ambas con los secretos en `secrets/`, que nunca se sube:
  - **Servidor de publicación (recomendado):** conectas tu canal en https://reels.julioperez.mx y descargas un archivo de credenciales. No necesitas proyecto de Google. Ver [Servidor de publicación](#servidor-de-publicación-sin-proyecto-de-google).
  - **Proyecto de Google propio:** ver [YouTube](#youtube-una-sola-vez-por-canal).
- **Plantilla de descripción:** copia `ejemplos/descripcion.txt` a `plantillas/<tu_canal>.txt` y apúntala en `youtube.channel_template` del job.
- **Palabras a censurar, crédito, hashtags y horario:** en el `job.yaml` de cada programa (ver `ejemplos/job_ejemplo.yaml`).

### Actualizar
```bash
cd ~/reelkit && git pull && bash install.sh
```
En Claude Code: `/plugin marketplace update jadrians`.

## Flujo por programa

Crea una carpeta por programa con el video adentro y trabaja desde ahí (`source ~/reelkit/.venv/bin/activate`):

| Paso | Comando | Resultado |
|---|---|---|
| 1. Transcribir | `python3 ~/reelkit/transcribe.py programa.mp4 transcripcion/` | `cues.json`, `cues.txt`, `palabras.json` |
| 2. Mapa de tomas | `python3 ~/reelkit/tomas.py programa.mp4` | qué tramos son cámara y cuáles pantalla |
| 3. Elegir reels | leer `cues.txt` y escribir `job.yaml` (ver `ejemplos/job_ejemplo.yaml`) | |
| 4. Render | `python3 ~/reelkit/render.py job.yaml --only 1 2 3` | `salida_reelkit/<file>.mp4` (~30–60 s por reel) |
| 5. Caras | `python3 ~/reelkit/caras.py programa.mp4 salida_reelkit/_check --ranges 0-130,2300-3600` | `hoja_caras.jpg` para elegir gestos |
| 6. Miniaturas | `python3 ~/reelkit/miniaturas.py job.yaml` | `miniaturas/Miniatura - <file>.jpg` |
| 7. Subir | `python3 ~/reelkit/upload.py upload job.yaml --servidor` (o `--token ~/reelkit/secrets/token.json`) | privados con fecha de publicación |

Con el skill instalado, basta con pedirle a Claude: *"Haz reels verticales de ~/Movies/programa_0212/programa.mp4"*. Propone los reels, espera tu visto bueno, renderiza, verifica y deja el comando de subida.

### Plantillas de fuente

Para programas que se repiten (la mañanera, una conferencia semanal), una plantilla en `plantillas/fuentes/<nombre>.yaml` guarda el contexto fijo: vocabulario para la transcripción, encuadre, estilo, censura, correcciones de nombres, configuración de YouTube, y como referencia los derechos de la fuente, las reglas editoriales y las piezas que salen. El `job.yaml` del día solo nombra la plantilla y agrega lo propio:

```yaml
plantilla: mananera
source: programa.mp4
transcript: transcripcion/cues.json
youtube: {credit: "Fragmento de la Mañanera del Pueblo (19/12/2026).", related: "<ID del resumen>"}
reels: [...]
```

- **Fusión:** lo que diga el job gana. Los diccionarios se combinan; las listas se reemplazan completas (una lista `censor.words` en el job sustituye a la de la plantilla). Para quitar un valor heredado, ponlo en `null`.
- **Herencia:** `hereda: en_vivo_gobierno` parte de otra plantilla. `mananera` extiende `en_vivo_gobierno`.
- **Idioma:** `transcripcion.idioma` en la plantilla (`es` por defecto, `en`, `pt`… o `auto`). `--lang` lo cambia para un programa. Con un idioma fijo whisper transcribe mejor; `auto` decide con los primeros 30 s de cada archivo (en vivo, de cada segmento de un minuto), así que no sirve para alternar idiomas dentro del mismo tramo. `transcribe.py` deja el idioma detectado en `transcripcion/idioma.json`. La lista de censura y las correcciones son por idioma: una plantilla en inglés debe traer las suyas.
- **Vocabulario:** `transcribe.py … --plantilla mananera` y `en_vivo.py --plantilla mananera` (por defecto en `en_vivo.command`; cámbialo con `PLANTILLA=` en `en_vivo.local`). `--vocab` agrega nombres extra.
- **Trazabilidad:** el job resuelto lleva `_plantilla: {nombre, version, linaje}`. Sube `version` cuando cambies una plantilla.
- **Revisar:** `python3 ~/reelkit/plantilla.py` lista las plantillas, `plantilla.py mananera` muestra una y `plantilla.py job.yaml` el job ya resuelto.

Ejemplo completo: `ejemplos/job_mananera.yaml`.

### Diseño de los reels: 6 formatos

`render.py` dibuja los gráficos con `formatos.py` (`style.diseno: ac`, el valor por defecto): paleta tinta `#0B0F17`, papel `#F3EEE3`, coral `#FF4B2B` (cifras y palabra resaltada) y amarillo `#FFD60A` (ondas, filos y etiquetas); Anton para títulos, Archivo Black en itálica para el headline e Inter para subtítulos y fichas. Hay seis formatos y cada reel recibe uno según lo que se dice:

| Formato | Cómo se ve | Cuándo lo elige |
|---|---|---|
| `bandas` | banda ondulada arriba con el título y otra abajo | cifra protagonista (%, $, millones, récord) |
| `marco` | la toma dentro de un marco papel, fecha en vertical | Corte, Congreso, leyes, reformas; citas |
| `diagonal` | banda amarilla inclinada arriba, headline inclinado abajo | preguntas; cifras |
| `pie` | foto arriba, titular en itálica sobre papel ondulado abajo | personas, derechos, libertad, salud |
| `vertical` | columna de tinta a la izquierda con el título girado | fechas, plazos, calendarios |
| `banda_baja` | banda de tinta abajo con el título y la cita en vertical | una cita entre comillas en el headline o el título |

La elección mira el título y el headline (y, en segundo plano, `yt_title`, `yt_summary` y las fichas), no repite el mismo formato dos veces seguidas y reparte entre los seis. Para fijarlo a mano: `formato: diagonal` en el reel. Para volver al diseño anterior (franja roja): `style: {diseno: clasico}`. Cada formato acomoda la cara, las fichas y los subtítulos para que no se encimen con sus gráficos. La cita vertical de `banda_baja` solo sale de texto entre comillas del headline o del título, nunca del `yt_title`.

Logo y rótulo de tu canal: `plantillas/marca/` (ver `plantillas/marca/LEEME.md`; no se suben al repositorio).

### Desde un video de YouTube (prompt para Claude)

reelkit no descarga videos: este prompt le pide a Claude que lo baje con `yt-dlp` y siga el skill. Cambia lo que está entre `< >`:

```
Haz reels verticales con reelkit a partir de este video de YouTube:
<URL del video>

1. Descarga
- Crea la carpeta ~/Movies/<nombre_proyecto>/ y baja ahí el video como programa.mp4
  con yt-dlp (mejor calidad hasta 1080p, mp4, con audio). Si yt-dlp no está, instálalo
  con brew.
- Anota el ID del video original: lo usaremos como "video completo".

2. Análisis (sigue la guía reels-programa-youtube)
- Transcribe con transcribe.py. Nombres propios para el vocabulario: <nombres, siglas>.
- Detecta tomas y quién habla. Enfoca a: <persona o conductor>.
- Propón <N> reels de 60–100 s con los momentos más fuertes. Para cada uno: inicio y fin,
  título de 3 líneas, yt_title, yt_summary, y una gráfica solo si dicen cifras.
- Reglas editoriales: <p. ej. no agregar "según X", no sacar frases de contexto>.
- Detente y espera mi visto bueno antes de renderizar.

3. Render y revisión
- Renderiza los reels que apruebe y muéstrame una hoja de cuadros para revisarlos.

4. Subida (cuando te diga "sube")
- Canal: <canal>, por el servidor (--servidor, secrets/servidor.json).
- Privacidad: <private | unlisted | public>. Programación: <p. ej. uno cada 2 h desde
  mañana a las 8:00, ventana 8–22, o "sin programar">.
- Pon el video original en youtube.related para que la descripción lleve el enlace
  «▶ Video completo».
- Usa la plantilla de descripción del canal.
- Al terminar, dame la lista de enlaces de Studio y recuérdame fijar el comentario,
  elegir el video relacionado en Studio y revisar Content ID.
```

- **Derechos:** baja solo videos propios, de dominio público (p. ej. conferencias de gobierno) o con permiso. Bajar videos ajenos va contra los términos de YouTube y los recortes pueden recibir reclamos de Content ID.
- Las dos pausas ("espera mi visto bueno" y "cuando te diga sube") evitan publicar sin revisar. Para correrlo de principio a fin, quítalas y deja la privacidad en `private`.
- Si es una mañanera con video resumen del mismo día, agrega: "el video completo es <URL del resumen>".

### Reels de verificación (refutar datos imprecisos)

Perfil `perfil: verificacion` (skill `reels-verificacion`): cita al personaje, marca el dato impreciso con un sello «✗ DATO IMPRECISO», responde con **tu voz** y fichas DICHO → REAL con su fuente, y termina con veredicto y pregunta.

| Paso | Comando | Resultado |
|---|---|---|
| Muestra de voz (una vez) | `python3 ~/reelkit/voz.py referencia mi_voz.wav --nombre yo` | `voces/yo.wav` (10–30 s) |
| Análisis y guion | Claude: `analisis.md` (fuentes) y `guion.md` (ver `ejemplos/guion_verificacion.md`) | tú apruebas |
| Voz clonada | `python3 ~/reelkit/voz.py job.yaml` | `voz/<id>/respuesta.wav` |
| Vista previa | `python3 ~/reelkit/render.py job.yaml` | `salida_reelkit/_previa/<file>.mp4` (no se sube) |
| Tu grabación | `python3 ~/reelkit/render.py job.yaml --only 1 --voz toma.wav` | corte + `para_editar/<file>/` |
| Velorn | `python3 ~/reelkit/velorn.py "para_editar/<file>"` (Velorn abierto) | proyecto con pistas V1, V2, A1, A2 |
| Subida | `upload.py upload job.yaml --servidor` (sube `final:` si lo pones) | con fuentes y declaración de voz sintética si aplica |

Job de ejemplo: `ejemplos/job_verificacion.yaml`. La voz usa Chatterbox (local, gratis) con el modelo de español de México/Latam en `.venv-voz`; `bash install.sh --sin-voz` lo salta (la respuesta queda como hueco para grabar).

### Transcripción en vivo (con splitstream)

Si la transmisión pasa por [splitstream](https://github.com/aprendomx/splitstream), `en_vivo.py` transcribe mientras sale al aire: al cortar la señal ya tienes la transcripción y el video, sin descargar nada.

1. En splitstream: **Ajustes → Grabación** encendida, con **Minutos por segmento** en 1. Funciona igual con OBS o con la fuente por URL, y aguanta los cambios al respaldo.
2. Una sola vez: `bash ~/reelkit/instalar_en_vivo.command`. Te pide la carpeta `recordings/` de splitstream, dónde crear los proyectos y la hora, y lo deja programado de lunes a viernes con launchd.
3. Cada día crea `<proyectos>/mananera_DDMMAA/`. Mientras transmites, `transcripcion/cues.txt` se actualiza cada minuto. Al terminar la sesión une los segmentos en `programa.mp4`, deja `transcripcion/LISTO` y avisa con una notificación.

A mano: `bash ~/reelkit/en_vivo.command`, o `python3 ~/reelkit/en_vivo.py --grabaciones <recordings> --proyecto <carpeta>`. Si se interrumpe, vuelve a correrlo y reanuda. Usa la mitad de los núcleos (`--hilos`) para no estorbarle a splitstream.

### Subcomandos de upload.py
- `servidor <archivo.json>`: instala las credenciales del servidor de publicación.
- `thumbs job.yaml`: asigna miniaturas a videos ya subidos (también con `--servidor`).
- `schedule job.yaml`: reprograma fechas de publicación (solo con proyecto de Google propio).
- Aceptan `--only` y `--dry-run`. `uploads.json` evita subir dos veces.

### Si usas Velorn
`cues.py` convierte la salida de `get_caption_status` de Velorn a `cues.json`, y `alinear.py` saca tiempos por palabra solo de los tramos del job. Con `transcribe.py` ya no hacen falta.

## Servidor de publicación (sin proyecto de Google)

Un servidor como https://reels.julioperez.mx guarda la autorización de YouTube de cada canal y
le da a cada uno su propia clave. reelkit sube por ahí con la biblioteca estándar de Python (sin
las bibliotecas de Google). Cada clave solo publica en su canal, así que varios equipos usan el
mismo servidor sin verse ni interferir entre sí.

1. Entra a https://reels.julioperez.mx/consentimiento y autoriza la cuenta (o cuenta de marca)
   dueña del canal. Si tienes varios canales, conecta cada uno.
2. En el panel pulsa **Descargar credenciales** (`reelkit-servidor-<canal>.json`).
3. Instálalo y pruébalo:
   ```bash
   python3 ~/reelkit/upload.py servidor ~/Downloads/reelkit-servidor-<canal>.json
   ```
   Queda en `secrets/servidor.json`, con permisos 600.
4. Sube con `--servidor`, o pon `via: servidor` en el bloque `youtube` del job:
   ```bash
   python3 ~/reelkit/upload.py upload job.yaml --servidor
   python3 ~/reelkit/upload.py upload job.yaml --servidor secrets/otro_canal.json   # otro canal
   ```

Notas:
- Los videos van en partes de 32 MB (Cloudflare limita cada petición a 100 MB) y la subida se reanuda si se corta.
- Cada reel lleva una referencia estable (`carpeta:id:file`): si se cae la conexión mientras YouTube procesa, reelkit espera el resultado en lugar de subir dos veces.
- Hay un límite diario de subidas por canal (la cuota de Google es compartida); `servidor.py` sin argumentos muestra el estado.
- `schedule` no funciona por el servidor, porque el permiso `youtube.upload` no permite editar videos ya subidos: programa la fecha al subir con `youtube.schedule`.
- El archivo de credenciales es un secreto. Si se filtra, pulsa **Regenerar clave** en el panel y descarga uno nuevo.

## Micronoticias en WordPress (opcional)

Cada reel ya publicado en YouTube puede convertirse en una nota de WordPress: resumen, video incrustado,
enlace «Ver en YouTube», la transcripción completa del tramo (con los `fixes` del job) y el crédito, con
una imagen destacada horizontal de 1200x675 y la fecha y hora en que el video salió en YouTube.

```bash
~/reelkit/.venv/bin/python ~/reelkit/micronoticias.py <proyecto> [--only 1 2]   # escribe <proyecto>/micronoticias/
scp <proyecto>/micronoticias/* servidor:/tmp/mn/ && scp ~/reelkit/publicar_micronoticias.sh servidor:/tmp/
ssh servidor 'bash /tmp/publicar_micronoticias.sh /tmp/mn 1 2 3'
```

- `publicar_micronoticias.sh` corre en el servidor con wp-cli. Sitio, autor, categoría y etiqueta se ajustan
  con `WP_DIR`, `WP_USER`, `MN_AUTOR`, `MN_CATEGORIA` y `MN_ETIQUETA`.
- Publica primero con la imagen ya puesta (los plugins que comparten en redes al publicar la usan) y luego
  le pone la fecha de YouTube. Si ya existe una nota con ese video, la salta.
- Si un video aún es privado o está programado, `micronoticias.py` avisa y la nota queda con la fecha del
  momento en que se publique: córrelo cuando el video ya sea público.

### Publicación automática en la Mac (launchd)

`bash ~/reelkit/instalar_micronoticias.command` prueba el acceso ssh, muestra qué publicaría y, si aceptas, deja
`micronoticias_auto.py` corriendo cada 30 minutos (`--quitar` lo desactiva). Solo publica los reels listados en
`<proyecto>/micronoticias/revisado.json` (`{"ids": ["1", "2"]}`) y cuando su video ya es público en YouTube.
El resultado (URL, fecha, comprobaciones y estado en Voceador) queda en `micronoticias/publicadas.json`.
Una nota con `"estado": "error"` no se reintenta sola. Correcciones de texto propias del día: `fixes_texto` en `job.yaml`.

## YouTube (una sola vez por canal)

1. En [Google Cloud Console](https://console.cloud.google.com/) crea un proyecto y habilita **YouTube Data API v3**.
2. Pantalla de consentimiento OAuth: tipo **Externo**, agrega tu correo como usuario de prueba.
3. Credenciales → **ID de cliente OAuth** → tipo **App de escritorio** → descarga el JSON como `~/reelkit/secrets/client_secret.json`.
4. Autoriza tu canal:
   ```bash
   python3 ~/reelkit/upload.py auth --client ~/reelkit/secrets/client_secret.json --token ~/reelkit/secrets/token.json
   ```

Cuota por proyecto de Google: hasta 100 subidas al día (bolsa propia de `videos.insert`) y 10,000 unidades para lo demás (cada miniatura cuesta 50). Cada equipo con su propio proyecto tiene su propia cuota.

## Notas
- OpenCV debe ser 4.x (`<5`): la versión 5 quitó los detectores Haar que usa el encuadre.
- La subida programada usa la zona horaria del job (`schedule.tz`, por defecto America/Mexico_City).
- Si el material es de terceros, revisa posibles reclamos de Content ID.
- Fuente Inter: SIL Open Font License (`fonts/OFL.txt`).
- `install.sh` es para macOS. En Linux: instala `ffmpeg` y `python3-venv` con tu gestor de paquetes y corre `pip install -r requirements.txt` dentro de una venv.

## Licencia

MIT © 2026 Julio Pérez. Ver [LICENSE](LICENSE). Las fuentes Inter de `fonts/` tienen su propia licencia (SIL OFL, `fonts/OFL.txt`).
