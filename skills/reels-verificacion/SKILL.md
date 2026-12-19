---
name: reels-verificacion
description: Reels verticales que refutan con datos a personajes públicos que dan cifras o hechos imprecisos — análisis con fuentes, marca del error, guion de respuesta con intención, vista previa con la voz clonada del usuario (Chatterbox, español de México), corte con su grabación real, materiales para editar y proyecto armado en Velorn — con reelkit.
---

# Reels de verificación (reelkit)

El reel cita al personaje, marca el dato impreciso y responde **con la voz del usuario**:
primero con su clon (vista previa para revisar), después con su grabación real. Termina en
materiales para editar a mano en Velorn y en la subida.

## 0. Arranque
- Igual que `reels-programa-youtube` §0: reelkit en `~/reelkit`, `doctor.py` (debe salir ✓ en «voz (Chatterbox)»; si no, `bash ~/reelkit/install.sh`), canal y bloque `youtube` del usuario.
- **Muestra de voz** (una vez): `~/reelkit/.venv/bin/python ~/reelkit/voz.py referencia <audio> --nombre <nombre> [--desde s] [--dur 20]` → `voces/<nombre>.wav`. 10–30 s de su voz sola, sin música. Va en `voz.referencia` del job.

## 1. Entrada
- URL (bájala con `yt-dlp` como en el README) o archivo local; tramo opcional donde está la afirmación. Proyecto: `~/Movies/verif_<slug>/` con `programa.mp4`.
- `transcribe.py` (todo o el tramo ampliado) y `tomas.py` como en el otro skill. Para una contradicción con otro video, transcríbelo en su propia carpeta (`transcripcion_<x>/`).

## 2. Análisis → `analisis.md`  · **Pausa 1**
Por afirmación verificable, una fila: cita textual con `start–end`, tipo, **dicho → real**, fuentes (primarias y oficiales primero, con fecha y enlace), confianza (alta/media) y veredicto en una línea.
- Tipos: `dato_falso`, `cifra_desactualizada`, `fuera_de_contexto`, `comparacion_engañosa`, `inconsistencia_interna` (se contradice con algo que dijo), `sin_sustento`.
- Verifica en la web cada cifra. Si solo hay fuentes secundarias, dilo. Evidencia mixta → «parcialmente cierto».
- Las opiniones y juicios de valor no se refutan; solo afirmaciones verificables.
- Espera a que el usuario elija qué entra. Las de **confianza media** necesitan su visto bueno explícito.

## 3. Guion → `guion.md`  · **Pausa 2**
Formato de `ejemplos/guion_verificacion.md`: `## Reel N` / `### Bloque N`, una frase por línea, etiquetas `[serio] [enfático] [irónico]`, `[pausa]` o `[pausa 1.2]`. 20–35 s por reel, frases cortas, **cifras escritas en palabras**. Muestra también la versión limpia para leer (`guion.texto_limpio`). El usuario aprueba o corrige.

## 4. job.yaml
Parte de `ejemplos/job_verificacion.yaml`. `perfil: verificacion`; por bloque `citas` (1–2, con `marca_at` en segundos del original —la cita que lo lleva muestra el sello «✗ DATO FALSO» mientras habla; `marca_texto` para otro texto— y `palabras` a marcar en rojo; `source`/`transcript` propios para contradicciones) y `fichas` (`dicho`/`real`/`fuente` para refutar, o `title`/`text`; `frase: n` = aparece cuando arranca esa frase del bloque). El formato **abre directo con la primera cita, sin gancho** (no pongas `gancho:`). `cierre: {veredicto, cta}` y `fuentes` con URL (obligatorias: sin ellas `render.py` se niega). Censura y `fixes` como siempre; escribe yt_title/yt_summary/cta ya censurados.

## 5. Vista previa con el clon  · **Pausa 3**
```bash
~/reelkit/.venv/bin/python ~/reelkit/voz.py job.yaml [--only 1]     # voz/<id>/respuesta.wav + tiempos.json
~/reelkit/.venv/bin/python ~/reelkit/render.py job.yaml [--only 1]  # salida_reelkit/_previa/<file>.mp4
```
Chatterbox carga en ~18 s y tarda ~11 s por frase en mps: con más de ~12 frases córrelo en segundo plano. Revisa con una hoja de cuadros (sello visible, ficha legible, subtítulos de la respuesta) y pásale al usuario el MP4. Si cambia el guion, repite `voz.py` y `render.py`. La vista previa **nunca se sube**.

## 6. Grabación real → corte
El usuario graba leyendo el guion limpio (un archivo por reel, todos los bloques seguidos; puede repetir una frase si se equivoca: se toma la última lectura).
```bash
~/reelkit/.venv/bin/python ~/reelkit/render.py job.yaml --only 1 --voz toma.wav
```
Alinea la toma con el guion, recalcula fichas y cortes, y deja `salida_reelkit/<file>.mp4`, el sidecar `<file>.json` y `para_editar/<file>/`. Lee los avisos «frase B1.2 no encontrada en la toma» y díselos. Si decide usar el clon como definitivo: `--voz clon` (se declarará como contenido sintético).

## 7. Velorn
Con Velorn abierto:
```bash
~/reelkit/.venv/bin/python ~/reelkit/velorn.py "para_editar/<file>" --nombre verif_<slug>   # --plan para ver sin tocar
```
Crea un proyecto 1080x1920 y acomoda **V1 imagen** (citas limpias, fondos, cierre), **A1 personaje** (audio de las citas), **V2 gráficos** (sello y fichas) y **A2 voz**. El título del reel queda en `08_titulo.png` para ponerlo a mano. Si Velorn no responde, entrega la carpeta: `tiempos.json` dice qué va en cada pista y segundo. Cuando el usuario exporte, pon la ruta en `final:` del reel.

## 8. Subida
Como en `reels-programa-youtube` §4. Se sube `final:` si existe, si no el corte. La descripción lleva «Fuentes:» con los enlaces. Si el reel usó el clon y hay `final:`, `upload.py` pregunta si la versión final aún lo lleva y lo declara (`containsSyntheticMedia`). Recuerda Content ID: las citas son fragmentos para comentario y crítica, pero pueden reclamarse.

## Reglas editoriales
- Se refuta el **dato**, no a la persona: «dato impreciso», «la cifra oficial es…», «no corresponde». Nunca «mentira» ni atribuir intención.
- Fuente visible en la ficha y en la descripción; preferir la primaria.
- La cita lleva contexto suficiente para entender lo que quiso decir; no cortar a media idea.
- Opinión ≠ afirmación verificable.

## Entrega
Corte con su ruta, carpeta `para_editar/`, proyecto de Velorn, comando de subida y lo que el usuario hace a mano (título en Velorn, exportar, `final:`, comentario fijado, Content ID).

## Gotchas
- Chatterbox vive en `.venv-voz` (Python 3.11); nunca instales torch en `.venv`. Si `perth` falla con `pkg_resources`: `.venv-voz/bin/pip install "setuptools<81"`.
- El modelo `multilingue` suena con acento ibérico/argentino; `es-mx` (por defecto) usa el núcleo de español de México/Latam de Resemble.
- `--voz toma.wav` es para **un** reel (`--only <id>`).
- La transcripción de la toma usa whisper `small`; si una cifra dicha no coincide con la escrita («2.6» vs «dos punto seis»), igual se alinea por las palabras vecinas.
