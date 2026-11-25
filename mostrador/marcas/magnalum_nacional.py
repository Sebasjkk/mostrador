"""
MAGNALUM NACIONAL: cada modelo (SPIRIT, BOMBAY...) con sus versiones de
distinta cantidad de luces (9080/5, 9080/8...). Las luces cuentan como
tamaño, asi que cada modelo es una publicacion. La foto del modelo esta en
el mismo PDF, al lado del nombre.
"""

import html
import re

from .comun import compacto, foto_del_pdf, guardar_foto, medida_de, numero, slug_foto, tipo_de, titulo, ul

MARCA = "Magnalum"
TITULO = "Magnalum nacional"

CODIGO = re.compile(r"\b(\d{4}/\d{1,2})\b")
PRECIO = re.compile(r"\$\s*([\d.]+,\d{2})")
ENCABEZADO = re.compile(r"\b(ARTICULO|DESCRIPCION|DE LISTA|ONLINE|ACERO ACERO)\b")
DESCRIPTIVAS = ("BASE", "ALTURA", "PARA", "ACERO", "ACRILICO", "ACRÍLICO", "CRISTAL", "LUCES", "HIERRO",
                "BRONCE", "VIDRIO", "LARGO", "DIAMETRO", "ANCHO", "MEDIDA", "LAMPARA", "LÁMPARA", "COLOR",
                "TERMINACION")


def reconoce(texto):
    t = texto.upper()
    if "MAGNALUM" not in t and "MAGNA-LUM" not in t:
        return 0
    # la nacional tiene dos columnas de precio (lista y venta por internet)
    return 15 + (10 if "VENTA POR INTERNET" in t or "ONLINE" in t else 0) + (5 if CODIGO.search(texto) else 0)


def arreglar_tildes(t):
    """Magnalum escribe las tildes al reves (ANDRÒMEDA) y el diametro como ǿ."""
    return t.translate(str.maketrans("ÀÈÌÒÙàèìòù", "ÁÉÍÓÚáéíóú")).replace("Ǿ", "Ø").replace("ǿ", "ø")


def titulo_modelo(l):
    """La linea con el nombre del modelo: todo mayusculas y sin precio."""
    t = re.sub(r"\s{2,}", " ", ENCABEZADO.sub("", l).strip(" -"))
    if not t or PRECIO.search(l) or CODIGO.search(l):
        return None
    if t != t.upper() or len(t) > 32 or re.fullmatch(r"[\d\s.]+", t):
        return None
    if t.split()[0].rstrip(".:") in DESCRIPTIVAS or re.match(r"^\d+\s*LUCES", t):
        return None
    if not re.search(r"[A-ZÁÉÍÓÚÀÈÌÒÙÑ]{3}", t):
        return None
    return arreglar_tildes(t).title()


def leer_pdf(ruta, carpeta=None, avance=None):
    """[{pagina, modelo, codigo, luces, base, precio_lista, desc}] y {modelo: foto}."""
    import pdfplumber
    filas, fotos = [], {}
    modelo = None
    item = {"codigo": None, "precios": None, "desc": []}

    def cerrar(pagina):
        nonlocal item
        if item["codigo"] and item["precios"]:
            base = next((re.sub(r"\s+", " ", d) for d in item["desc"] if d.upper().startswith("BASE")), "")
            base = re.sub(r"(?i)^base\s*(de\s*)?", "", arreglar_tildes(base)).strip(" .")
            filas.append({"pagina": pagina, "modelo": modelo, "codigo": item["codigo"],
                          "luces": int(item["codigo"].split("/")[1]), "base": base,
                          "precio_lista": numero(item["precios"][0]),
                          "desc": [arreglar_tildes(d) for d in item["desc"]]})
        item = {"codigo": None, "precios": None, "desc": []}

    with pdfplumber.open(ruta) as pdf:
        total = len(pdf.pages)
        for n, pg in enumerate(pdf.pages, 1):
            if n == 1:                       # la tapa, con las condiciones
                continue
            if avance:
                avance(f"Leyendo la lista: página {n} de {total}", n, total)
            titulos = []                     # (top, modelo) de esta pagina
            for linea in pg.extract_text_lines():
                l = linea["text"].strip()
                t = titulo_modelo(l)
                if t:
                    cerrar(n)
                    modelo = t
                    titulos.append((linea["top"], t))
                    continue
                cod = CODIGO.search(l)
                pre = PRECIO.findall(l)
                if cod and item["codigo"]:
                    cerrar(n)
                if len(pre) >= 2 and item["precios"]:
                    cerrar(n)
                if cod:
                    item["codigo"] = cod.group(1)
                if len(pre) >= 2:
                    item["precios"] = pre[:2]
                resto = PRECIO.sub("", CODIGO.sub("", l)).strip()
                if resto and not re.fullmatch(r"\d+", resto):
                    item["desc"].append(resto)
            # cada foto va con el modelo cuyo nombre esta mas cerca por arriba
            if carpeta and titulos:
                for im in pg.images:
                    centro = (im["top"] + im["bottom"]) / 2
                    arriba = [x for x in titulos if x[0] <= centro + 20]
                    top, mod = max(arriba) if arriba else min(titulos)
                    if mod in fotos:
                        continue
                    try:
                        datos = foto_del_pdf(im)
                    except Exception:        # noqa: BLE001
                        datos = None
                    if datos and len(datos) > 3000:
                        fotos[mod] = guardar_foto(datos, carpeta, slug_foto(mod))
        cerrar(total)
    return [f for f in filas if f["modelo"]], fotos


def leer(ruta, existentes, avance, carpeta=None):
    filas, fotos = leer_pdf(ruta, carpeta, avance)
    nuevas = [f for f in filas if compacto(f["codigo"]) not in existentes]
    por_modelo = {}
    for f in nuevas:
        por_modelo.setdefault(f["modelo"], []).append(f)
    disenos = []
    for modelo, fs in por_modelo.items():
        texto = " ".join([modelo] + fs[0]["desc"])
        tipo = tipo_de(texto) or "colgante"
        variantes = [{"codigo": f["codigo"], "precio_lista": f["precio_lista"],
                      "partes": {"luces": f"{f['luces']} luces" if f["luces"] != 1 else "1 luz",
                                 "medida": ("Base " + medida_de(f["base"])) if medida_de(f["base"]) else "",
                                 "potencia": ""},
                      "color": "", "foto": fotos.get(modelo), "detalle": " · ".join(f["desc"])} for f in fs]
        versiones = "; ".join(f"{f['luces']} luces: " + ", ".join(d.capitalize() for d in f["desc"]) for f in fs)
        disenos.append({
            "linea": modelo, "tipo": tipo, "nombre": titulo(modelo),
            "descripcion": f"<p>{html.escape(titulo(modelo))}, de Magnalum.</p>"
                           + ul([("Versiones", versiones), ("Código", ", ".join(f["codigo"] for f in fs))]),
            "fotos": [fotos[modelo]] if modelo in fotos else [],
            "fuente": f"lista nacional, página {fs[0]['pagina']}",
            "variantes": variantes})
    return disenos, []

