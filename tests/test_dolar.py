"""Pruebas del dolar: anotar precios en USD y recalcularlos con otro dolar (sin tocar ninguna tienda)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mostrador import dolar  # noqa: E402

REGLA = {"descuentos": [30], "multiplicador": 1.7, "iva": "", "cotizacion": 1000, "redondeo": 100,
         "modo_redondeo": "cercano"}


@pytest.fixture(autouse=True)
def datos_temporales(tmp_path, monkeypatch):
    monkeypatch.setenv("MOSTRADOR_DATOS", str(tmp_path))


def tienda(precio_vk=833000):
    return [{"id": 1, "name": {"es": "Colgante PR-FEZ"}, "brand": "Vonderk",
             "variants": [{"id": 11, "sku": "PR-FEZ-S1-CR", "price": str(precio_vk), "values": []}]},
            {"id": 2, "name": {"es": "Lámpara VK-S20"}, "brand": "Vonderk",
             "variants": [{"id": 21, "sku": "VK-S20-NG", "price": "255900", "values": [{"es": "Negro"}]},
                          {"id": 22, "sku": "VK-S20-BR", "price": "296300", "values": [{"es": "Bronce"}]}]}]


def anotar():
    return dolar.anotar([
        {"producto_id": 1, "variante_id": 11, "usd": 700, "sku": "PR-FEZ-S1-CR", "producto": "Colgante PR-FEZ", "codigo": "PR-FEZ-S1-CR"},
        {"producto_id": 2, "variante_id": 21, "usd": 215, "sku": "VK-S20-NG", "producto": "Lámpara VK-S20", "codigo": "VK-S20-NG-E27-220V"},
        {"producto_id": 2, "variante_id": 22, "usd": 249, "sku": "VK-S20-BR", "producto": "Lámpara VK-S20", "codigo": "VK-S20-BR-E27-220V"},
    ], REGLA)


def test_lista_en_pesos_no_se_anota():
    assert dolar.anotar([{"producto_id": 1, "variante_id": 11, "usd": 1}], dict(REGLA, cotizacion="")) == 0
    assert dolar.leer()["variantes"] == {}


def test_anota_y_recalcula_con_el_dolar_nuevo():
    assert anotar() == 3
    e = dolar.estado(tienda())
    assert e["cotizacion"] == 1000 and e["variantes"] == 3 and e["productos"] == 2
    v = dolar.vista(tienda(), 1200)
    nuevos = {c["sku"]: c["precio_nuevo"] for c in v["cambios"]}
    # 700 USD x 0,70 x 1,7 x 1200 = 999.600 -> redondeado a $100
    assert nuevos["PR-FEZ-S1-CR"] == 999600
    assert nuevos["VK-S20-NG"] == 307000 and nuevos["VK-S20-BR"] == 355600
    assert all(c["estado"] == "sube" and c["elegido"] for c in v["cambios"])


def test_mismo_dolar_no_cambia_nada():
    anotar()
    v = dolar.vista(tienda(), 1000)
    fez = next(c for c in v["cambios"] if c["sku"] == "PR-FEZ-S1-CR")
    assert fez["estado"] == "igual" and not fez["elegido"]


def test_productos_borrados_de_la_tienda_se_olvidan():
    anotar()
    sin_fez = [p for p in tienda() if p["id"] != 1]
    v = dolar.vista(sin_fez, 1100)
    assert {c["sku"] for c in v["cambios"]} == {"VK-S20-NG", "VK-S20-BR"}
    assert "1:11" not in dolar.leer()["variantes"]


def test_guardar_cotizacion():
    anotar()
    dolar.guardar_cotizacion(1500)
    assert dolar.leer()["cotizacion"] == 1500
