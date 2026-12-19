# Perfil «Verificación» Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un segundo perfil de reel en reelkit que refuta datos imprecisos: cita del personaje con marca de error, respuesta con voz (clon para la vista previa, toma real para el corte), fichas con fuente, materiales para editar en Velorn y subida con declaración de contenido sintético.

**Architecture:** Módulos nuevos y planos, como el resto de reelkit: `verificacion.py` (modelo del job, validación, línea de tiempo), `guion.py` (guion con intenciones), `voz.py` (motores de voz y alineación de la toma real; Chatterbox corre en `.venv-voz` por subproceso con `voz_chatterbox.py`), `graficos_verif.py` (marca y ficha de refutación), `render_verif.py` (compone segmentos reusando `render.render_reel` y exporta `para_editar/`). `render.py` despacha `perfil: verificacion`; `upload.py` suma `final:`, `synthetic` y fuentes.

**Tech Stack:** Python 3.12 (`.venv`), ffmpeg/libass, Pillow, faster-whisper; Chatterbox Multilingual en `.venv-voz` (Python 3.11); pytest.

**Spec:** `docs/superpowers/specs/2026-12-10-reels-verificacion-design.md`

## Global Constraints

- Salida 1080x1920, 30 fps, AAC 48 kHz, loudnorm I=−14 (valores de `DEFAULT_STYLE`); estilo actual: rojo `#C8102E`, acento `#FFD400`.
- Todo local salvo búsqueda web y motores de paga opcionales. Chatterbox: `ChatterboxMultilingualTTS`, `language_id="es"`.
- Chatterbox en entorno aparte `.venv-voz` (Python 3.11); `install.sh --sin-voz` lo salta. Nunca instalar torch en `.venv`.
- Secretos en `secrets/` (600), nunca impresos. Muestras de voz en `voces/` (en `.gitignore`).
- Vocabulario en pantalla: «DATO IMPRECISO», «DICHO», «REAL»; nunca «mentira»/«miente».
- Cada ficha de refutación lleva `fuente`; cada reel de verificación lleva `fuentes` con URL. Sin eso no se renderiza.
- 1–3 bloques por reel; 1–2 citas por bloque.
- La vista previa (clon) va a `salida_reelkit/_previa/` y nunca se sube. `para_editar/` solo se genera con voz real (`--voz toma.wav`) o con `--voz clon` (clon definitivo).
- `synthetic` se envía a YouTube (`containsSyntheticMedia`) cuando la versión subida lleva voz clonada.
- Mensajes y nombres de CLI en español, como el resto de reelkit.
- Tests: `.venv/bin/python -m pytest tests -q`; pytest en `requirements-dev.txt`.

## Review Focus

1. **Toma real con tropiezos** (el usuario repite una frase o se equivoca): la alineación debe quedarse con la última lectura completa de cada frase y avisar de frases no encontradas, no fallar. → test en Task 5.
2. **`--voz toma.wav` con varios reels seleccionados:** una toma es de un solo reel; debe negarse con mensaje claro y pedir `--only <id>`. → test en Task 7.
3. **Cita de otra fuente con otra resolución/fps** (contradicción con un video de marzo): el concat final debe salir uniforme. → test en Task 7.
4. **Palabras censuradas en guion, fichas `dicho`/`real` y veredicto:** también se censuran (4/0), igual que títulos y fichas actuales. → test en Task 6.
5. **`.venv-voz` ausente o Chatterbox roto:** `voz.py` debe decir qué hacer (`bash install.sh` o `--motor prueba`) y `render.py` caer a hueco de silencio con aviso. → test en Task 3.

---

### Task 1: Base de pruebas y modelo del job (`verificacion.py`)

**Files:**
- Create: `requirements-dev.txt` (`pytest>=8`), `tests/conftest.py`, `tests/test_verificacion.py`, `verificacion.py`

**Interfaces:**
- Produces:
  - `validar(job: dict) -> list[str]` — errores legibles en español; lista vacía = válido.
  - `bloques_de(reel: dict) -> list[dict]` — normaliza: cada bloque con `citas: list[dict]` (acepta `cita:` singular), `respuesta: dict`, `fichas: list`.
  - `fuente_de_cita(job: dict, cita: dict) -> tuple[str, str|None]` — `(source, transcript)` de la cita o los del job.
  - `@dataclass Segmento(tipo: str, bloque: int|None, inicio: float, dur: float, archivo: str|None = None, cita: int|None = None)`; `tipo ∈ {"gancho","cita","respuesta","cierre"}`.
  - `linea_de_tiempo(reel: dict, dur_gancho: float, dur_citas: list[list[float]], dur_respuestas: list[float], dur_cierre: float) -> list[Segmento]` — orden: gancho (si dur>0), por bloque citas→respuesta, cierre; `inicio` acumulado.

- [ ] **Step 1: Instalar pytest y crear `tests/conftest.py`** con `sys.path.insert(0, <raíz del repo>)` y la fixture `job_min` (un job `perfil: verificacion`, `source: programa.mp4`, un reel con un bloque, una cita `{start: 10, end: 20, marca_at: 15}`, ficha `{frase: 1, dur: 9, dicho: "40%", real: "12.3%", fuente: "INEGI · ENOE 3T 2026"}`, `fuentes: [{nombre: INEGI, url: "https://inegi.org.mx", fecha: "2026"}]`, `cierre: {veredicto: "…", cta: "¿…?"}`).

Run: `.venv/bin/pip install -q -r requirements-dev.txt`

- [ ] **Step 2: Escribir tests que fallan**

```python
def test_job_valido(job_min): assert validar(job_min) == []
def test_falta_fuentes(job_min):
    del job_min["reels"][0]["fuentes"]; assert any("fuentes" in e for e in validar(job_min))
def test_fuente_sin_url(job_min):
    job_min["reels"][0]["fuentes"][0]["url"] = "inegi"; assert any("url" in e for e in validar(job_min))
def test_ficha_refutacion_sin_fuente(job_min):
    del job_min["reels"][0]["bloques"][0]["fichas"][0]["fuente"]; assert any("fuente" in e for e in validar(job_min))
def test_marca_fuera_de_cita(job_min):
    job_min["reels"][0]["bloques"][0]["citas"][0]["marca_at"] = 25; assert any("marca_at" in e for e in validar(job_min))
def test_limites_bloques_y_citas(job_min):
    b = job_min["reels"][0]["bloques"][0]
    b["citas"] = [b["citas"][0]] * 3; assert any("citas" in e for e in validar(job_min))
    job_min["reels"][0]["bloques"] = [dict(b, citas=b["citas"][:1])] * 4; assert any("bloques" in e for e in validar(job_min))
def test_cita_singular_y_fuente_propia(job_min):
    b = job_min["reels"][0]["bloques"][0]; b["cita"] = dict(b.pop("citas")[0], source="marzo.mp4")
    (blq,) = bloques_de(job_min["reels"][0]); assert fuente_de_cita(job_min, blq["citas"][0])[0] == "marzo.mp4"
def test_linea_de_tiempo(job_min):
    segs = linea_de_tiempo(job_min["reels"][0], 3.0, [[10.0]], [12.5], 5.0)
    assert [s.tipo for s in segs] == ["gancho", "cita", "respuesta", "cierre"]
    assert [s.inicio for s in segs] == [0.0, 3.0, 13.0, 25.5]
```

- [ ] **Step 3: Correr y verificar que fallan** — Run: `.venv/bin/python -m pytest tests/test_verificacion.py -q` → Expected: FAIL (`ModuleNotFoundError: verificacion`).

- [ ] **Step 4: Implementar `verificacion.py`** con las firmas de Interfaces. Una ficha es «de refutación» si tiene `dicho` o `real`. Solo valida reels cuando `job.get("perfil") == "verificacion"`.

- [ ] **Step 5: Correr y verificar que pasan** — mismo comando → Expected: `8 passed`.

- [ ] **Step 6: Commit** — `git add requirements-dev.txt tests/ verificacion.py && git commit -m "verificacion: modelo del job, validación y línea de tiempo"`

---

### Task 2: Guion con intenciones (`guion.py`)

**Files:**
- Create: `guion.py`, `tests/test_guion.py`

**Formato de `guion.md`** (lo escribe Claude; el usuario lo lee):
```
## Reel 1
### Bloque 1
[serio] La cifra oficial del INEGI es doce punto tres por ciento.
[pausa 0.8]
[enfático] No cuarenta.
```
Líneas sin etiqueta = `neutral`. `[pausa]` sin número = 0.6 s y se suma a `pausa_despues` de la frase anterior. Texto fuera de `## Reel`/`### Bloque` se ignora (notas).

**Interfaces:**
- Produces:
  - `@dataclass Frase(reel: str, bloque: int, idx: int, texto: str, intencion: str, pausa_despues: float = 0.0)` — `idx` 1-based dentro del bloque.
  - `leer_guion(path: str) -> list[Frase]`
  - `frases_de(frases: list[Frase], reel_id) -> list[Frase]` — compara `str(reel_id)`.
  - `INTENCIONES: dict[str, tuple[float, float]]` = `{"neutral": (0.5, 0.5), "serio": (0.4, 0.5), "enfatico": (0.7, 0.3), "ironico": (0.6, 0.4)}` → `(exaggeration, cfg_weight)`.
  - `parametros(intencion: str) -> tuple[float, float]` — sin acentos ni mayúsculas; desconocida → neutral.
  - `texto_limpio(frases) -> str` — versión para leer en voz alta, sin etiquetas.

- [ ] **Step 1: Escribir tests que fallan**

```python
def test_lee_bloques_e_intenciones(tmp_path):
    p = tmp_path / "guion.md"; p.write_text(EJEMPLO)   # el ejemplo de arriba
    fs = leer_guion(str(p))
    assert [(f.bloque, f.idx, f.intencion) for f in fs] == [(1, 1, "serio"), (1, 2, "enfatico")]
    assert fs[0].pausa_despues == 0.8 and fs[0].reel == "1"
def test_parametros(): assert parametros("Enfático") == (0.7, 0.3); assert parametros("??") == (0.5, 0.5)
def test_pausa_default(tmp_path): ...  # "[pausa]" sola → 0.6
def test_texto_limpio(tmp_path): assert "[" not in texto_limpio(leer_guion(...))
```

- [ ] **Step 2: Correr** `.venv/bin/python -m pytest tests/test_guion.py -q` → FAIL.
- [ ] **Step 3: Implementar `guion.py`.**
- [ ] **Step 4: Correr** → PASS.
- [ ] **Step 5: Commit** — `git commit -m "guion: lectura de guion.md con intenciones"`

---

### Task 3: Motores de voz y clon (`voz.py`, `voz_chatterbox.py`)

**Files:**
- Create: `voz.py`, `voz_chatterbox.py`, `tests/test_voz.py`

**Contrato de tiempos (`voz/<reel_id>/tiempos.json` para el clon):**
```json
{"motor": "chatterbox", "audio": "voz/1/respuesta.wav",
 "frases": [{"bloque": 1, "idx": 1, "start": 0.0, "end": 3.21, "texto": "…"}],
 "bloques": [{"bloque": 1, "start": 0.0, "end": 4.9}]}
```
Rutas relativas a la carpeta del job. Audio mono 48 kHz WAV. Cada bloque termina 0.3 s después de su última frase. Entre bloques se dejan 0.5 s de silencio.

**Interfaces:**
- Consumes: `Frase`, `parametros`, `frases_de` (Task 2).
- Produces:
  - `class ErrorVoz(Exception)`
  - `sintetizar(frases: list[Frase], motor: str, referencia: str|None, destino_dir: str) -> dict` — escribe `respuesta.wav` + `tiempos.json` en `destino_dir` y devuelve el dict de tiempos. Motores: `"chatterbox"`, `"prueba"`.
  - `motor_prueba(texto: str, intencion: str, out_wav: str) -> None` — tono de 220 Hz, 0.35 s por palabra (para tests y para usuarios sin voz).
  - `motor_chatterbox(lote: list[dict], referencia: str) -> None` — lote `[{"texto", "exaggeration", "cfg_weight", "out"}]`; corre `.venv-voz/bin/python voz_chatterbox.py <lote.json> <referencia>` en un subproceso, una sola carga del modelo. Sin `.venv-voz` → `ErrorVoz("Chatterbox no está instalado: corre `bash ~/reelkit/install.sh` o usa --motor prueba")`.
  - `cargar_tiempos(path: str) -> dict`
  - CLI: `voz.py job.yaml [--only ID ...] [--motor chatterbox|prueba]` (lee `job["voz"]` = `{motor, referencia}` y `job["guion"]`) y `voz.py referencia <audio> --nombre <n>` (recorta a ≤30 s, mono 24 kHz, loudnorm, escribe `voces/<n>.wav`).
- `voz_chatterbox.py`: elige `mps` si `torch.backends.mps.is_available()` y la prueba de una frase no falla; si no, `cpu`. Guarda cada `out` con `torchaudio.save` a la frecuencia del modelo; `voz.py` re-muestrea a 48 kHz al unir con ffmpeg.

- [ ] **Step 1: Escribir tests que fallan**

```python
def test_sintetiza_con_motor_prueba(tmp_path, frases_2_bloques):
    t = sintetizar(frases_2_bloques, "prueba", None, str(tmp_path))
    assert (tmp_path / "respuesta.wav").exists()
    assert [b["bloque"] for b in t["bloques"]] == [1, 2]
    f = t["frases"]; assert all(a["end"] <= b["start"] for a, b in zip(f, f[1:]))
    assert t["bloques"][1]["start"] >= t["bloques"][0]["end"] + 0.5 - 1e-3
def test_pausa_respetada(tmp_path, frases_con_pausa_08):
    t = sintetizar(frases_con_pausa_08, "prueba", None, str(tmp_path))
    assert t["frases"][1]["start"] - t["frases"][0]["end"] >= 0.8 - 1e-2
def test_sin_venv_voz_da_error_claro(tmp_path, monkeypatch, frases_2_bloques):
    monkeypatch.setattr(voz, "VENV_VOZ", str(tmp_path / "no_existe"))
    with pytest.raises(ErrorVoz, match="install.sh"):
        sintetizar(frases_2_bloques, "chatterbox", "voces/x.wav", str(tmp_path))
```

- [ ] **Step 2: Correr** `.venv/bin/python -m pytest tests/test_voz.py -q` → FAIL.
- [ ] **Step 3: Implementar `voz.py` y `voz_chatterbox.py`.** Los tiempos salen de medir la duración de cada WAV generado (`probe` con ffprobe), no de estimarla.
- [ ] **Step 4: Correr** → PASS.
- [ ] **Step 5: Commit** — `git commit -m "voz: motores chatterbox y prueba, tiempos por frase"`

---

### Task 4: Instalación del stack de voz

**Files:**
- Create: `requirements-voz.txt` (`chatterbox-tts`, `torchaudio`)
- Modify: `install.sh`, `doctor.py`, `.gitignore` (agregar `voces/`, `.venv-voz/`, `para_editar/`)

- [ ] **Step 1: `install.sh`**: después del modelo de whisper, salvo `--sin-voz` (aceptar las banderas en cualquier orden junto a `--small`): `PY311=$(command -v python3.11 || { brew install python@3.11; echo "$(brew --prefix)/bin/python3.11"; })`, crear `.venv-voz` con él, `pip install -r requirements-voz.txt` y descargar el modelo con `.venv-voz/bin/python -c "from chatterbox.mtl_tts import ChatterboxMultilingualTTS as M; M.from_pretrained(device='cpu')"`.
- [ ] **Step 2: `doctor.py`**: `check("voz (Chatterbox)", <.venv-voz/bin/python -c "import chatterbox"> sale 0, "bash install.sh  (o --sin-voz si no usarás voz)")` e informar si `mps` está disponible. No es fatal: el resto del doctor sigue.
- [ ] **Step 3: Verificar en la Mac**

Run: `bash install.sh && .venv/bin/python voz.py referencia <muestra.wav> --nombre prueba && .venv/bin/python -c "import voz,guion; ..."` sintetizando una frase con `chatterbox`.
Expected: `doctor.py` en verde para voz y un WAV audible. Anotar en el commit si corrió en `mps` o `cpu` y cuánto tardó por frase. Si `mps` falla, dejar `cpu` y anotar `chatterbox-mlx` como pendiente en el skill (Task 10).

- [ ] **Step 4: Commit** — `git commit -m "install: Chatterbox en .venv-voz (--sin-voz para saltarlo)"`

---

### Task 5: Alineación de la toma real

**Files:**
- Modify: `voz.py`
- Test: `tests/test_alinear_toma.py`

**Interfaces:**
- Consumes: `Frase` (Task 2); contrato de tiempos (Task 3).
- Produces:
  - `emparejar(palabras: list[dict], frases: list[Frase], gap_bloque: float = 0.5) -> tuple[dict, list[str]]` — `palabras` = `[{"word", "start", "end"}]` (formato de faster-whisper); devuelve `(tiempos_dict con "motor": "toma", avisos)`. Pura, sin audio.
  - `alinear_toma(wav: str, frases: list[Frase], destino_dir: str, modelo: str = "small") -> dict` — transcribe con faster-whisper (`word_timestamps=True`, `language="es"`), llama a `emparejar`, copia la toma a `destino_dir/toma.wav` (mono 48 kHz) y escribe `destino_dir/toma_tiempos.json`.

Algoritmo de `emparejar` (no lo determinan los tests por sí solos): normalizar (minúsculas, sin acentos ni puntuación); para cada frase en orden, buscar con `difflib.SequenceMatcher` la ventana de palabras a partir del cursor con mejor razón (≥0.6). Si la misma frase vuelve a aparecer completa antes del inicio de la siguiente (repetición), quedarse con la **última**. Frases sin coincidencia → aviso `"frase B1.2 no encontrada en la toma"` y se interpolan entre sus vecinas. Los bloques van de la primera a la última frase + 0.3 s.

- [ ] **Step 1: Escribir tests que fallan** (palabras sintéticas, sin audio)

```python
def test_empareja_en_orden(frases_2_bloques): t, av = emparejar(PALABRAS_LIMPIAS, frases_2_bloques); assert av == []
    # y los start/end de cada frase coinciden con las palabras primera/última de PALABRAS_LIMPIAS
def test_repeticion_se_queda_con_la_ultima(frases_2_bloques):
    t, _ = emparejar(PALABRAS_CON_FRASE1_REPETIDA, frases_2_bloques)
    assert t["frases"][0]["start"] == INICIO_SEGUNDA_LECTURA
def test_frase_faltante_avisa(frases_2_bloques):
    t, av = emparejar(PALABRAS_SIN_FRASE_2, frases_2_bloques)
    assert av == ["frase B1.2 no encontrada en la toma"] and len(t["frases"]) == len(frases_2_bloques)
```

- [ ] **Step 2: Correr** `.venv/bin/python -m pytest tests/test_alinear_toma.py -q` → FAIL.
- [ ] **Step 3: Implementar `emparejar` y `alinear_toma`.**
- [ ] **Step 4: Correr** → PASS.
- [ ] **Step 5: Commit** — `git commit -m "voz: alinear la toma real con el guion"`

---

### Task 6: Gráficos de verificación y marca en subtítulos

**Files:**
- Create: `graficos_verif.py`, `tests/test_graficos_verif.py`
- Modify: `render.py` (`build_ass`, `render_reel`)

**Interfaces:**
- Consumes: `render.font`, `render.hex2rgb`, `render.censor_text`, `render.W/H` (existentes).
- Produces:
  - `marca_png(path: str, style: dict, texto: str = "✗ DATO IMPRECISO") -> None` — sello rojo `style["title_color"]`, ligeramente girado (−4°), 1080x1920 transparente, centrado en y=`style.get("marca_y", 560)`.
  - `ficha_refutacion_png(path: str, ficha: dict, style: dict) -> None` — tarjeta como las de `chart_pngs` (`chart_top`, 980 px, borde `accent`): fila «DICHO: {dicho}» en gris con tachado rojo, fila «REAL: {real}» en `accent`, pie «Fuente: {fuente}» en blanco 30 px.
  - `censurar_ficha(ficha: dict, rx) -> dict` — aplica `censor_text` a `dicho`, `real`, `fuente`, `title`, `text`.
  - `render.build_ass(..., marcar: list[str] | None = None)` — palabras que coinciden (regex, sin mayúsculas) se pintan en `title_color` en todos sus cuadros, no solo cuando están activas.
  - `render_reel`: con `style["solo_imagen"]` verdadero no dibuja título, headline, fichas, cta ni subtítulos (para la cita «limpia» de `para_editar/`).

- [ ] **Step 1: Escribir tests que fallan**

```python
def test_marca_png(tmp_path): marca_png(str(tmp_path/"m.png"), STYLE); im = Image.open(tmp_path/"m.png"); assert im.size == (1080, 1920) and im.getbbox()
def test_ficha_refutacion(tmp_path): ficha_refutacion_png(..., {"dicho": "40%", "real": "12.3%", "fuente": "INEGI"}, STYLE); assert Image.open(...).getbbox()
def test_censura_ficha(): rx = re.compile(r"narco\w*", re.I); assert "N4RC0" in censurar_ficha({"dicho": "narcos"}, rx)["dicho"].upper()
def test_ass_marca_palabra(tmp_path):
    build_ass(p, [{"start": 0, "end": 2, "text": "subió un 40% este año"}], 0, 2, {}, STYLE, None, marcar=["40%"])
    assert all(ass_color(STYLE["title_color"]) in l for l in open(p) if "40%" in l and l.startswith("Dialogue"))
```

- [ ] **Step 2: Correr** `.venv/bin/python -m pytest tests/test_graficos_verif.py -q` → FAIL.
- [ ] **Step 3: Implementar** `graficos_verif.py` y los cambios en `render.py`. Para `marcar` cuidar que una palabra activa y marcada se vea como marcada (`title_color` gana sobre `accent`).
- [ ] **Step 4: Correr** el archivo y la suite completa → PASS, sin romper el perfil actual.
- [ ] **Step 5: Commit** — `git commit -m "graficos: marca de dato impreciso, ficha de refutación y palabras marcadas"`

---

### Task 7: Render del reel de verificación (`render_verif.py`)

**Files:**
- Create: `render_verif.py`, `tests/test_render_verif.py`
- Modify: `render.py` (`main`: despacho y `--voz`)

**Interfaces:**
- Consumes: Tasks 1–6; `render.render_reel`, `render.probe`, `render.build_ass`, `render.censor_re`.
- Produces:
  - `render_verificacion(job: dict, reel: dict, base_dir: str, style: dict, voz: str|None) -> dict` — `voz`: `None` (vista previa con el clon de `voz/<id>/tiempos.json`, o hueco de silencio si no existe, con aviso), `"clon"` (clon como definitivo) o ruta a la toma (llama a `alinear_toma`). Devuelve `{"mp4": ruta, "voz": "clon"|"toma"|"silencio", "segmentos": list[Segmento], "tiempos_voz": dict|None}`.
  - Salida: vista previa → `<output_dir>/_previa/<file>.mp4`; `"clon"`/toma → `<output_dir>/<file>.mp4` y sidecar `<output_dir>/<file>.json` = `{"voz": ..., "segmentos": [...]}`.
  - `render.py job.yaml [--only ...] [--voz toma.wav|clon]`: si `job["perfil"] == "verificacion"`, valida con `validar` (sale con los errores si hay) y llama a `render_verificacion`; `--voz <wav>` con más o menos de un reel seleccionado → `SystemExit("--voz con una toma necesita un solo reel: usa --only <id>")`.

Composición (decide lo que el test no fija):
- **Gancho:** `reel["gancho"]` `{start, end}` de la primera cita, con `render_reel` y `headline` = primera línea del veredicto. Opcional.
- **Cita:** `render_reel(dict(job, source=..., transcript=...), {start, end, title, shots, snap}, ..., out_override=tmp)` y un overlay de `marca_png` en `marca_at - start` durante 2.5 s; `build_ass(..., marcar=cita["palabras"])`. Sin `headline` ni `cta`.
- **Respuesta:** fondo = último cuadro de la cita anterior, escalado, `gblur=sigma=18`, `eq=brightness=-0.25` (o `style["respuesta_fondo"] = "placa"` → color `#101010`); título del reel arriba; fichas en `at` = inicio de la frase `frase` relativo al bloque (o `at` explícito); subtítulos desde las frases (texto de `guion.md`, `sub_words` por grupo, censurados); audio = tramo del bloque en el WAV de voz, `loudnorm` a −14.
- **Cierre:** placa con `veredicto` (ficha de texto) y la ficha de `cta` actual; audio en silencio; `style.get("cierre_dur", 5.0)` s.
- **Unión:** filtro `concat` re-codificando (no `-c copy`) con `scale=1080:1920,fps=30,format=yuv420p` y `aresample=48000` por segmento, para tolerar citas de otra fuente.

- [ ] **Step 1: Fixture de video** en `tests/conftest.py`: `video_prueba(tmp_path)` genera con ffmpeg `testsrc2=size=1280x720:rate=30` + `sine=f=440` de 30 s → `programa.mp4`, y otra fuente `marzo.mp4` de 640x360 a 25 fps; `cues.json` con 3 cues; `guion.md` de 1 reel y 2 bloques; job con `shots: [{from: 0, to: 40, fit: true}]` y `voz: {motor: prueba}`.

- [ ] **Step 2: Escribir tests que fallan** (marcar como `@pytest.mark.lento`)

```python
def test_previa_con_clon(job_video):
    sintetizar(frases_de(leer_guion(...), 1), "prueba", None, str(base/"voz/1"))
    r = render_verificacion(job, reel, base, style, voz=None)
    assert "/_previa/" in r["mp4"] and r["voz"] == "clon"
    assert abs(probe_dur(r["mp4"]) - (r["segmentos"][-1].inicio + r["segmentos"][-1].dur)) < 0.2
def test_sin_voz_usa_silencio(job_video): assert render_verificacion(..., voz=None)["voz"] == "silencio"
def test_cita_de_otra_fuente_sale_uniforme(job_video_con_marzo):
    r = render_verificacion(...); assert probe_wh_fps(r["mp4"]) == (1080, 1920, 30)
def test_voz_toma_con_varios_reels_se_niega(job_2_reels):
    with pytest.raises(SystemExit, match="--only"): render_main([job_path, "--voz", "toma.wav"])
def test_job_invalido_no_renderiza(job_sin_fuentes):
    with pytest.raises(SystemExit, match="fuentes"): render_main([job_path])
```

- [ ] **Step 3: Correr** `.venv/bin/python -m pytest tests/test_render_verif.py -q` → FAIL.
- [ ] **Step 4: Implementar `render_verif.py` y el despacho en `render.py`.** `render.main` acepta `argv` opcional para poder probarlo.
- [ ] **Step 5: Correr** → PASS. Revisar a ojo una hoja de cuadros del MP4 (`fps=1/3,tile`): marca visible, ficha legible, subtítulos de la respuesta.
- [ ] **Step 6: Commit** — `git commit -m "render: perfil verificación con vista previa, voz real y citas de varias fuentes"`

---

### Task 8: Materiales para editar (`para_editar/` y `tiempos.json`)

**Files:**
- Modify: `render_verif.py`
- Test: `tests/test_para_editar.py`

**Interfaces:**
- Consumes: el resultado de `render_verificacion` (Task 7).
- Produces: `exportar_para_editar(job: dict, reel: dict, base_dir: str, resultado: dict) -> str` — crea `<base_dir>/para_editar/<file>/` y devuelve la ruta. `render_verificacion` lo llama solo cuando `voz != None`.

Contenido (nombres exactos):
```
01_gancho.mp4                       (si hay gancho)
02_cita_b{n}[_{k}].mp4              con subtítulos y marca
02_cita_b{n}[_{k}]_limpia.mp4       render con style solo_imagen
03_marca_b{n}[_{k}].png
04_ficha_b{n}_{i}.png
05_voz_b{n}.wav                     tramo del bloque de la toma (o del clon si voz="clon")
06_fondo_respuesta_b{n}.mp4         fondo sin fichas ni subtítulos
07_cierre.mp4
subtitulos.srt                      citas + respuesta, en tiempo de la línea final
tiempos.json
corte_referencia.mp4                copia del MP4 final
guion.md  analisis.md  fuentes.md   copiados si existen en base_dir; fuentes.md se genera desde reel["fuentes"] si no existe
```
`tiempos.json`:
```json
{"duracion": 58.4, "fps": 30,
 "pistas": {"V1": [{"archivo": "02_cita_b1_limpia.mp4", "inicio": 3.0, "dur": 10.0}],
            "V2": [{"archivo": "03_marca_b1.png", "inicio": 8.0, "dur": 2.5}],
            "A1": [{"archivo": "02_cita_b1_limpia.mp4", "inicio": 3.0, "dur": 10.0}],
            "A2": [{"archivo": "05_voz_b1.wav", "inicio": 13.0, "dur": 12.5}]}}
```

- [ ] **Step 1: Escribir tests que fallan** (`lento`, reusa la fixture de Task 7 con `voz="clon"`)

```python
def test_para_editar_completo(job_video):
    d = Path(render_verificacion(..., voz="clon")["para_editar"])
    for n in ["02_cita_b1_limpia.mp4", "03_marca_b1.png", "04_ficha_b1_1.png", "05_voz_b1.wav",
              "subtitulos.srt", "tiempos.json", "corte_referencia.mp4", "fuentes.md"]:
        assert (d / n).exists(), n
    t = json.loads((d / "tiempos.json").read_text())
    assert set(t["pistas"]) == {"V1", "V2", "A1", "A2"}
    assert all((d / c["archivo"]).exists() for p in t["pistas"].values() for c in p)
def test_previa_no_genera_para_editar(job_video): assert "para_editar" not in render_verificacion(..., voz=None)
```

- [ ] **Step 2: Correr** → FAIL. **Step 3: Implementar.** **Step 4: Correr** → PASS.
- [ ] **Step 5: Commit** — `git commit -m "render: carpeta para_editar con tiempos.json"`

---

### Task 9: Subida: `final:`, `synthetic` y fuentes

**Files:**
- Modify: `upload.py` (`description`, `cmd_upload`), `servidor.py` (`publicar` sin cambios de firma; solo pasa `synthetic`)
- Test: `tests/test_upload_verif.py`

**Interfaces:**
- Produces:
  - `archivo_a_subir(reel: dict, base: str, out_dir: str) -> str` — `reel["final"]` (relativo a `base`) si existe; si no, `<out_dir>/<file>.mp4`. Nunca `_previa/`.
  - `es_sintetico(reel: dict, out_dir: str, preguntar=input) -> bool` — `reel["synthetic"]` si está; si no, lee el sidecar `<file>.json`: `voz == "clon"` → `True`, salvo que haya `final:`, en cuyo caso pregunta «¿La versión final de <file> lleva la voz clonada? [s/n]». Sin sidecar → `False`.
  - `description`: si `reel["fuentes"]`, agrega antes de la plantilla `"Fuentes:\n" + "\n".join(f"• {nombre} ({fecha}): {url}")`.
  - `cmd_upload`: `containsSyntheticMedia = es_sintetico(...)`; con servidor, `"synthetic": 1` cuando es verdadero (el servidor ya lo acepta en `app/lib/Publisher.php`). `--dry-run` muestra el valor sin preguntar (marca «se preguntará al subir»).

- [ ] **Step 1: Escribir tests que fallan**

```python
def test_final_tiene_prioridad(tmp_path): ...  assert archivo_a_subir({"file": "V", "final": "export/v.mp4"}, b, o).endswith("export/v.mp4")
def test_nunca_previa(tmp_path): assert "_previa" not in archivo_a_subir({"file": "V"}, b, o)
def test_sintetico_por_sidecar(tmp_path): (o/"V.json").write_text('{"voz": "clon"}'); assert es_sintetico({"file": "V"}, o)
def test_sintetico_con_final_pregunta(tmp_path):
    (o/"V.json").write_text('{"voz": "clon"}'); assert es_sintetico({"file": "V", "final": "x.mp4"}, o, preguntar=lambda _: "n") is False
def test_explicito_gana(tmp_path): assert es_sintetico({"file": "V", "synthetic": True}, o)
def test_descripcion_con_fuentes(): assert "Fuentes:\n• INEGI (2026): https://inegi.org.mx" in description(job, reel, base)
```

- [ ] **Step 2: Correr** → FAIL. **Step 3: Implementar.** **Step 4: Correr** toda la suite → PASS.
- [ ] **Step 5: Verificar `--dry-run`** con el job de ejemplo (Task 10): muestra el archivo `final:` o el render, `containsSyntheticMedia` y las fuentes en la descripción.
- [ ] **Step 6: Commit** — `git commit -m "upload: final:, contenido sintético y fuentes en la descripción"`

---

### Task 10: Skill, ejemplo, README y armado en Velorn

**Files:**
- Create: `skills/reels-verificacion/SKILL.md`, `ejemplos/job_verificacion.yaml`, `ejemplos/guion_verificacion.md`
- Modify: `README.md` (sección «Reels de verificación»), plugin/marketplace del repo si lista skills (revisar `.claude-plugin/` o donde esté declarado `reels-programa-youtube`)

- [ ] **Step 1: `ejemplos/job_verificacion.yaml`** con todos los campos de Task 1/7/9 comentados como en `job_ejemplo.yaml` (incluye una cita con `source:` propia para el caso de contradicción). Validarlo: `.venv/bin/python -c "import yaml,verificacion; print(verificacion.validar(yaml.safe_load(open('ejemplos/job_verificacion.yaml'))))"` → `[]`.
- [ ] **Step 2: `SKILL.md`** (mismo tono y estructura que `reels-programa-youtube`), con:
  - Entrada (URL con `yt-dlp` o archivo local, tramo opcional) → proyecto `~/Movies/verif_<slug>/`.
  - Análisis → `analisis.md` con la tabla por afirmación (cita y tiempos, tipo, dicho/real, fuentes primarias con fecha, confianza, veredicto). Tipos: `dato_falso`, `cifra_desactualizada`, `fuera_de_contexto`, `comparacion_engañosa`, `inconsistencia_interna`, `sin_sustento`. **Pausa 1:** el usuario elige qué entra; la confianza media requiere visto bueno explícito.
  - Guion → `guion.md` (formato de Task 2, 20–35 s por reel, etiquetas `[serio] [enfático] [irónico] [pausa n]`) + versión limpia. **Pausa 2.**
  - `voz.py job.yaml` → `render.py job.yaml` → vista previa en `_previa/` + hoja de cuadros. **Pausa 3:** revisión.
  - El usuario graba leyendo la versión limpia → `render.py job.yaml --only <id> --voz toma.wav`; revisar avisos de frases no encontradas.
  - **Velorn:** con Velorn abierto, listar las herramientas de su MCP. Si puede crear proyecto, importar medios y colocarlos en pistas, armar con `para_editar/<file>/tiempos.json` (V1, V2, A1, A2). Si solo importa, importar la carpeta y decirle al usuario que `tiempos.json` es la guía. Si no está conectado, entregar la carpeta. Exportar desde Velorn → `final:` en el job.
  - Subida como el skill actual; el aviso de contenido sintético cuando aplique; recordar Content ID.
  - Reglas editoriales del spec (refutar el dato, fuente visible, cita con contexto, opinión ≠ afirmación, «parcialmente cierto»).
  - Gotchas: Chatterbox en `.venv-voz`; `mps` vs `cpu` según lo que salió en Task 4; `voz.py referencia` con 10–30 s limpios.
- [ ] **Step 3: README**: sección corta con el flujo (3 comandos y las pausas) y `install.sh --sin-voz`.
- [ ] **Step 4: Prueba de punta a punta en la Mac** con un video real corto: análisis → guion → `voz.py` (Chatterbox) → previa → toma grabada → `--voz` → `para_editar/` → `upload.py --dry-run`. Expected: todo corre sin editar código; anotar en el skill lo que haya que aclarar.
- [ ] **Step 5: Commit** — `git commit -m "skill reels-verificacion, ejemplo y README"`

---

### Task 11 (segunda entrega): motores ElevenLabs y fish.audio

**Files:**
- Modify: `voz.py`
- Test: `tests/test_voz_motores.py`

**Interfaces:**
- Produces: `motor_elevenlabs(lote, cfg)` y `motor_fish(lote, cfg)`, con el mismo lote que `motor_chatterbox`. `cfg` se lee de `secrets/elevenlabs.json` (`{"api_key", "voice_id", "model": "eleven_v3"}`) y `secrets/fishaudio.json` (`{"api_key", "reference_id"}`); errores sin mostrar la clave. ElevenLabs recibe las etiquetas de intención en el texto (`[serious]`, etc.: tabla de equivalencias en el módulo); fish usa sus marcas de emoción. `voz.py referencia --motor elevenlabs|fish` crea el clon en el servicio y guarda el id. HTTP con `urllib` (sin SDK), igual que `servidor.py`.

- [ ] **Step 1: Tests con un servidor HTTP falso** (`http.server` en un hilo) que verifican la petición (encabezados y cuerpo, intención incluida) y que se escribe el WAV. **Step 2:** FAIL. **Step 3:** implementar. **Step 4:** PASS. **Step 5:** commit `"voz: motores ElevenLabs y fish.audio"`.
