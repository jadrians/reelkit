#!/usr/bin/env python3
"""reelkit/velorn.py — arma en Velorn el proyecto de un reel de verificación.

    python3 velorn.py "para_editar/<file>" [--nombre verif_<slug>] [--url http://127.0.0.1:19790/mcp] [--plan]

Habla con el servidor MCP local de Velorn (Velorn abierto): crea un proyecto 1080x1920 a 30 fps,
importa las piezas de para_editar/ y las coloca según tiempos.json:
  V1 imagen (citas limpias, fondos, gancho, cierre; su audio cae solo en la pista de audio = A1)
  V2 gráficos (marcas y fichas)   ·   A2 voz (tu toma o el clon)
--plan muestra lo que haría sin tocar Velorn.
"""
import argparse, json, os, sys, urllib.error, urllib.request

URL = "http://127.0.0.1:19790/mcp"


class ErrorVelorn(Exception):
    pass


def plan_velorn(tiempos: dict) -> dict:
    p = tiempos["pistas"]
    con_audio = {(c["archivo"], c["inicio"]) for c in p.get("A1", [])}
    importar, colocar = [], []
    for pista in ("V1", "V2", "A2"):
        for c in p.get(pista, []):
            if c["archivo"] not in importar:
                importar.append(c["archivo"])
            audio = pista == "A2" or (pista == "V1" and (c["archivo"], c["inicio"]) in con_audio)
            colocar.append({"archivo": c["archivo"], "pista": pista, "inicio": c["inicio"], "dur": c["dur"],
                            "audio": audio})
    return {"importar": importar, "colocar": colocar}


class Velorn:
    def __init__(self, url=URL):
        self.url, self.n = url, 0

    def call(self, tool, args):
        self.n += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self.n, "method": "tools/call",
                           "params": {"name": tool, "arguments": args}}).encode()
        req = urllib.request.Request(self.url, body, {"Content-Type": "application/json",
                                                      "Accept": "application/json"})
        try:
            r = json.load(urllib.request.urlopen(req, timeout=300))
        except (urllib.error.URLError, ConnectionError) as e:
            raise ErrorVelorn(f"no pude hablar con Velorn en {self.url} (¿está abierto?): {e}")
        if "error" in r:
            raise ErrorVelorn(f"{tool}: {r['error']}")
        c = r["result"].get("content") or [{}]
        try:
            out = json.loads(c[0].get("text", "{}"))
        except ValueError:
            out = {"message": c[0].get("text", "")}
        if r["result"].get("isError") or out.get("success") is False and not args.get("previewOnly", False):
            raise ErrorVelorn(f"{tool}: {out.get('message') or out}")
        return out


def armar(carpeta: str, nombre: str, url: str = URL) -> str:
    carpeta = os.path.abspath(carpeta)
    with open(os.path.join(carpeta, "tiempos.json"), encoding="utf-8") as f:
        tiempos = json.load(f)
    plan = plan_velorn(tiempos)
    v = Velorn(url)
    r = v.call("create_project", {"name": nombre, "width": tiempos.get("ancho", 1080),
                                  "height": tiempos.get("alto", 1920), "fps": tiempos.get("fps", 30),
                                  "previewOnly": False})
    ruta = (r.get("result") or {}).get("project", {}).get("path", nombre)
    tl = v.call("get_timeline", {"includeClips": False})
    pistas = {"V1": next(t["id"] for t in tl["tracks"] if t["type"] == "video")}
    v.call("update_track", {"trackId": pistas["V1"], "name": "V1 imagen", "previewOnly": False})
    pistas["V2"] = v.call("add_track", {"type": "video", "name": "V2 gráficos", "previewOnly": False})
    pistas["A2"] = v.call("add_track", {"type": "audio", "name": "A2 voz", "channels": "mono", "previewOnly": False})
    tl = v.call("get_timeline", {"includeClips": False})
    ids = {t["name"]: t["id"] for t in tl["tracks"]}
    pistas = {"V1": ids.get("V1 imagen", pistas["V1"]), "V2": ids["V2 gráficos"], "A2": ids["A2 voz"]}
    a1 = next((t["id"] for t in tl["tracks"] if t["type"] == "audio" and t["id"] != pistas["A2"]), None)
    if a1:  # ahí cae el audio de los clips de V1
        v.call("update_track", {"trackId": a1, "name": "A1 personaje", "previewOnly": False})
    activos = {}
    for a in plan["importar"]:
        r = v.call("import_asset_from_path", {"path": os.path.join(carpeta, a), "folderName": "para_editar",
                                              "previewOnly": False})
        activos[a] = r["result"]["asset"]["id"]
        print(f"velorn: importado {a}", flush=True)
    for c in plan["colocar"]:
        v.call("add_asset_to_timeline", {"assetId": activos[c["archivo"]], "trackId": pistas[c["pista"]],
                                         "startSeconds": c["inicio"], "durationSeconds": c["dur"],
                                         "includeAudio": c["audio"], "resolveOverlaps": False,
                                         "previewOnly": False})
    v.call("save_project", {"previewOnly": False})
    print(f"velorn: proyecto {nombre} armado ({len(plan['colocar'])} clips) en {ruta}")
    return ruta


def main(argv=None):
    ap = argparse.ArgumentParser(prog="velorn.py")
    ap.add_argument("carpeta", help="para_editar/<file>")
    ap.add_argument("--nombre", help="nombre del proyecto en Velorn (por defecto, el de la carpeta)")
    ap.add_argument("--url", default=URL)
    ap.add_argument("--plan", action="store_true", help="solo mostrar el plan")
    a = ap.parse_args(argv)
    nombre = a.nombre or os.path.basename(os.path.abspath(a.carpeta)).replace(" ", "_")
    if a.plan:
        with open(os.path.join(a.carpeta, "tiempos.json"), encoding="utf-8") as f:
            print(json.dumps(plan_velorn(json.load(f)), ensure_ascii=False, indent=1))
        return
    try:
        armar(a.carpeta, nombre, a.url)
    except ErrorVelorn as e:
        sys.exit(f"velorn: {e}")


if __name__ == "__main__":
    main()
