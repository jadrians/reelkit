# Perfil de reel «Verificación» — diseño

Fecha: 2026-12-10 · Estado: aprobado por el usuario (2026-12-10)

## Intención

Un segundo tipo de reel en reelkit para **refutar con datos** a personajes públicos que dan cifras o hechos
imprecisos en sus opiniones. El sistema analiza lo que se dice, marca dónde está el error o la inconsistencia
con la fuente que lo desmiente, arma un primer corte y deja los materiales listos para que el usuario termine
el reel a mano en **Velorn**. La respuesta va con **la voz del usuario**: él la graba después a partir del
guion; mientras tanto, un **clon de su voz** con intención marcada sirve de guía (o de versión final si le gusta).

Hoy reelkit solo tiene el perfil «programa largo → reels» (skill `reels-programa-youtube`): la única voz es la
del ponente y la verificación (paso 1.5) solo avisa al usuario; nunca llega al video.

## Metas

- Análisis por afirmación: cita textual con tiempos, tipo de problema, dato correcto, fuente con enlace.
- Guion de respuesta para leer, con intención y duración objetivo por frase.
- Vista previa en MP4 (1080x1920) con voz clonada para revisión, y corte con la voz real del usuario (`--voz toma.wav`).
- Carpeta `para_editar/` con cada pieza suelta y numerada.
- Si Velorn está abierto: proyecto armado con pistas separadas vía su MCP.
- Subida con la declaración de contenido sintético cuando se use la voz clonada.

## No metas

- No publicar sin revisión humana del análisis y del guion.
- No reemplazar la grabación real del usuario: el clon es guía u opción, no obligatorio.
- No refutar opiniones o juicios de valor; solo afirmaciones verificables (cifras, fechas, hechos, citas).
- No construir un editor propio ni depender de Velorn para tener un resultado.

## Anti-metas (sería un fracaso aunque funcione)

- Un reel que ataque a la persona en lugar del dato, o que la llame mentirosa: se dice «dato impreciso»,
  «la cifra oficial es…», nunca se atribuye intención.
- Una refutación sin fuente verificable en pantalla y en la descripción.
- Sacar la frase de contexto para que parezca más errónea de lo que fue (la cita debe incluir lo
  suficiente para que se entienda lo que quiso decir).
- Publicar voz clonada sin declararla como contenido sintético.

## Restricciones

- Todo corre local (Python + ffmpeg + faster-whisper), igual que reelkit. Lo externo: búsqueda web para
  verificar y, opcionalmente, ElevenLabs/fish.audio. La voz por defecto (Chatterbox) y Velorn corren local.
- Reusar `render.py` (encuadre, subtítulos, fichas, censura, loudnorm −14 LUFS) en lugar de duplicarlo.
- Derechos: el material del personaje se usa como cita para comentario/crítica; fragmentos cortos, con
  crédito. Content ID puede reclamar igual: recordarlo en la entrega.
- El servidor de publicación ya acepta `synthetic` (`app/lib/Publisher.php` → `containsSyntheticMedia`);
  `servidor.py` y `upload.py` aún no lo envían (hoy fijo en `False`).

## Enfoques considerados

| | Enfoque | A favor | En contra |
|---|---|---|---|
| A | reelkit renderiza el corte y deja `para_editar/`; el usuario importa a Velorn a mano | Funciona siempre, sin Velorn | Armado manual cada vez |
| **B** | **A + Claude arma el proyecto en Velorn con su MCP** | Abres Velorn y el reel ya está montado y editable | Depende de lo que permita el MCP de Velorn |

**Elegido: B, construido sobre A** (decisión del usuario). El render y la carpeta son la base; el armado en
Velorn es una capa encima. Si el MCP de Velorn no permite importar y acomodar clips, la capa se degrada a A
sin perder nada.

Voz (decisión del usuario): **Chatterbox Multilingual** (Resemble AI, local, gratis, español `es`, clon
*zero-shot* con un audio de referencia) como motor por defecto, **incluido en `install.sh`**. En segundo plano,
motores de paga intercambiables: **ElevenLabs** (v3, etiquetas de intención en el texto) y/o **fish.audio**
(clon por API, marcas de emoción). Se elige con `voz.motor` en el job; mismo contrato de salida para los tres.

## Decidido con el usuario

- La respuesta es **su voz grabada**, a partir de los datos que se le den.
- Quiere un **clon de su voz con intención** si es posible.
- Edición manual en **Velorn**.
- Enfoque **B**.
- Flujo de voz (usuario): **vista previa con voz clonada para revisión → `render.py --voz toma.wav` con su
  grabación → paso a edición** (`para_editar/` + Velorn) a partir de la versión con voz real.
- Voz: **Chatterbox** en el stack de instalación ahora; ElevenLabs y fish.audio como motores secundarios.
- Lo que se sube: el campo `final:` del reel (exportación de Velorn) si existe; si no, el corte de reelkit.
  `synthetic` se confirma al subir: si el reel usó clon, `upload.py` pregunta si la versión final aún lo lleva.
  *(Propuesta de Claude, presentada al usuario sin objeción.)*

## Decisiones de Claude (a confirmar al aprobar este documento)

- **Contradicciones (`inconsistencia_interna`) con dos clips en video:** una `cita` puede traer su propio
  `source` (otro video/fecha) y `transcript`; un bloque admite `citas: [...]` (1–2). Más trabajo, pero el
  contraste «hoy dice X / en marzo dijo Y» es el corazón del formato.


## Diseño

### Flujo

1. **Entrada:** URL (YouTube u otra que baje `yt-dlp`) o archivo local + opcionalmente el tramo
   (inicio/fin) donde está la afirmación. Proyecto en `~/Movies/verif_<slug>/`.
2. **Transcribir** el tramo (o todo si no hay tramo) con `transcribe.py` → `cues.json`, `palabras.json`.
3. **Análisis** (Claude, con búsqueda web) → `analisis.yaml` + `analisis.md` legible. Por afirmación:
   - `cita`: texto exacto, `start`/`end` (segundos del original), `contexto` (tramo ampliado mínimo).
   - `tipo`: `dato_falso` | `cifra_desactualizada` | `fuera_de_contexto` | `comparacion_engañosa` |
     `inconsistencia_interna` (se contradice con algo que dijo antes) | `sin_sustento`.
   - `dicho` vs `real`: la cifra/hecho dicho y el correcto.
   - `fuentes`: lista `{nombre, url, fecha, cita_textual}`; preferir fuente primaria/oficial.
   - `confianza`: alta | media. Las de confianza media no van al reel sin visto bueno explícito.
   - `veredicto`: una línea neutral.
   **Pausa:** el usuario aprueba qué afirmaciones entran.
4. **Guion** → `guion.md`: frases cortas para leer, cada una con intención (`[serio]`, `[pausa]`…) y
   duración objetivo; total 20–35 s de respuesta. Versión con etiquetas para ElevenLabs y versión limpia
   para leer. **Pausa:** el usuario aprueba o corrige el guion.
5. **Voz clonada:** `voz.py guion.md` → `voz/respuesta_clon.wav` (+ `voz/tiempos.json` por frase). Se sintetiza
   **frase por frase** y se une con las pausas del guion; así salen tiempos exactos sin alinear y cada frase
   lleva su intención. Si el motor falla o el usuario no quiere clon, se salta y el corte usa un hueco de
   silencio del largo objetivo.
6. **Vista previa (clon)** → `render.py job.yaml` renderiza `salida_reelkit/_previa/<file>.mp4` con la voz
   clonada, solo para revisión de contenido, tono y ritmo. **Pausa:** el usuario revisa; si cambia el guion,
   se regenera voz y previa.
7. **Grabación real** → el usuario graba leyendo `guion.md` y corre `render.py job.yaml --voz toma.wav`
   (por reel: `--only 1 --voz toma.wav`). Alinea la toma con el guion (faster-whisper, por frase), recalcula
   tiempos de fichas, marcas y cortes, y renderiza `salida_reelkit/<file>.mp4` con su voz.
8. **Paso a edición** → con la versión de voz real se generan `para_editar/` y, si Velorn está abierto y su
   MCP lo permite, el proyecto armado en Velorn. Los materiales siempre parten de la voz real, no del clon.
9. **Subida** del `final:` (exportación de Velorn) o del corte de reelkit. `synthetic: true` solo si la
   versión final lleva voz clonada (el usuario decidió usar el clon como definitivo); `upload.py` lo confirma.

### Estructura del reel (≈45–75 s)

```
Gancho   0–3 s    la frase errónea, tal cual (subtítulo grande)
Cita     3–~25 s  el personaje con subtítulos; en el segundo del error, marca «✗ DATO IMPRECISO»
                  sobre/junto a la cifra dicha (sello rojo + subrayado de la palabra en subtítulos)
Respuesta ~25–55 s voz del usuario sobre fondo (cuadro congelado del personaje desenfocado o
                  placa de color del canal), con fichas: «DICHO: X» tachado → «REAL: Y», y la
                  fuente en pie (nombre · fecha)
Cierre   ~5 s     veredicto en una línea + pregunta abierta (cta)
```

Varias afirmaciones en un reel: alternar cita→respuesta por bloque (máx. 2–3 por reel).

### Extensión del job.yaml

```yaml
perfil: verificacion
reels:
  - id: 1
    file: "Verif 1 - Tema"
    bloques:
      - cita: {start: 812.3, end: 829.0, marca_at: 822.4, palabras: ["40%"]}
        respuesta: {voz: "voz/b1.mp3", dur: 14}   # o sin voz: hueco de dur s
        fichas:
          - {at: 1.0, dur: 9, tipo: refutacion, dicho: "40%", real: "12.3%",
             fuente: "INEGI · ENOE 3T 2026"}
    cierre: {veredicto: "La cifra oficial es 12.3%, no 40%.", cta: "¿…?"}
    yt_title / yt_summary / thumb   # como hoy; la descripción lista las fuentes
    synthetic: true                  # se envía a YouTube
```

`render.py` detecta `perfil: verificacion` y compone bloques; reusa encuadre, subtítulos, censura y
loudnorm. La voz del usuario se normaliza aparte y se mezcla sin el audio del personaje durante la respuesta.

### Carpeta `para_editar/`

```
01_gancho.mp4            02_cita_b1.mp4  (vertical, con subtítulos quemados)
02_cita_b1_limpia.mp4    (vertical, sin subtítulos ni marcas)
03_marca_b1.png          (sello «✗ DATO IMPRECISO», transparente) + tiempo en tiempos.json
04_ficha_b1_1.png        (fichas transparentes 1080x1920)
05_voz_b1.wav (toma real recortada por bloque)       06_fondo_respuesta.mp4
subtitulos.srt           tiempos.json (dónde va cada pieza en la línea de tiempo)
guion.md  analisis.md  fuentes.md   corte_referencia.mp4
```

`tiempos.json` es la fuente para el armado en Velorn y para quien lo arme a mano. `corte_referencia.mp4` es el render con voz real.

### Armado en Velorn

Antes de implementar: con Velorn abierto, listar las herramientas de su MCP y confirmar si puede crear
proyecto, importar medios y colocarlos en pistas con tiempos. Pistas objetivo: V1 cita/fondo, V2 fichas y
marcas, A1 audio del personaje, A2 voz del usuario. Si no puede colocar, solo
se importa la carpeta y se deja `tiempos.json` como guía.

### Piezas de código

- `skills/reels-verificacion/SKILL.md` — flujo, reglas editoriales, pausas.
- `voz.py` — interfaz común `sintetizar(frases, voz) -> wav + tiempos` con tres motores:
  - `chatterbox` (por defecto): `ChatterboxMultilingualTTS`, `language_id="es"`, referencia
    `voces/<nombre>.wav` (10–30 s limpios del usuario; carpeta en `.gitignore`). La intención de cada frase se
    traduce a parámetros: `[serio]` exaggeration≈0.4/cfg≈0.5, `[enfático]` ≈0.7/0.3, `[irónico]` ≈0.6/0.4,
    `[pausa]` = silencio. Tabla ajustable en el skill. Dispositivo: `mps` si funciona, si no `cpu`
    (verificar en la Mac; existe el fork `chatterbox-mlx` como plan B para Apple Silicon).
  - `elevenlabs`: clave en `secrets/elevenlabs.json` (600, nunca se muestra), `voice_id` del clon;
    las etiquetas van tal cual en el texto (v3).
  - `fish`: clave en `secrets/fishaudio.json`, `reference_id` del modelo de voz; intención con sus marcas.
  - `voz.py referencia <audio> --nombre <n>`: recorta/normaliza la muestra (chatterbox) o crea el clon en el
    servicio (elevenlabs/fish) y guarda el id.
- `install.sh` — Chatterbox en un **entorno aparte `.venv-voz`** (Python 3.11, la versión probada por sus
  autores; torch fija versiones que chocarían con faster-whisper/numpy en `.venv`). Bandera `--sin-voz` para
  saltarlo. Descarga el modelo la primera vez. `doctor.py` revisa `.venv-voz` y el dispositivo.
  `render.py`/`voz.py` invocan `.venv-voz/bin/python` como subproceso.
- `render.py` — modo `perfil: verificacion` (bloques, marca, fichas `tipo: refutacion`, fondo de respuesta,
  export de `para_editar/`).
- `upload.py` / `servidor.py` — campo `synthetic` y lista de fuentes en la descripción.
- `ejemplos/job_verificacion.yaml`.

### Reglas editoriales (van al skill)

- Refutar el dato, no a la persona. Vocabulario: «impreciso», «la cifra oficial es», «no corresponde».
- Cada refutación con fuente primaria visible; si solo hay fuentes secundarias, decirlo.
- Cita con contexto suficiente; no cortar a media idea.
- Distinguir opinión (no se refuta) de afirmación verificable.
- Si la evidencia es mixta, el veredicto lo dice («parcialmente cierto»).

## Queda al implementador

- Diseño visual exacto de la marca y de la ficha de refutación (respetando el estilo actual: rojo
  `#C8102E`, acento `#FFD400`).
- Fondo de la respuesta (congelado desenfocado vs placa) — elegir uno por defecto y dejar opción.
- Modelos y parámetros exactos de ElevenLabs y fish.audio (motores secundarios; pueden ir en una segunda
  entrega).
