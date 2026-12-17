"""Pruebas de la carga de marcas: reglas de armado y lectores (sin tocar ninguna tienda)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mostrador import alta, marcas  # noqa: E402
from mostrador.marcas import comun, dabor, gmge, ronda  # noqa: E402

REGLA = {"descuentos": [], "multiplicador": 1, "redondeo": 0}
CATS = [{"id": 1, "name": {"es": "Interior"}, "parent": 0},
        {"id": 2, "name": {"es": "Colgantes"}, "parent": 1},
        {"id": 3, "name": {"es": "Plafones"}, "parent": 1},
        {"id": 4, "name": {"es": "Apliques"}, "parent": 9}]


def var(codigo, precio, medida="", potencia="", color="", luces="", foto=None, detalle=""):
    return {"codigo": codigo, "precio_lista": precio, "color": color, "foto": foto, "detalle": detalle,
            "partes": {"luces": luces, "medida": medida, "potencia": potencia}}


def diseno(nombre, tipo, variantes, fotos=("https://x/f.png",)):
    return {"linea": nombre.split()[-1], "tipo": tipo, "nombre": nombre, "descripcion": "<p>x</p>",
            "fotos": list(fotos), "variantes": variantes}


def armar(*disenos, productos=(), asignacion=None):
    return alta.armar(list(disenos), list(productos), CATS, REGLA, asignacion)["publicaciones"]


# ------------------------------------------------------------ reglas

def test_la_mas_barata_va_primera_y_su_foto_es_la_portada():
    p, = armar(diseno("Colgante Lenka 1 aro", "colgante", [
        var("L8648", 300, "Ø80 cm", "48W", foto="https://x/80.png"),
        var("L8624", 100, "Ø40 cm", "24W", foto="https://x/40.png"),
        var("L8636", 200, "Ø60 cm", "36W", foto="https://x/60.png")]))
    assert [v["codigo"] for v in p["variantes"]] == ["L8624", "L8636", "L8648"]
    assert p["fotos"][0] == "https://x/40.png"
    assert p["atributos"] == ["Tamaño"]
    assert p["variantes"][0]["valores"] == ["Ø40 cm · 24W"]


def test_solo_tamano_y_color_con_valores_legibles():
    p, = armar(diseno("Plafón Seema 60×53 cm", "plafon", [
        var("L6660", 350, "60×53 cm", color="Dorado"), var("L6560", 140, "60×53 cm", color="Negro")]))
    assert p["atributos"] == ["Color"]                    # la medida no cambia: no hay desplegable de tamaño
    assert [v["valores"] for v in p["variantes"]] == [["Negro"], ["Dorado"]]


def test_tamano_y_color_juntos():
    p, = armar(diseno("Colgante FUN", "colgante", [
        var("FUN-CO-40-BL", 100, "Ø40 cm", "30W", "Blanco"), var("FUN-CO-40-NG", 100, "Ø40 cm", "30W", "Negro"),
        var("FUN-CO-60-BL", 150, "Ø60 cm", "40W", "Blanco"), var("FUN-CO-60-NG", 150, "Ø60 cm", "40W", "Negro")]))
    assert p["atributos"] == ["Tamaño", "Color"]
    assert p["variantes"][0]["valores"] == ["Ø40 cm · 30W", "Blanco"]


def test_las_luces_cuentan_como_tamano():
    p, = armar(diseno("Roma", "colgante", [var("4048/8", 2, luces="8 luces"), var("4048/6", 1, luces="6 luces")]))
    assert p["atributos"] == ["Tamaño"] and p["variantes"][0]["valores"] == ["6 luces"]


def test_variantes_iguales_llevan_el_codigo():
    p, = armar(diseno("X", "colgante", [var("A-1", 1), var("A-2", 2)]))
    assert p["atributos"] == ["Tamaño"]
    assert [v["valores"][0] for v in p["variantes"]] == ["A-1", "A-2"]


def test_nota_de_precio_solo_con_varias_variantes():
    uno, dos = armar(diseno("Uno", "colgante", [var("U", 1)]), diseno("Dos", "colgante", [var("D1", 1, "Ø1 cm"), var("D2", 2, "Ø2 cm")]))
    assert alta.NOTA not in uno["descripcion"] and dos["descripcion"].endswith(alta.NOTA)
    assert uno["atributos"] == []


def test_aclara_el_control_remoto():
    con, sin = armar(diseno("Plafón A", "plafon", [var("A1", 1, detalle="Plafón LED 35W con control remoto")]),
                     diseno("Plafón B", "plafon", [var("B1", 1, detalle="Plafón LED 35W")]))
    assert con["descripcion"].startswith(alta.NOTA_CONTROL) and "control remoto" not in sin["descripcion"]


def test_categoria_del_tipo_con_su_padre():
    p, = armar(diseno("Colgante A", "colgante", [var("A", 1)]))
    assert p["categorias"] == [1, 2]


def test_sin_tipo_o_sin_foto_no_se_eligen_solas():
    sin_tipo, sin_foto = armar(diseno("Riel", "", [var("R", 1)]), diseno("Colgante B", "colgante", [var("B", 1)], fotos=()))
    assert not sin_tipo["elegido"] and not sin_foto["elegido"]
    assert "Sin foto" in sin_foto["motivo"]


def test_avisa_si_ya_hay_un_producto_con_ese_nombre():
    p, = armar(diseno("Plafón ICE", "plafon", [var("ICE-PL38BL", 1)]), productos=[{"id": 9, "name": {"es": "Plafón ICE"}}])
    assert not p["elegido"] and "Plafón ICE" in p["motivo"]


def test_lo_descartado_la_vez_anterior_no_se_elige():
    p, = alta.armar([diseno("Colgante A", "colgante", [var("A1", 1)])], [], CATS, REGLA, descartados=["a-1"])["publicaciones"]
    assert not p["elegido"] and "última vez" in p["motivo"]


def test_codigo_repetido_va_una_sola_vez():
    r = alta.armar([diseno("A", "colgante", [var("X1", 1)]), diseno("B", "colgante", [var("X1", 2), var("X2", 3)])],
                   [], CATS, REGLA)
    codigos = [v["codigo"] for p in r["publicaciones"] for v in p["variantes"]]
    assert codigos == ["X1", "X2"] and r["avisos"]


def test_mover_una_variante_a_otra_publicacion():
    pubs = armar(diseno("Colgante Lenka", "colgante", [var("L8624", 1, "Ø40 cm"), var("L8672", 9, "Ø72 cm")]),
                 asignacion={"L8672": "Colgante Lenka 3 aros"})
    assert sorted(p["nombre"] for p in pubs) == ["Colgante Lenka", "Colgante Lenka 3 aros"]


def test_precio_con_la_regla():
    r = alta.armar([diseno("A", "colgante", [var("A", 10000)])], [], CATS,
                   {"descuentos": [10], "multiplicador": 1.7, "redondeo": 100})
    assert r["publicaciones"][0]["variantes"][0]["precio"] == 15300


# ------------------------------------------------------------ ayudas de lectura

@pytest.mark.parametrize("texto,unidad,esperado", [
    ("Plafon circular ancho de aluminio de ø40cm de 33w led", "cm", "Ø40 cm"),
    ("Colgante forma cilindrica, de hilo ø370*h700mm de 40w", "cm", "Ø37×70 cm"),
    ("COLG PLACAS Ø600X125 54W", "mm", "Ø60×12,5 cm"),
    ("Colgante de chapa color madera de ø1,05mts. de 15w", "cm", "Ø105 cm"),
    ("sin medidas", "cm", ""),
])
def test_medida(texto, unidad, esperado):
    assert comun.medida_de(texto, unidad) == esperado


def test_separar_por_aros_y_forma():
    vs = [var("L8624", 1, detalle="Colgante 1 aro Ø40"), var("L8636", 2, detalle="Colgante 1 aro Ø60"),
          var("L8660", 3, detalle="Colgante 2 aros"), var("L86108", 4, detalle="Colgante 3 aros")]
    nombres = sorted(d["nombre"] for d in comun.separar("Lenka", "colgante", vs))
    assert nombres == ["Colgante Lenka 1 aro", "Colgante Lenka 2 aros", "Colgante Lenka 3 aros"]


def test_firma_iguala_tamanos_del_mismo_diseno():
    assert comun.firma("Colgante forma cilindrica, de hilo ø370*h700mm de 40w") == \
        comun.firma("Colgante forma cilindrica de hilo ø550*h1100mm de 60w")
    assert comun.firma("Aplique camarin 1 luz") == comun.firma("Aplique camarin 2 luces")
    assert comun.firma("Embutido redondo") != comun.firma("Embutido cuadrado")


@pytest.mark.parametrize("cod,esperado", [
    ("FUN-PL-60-NG", ("FUN-PL", "60", "Negro")), ("HOLE-L BL", ("HOLE", "L", "Blanco")),
    ("ICE-PL38BL", ("ICE-PL38", None, "Blanco")), ("BALL-AP", ("BALL-AP", None, None)),
])
def test_gmge_partes_del_codigo(cod, esperado):
    assert gmge.partes_codigo(cod) == esperado


def test_dabor_sin_cantidad_y_talle():
    assert dabor.sin_cantidad("DAKAR-PS (1u)") == "DAKAR-PS"
    assert dabor.talle_de("DAKAR-PS") == "Chico" and dabor.talle_de("ARCILA-L") == "Grande"
    assert dabor.talle_de("EMBU-8") == ""


@pytest.mark.parametrize("texto,esperado", [
    ("Ø: 60cm + 40cm", "Ø60+40 cm"), ("Ø:85cm H:85cm", "Ø85 cm"), ("L: 40cm A:40cm", "40×40 cm"),
    ("L:48cm H:10cm A:35cm", "48×35 cm"), ("H:170cm", "alto 170 cm"), ("", "")])
def test_ronda_medida(texto, esperado):
    assert ronda._medida(texto) == esperado


def test_ronda_colores_de_un_codigo_sin_color():
    assert ronda._colores("BEIGE, BLANCO O NEGRO") == ["beige", "blanco", "negro"]
    assert ronda._colores("NEGRO/MADERA") == []          # es un solo acabado
    assert ronda._colores("CROMO") == []


def test_ronda_redondos_aparte_de_cuadrados():
    f = lambda cod, med: {"codigo": cod, "redondo": "Ø" in med, "cuadrado": ronda._cuadrado(med),  # noqa: E731
                          "ancho": ronda._ancho(med), "sin_medida": not med}
    g = ronda._por_forma({("Plafón Patagonia", "plafon"): [f("8500cr", "Ø:40cm"), f("8545cr", "L:40cm A:40cm"),
                                                              f("8542cr", "L:25cm A:15,5cm")]})
    assert {k[0]: [x["codigo"] for x in v] for k, v in g.items()} == {
        "Plafón Patagonia redondo": ["8500cr"], "Plafón Patagonia cuadrado": ["8545cr", "8542cr"]}
    g = ronda._por_forma({("Colgante Lio", "colgante"): [f("20813bl", "Ø:30cm"), f("20823bl", "L:73cm A:10cm")]})
    assert sorted(k[0] for k in g) == ["Colgante Lio lineal", "Colgante Lio redondo"]


LISTA_RONDA = Path(r"E:\herramienta imperio iluminacion\Documentos por proveedor\Marcha iluminacion"
                   r"\RONDA 05-05-2026 -20% X1.70 GANANCIA.pdf")


@pytest.mark.skipif(not LISTA_RONDA.exists(), reason="la lista completa de Ronda no esta en esta PC")
def test_ronda_lista_completa():
    assert ronda.es_tabla(LISTA_RONDA)
    filas = {f["codigo"]: f for f in ronda.leer_tabla(LISTA_RONDA)}
    # "2010 ... BEIGE, BLANCO O NEGRO" -> un codigo por color, como en la web
    assert {c: filas[c]["precio_lista"] for c in ("2010bg", "2010bl", "2010ne")} == dict.fromkeys(
        ("2010bg", "2010bl", "2010ne"), 521600)
    assert filas["2010ne"]["linea"] == "Mandala" and filas["2010ne"]["luces"] == "8 luces"
    assert filas["731360ne"]["medida"] == "Ø60+40 cm" and filas["731360ne"]["precio_lista"] == 319500
    # en las paginas con otras columnas (ECO, CROM, DROP) tambien
    assert filas["1503ne"]["medida"] == "70×10 cm" and filas["1503ne"]["luces"] == "5 luces"
    # "CROMO CADA PLAQUETA DE 6.8W": el color es cromo
    assert filas["8500cr"]["color"] == "Cromo" and "cromo, cada plaqueta" in filas["8500cr"]["desc"]


@pytest.mark.parametrize("texto,clave", [
    ("www.markasiluminacion.com  MARKAS ILUMINACIÓN S.R.L.", "markas"),
    ("GMGE HOJA: 1\nEMISION DE LISTA DE PRECIOS", "gmge"),
    ("MAGNALUM\nLISTA .COLUMNA VENTA POR INTERNET\n9080/5", "magnalum_nacional"),
    ("MAGNALUM\nILUMINACION\nLOS PRECIOS SON DE CONTADO NETO MAS IVA\nOM 1010/80", "magnalum_importado"),
    ("INDICE\nARTEFACTOS ILUMINACION\nDABOR", "dabor"),
    ("Los pagos remitidos a MENTRAU S.A.", "vonderk"),
    ("Lista de precios\nIluminación Ronda S.A. · Agüero 762, CABA · iluminacionronda.com.ar", "ronda"),
])
def test_reconoce_la_marca_por_el_texto(texto, clave):
    (puntaje, m), (segundo, _) = marcas.puntajes(texto)[:2]
    assert marcas.clave(m) == clave and puntaje >= marcas.MINIMO and puntaje > segundo


def test_texto_de_otra_marca_no_se_reconoce():
    (puntaje, _), = marcas.puntajes("Lista de precios de Iluminación Pepito")[:1]
    assert puntaje < marcas.MINIMO


# ------------------------------------------------------------ con las listas de verdad (si estan en esta PC)

DOCS = Path(r"E:\herramienta imperio iluminacion\Documentos por proveedor")
ARCHIVOS = sorted(p for p in DOCS.rglob("*") if p.suffix.lower() in (".pdf", ".xlsx")) if DOCS.exists() else []
ESPERADO = [("markas", "MARKAS"), ("magnalum_importado", "MAGNALUM IMPORTADO"), ("magnalum_nacional", "MAGNALUM NACIONAL"),
            ("gmge", "GMGE"), ("dabor", "DABOR"), ("ronda", "RONDA"), ("vonderk", "VONDERK"), ("vonderk", "LISTA DE PRECIOS - "),
            ("leuk", "LEUK"), ("ara", "ARA "), ("delta", "DELTA"), ("imdi", "IMDI"), ("nikel", "NIKEL"),
            ("perfecta", "PERFECTA"), ("fiumine", "FIUMINE")]


@pytest.mark.skipif(not ARCHIVOS, reason="las listas de los proveedores no estan en esta PC")
@pytest.mark.parametrize("archivo", ARCHIVOS, ids=lambda p: p.name[:40])
def test_detecta_las_listas_reales(archivo):
    esperado = next((c for c, pref in ESPERADO if archivo.name.upper().startswith(pref)), None)
    m = marcas.detectar(archivo)
    assert (marcas.clave(m) if m else None) == esperado


class _TiendaFalsa:
    def post(self, ruta, cuerpo):
        return {"id": 7, "variants": [{"id": 70 + i, "sku": v["sku"]} for i, v in enumerate(cuerpo["variants"])]}


class _TareaFalsa:
    def anotar(self, linea):
        pass


@pytest.mark.parametrize("marca,esperado", [
    ("Magnalum", ["original", "portada", "original"]),      # la foto de la marca primera
    ("Markas", ["portada", "original", "original"]),        # la recortada sobre gris primera
])
def test_orden_de_fotos_por_marca(monkeypatch, marca, esperado):
    subidas = []

    def subir(tn, pid, datos, nombre="", posicion=None, normalizar_esta=None):
        subidas.append((posicion, "portada" if datos == b"gris" else "original"))
        return {"id": 100 + posicion}
    monkeypatch.setattr(alta, "_bytes", lambda f: f.encode())
    monkeypatch.setattr(alta.fotos, "subir", subir)
    monkeypatch.setattr(alta.portadas, "portada", lambda datos: (b"gris", True))
    p = {"nombre": "Lámpara", "descripcion": "", "fotos": ["a.jpg", "b.jpg"],
         "variantes": [{"codigo": "X1", "precio": 10, "precio_lista": 5, "valores": [], "foto": "a.jpg"}]}
    r = alta._crear_una(_TiendaFalsa(), p, marca, _TareaFalsa())
    assert [s for _, s in sorted(subidas)] == esperado
    assert r["fotos"] == 3
