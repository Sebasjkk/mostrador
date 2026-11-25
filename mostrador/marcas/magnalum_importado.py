"""
MAGNALUM IMPORTADO: una fila por articulo, en columnas (codigo, foto,
nombre, medidas, potencia, descripcion, precio), con la foto embebida al
lado. Los renglones seguidos del mismo modelo (ZOE 3 / ZOE 5 / ZOE 10) van
juntos como variantes de tamaño.
"""

import html
import re
from collections import Counter

from .comun import compacto, foto_del_pdf, guardar_foto, numero, potencia_de, slug_foto, tipo_de, titulo, ul
from .magnalum_nacional import arreglar_tildes

MARCA = "Magnalum"
TITULO = "Magnalum importado"

# columnas por posicion horizontal (puntos)
COLUMNAS = [("codigo", 0), ("foto", 145), ("nombre", 245), ("medidas", 318),
            ("potencia", 405), ("descripcion", 442), ("precio", 505)]
PRECIO = re.compile(r"^\d{1,3}(?:\.\d{3})*,\d{2}$")
NO_MODELO = {"COLGANTE", "ARAÑA", "ARANA", "PLAFON", "APLIQUE", "LAMPARA", "VELADOR"}
CONECTORES = {"DE", "X", "CON", "Y", "EN"}
TIPOS = ("APLIQUE", "PLAFON", "VELADOR")


def reconoce(texto):
    t = texto.upper()
    if "MAGNALUM" not in t or "VENTA POR INTERNET" in t or "ONLINE" in t:   # esas son de la nacional
        return 0
    # la importada: "LOS PRECIOS SON DE CONTADO NETO" y codigos tipo "OM 1010/80"
    return 15 + (10 if "CONTADO NETO" in t else 0) + (5 if re.search(r"\b[A-Z]{2,3}\s?\d{3,4}/\d+", t) else 0)


def _columna(x0):
    nombre = COLUMNAS[0][0]
    for col, desde in COLUMNAS:
        if x0 >= desde:
            nombre = col
    return nombre


def articulos(ruta, avance=None):
    """[{pagina, codigo, nombre, medidas, potencia, descripcion, precio_lista, foto (bytes)}]."""
    import pdfplumber
    salida = []
    with pdfplumber.open(ruta) as pdf:
        total = len(pdf.pages)
        for pagina, pg in enumerate(pdf.pages, 1):
            if avance:
                avance(f"Leyendo la lista: página {pagina} de {total}", pagina, total)
            palabras = pg.extract_words()
            precios = sorted(((w["top"] + w["bottom"]) / 2, w) for w in palabras
                             if w["x0"] >= 505 and PRECIO.match(w["text"]))
            if not precios:
                continue
            ys = [y for y, _ in precios]
            cortes = [0] + [(a + b) / 2 for a, b in zip(ys, ys[1:])] + [pg.height]
            arriba = min((w["bottom"] for w in palabras if w["text"] == "PRECIO"), default=0)
            for i, (y, w_precio) in enumerate(precios):
                desde, hasta = max(cortes[i], arriba), cortes[i + 1]
                t_desde, t_hasta = max(desde, y - 40), min(hasta, y + 40)
                cols = {c: [] for c, _ in COLUMNAS}
                for w in palabras:
                    centro = (w["top"] + w["bottom"]) / 2
                    if t_desde <= centro < t_hasta and w is not w_precio and w["text"] != "$":
                        cols[_columna(w["x0"])].append((round(w["top"]), w["x0"], w["text"]))
                texto = {c: " ".join(t for _, _, t in sorted(v)) for c, v in cols.items()}
                foto = None
                for im in pg.images:
                    if desde <= (im["top"] + im["bottom"]) / 2 < hasta:
                        try:
                            foto = foto_del_pdf(im)
                        except Exception:        # noqa: BLE001
                            foto = None
                        break
                codigo = re.sub(r"\s+", " ", texto["codigo"]).strip()
                codigo = re.sub(r"\s+(COLGANTES?|APLIQUE|PLAFON)$", "", codigo)
                salida.append({
                    "pagina": pagina, "codigo": codigo, "nombre": arreglar_tildes(texto["nombre"]).strip(),
                    "medidas": texto["medidas"].strip(),
                    "potencia": re.sub(r"(?<=\d) (?=\d)", "", texto["potencia"]).strip(),
                    "descripcion": texto["descripcion"].replace("- ", "-").strip(),
                    "precio_lista": numero(w_precio["text"]), "foto": foto})
    return salida


def _tipo(nombre):
    return next((t for t in TIPOS if t in nombre.upper()), "")


def agrupar(arts):
    """Renglones seguidos del mismo modelo (misma primera palabra y mismo tipo)."""
    grupos = []
    for a in arts:
        palabra = (a["nombre"].split() or [""])[0]
        g = grupos[-1] if grupos else None
        if g and palabra and palabra.upper() not in NO_MODELO and g["palabra"] == palabra \
                and g["tipo"] == _tipo(a["nombre"]):
            g["articulos"].append(a)
        else:
            grupos.append({"palabra": palabra, "tipo": _tipo(a["nombre"]), "articulos": [a]})
    return [g["articulos"] for g in grupos]


def nombre_comun(nombres):
    comun = []
    for palabras in zip(*[n.split() for n in nombres]):
        if len(set(palabras)) > 1:
            break
        comun.append(palabras[0])
    while comun and comun[-1].upper() in CONECTORES:
        comun.pop()
    return " ".join(comun)


def leer(ruta, existentes, avance, carpeta=None):
    arts = articulos(ruta, avance)
    repetidos = {c for c, n in Counter(a["codigo"] for a in arts).items() if n > 1}
    for a in arts:
        # el mismo codigo en dos renglones: se distingue con la primera palabra del nombre
        a["sku"] = a["codigo"] + (f" {a['nombre'].split()[0]}" if a["codigo"] in repetidos and a["nombre"] else "")
    disenos = []
    for grupo in agrupar(arts):
        grupo = [a for a in grupo if compacto(a["sku"]) not in existentes]
        if not grupo:
            continue
        nombres = [a["nombre"] for a in grupo]
        comun = nombre_comun(nombres) if len(grupo) > 1 else nombres[0]
        nombre = titulo((comun or nombres[0]).title())
        restos = [n[len(comun):].strip() for n in nombres]
        usar_resto = len(grupo) > 1 and all(restos) and len(set(restos)) == len(restos)
        medidas = [a["medidas"].capitalize() for a in grupo]
        usar_medida = not usar_resto and all(medidas) and len(set(medidas)) == len(medidas)
        variantes, fotos = [], []
        for i, a in enumerate(grupo):
            foto = guardar_foto(a["foto"], carpeta, slug_foto(nombre)) if a["foto"] and carpeta else None
            if foto and foto not in fotos:
                fotos.append(foto)
            etiqueta = (titulo(restos[i].title()) if usar_resto else medidas[i][:60] if usar_medida else "")
            variantes.append({"codigo": a["sku"], "precio_lista": a["precio_lista"],
                              "partes": {"luces": "", "medida": etiqueta, "potencia": potencia_de(a["potencia"])},
                              "color": "", "foto": foto,
                              "detalle": " ".join(x for x in (a["nombre"], a["medidas"], a["potencia"]) if x)})
        if len(grupo) == 1:
            a = grupo[0]
            datos = [("Medidas", a["medidas"].capitalize()), ("Potencia", a["potencia"]),
                     ("Materiales", a["descripcion"].capitalize()), ("Código", a["codigo"])]
        else:
            datos = [("Versiones", "; ".join(f"{titulo(a['nombre'].title())}: {a['medidas'].lower()}" for a in grupo)),
                     ("Materiales", grupo[0]["descripcion"].capitalize()),
                     ("Código", ", ".join(a["codigo"] for a in grupo))]
        disenos.append({
            "linea": nombre, "tipo": tipo_de(" ".join(nombres)) or "colgante", "nombre": nombre,
            "descripcion": f"<p>{html.escape(nombre)}, de Magnalum.</p>" + ul(datos),
            "fotos": fotos, "fuente": f"lista importados, página {grupo[0]['pagina']}",
            "variantes": variantes})
    return disenos, []
