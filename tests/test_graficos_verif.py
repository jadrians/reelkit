import re
from PIL import Image
import render
from render import build_ass, ass_color
from graficos_verif import marca_png, ficha_refutacion_png, censurar_ficha

STYLE = dict(render.DEFAULT_STYLE)


def test_marca_png(tmp_path):
    p = tmp_path / "m.png"
    marca_png(str(p), STYLE)
    im = Image.open(p)
    assert im.size == (1080, 1920) and im.getbbox()
    # el sello es rojo (title_color) en algún punto
    r, g, b = render.hex2rgb(STYLE["title_color"])[:3]
    assert (r, g, b, 255) in set(im.crop(im.getbbox()).getdata())


def test_ficha_refutacion(tmp_path):
    p = tmp_path / "f.png"
    ficha_refutacion_png(str(p), {"dicho": "40%", "real": "12.3%", "fuente": "INEGI · ENOE 3T 2026"}, STYLE)
    im = Image.open(p)
    assert im.size == (1080, 1920) and im.getbbox()


def test_censura_ficha():
    rx = re.compile(r"narco\w*", re.I)
    f = censurar_ficha({"dicho": "narcos", "real": "otro", "fuente": "narcodatos", "text": ["los narcos"]}, rx)
    assert "narco" not in f["dicho"].lower() and "narco" not in f["fuente"].lower()
    assert "narco" not in f["text"][0].lower()


def test_ass_marca_palabra(tmp_path):
    p = tmp_path / "s.ass"
    build_ass(str(p), [{"start": 0, "end": 2, "text": "subió un 40% este año"}], 0, 2, {}, STYLE, None, marcar=["40%"])
    lineas = [l for l in open(p, encoding="utf-8") if l.startswith("Dialogue") and "40%" in l]
    rojo = ass_color(STYLE["title_color"])
    assert lineas and all(("{\\c" + rojo + "}40%") in l for l in lineas)


def test_ass_sin_marcar_igual_que_antes(tmp_path):
    p = tmp_path / "s.ass"
    build_ass(str(p), [{"start": 0, "end": 2, "text": "subió un 40% este año"}], 0, 2, {}, STYLE, None)
    assert ass_color(STYLE["title_color"]) not in open(p, encoding="utf-8").read().split("[Events]")[1]
