#!/usr/bin/env python3
"""reelkit/voz_chatterbox.py — corre DENTRO de .venv-voz (lo llama voz.py).

    .venv-voz/bin/python voz_chatterbox.py <lote.json> <referencia.wav> [modelo]

lote.json: [{"texto", "exaggeration", "cfg_weight", "out"}]. Carga el modelo una vez.
modelo: latam (demo oficial de Resemble para México/Latam, código v3), es-mx ( núcleo t3 de español de México/Latam de Resemble con el vocoder base),
        es-mx-v3 (mismo núcleo con el vocoder v3) o multilingue (el modelo general, acento neutro/ibérico).
Dispositivo: VOZ_DEVICE si está definido; si no, mps cuando funciona, y si no cpu.
"""
import json, os, sys, time

import torch
import torchaudio

HERE = os.path.dirname(os.path.abspath(__file__))
VENDOR_LATAM = os.path.join(HERE, "vendor", "chatterbox_latam")  # código de la demo oficial de Resemble (MIT)


BASE = "ResembleAI/chatterbox"
LATAM = "ResembleAI/Chatterbox-Multilingual-es-mx-latam"
MODELOS = ("latam", "es-mx", "es-mx-v3", "multilingue")


def ckpt_es_mx(v3=False):
    """Carpeta con la estructura que espera from_local, armada con enlaces a la caché de Hugging Face."""
    from pathlib import Path
    from huggingface_hub import snapshot_download
    base = Path(snapshot_download(BASE, allow_patterns=["ve.pt", "conds.pt", "s3gen.pt",
                                                         "grapheme_mtl_merged_expanded_v1.json"]))
    lat = Path(snapshot_download(LATAM, allow_patterns=["t3_es_mx_latam.safetensors", "s3gen_v3.pt"]))
    d = Path(os.path.dirname(os.path.abspath(__file__))) / "modelos" / ("chatterbox-es-mx" + ("-v3" if v3 else ""))
    d.mkdir(parents=True, exist_ok=True)
    enlaces = {"ve.pt": base / "ve.pt", "conds.pt": base / "conds.pt",
               "grapheme_mtl_merged_expanded_v1.json": base / "grapheme_mtl_merged_expanded_v1.json",
               "t3_mtl23ls_v2.safetensors": lat / "t3_es_mx_latam.safetensors",
               "s3gen.pt": (lat / "s3gen_v3.pt") if v3 else (base / "s3gen.pt")}
    for nombre, destino in enlaces.items():
        p = d / nombre
        if p.is_symlink() or p.exists():
            p.unlink()
        p.symlink_to(destino)
    return d


def desde(modelo, dev):
    if modelo == "latam":  # carga idéntica a la demo oficial es-mx-latam (s3gen v3 + código v3)
        sys.path.insert(0, VENDOR_LATAM)
        from chatterbox.tts import ChatterboxTTS
        return ChatterboxTTS.from_pretrained(dev)
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    if modelo == "multilingue":
        return ChatterboxMultilingualTTS.from_pretrained(device=dev)
    if modelo == "es-mx-v3":  # s3gen_v3 no trae dos buffers que S3Gen calcula solo
        from chatterbox.models.s3gen import S3Gen
        orig = S3Gen.load_state_dict
        S3Gen.load_state_dict = lambda self, sd, strict=True: orig(self, sd, strict=False)
    return ChatterboxMultilingualTTS.from_local(ckpt_es_mx(v3=modelo == "es-mx-v3"), dev)


def cargar(ref, modelo="latam"):
    pedidos = [os.environ["VOZ_DEVICE"]] if os.environ.get("VOZ_DEVICE") else (
        ["mps", "cpu"] if torch.backends.mps.is_available() else ["cpu"])
    ultimo = None
    for dev in pedidos:
        try:
            m = desde(modelo, dev)
            m.generate("Prueba.", language_id="es", audio_prompt_path=ref)  # falla aquí si el dispositivo no sirve
            return m, dev
        except Exception as e:  # noqa: BLE001
            ultimo = e
            print(f"voz: {dev} no funcionó ({type(e).__name__}: {str(e)[:160]})", file=sys.stderr)
    raise SystemExit(f"no pude cargar Chatterbox: {ultimo}")


def main():
    lote = json.load(open(sys.argv[1], encoding="utf-8"))
    ref = sys.argv[2]
    modelo = sys.argv[3] if len(sys.argv) > 3 else "latam"
    if modelo not in MODELOS:
        raise SystemExit(f"modelo de voz desconocido: {modelo} (opciones: {', '.join(MODELOS)})")
    t0 = time.time()
    model, dev = cargar(ref, modelo)
    print(f"voz: Chatterbox {modelo} en {dev} ({time.time() - t0:.0f} s de carga)", file=sys.stderr, flush=True)
    for i, it in enumerate(lote, 1):
        t1 = time.time()
        wav = model.generate(it["texto"], language_id="es", audio_prompt_path=ref,
                             exaggeration=float(it["exaggeration"]), cfg_weight=float(it["cfg_weight"]))
        torchaudio.save(it["out"], wav.cpu(), model.sr)
        print(f"voz: frase {i}/{len(lote)} en {time.time() - t1:.1f} s", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
