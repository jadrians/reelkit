#!/usr/bin/env python3
"""reelkit/micronoticias_auto.py — publica solo las micronoticias ya revisadas, cuando el video ya es público.

Corre EN LA MAC (launchd, ver instalar_micronoticias.command): necesita red y ssh sin contraseña al servidor.
Uso: micronoticias_auto.py [--seco]        --seco: dice qué haría, sin publicar ni escribir nada

Por cada <PROYECTOS>/<proyecto>/micronoticias/:
  revisado.json    lo deja quien revisó las notas: {"ids": ["1", "2"]}. Sin este archivo no se publica nada.
                   Con "atrasado": true (días anteriores) sale una sola nota por vuelta, de 8:00 a 22:00 y solo si
                   en esa vuelta no salió ninguna del día, para no saturar Facebook. Primero las más recientes.
  <id>.json/.jpg   los prepara micronoticias.py
  publicadas.json  lo escribe este script: estado, post, url, fechas, comprobaciones y resultado en Voceador
Una nota con estado "error" NO se reintenta sola: se revisa a mano y se borra su entrada de publicadas.json.
"""
import argparse, fcntl, json, os, re, subprocess, sys, tempfile, urllib.request
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from micronoticias import fecha_youtube  # noqa: E402



def servidor():
    """usuario@host del servidor: variable MN_SERVIDOR o micronoticias.local (no se sube al repositorio)."""
    v = os.environ.get("MN_SERVIDOR", "")
    f = AQUI / "micronoticias.local"
    if not v and f.exists():
        m = re.search(r'^MN_SERVIDOR="?([^"\n]+)"?', f.read_text(), re.M)
        v = m.group(1).strip() if m else ""
    if not re.fullmatch(r"[\w.-]+@[\w.-]+", v):
        raise SystemExit("Falta MN_SERVIDOR (usuario@host) en micronoticias.local: corre instalar_micronoticias.command")
    return v


SERVIDOR = servidor()
WP_DIR = os.environ.get("WP_DIR", "/var/www/microfono.mx/htdocs")
PROYECTOS = Path(os.environ.get("PROYECTOS", "/Volumes/data/proyectos"))
SITIO = os.environ.get("MN_SITIO", "https://microfono.mx/")
SSH = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=20"]

VOCEADOR = r"""<?php
// Estado en Voceador de los posts dados. No incluye columnas que parezcan credenciales.
global $wpdb; $t = $wpdb->prefix . 'voceador_jobs';
$cols = $wpdb->get_col("SHOW COLUMNS FROM `$t`"); $c = null;
foreach (array('post_id', 'id_post', 'wp_post_id') as $x) { if (in_array($x, $cols, true)) { $c = $x; break; } }
if (!$c) { echo json_encode(array('error' => 'sin columna de post', 'columnas' => $cols)); return; }
$ids = implode(',', array_map('intval', $args)); $out = array();
foreach ($wpdb->get_results("SELECT * FROM `$t` WHERE `$c` IN ($ids)", ARRAY_A) as $r) {
  $f = array(); foreach ($r as $k => $v) {
    if (!preg_match('/token|secret|pass|key|auth/i', $k)) $f[$k] = is_string($v) ? mb_substr($v, 0, 300) : $v; }
  $out[$r[$c]][] = $f; }
echo json_encode($out ? $out : new stdClass());
"""


def log(*a):
    print(datetime.now().strftime("%d/%m %H:%M"), *a, flush=True)


def ssh(cmd, t=300):
    return subprocess.run(["ssh", *SSH, SERVIDOR, cmd], capture_output=True, text=True, timeout=t)


def guardar(ruta, datos):
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, ruta)


def comprobar(url, vid):
    """(código HTTP, ¿trae el video?)"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 reelkit"})
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, vid in r.read().decode("utf-8", "ignore")
    except Exception as e:
        return getattr(e, "code", 0), False


def publicar(pr, rid, nota, remoto):
    """Sube una nota, la publica y devuelve su registro. Los ids y nombres ya vienen validados."""
    mn = pr / "micronoticias"
    r = ssh(f"mkdir -p {remoto}")
    if r.returncode:
        raise ConnectionError(r.stderr.strip()[-200:])
    r = subprocess.run(["scp", "-q", *SSH, str(mn / f"{rid}.json"), str(mn / f"{rid}.jpg"),
                        str(AQUI / "publicar_micronoticias.sh"), f"{SERVIDOR}:{remoto}/"],
                       capture_output=True, text=True, timeout=300)
    if r.returncode:
        raise ConnectionError(r.stderr.strip()[-200:])
    reg = {"youtube": nota["youtube"], "titulo": nota["titulo"], "fecha_youtube": nota["fecha"],
           "intento": datetime.now().isoformat(timespec="seconds")}
    r = ssh(f"WP_DIR={WP_DIR} bash {remoto}/publicar_micronoticias.sh {remoto} {rid}")
    sal = r.stdout.strip()
    ya = re.search(rf"^{rid} ya existe \(post ([\d ]+)\)", sal, re.M)
    m = re.search(rf"^{rid} post=(\d+) fecha=(.*?) media=(\d*) (\S+)", sal, re.M)
    if ya:
        posts = ya.group(1).split()
        if len(posts) != 1:
            return {**reg, "estado": "error", "error": f"la búsqueda de duplicados dio {len(posts)} posts"}
        post, media = posts[0], None
    elif m:
        post, media = m.group(1), m.group(3)
    else:
        return {**reg, "estado": "error", "error": ("salida inesperada; puede haber quedado un borrador: "
                                                  + (sal + " " + r.stderr.strip()))[-400:]}
    q = ssh(f"cd {WP_DIR} && for c in post_status post_date url; do sudo -u www-data wp post get {post} --field=$c 2>/dev/null; done")
    v = (q.stdout.strip().split("\n") + ["", "", ""])[:3]
    http, video = comprobar(v[2], nota["youtube"].rsplit("/", 1)[-1]) if v[2] else (0, False)
    reg.update(post=int(post), media=media, url=v[2], post_status=v[0], post_date=v[1], http=http, video_incrustado=video,
               fecha_ok=v[1] == nota["fecha"], ya_existia=bool(ya))
    fallas = [t for ok, t in [(v[0] == "publish", f"estado {v[0] or '?'}"), (http == 200, f"HTTP {http}"),
                              (video, "sin video incrustado"), (reg["fecha_ok"], "la fecha no coincide"),
                              (ya or media, "sin imagen destacada")] if not ok]
    reg["estado"] = "error" if fallas else "publicada"
    if fallas:
        reg["error"] = "; ".join(fallas)
    return reg


def voceador(posts, remoto):
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "voceador.php"; f.write_text(VOCEADOR)
        r = subprocess.run(["scp", "-q", *SSH, str(f), f"{SERVIDOR}:{remoto}/voceador.php"], capture_output=True, timeout=120)
        if r.returncode:
            return {}
    r = ssh(f"chmod a+rx {remoto}; chmod a+r {remoto}/voceador.php; cd {WP_DIR} && sudo -u www-data wp eval-file {remoto}/voceador.php "
            + " ".join(str(int(p)) for p in posts) + " 2>/dev/null")
    try:
        return json.loads(r.stdout.strip().split("\n")[-1])
    except Exception:
        return {"error": (r.stdout + r.stderr)[-300:]}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--seco", action="store_true"); a = ap.parse_args()
    candado = open(Path(tempfile.gettempdir()) / "reelkit_micronoticias.lock", "w")
    try:
        fcntl.flock(candado, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return
    if not PROYECTOS.is_dir():
        log("no está montado", PROYECTOS); return
    revs = []
    for rev in PROYECTOS.glob("*/micronoticias/revisado.json"):
        try:
            atr = bool(json.loads(rev.read_text()).get("atrasado"))
        except Exception:
            atr = False
        m = re.search(r"_(\d\d)(\d\d)(\d\d)$", rev.parent.parent.name)
        revs.append((atr, -int(m.group(3) + m.group(2) + m.group(1)) if m else 0, str(rev), rev))
    salieron = 0
    for atr, _, _, rev in sorted(revs, key=lambda x: x[:3]):
        mn = rev.parent; pr = mn.parent
        if not re.fullmatch(r"\w[\w-]*", pr.name):
            log("nombre de proyecto no válido:", pr.name); continue
        try:
            ids = [str(i) for i in json.loads(rev.read_text())["ids"]]
            ups = json.loads((pr / "uploads.json").read_text())
            pub = mn / "publicadas.json"
            est = json.loads(pub.read_text()) if pub.exists() else {}
        except Exception as e:
            log(pr.name, "no se pudo leer:", e); continue
        remoto = f"/tmp/mn_{pr.name}"
        for rid in ids:
            if rid in est:
                continue
            if atr and (salieron or not 8 <= datetime.now().hour < 22):
                break
            if not re.fullmatch(r"\d+", rid) or not (mn / f"{rid}.json").exists() or not (mn / f"{rid}.jpg").exists():
                log(pr.name, rid, "falta la nota o la imagen"); continue
            nota = json.loads((mn / f"{rid}.json").read_text())
            vid = ups.get(rid, "")
            if not re.fullmatch(r"[\w-]{11}", vid) or nota["youtube"] != f"https://youtu.be/{vid}":
                log(pr.name, rid, "el video de la nota no coincide con uploads.json"); continue
            fecha, gmt = fecha_youtube(vid, "America/Mexico_City")
            if not fecha or datetime.fromisoformat(gmt) > datetime.utcnow():
                continue  # todavía privado o programado: lo toma otra vuelta
            if a.seco:
                log("[seco]", pr.name, rid, nota["titulo"], "→", fecha); salieron += 1; continue
            nota.update(fecha=fecha, fecha_gmt=gmt); guardar(mn / f"{rid}.json", nota)
            try:
                est[rid] = publicar(pr, rid, nota, remoto)
            except (ConnectionError, subprocess.TimeoutExpired) as e:
                if isinstance(e, ConnectionError):
                    log("sin conexión al servidor:", e); return  # no se publicó nada: se reintenta
                est[rid] = {"estado": "error", "error": "se agotó el tiempo; revisar si quedó publicada", "youtube": nota["youtube"]}
            guardar(pub, est)
            if not est[rid].get("ya_existia"):
                salieron += 1
            log(pr.name, rid, est[rid]["estado"], est[rid].get("url", ""), est[rid].get("error", ""))
        # Facebook: se consulta durante las 24 h siguientes a publicar
        hace = (datetime.now() - timedelta(hours=24)).isoformat()
        rec = {str(v["post"]): k for k, v in est.items() if v.get("post") and v.get("intento", "") > hace}
        if rec and not a.seco:
            try:
                res = voceador(rec, remoto)
            except subprocess.TimeoutExpired:
                res = {}
            for post, k in rec.items():
                est[k]["voceador"] = res if "error" in res else res.get(post, est[k].get("voceador", []))
            guardar(pub, est)


if __name__ == "__main__":
    main()
