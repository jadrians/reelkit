"""El sello «✗ DATO FALSO» se ve durante toda la cita en que habla el personaje."""
import inspect
from graficos_verif import marca_png
from render_verif import tramo_marca


def test_sello_dice_dato_falso_por_defecto():
    assert inspect.signature(marca_png).parameters["texto"].default == "✗ DATO FALSO"


def test_sello_cubre_toda_la_cita():
    assert tramo_marca({"marca_at": 65.4}, 62.4, 77.3) == [(0.0, 14.9)]


def test_cita_sin_marca_no_lleva_sello():
    assert tramo_marca({}, 52.2, 57.8) is None


def test_sello_solo_mientras_habla_el_personaje():
    """marca_tramos (segundos del original): el sello se apaga cuando habla otro."""
    cita = {"marca_at": 65.4, "marca_tramos": [[62.4, 70.4], [73.8, 80.0]]}
    assert tramo_marca(cita, 62.4, 77.3) == [(0.0, 8.0), (11.4, 3.5)]
