#!/usr/bin/env python3
"""reelkit/upload.py — sube los reels de un job.yaml a YouTube con la API (privados por defecto).

Requisitos (una vez):
    pip install google-api-python-client google-auth-oauthlib pyyaml
    1. En Google Cloud Console: crear proyecto, habilitar "YouTube Data API v3",
       pantalla de consentimiento (tipo Externo, agregar tu correo como usuario de prueba)
       y credencial OAuth de tipo "App de escritorio". Descargar el JSON como client_secret.json.
    2. python3 upload.py auth --client client_secret.json --token token.json
       Se abre el navegador; autoriza con la cuenta dueña del canal.
       (Con --manual imprime la URL y pides pegar la URL de redirección.)

Uso:
    python3 upload.py upload job.yaml --token token.json [--only 1 3] [--dry-run]

Sin proyecto de Google propio, a través de un servidor de publicación (ver servidor.py):
    python3 upload.py servidor ~/Downloads/reelkit-servidor-<canal>.json   # una vez
    python3 upload.py upload job.yaml --servidor [--only 1 3] [--dry-run]
    (o en el job: youtube: {via: servidor})

Guarda uploads.json junto al job para no subir dos veces el mismo reel.
"""
import argparse, json, os, sys

import yaml
from plantilla import cargar_job

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # servidor.py

SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.readonly"]


def cmd_auth(a):
    from google_auth_oauthlib.flow import InstalledAppFlow
    if not a.manual:
        # En tu Mac: abre el navegador, autorizas y listo
        flow = InstalledAppFlow.from_client_secrets_file(a.client, SCOPES)
        creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
        with open(a.token, "w") as f:
            f.write(creds.to_json())
        print(f"Token guardado en {a.token}")
        return
    flow = InstalledAppFlow.from_client_secrets_file(a.client, SCOPES, redirect_uri="http://localhost")
    url, _ = flow.authorization_url(access_type="offline", prompt="consent")
    print("\nAbre esta URL, autoriza y pega la URL completa a la que te redirige:\n\n" + url + "\n")
    resp = a.response or input("URL de redirección: ").strip()
    flow.fetch_token(authorization_response=resp.replace("http://", "https://", 1))
    with open(a.token, "w") as f:
        f.write(flow.credentials.to_json())
    print(f"Token guardado en {a.token}")


def youtube(token):
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    creds = Credentials.from_authorized_user_file(token, SCOPES)
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        with open(token, "w") as f:
            f.write(creds.to_json())
    return build("youtube", "v3", credentials=creds)


def description(job, reel, base):
    yt = job.get("youtube", {})
    q = reel["cta"] if "cta" in reel else ((reel.get("cierre") or {}).get("cta") or job.get("cta"))
    parts = [q, reel.get("yt_summary", ""), yt.get("credit", "")]
    # Enlace al video largo (resumen del día, análisis completo): por reel o para todo el job.
    # Acepta URL o ID de YouTube. La API no permite fijar el campo "Video relacionado" de los
    # Shorts, así que se agrega como enlace en la descripción.
    rel = reel.get("related", yt.get("related"))
    if rel:
        rel = str(rel).strip()
        url = rel if rel.startswith("http") else f"https://youtu.be/{rel}"
        parts.append(f"▶ {yt.get('related_label', 'Video completo')}: {url}")
    fuentes = reel.get("fuentes") or []
    if fuentes:  # perfil verificación: cada refutación con su fuente
        parts.append("Fuentes:\n" + "\n".join(
            f"• {f.get('nombre', '')} ({f.get('fecha', 's/f')}): {f.get('url', '')}" for f in fuentes))
    tpl = yt.get("channel_template")
    if tpl:
        cands = [os.path.join(base, tpl), os.path.join(os.path.dirname(os.path.abspath(__file__)), tpl)]
        tpl_path = next((c for c in cands if os.path.exists(c)), cands[0])
        with open(tpl_path, encoding="utf-8") as f:
            parts.append(f.read().strip())
    parts.append(reel.get("hashtags", yt.get("hashtags", "")))
    return "\n\n".join(p for p in parts if p)


def archivo_a_subir(reel, base, out_dir):
    """`final:` (p. ej. lo exportado de Velorn) si está; si no, el render. Nunca la vista previa."""
    if reel.get("final"):
        return os.path.join(base, reel["final"])
    return os.path.join(out_dir, (reel.get("file") or f"Reel {reel['id']}") + ".mp4")


def es_sintetico(reel, out_dir, preguntar=input):
    """¿La versión que se sube lleva voz clonada? (containsSyntheticMedia)."""
    if "synthetic" in reel:
        return bool(reel["synthetic"])
    side = os.path.join(out_dir, (reel.get("file") or f"Reel {reel.get('id')}") + ".json")
    if not os.path.exists(side):
        return False
    with open(side, encoding="utf-8") as f:
        clon = json.load(f).get("voz") == "clon"
    if clon and reel.get("final"):
        try:
            r = preguntar(f"¿La versión final de {reel.get('file')} lleva la voz clonada? [s/n] ")
        except EOFError:
            raise SystemExit(f"{reel.get('file')}: no sé si la versión final lleva voz clonada; "
                             "pon `synthetic: true|false` en el reel")
        return str(r).strip().lower().startswith(("s", "y"))
    return clon


def thumb_path(reel, base):
    t = reel.get("thumbnail") or os.path.join("miniaturas", f"Miniatura - {reel.get('file') or 'Reel ' + str(reel['id'])}.jpg")
    t = os.path.join(base, t)
    return t if os.path.exists(t) else None


def set_thumb(yt, vid, path, rid):
    from googleapiclient.http import MediaFileUpload
    try:
        yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(path, mimetype="image/jpeg")).execute()
        print(f"[{rid}] miniatura asignada: {os.path.basename(path)}")
    except Exception as e:  # p. ej. canal sin verificar para miniaturas personalizadas
        print(f"[{rid}] no se pudo asignar la miniatura: {e}")


def servidor_de(a, job):
    """Servidor de publicación si se pidió con --servidor o con youtube.via: servidor en el job."""
    ruta = a.servidor
    if ruta is None and str(job.get("youtube", {}).get("via", "")).lower() == "servidor":
        ruta = ""
    if ruta is None:
        return None
    from servidor import Servidor
    return Servidor(ruta or None)


def ref_de(base, reel):
    """Referencia estable por reel: el servidor no repite una publicación con la misma ref."""
    return f"{os.path.basename(base)}:{reel['id']}:{reel.get('file') or ''}"


def cmd_servidor(a):
    from servidor import instalar
    instalar(a.archivo)


def cmd_thumbs(a):
    job = cargar_job(a.job)
    base = os.path.dirname(os.path.abspath(a.job))
    state = json.load(open(os.path.join(base, "uploads.json")))
    srv = servidor_de(a, job)
    yt = None if a.dry_run or srv else youtube(a.token)
    for reel in job["reels"]:
        rid = str(reel["id"])
        if a.only and rid not in a.only:
            continue
        vid, path = state.get(rid), thumb_path(reel, base)
        if not vid or not path:
            print(f"[{rid}] sin video subido o sin miniatura ({vid}, {path})"); continue
        if a.dry_run:
            print(f"[{rid}] https://youtu.be/{vid} <- {os.path.basename(path)}"); continue
        if srv:
            try:
                srv.miniatura(vid, path); print(f"[{rid}] miniatura asignada: {os.path.basename(path)}")
            except Exception as e:
                print(f"[{rid}] no se pudo asignar la miniatura: {e}")
            continue
        set_thumb(yt, vid, path, rid)


def publish_times(job, reels):
    """Fechas de publicación escalonadas: youtube.schedule {start, every_hours, tz} o publish_at por reel.
    Devuelve {id: ISO-8601 UTC}."""
    from datetime import datetime, timedelta, timezone
    from zoneinfo import ZoneInfo
    sch = job.get("youtube", {}).get("schedule") or {}
    tz = ZoneInfo(sch.get("tz", "America/Mexico_City"))
    out, t = {}, None
    w0, w1 = (sch.get("window") or [0, 24])  # horas locales permitidas, p. ej. [8, 22]

    def in_window(dt):
        if dt.hour < w0:
            return dt.replace(hour=w0, minute=0)
        if dt.hour >= w1 or False:
            return (dt + timedelta(days=1)).replace(hour=w0, minute=0)
        return dt
    if str(sch.get("start", "")).lower() == "auto":  # primera publicación: la siguiente hora en punto + 1
        now = datetime.now(tz)
        t = in_window(now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=2))
    elif sch.get("start"):
        t = datetime.strptime(str(sch["start"]), "%Y-%m-%d %H:%M").replace(tzinfo=tz)
    step = timedelta(hours=float(sch.get("every_hours", 3)))
    for reel in reels:
        rid = str(reel["id"])
        if reel.get("publish_at"):
            dt = datetime.strptime(str(reel["publish_at"]), "%Y-%m-%d %H:%M").replace(tzinfo=tz)
        elif t is not None:
            dt = in_window(t); t = dt + step
        else:
            continue
        if dt <= datetime.now(timezone.utc):
            raise SystemExit(f"[{rid}] la fecha {dt} ya pasó: ajusta schedule.start")
        out[rid] = dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return out


def cmd_schedule(a):
    """Programa (o reprograma) la publicación de videos ya subidos."""
    job = cargar_job(a.job)
    base = os.path.dirname(os.path.abspath(a.job))
    if not a.dry_run and servidor_de(a, job):
        raise SystemExit("schedule no está disponible a través del servidor (el permiso youtube.upload no permite "
                         "editar videos ya subidos). Programa al subir (youtube.schedule) o cambia la fecha en YouTube Studio.")
    state = json.load(open(os.path.join(base, "uploads.json")))
    reels = [r for r in job["reels"] if not a.only or str(r["id"]) in a.only]
    times = publish_times(job, reels)
    yt = None if a.dry_run else youtube(a.token)
    for reel in reels:
        rid = str(reel["id"]); vid = state.get(rid)
        if not vid or rid not in times:
            print(f"[{rid}] sin video o sin fecha"); continue
        if a.dry_run:
            print(f"[{rid}] https://youtu.be/{vid} -> {times[rid]} UTC"); continue
        yt.videos().update(part="status", body={"id": vid, "status": {
            "privacyStatus": "private", "publishAt": times[rid],
            "selfDeclaredMadeForKids": False}}).execute()
        print(f"[{rid}] programado: {times[rid]} UTC  https://youtu.be/{vid}")


def cmd_upload(a):
    job = cargar_job(a.job)
    base = os.path.dirname(os.path.abspath(a.job))
    out_dir = os.path.join(base, job.get("output_dir", "salida"))
    state_path = os.path.join(base, "uploads.json")
    state = json.load(open(state_path)) if os.path.exists(state_path) else {}
    yt_cfg = job.get("youtube", {})
    srv = servidor_de(a, job)
    yt = None if a.dry_run or srv else youtube(a.token)
    if yt:
        ch = yt.channels().list(part="snippet", mine=True).execute()["items"][0]["snippet"]["title"]
        print(f"Canal autenticado: {ch}")
    if srv:
        st = srv.estado()
        cta = st.get("cuenta") or {}
        print(f"Servidor {srv.url} · canal: {cta.get('channel_title')} · hoy {st.get('subidas_hoy', 0)}/{st.get('limite_diario', '∞')}")
    times = publish_times(job, [r for r in job["reels"] if not a.only or str(r["id"]) in a.only])
    for reel in job["reels"]:
        rid = str(reel["id"])
        if a.only and rid not in a.only:
            continue
        if rid in state and not a.force:
            print(f"[{rid}] ya subido: https://youtu.be/{state[rid]}")
            continue
        path = archivo_a_subir(reel, base, out_dir)
        if a.dry_run:
            sintetico = reel.get("synthetic", "se preguntará al subir" if reel.get("final") and
                                 os.path.exists(os.path.join(out_dir, (reel.get("file") or "") + ".json"))
                                 else es_sintetico(reel, out_dir))
        else:
            sintetico = es_sintetico(reel, out_dir)
        body = {
            "snippet": {"title": reel.get("yt_title", reel.get("file", f"Reel {rid}"))[:100],
                        "description": description(job, reel, base)[:5000],
                        "categoryId": str(yt_cfg.get("category", 25)),
                        "defaultLanguage": "es", "defaultAudioLanguage": "es"},
            "status": {"privacyStatus": reel.get("privacy", yt_cfg.get("privacy", "private")),
                       "selfDeclaredMadeForKids": False,
                       "containsSyntheticMedia": sintetico is True},
        }
        if rid in times:
            body["status"].update({"privacyStatus": "private", "publishAt": times[rid]})
        if a.dry_run:
            if sintetico not in (True, False):
                body["status"]["containsSyntheticMedia"] = sintetico
            print(f"[{rid}] {path}{' (vía servidor)' if srv else ''}\n{json.dumps(body, ensure_ascii=False, indent=1)}\n")
            continue
        if not os.path.exists(path):
            print(f"[{rid}] no existe {path}: ¿falta renderizar?"); continue
        if srv:
            r = srv.publicar({
                "title": body["snippet"]["title"],
                "description": body["snippet"]["description"],
                "category_id": body["snippet"]["categoryId"],
                "privacy": body["status"]["privacyStatus"],
                "publish_at": body["status"].get("publishAt"),
                "ref": ref_de(base, reel),
                "synthetic": 1 if sintetico is True else None,
            }, video=path, miniatura=thumb_path(reel, base), etiqueta=f"[{rid}]")
            vid = r["youtube"]["id"]
            state[rid] = vid
            json.dump(state, open(state_path, "w"), indent=1)
            cuando = r["youtube"].get("publica") or r["youtube"].get("privacidad")
            print(f"[{rid}] subido ({cuando}): https://youtu.be/{vid}")
            for aviso in r.get("avisos", []):
                print(f"[{rid}] ⚠ {aviso}")
            continue
        from googleapiclient.http import MediaFileUpload
        req = yt.videos().insert(part="snippet,status", body=body,
                                 media_body=MediaFileUpload(path, chunksize=8 * 1024 * 1024, resumable=True))
        resp = None
        while resp is None:
            status, resp = req.next_chunk()
            if status:
                print(f"[{rid}] {int(status.progress() * 100)}%", end="\r")
        state[rid] = resp["id"]
        json.dump(state, open(state_path, "w"), indent=1)
        print(f"[{rid}] subido ({'se publica ' + __import__('datetime').datetime.strptime(times[rid], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=__import__('datetime').timezone.utc).astimezone(__import__('zoneinfo').ZoneInfo('America/Mexico_City')).strftime('%a %d/%m %H:%M CDMX') if rid in times else body['status']['privacyStatus']}): https://youtu.be/{resp['id']}")
        tp = thumb_path(reel, base)
        if tp:
            set_thumb(yt, resp["id"], tp, rid)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("auth"); p.add_argument("--client", required=True)
    p.add_argument("--token", default="token.json"); p.add_argument("--response")
    p.add_argument("--manual", action="store_true", help="sin navegador local: pegar la URL de redirección")
    p = sub.add_parser("servidor", help="instala el archivo de credenciales descargado del servidor de publicación")
    p.add_argument("archivo")
    srv_help = "publicar a través del servidor de publicación (por defecto secrets/servidor.json)"
    p = sub.add_parser("upload"); p.add_argument("job"); p.add_argument("--token", default="token.json")
    p.add_argument("--only", nargs="*"); p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--servidor", nargs="?", const="", default=None, metavar="CREDENCIALES", help=srv_help)
    p = sub.add_parser("thumbs"); p.add_argument("job"); p.add_argument("--token", default="token.json")
    p.add_argument("--only", nargs="*"); p.add_argument("--dry-run", action="store_true")
    p.add_argument("--servidor", nargs="?", const="", default=None, metavar="CREDENCIALES", help=srv_help)
    p = sub.add_parser("schedule"); p.add_argument("job"); p.add_argument("--token", default="token.json")
    p.add_argument("--only", nargs="*"); p.add_argument("--dry-run", action="store_true")
    p.add_argument("--servidor", nargs="?", const="", default=None, metavar="CREDENCIALES", help=srv_help)
    a = ap.parse_args()
    {"auth": cmd_auth, "servidor": cmd_servidor, "upload": cmd_upload, "thumbs": cmd_thumbs,
     "schedule": cmd_schedule}[a.cmd](a)


if __name__ == "__main__":
    main()
