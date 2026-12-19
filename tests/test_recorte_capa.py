"""La misma imagen usada en dos capas debe quedar en la misma posición."""
from PIL import Image
from render import recortar_capa


def test_misma_capa_dos_veces_misma_posicion(tmp_path):
    p = tmp_path / "sello.png"
    im = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    im.paste((255, 0, 0, 255), (300, 500, 700, 600))
    im.save(p)
    a = recortar_capa(str(p), 0, 1080, 1920)
    b = recortar_capa(str(p), 1, 1080, 1920)
    assert a[1] == b[1] == (300, 500, 700, 600)
    assert a[0] != b[0]
