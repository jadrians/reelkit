#!/usr/bin/env python3
"""reelkit/servidor.py — cliente de un servidor de publicación (p. ej. https://reels.julioperez.mx).

En lugar de crear un proyecto de Google propio, el equipo conecta su canal en el servidor,
descarga su archivo de credenciales y reelkit sube por ahí:

    python3 upload.py servidor ~/Downloads/reelkit-servidor-<canal>.json   # una vez
    python3 upload.py upload job.yaml --servidor                           # cada programa

El archivo (secrets/servidor.json) contiene la URL, la clave de API del canal y su nombre.
Cada clave solo puede publicar en su canal. Solo usa la biblioteca estándar.

Los videos se envían en partes (Cloudflare limita cada petición a 100 MB) y la subida se
reanuda si se corta. La publicación lleva una referencia única (ref): si la conexión se cae
mientras YouTube procesa, se consulta el resultado en lugar de subir dos veces.
"""
import hashlib
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT = os.path.join(HERE, "secrets", "servidor.json")
UA = "reelkit-servidor/1"


class ErrorServidor(RuntimeError):
    pass


class Servidor:
    def __init__(self, cred_path=None):
        path = cred_path or DEFAULT
        if not os.path.exists(path):
            raise ErrorServidor(f"No existe {path}. Descarga tus credenciales en el panel del servidor y corre: "
                                f"python3 upload.py servidor <archivo.json>")
        with open(path, encoding="utf-8") as f:
            c = json.load(f)
        if c.get("tipo") != "reelkit-servidor" or not c.get("url") or not c.get("api_key"):
            raise ErrorServidor(f"{path} no es un archivo de credenciales de reelkit-servidor")
        self.url = c["url"].rstrip("/")
        self.key = c["api_key"]
        self.canal = c.get("canal") or {}

    # --- HTTP ---------------------------------------------------------------------------
    def _req(self, method, path, data=None, headers=None, timeout=120):
        h = {"Authorization": f"Bearer {self.key}", "User-Agent": UA, "Accept": "application/json"}
        h.update(headers or {})
        req = urllib.request.Request(self.url + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            body = e.read()
            try:
                return e.code, json.loads(body)
            except ValueError:
                return e.code, {"ok": False, "error": f"HTTP {e.code}: {body[:200].decode('utf-8', 'replace')}"}

    def _json(self, method, path, obj=None, timeout=120):
        data = json.dumps(obj).encode() if obj is not None else None
        return self._req(method, path, data, {"Content-Type": "application/json"} if data else None, timeout)

    # --- API ----------------------------------------------------------------------------
    def estado(self):
        code, r = self._req("GET", "/api/estado")
        if code != 200 or not r.get("ok"):
            raise ErrorServidor(r.get("error") or f"HTTP {code}")
        return r

    def subir(self, path, etiqueta=""):
        """Sube un archivo en partes; devuelve el id de subida."""
        size = os.path.getsize(path)
        sha = hashlib.sha256()
        with open(path, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                sha.update(b)
        code, r = self._json("POST", "/api/subidas", {"nombre": os.path.basename(path), "tamano": size,
                                                      "sha256": sha.hexdigest()})
        if code not in (200, 201) or not r.get("ok"):
            raise ErrorServidor(r.get("error") or f"HTTP {code}")
        uid, parte, pos = r["id"], int(r.get("parte", 32 << 20)), 0
        fallos = 0
        with open(path, "rb") as f:
            while pos < size:
                f.seek(pos)
                chunk = f.read(parte)
                end = pos + len(chunk) - 1
                try:
                    code, r = self._req("PUT", f"/api/subidas/{uid}", chunk, {
                        "Content-Type": "application/octet-stream",
                        "Content-Range": f"bytes {pos}-{end}/{size}"}, timeout=300)
                except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                    code, r = 0, {"error": str(e)}
                if code == 200 and r.get("ok"):
                    pos, fallos = int(r["recibido"]), 0
                elif code == 409 and "recibido" in r:   # el servidor dice desde dónde seguir
                    pos = int(r["recibido"])
                else:
                    fallos += 1
                    if fallos > 5:
                        raise ErrorServidor(f"subida de {os.path.basename(path)} falló: {r.get('error')}")
                    time.sleep(2 ** fallos)
                    _, st = self._req("GET", f"/api/subidas/{uid}")
                    pos = int(st.get("recibido", pos))
                if etiqueta:
                    print(f"{etiqueta} {os.path.basename(path)}: {int(pos * 100 / size)}%", end="\r", flush=True)
        if etiqueta:
            print()
        return uid

    def publicar(self, campos, video=None, miniatura=None, etiqueta=""):
        """Publica en YouTube. campos: title, description, privacy, publish_at, category_id, ref…"""
        campos = {k: v for k, v in campos.items() if v not in (None, "")}
        if video:
            campos["video_subida"] = self.subir(video, etiqueta)
        if miniatura:
            campos["thumbnail_subida"] = self.subir(miniatura)
        campos.setdefault("destinos", "youtube")
        try:
            code, r = self._json("POST", "/api/publicar", campos, timeout=900)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            code, r = 0, {"error": str(e)}
        # Cloudflare corta a los 100 s (524) aunque el servidor siga: consultar por ref.
        if (code in (0, 502, 504, 520, 522, 524) or r.get("en_proceso")) and campos.get("ref"):
            r = self.esperar(campos["ref"], etiqueta)
        if not r.get("ok"):
            raise ErrorServidor(r.get("error") or f"HTTP {code}")
        return r

    def esperar(self, ref, etiqueta="", maximo=1800):
        t0 = time.time()
        while time.time() - t0 < maximo:
            time.sleep(10)
            code, r = self._req("GET", "/api/publicacion?ref=" + urllib.parse.quote(ref, safe=""))
            if code == 200 and r.get("estado") in ("listo", "error"):
                return r
            if etiqueta:
                print(f"{etiqueta} YouTube procesando… {int(time.time() - t0)} s", end="\r", flush=True)
        raise ErrorServidor(f"sin respuesta para {ref}; revisa el panel del servidor")

    def miniatura(self, youtube_id, path):
        uid = self.subir(path)
        code, r = self._json("POST", "/api/miniatura", {"youtube_id": youtube_id, "thumbnail_subida": uid})
        if not r.get("ok"):
            raise ErrorServidor(r.get("error") or f"HTTP {code}")
        return r


def instalar(origen, destino=DEFAULT):
    """Copia el archivo de credenciales descargado a secrets/ (600) y lo prueba."""
    with open(origen, encoding="utf-8") as f:
        c = json.load(f)
    if c.get("tipo") != "reelkit-servidor":
        raise ErrorServidor(f"{origen} no es un archivo de credenciales de reelkit-servidor")
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    if os.path.abspath(origen) != os.path.abspath(destino):
        shutil.copyfile(origen, destino)
    os.chmod(destino, 0o600)
    st = Servidor(destino).estado()
    cta = st.get("cuenta") or {}
    print(f"Credenciales guardadas en {destino}")
    print(f"Servidor: {c['url']}  ·  canal: {cta.get('channel_title')} ({cta.get('channel_id')})")
    print(f"Límite: {st.get('subidas_hoy', 0)}/{st.get('limite_diario', '∞')} subidas hoy")
    return destino


if __name__ == "__main__":
    if len(sys.argv) == 2:
        instalar(sys.argv[1])
    else:
        s = Servidor()
        print(json.dumps(s.estado(), ensure_ascii=False, indent=1))
