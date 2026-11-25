"""
GMGE: la lista en PDF es una tabla (ARTICULO | NOMBRE | MED. | LISTA1 | FOTO)
con el nombre abreviado. La ficha de la web (gmge.com.ar) trae la descripcion,
el acabado, las medidas y las fotos en alta (las del PDF son miniaturas). Se
busca cada codigo con el buscador de la web.

Los codigos de un mismo diseño comparten la raiz y cambian el final:
FUN-PL-40-NG / FUN-PL-60-BL (tamaño y color), HOLE-M / HOLE-L BL. Las
distintas piezas de una linea (BALL-AP, BALL-LM, BALL-LP) van aparte.
"""

import html
import re

from .comun import NOMBRE_TIPO, compacto, en_paralelo, limpiar_html, medida_de, pagina, potencia_de, tipo_de, ul

MARCA = "GMGE"
WEB = "https://gmge.com.ar/"
PRECIO = re.compile(r"^\d+\.\d{2}$")
COLORES = {"BL": "Blanco", "BCO": "Blanco", "NG": "Negro", "NEG": "Negro", "DO": "Dorado", "DOR": "Dorado",
           "OR": "Oro", "CR": "Cromo", "MAD": "Madera", "GR": "Gris", "BR": "Bronce", "CO": None}
TALLES = {"XS": "Extra chico", "S": "Chico", "M": "Mediano", "L": "Grande", "XL": "Extra grande", "XXL": "XXL"}
# pieza de la linea, por el codigo
PIEZAS = {"AP": "aplique", "PL": "plafon", "CO": "colgante", "LM": "mesa", "LP": "pie", "VE": "mesa", "EMB": "embutido"}


def reconoce(texto):
    t = texto.upper()
    return (20 if re.search(r"\bGMGE\b", t) else 0) + (10 if "EMISION DE LISTA DE PRECIOS" in t else 0)


def leer_pdf(ruta, avance=None):
    """[{codigo, nombre, precio_lista, pagina}]. (Las fotos del PDF son miniaturas: no sirven.)"""
    import pdfplumber
    filas = []
    with pdfplumber.open(ruta) as pdf:
        total = len(pdf.pages)
        for n, pg in enumerate(pdf.pages, 1):
            if avance:
                avance(f"Leyendo la lista: página {n} de {total}", n, total)
            ws = pg.extract_words()
            precios = [w for w in ws if w["x0"] >= 320 and PRECIO.match(w["text"])]
            for p in precios:
                y = (p["top"] + p["bottom"]) / 2
                fila = sorted((w for w in ws if abs((w["top"] + w["bottom"]) / 2 - y) < 4 and w is not p),
                              key=lambda w: w["x0"])
                cod = " ".join(w["text"] for w in fila if w["x0"] < 118).strip()
                nom = " ".join(w["text"] for w in fila if 118 <= w["x0"] < 320).strip()
                if cod and cod.upper() != "ARTICULO":
                    filas.append({"codigo": cod, "nombre": nom, "precio_lista": float(p["text"]), "pagina": n})
    return filas


def buscar(cod):
    """La ficha de la web para un codigo: se busca el codigo entero y, si no
    aparece, sin el color del final y despues solo la raiz."""
    raiz, _, _ = partes_codigo(cod)
    for q in dict.fromkeys((cod, re.sub(r"[\s-]+(BL|NG|B|N)$", "", cod), raiz, raiz.split("-")[0])):
        t = pagina(WEB + "ajax/grilla-productos.php",
                   params={"action": "ajax", "page": 1, "query": q, "cat": "", "orden": "", "per_page": 60,
                           "pd_etiqueta": ""})
        res = re.findall(r"window\.location\.href='([^']+)'\"[^>]*>\s*<img [^>]*alt=\"([^\"]*)\"", t)
        if res:
            exacto = [u for u, alt in res if compacto(html.unescape(alt)) == compacto(cod)]
            url = (exacto or [res[0][0]])[0]
            return "https:" + url if url.startswith("//") else url
    return None


def ficha(url):
    t = pagina(url)
    datos = {}
    for k, v in re.findall(r'<div class="text-primary text-uppercase">([^<]+)</div></div>\s*'
                           r'<div class="col-11 offset-1"><p>(.*?)</p>', t, re.S):
        datos[limpiar_html(k).lower()] = limpiar_html(v)
    desc = re.search(r'<div class="col-11 offset-1 mb-4">(.*?)</div>', t, re.S)
    fotos = []
    for f in re.findall(r'href="([^"]*/img/productos/grandes/[^"]+)"', t):
        f = "https:" + f if f.startswith("//") else f
        if f not in fotos:
            fotos.append(f)
    # la amplia de la primera va primero (es la mejor); las _1, _2... suelen ser planos
    m = re.search(r"/grandes/(\d+)\.jpg", " ".join(fotos))
    if m:
        fotos = [f"https://gmge.com.ar/img/productos/amplias/{m.group(1)}.jpg"] + \
                [f for f in fotos if not f.endswith(f"/grandes/{m.group(1)}.jpg")]
    return {"descripcion": limpiar_html(desc.group(1)) if desc else "", "datos": datos, "fotos": fotos}


def partes_codigo(cod):
    """'FUN-PL-60-NG' -> raiz 'FUN-PL', talle '60', color 'Negro'."""
    tokens = [x for x in re.split(r"[-\s]+", cod.upper()) if x]
    color = talle = None
    pegado = re.fullmatch(r"(.*\d)(BL|NG|GR)", tokens[-1]) if tokens else None     # ICE-PL38BL
    if pegado and len(tokens) > 1:
        tokens[-1], color = pegado.group(1), COLORES.get(pegado.group(2)) or "Gris"
    while len(tokens) > 1:
        t = tokens[-1]
        if t in COLORES and COLORES[t] and color is None:
            color = COLORES[t]
        elif (t in TALLES or re.fullmatch(r"\d+[A-Z]?", t)) and talle is None:
            talle = t
        else:
            break
        tokens.pop()
    return "-".join(tokens), talle, color


def leer(ruta, existentes, avance, carpeta=None):
    avisos = []
    filas = [f for f in leer_pdf(ruta, avance) if compacto(f["codigo"]) not in existentes]
    avance(f"{len(filas)} códigos nuevos. Buscando las fichas en la web de GMGE…")
    if not filas:
        return [], avisos
    hechas = [0]

    def traer(f):
        try:
            url = buscar(f["codigo"])
            r = ficha(url) if url else None
        except Exception:        # noqa: BLE001
            r = None
        hechas[0] += 1
        avance(f"Fichas de la web: {hechas[0]} de {len(filas)}", hechas[0], len(filas))
        return r
    for f, r in zip(filas, en_paralelo(traer, filas, hilos=6)):
        f["web"] = r
    sin_web = [f["codigo"] for f in filas if not f["web"]]
    if sin_web:
        avisos.append(f"{len(sin_web)} códigos no están en la web de GMGE (sin foto: quedan ocultos): "
                      + ", ".join(sin_web[:20]) + (" …" if len(sin_web) > 20 else ""))

    # TRAKSLIM-CO125B / TRAKSLIM-CO125N: la B y la N pegadas al final son el color
    codigos = {f["codigo"].upper() for f in filas}
    for f in filas:
        c = f["codigo"].upper()
        if re.search(r"[A-Z0-9]{2}[BN]$", c) and c[:-1] + {"B": "N", "N": "B"}[c[-1]] in codigos:
            f["base"], f["color_bn"] = c[:-1], {"B": "Blanco", "N": "Negro"}[c[-1]]

    grupos = {}
    for f in filas:
        raiz, talle, color = partes_codigo(f.get("base", f["codigo"]))
        color = f.get("color_bn") or color
        w = f["web"] or {"descripcion": "", "datos": {}, "fotos": []}
        texto = f"{w['descripcion']} {f['nombre']}"
        pieza = next((PIEZAS[t] for t in reversed(raiz.split("-")) if t in PIEZAS), "")
        tipo = pieza or tipo_de(texto) or ("plafon" if re.match(r"PL\b", f["nombre"]) else "")
        med = (w["datos"].get("medidas") or "")
        f.update(raiz=raiz, tipo=tipo, color=color or w["datos"].get("acabado", "").capitalize() or "",
                 medida=medida_de(med) or medida_de(f["nombre"], "mm") or (TALLES.get(talle or "", talle or "")),
                 potencia=w["datos"].get("potencia", "").upper().replace(" ", "") or potencia_de(f["nombre"]),
                 fotos=w["fotos"], texto=w["descripcion"] or f["nombre"])
        grupos.setdefault((raiz, tipo), []).append(f)

    for fs in grupos.values():
        # la ficha de una linea entera trae una sola medida: si dos tamaños quedan
        # con la misma, se usa la del nombre en la lista (en mm) o el talle
        if len({f["medida"] for f in fs}) < len({partes_codigo(f.get("base", f["codigo"]))[1] for f in fs}):
            for f in fs:
                talle = partes_codigo(f.get("base", f["codigo"]))[1] or ""
                f["medida"] = medida_de(f["nombre"], "mm") or TALLES.get(talle, talle)

    disenos = []
    for (raiz, tipo), fs in grupos.items():
        linea = raiz.split("-")[0]
        nombre = " ".join(x for x in (NOMBRE_TIPO.get(tipo, ""), linea) if x)
        if not tipo:
            avisos.append(f"Sin tipo claro (revisá el nombre y la categoría): {', '.join(f['codigo'] for f in fs)}")
        desc = fs[0]["texto"]
        lampara = fs[0]["web"]["datos"].get("lámpara", "") if fs[0]["web"] else ""
        disenos.append({
            "linea": linea, "tipo": tipo, "nombre": nombre,
            "descripcion": f"<p>{html.escape(desc[:1].upper() + desc[1:])}.</p>" + ul(
                [("Lámpara", lampara), ("Medidas", fs[0]["medida"] if len(fs) == 1 else ""),
                 ("Código", ", ".join(f["codigo"] for f in fs))]),
            "fotos": list(dict.fromkeys(x for f in fs for x in f["fotos"]))[:8],
            "fuente": "gmge.com.ar" if any(f["web"] for f in fs) else f"lista, página {fs[0]['pagina']}",
            "variantes": [{"codigo": f["codigo"], "precio_lista": f["precio_lista"],
                           "partes": {"luces": "", "medida": f["medida"], "potencia": f["potencia"]},
                           "color": f["color"], "foto": f["fotos"][0] if f["fotos"] else None,
                           "detalle": f"{f['codigo']} {f['nombre']}"} for f in fs]})
    return disenos, avisos

