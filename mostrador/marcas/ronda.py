"""
RONDA (Iluminacion Ronda S.A.): la lista en PDF es una tabla
(Foto | Codigo | Descripcion | Precio de lista) en pesos, sin IVA. Los codigos
son el modelo + el color: 809240ne = modelo 809240 en negro (bl blanco,
ne negro, ma madera).

La web (iluminacionronda.com.ar/producto/<modelo>/) trae el nombre de la
linea ("Plafón Nova"), su descripcion y las fotos en alta (las del PDF son
chicas). Los modelos con el mismo nombre en la web (809240 y 809250: Plafón
Nova Ø40 y Ø50) van juntos como tamaños; las formas distintas van aparte.
"""

import html
import json
import re

from .comun import (NOMBRE_TIPO, compacto, en_paralelo, foto_del_pdf, forma_de, guardar_foto, limpiar_html, luces_de,
                    medida_de, pagina, potencia_de, separar, sin_tildes, tipo_de, titulo, ul)

MARCA = "Ronda"
WEB = "https://iluminacionronda.com.ar"
COLORES = {"bl": "Blanco", "ne": "Negro", "ma": "Madera", "do": "Dorado", "cr": "Cromo", "ac": "Acero",
           "or": "Oro", "gr": "Gris", "co": "Cobre"}
CODIGO = re.compile(r"^(\d{4,6})([a-z]{2})$")


def reconoce(texto):
    t = texto.lower()
    return (20 if "iluminacionronda" in t else 0) + (10 if "iluminación ronda" in t or "iluminacion ronda" in t else 0)


def leer_pdf(ruta, avance=None):
    """[{codigo, modelo, color, desc, precio_lista, pagina}]."""
    import pdfplumber
    filas = []
    with pdfplumber.open(ruta) as pdf:
        total = len(pdf.pages)
        for n, pg in enumerate(pdf.pages, 1):
            if avance:
                avance(f"Leyendo la lista: página {n} de {total}", n, total)
            ws = pg.extract_words()
            cods = sorted((w for w in ws if 110 <= w["x0"] < 210 and CODIGO.match(w["text"])), key=lambda w: w["top"])
            for i, c in enumerate(cods):
                desde = c["top"] - 14
                # el ultimo renglon de la pagina termina a dos lineas de su codigo (abajo esta el pie)
                hasta = cods[i + 1]["top"] - 14 if i + 1 < len(cods) else c["top"] + 24
                desc = [w for w in ws if 205 <= w["x0"] < 470 and desde <= w["top"] < hasta]
                desc = " ".join(w["text"] for w in sorted(desc, key=lambda w: (round(w["top"]), w["x0"])))
                precio = [w for w in ws if w["x0"] >= 470 and abs(w["top"] - c["top"]) < 14
                          and re.fullmatch(r"[\d.]+(,\d+)?", w["text"])]
                if not precio:
                    continue
                m = CODIGO.match(c["text"])
                filas.append({"codigo": c["text"], "modelo": m.group(1), "color": COLORES.get(m.group(2), m.group(2)),
                              "desc": re.sub(r"\s+", " ", desc).strip(),
                              "precio_lista": float(precio[0]["text"].replace(".", "").replace(",", ".")),
                              "pagina": n})
    return filas


# ---------------------------------------------------------- la lista completa
# La lista general (47 paginas) es otra tabla: titulo "LINEA MANDALA - PORTALAMPARA
# G-9 ACABADOS DISPONIBLES: ..." y debajo Codigo | Aplicacion | Medidas | Luces |
# Acabados | Observaciones | Precio. Hay codigos sin color ("2010 ... BEIGE, BLANCO
# O NEGRO") que en la web son uno por color (2010bg, 2010bl, 2010ne).

SUFIJO = {"blanco": "bl", "negro": "ne", "beige": "bg", "cromo": "cr", "acero": "ac", "cobre": "co", "oro": "oo",
          "madera": "ma", "dorado": "do", "gris": "gr", "satinado": "sa", "serigrafiado": "se", "perlado": "pe"}
COLOR_SUFIJO = {v: k.capitalize() for k, v in SUFIJO.items()}
CODIGO_TABLA = re.compile(r"^(\d{3,6})([a-z]{2})?$")
LINEA = re.compile(r"LINEA\s*(.+?)\s*-\s*(?:PORTALAMPARAS?|PLAQUETAS?|Z-PLAQUETAS)\b"
                   r"|LINEA\s*([A-Z0-9ÁÉÍÓÚÑ]+(?:\s[A-Z0-9]{1,3})?)(?=\s|$)")
# Las columnas cambian de lugar de una seccion a otra: solo Observaciones y Precio
# estan siempre a la derecha; el resto se reconoce por lo que dice.
X_OBS, X_PRECIO = 445, 545
PARTES = re.compile(
    r"^(?P<aplicacion>(?:(?!(?:[ØøLAPHD]|Tubo|Hueco|DIFUSOR)\s?:|\d)\S+\s*)*)"
    r"(?P<medidas>(?:(?:[ØøLAPHD]|Tubo|Hueco|DIFUSOR\s+[LA])\s?:\s?[\d.,]+\s?(?:cm|m)?(?:\s?\+\s?[\d.,]+\s?(?:cm)?)*\s*)*)"
    r"(?P<luces>\d+\s+(?:LUCES|LUZ)\b)?\s*(?P<acabados>.*)$")


def es_tabla(ruta):
    import pdfplumber
    with pdfplumber.open(ruta) as pdf:
        for pg in pdf.pages[:10]:
            t = pg.extract_text() or ""
            if "Aplicaci" in t and "Observaciones" in t:
                return True
    return False


def _renglones(ws, tolerancia=4):
    filas = []
    for w in sorted(ws, key=lambda w: (w["top"], w["x0"])):
        if filas and w["top"] - filas[-1][0] <= tolerancia:
            filas[-1][1].append(w)
        else:
            filas.append((w["top"], [w]))
    return [(top, sorted(f, key=lambda w: w["x0"])) for top, f in filas]


def _medida(texto):
    """'Ø: 60cm + 40cm H:110cm' -> 'Ø60+40 cm'; 'L:40cm A:40cm' -> '40×40 cm'."""
    t = texto.replace(" ", "")
    d = re.search(r"[ØøÐ]:?([\d,]+)(?:cm)?((?:\+[\d,]+(?:cm)?)*)", t)
    if d:
        extra = re.sub(r"cm", "", d.group(2) or "")
        return f"Ø{d.group(1)}{extra} cm"
    lados = [re.search(rf"{k}:?([\d,]+)", t) for k in ("L", "A", "P")]
    lados = [m.group(1) for m in lados if m]
    if lados:
        return "×".join(lados) + " cm"
    h = re.search(r"H:?([\d,]+)", t)
    return f"alto {h.group(1)} cm" if h else ""


def _cuadrado(texto):
    t = texto.replace(" ", "")
    lado, ancho = re.search(r"L:?([\d,]+)", t), re.search(r"A:?([\d,]+)", t)
    return bool(lado and ancho and lado.group(1) == ancho.group(1))


def _ancho(texto):
    """Ancho / largo (0 si no hay ancho): 80x10 es una barra (0,12), 48x35 un rectangulo (0,7)."""
    t = texto.replace(" ", "")
    lado, ancho = re.search(r"L:?([\d,]+)", t), re.search(r"A:?([\d,]+)", t)
    if not (lado and ancho):
        return 0
    a, b = (float(x.group(1).replace(",", ".")) for x in (lado, ancho))
    return min(a, b) / max(a, b) if max(a, b) else 0


def fotos_de_la_lista(ruta, carpeta):
    """{codigo o modelo: ruta} de las fotos del PDF, para los modelos que no estan en la web.

    Cada foto es un marco (256x256), la foto del producto y la etiqueta con el
    codigo abajo: se busca la foto que esta justo arriba de cada etiqueta."""
    import pdfplumber
    salida = {}
    with pdfplumber.open(ruta) as pdf:
        for pg in pdf.pages:
            ws = pg.extract_words(x_tolerance=1.5)
            filas_precio = [w["top"] for w in ws if w["text"] == "$"]
            for w in ws:
                m = CODIGO_TABLA.match(w["text"])
                if not m or w["x0"] < 40 or any(abs(w["top"] - t) < 4 for t in filas_precio):
                    continue
                cx = (w["x0"] + w["x1"]) / 2
                fotos = [im for im in pg.images
                         if im["x0"] - 3 <= cx <= im["x1"] + 3 and im["top"] < w["top"] <= im["bottom"] + 30
                         and tuple(im["srcsize"]) != (256, 256) and im["bottom"] - im["top"] > 30]
                if not fotos or w["text"] in salida:
                    continue
                im = max(fotos, key=lambda im: (im["x1"] - im["x0"]) * (im["bottom"] - im["top"]))
                try:
                    datos = foto_del_pdf(im)
                except Exception:        # noqa: BLE001  (una foto rara no frena la lectura)
                    datos = None
                if datos:
                    ruta_foto = guardar_foto(datos, carpeta, f"ronda-{w['text']}")
                    salida[w["text"]] = ruta_foto
                    salida.setdefault(m.group(1), ruta_foto)
    return salida


def _colores(acabados):
    """'BEIGE, BLANCO O NEGRO' -> ['beige', 'blanco', 'negro']; 'NEGRO/MADERA' -> [] (es uno solo)."""
    partes = [p.strip().lower() for p in re.split(r",|\s+O\s+|\s+Y\s+", acabados.upper()) if p.strip()]
    partes = [sin_tildes(p) for p in partes]
    return partes if len(partes) > 1 and all(p in SUFIJO for p in partes) else []


def leer_tabla(ruta, avance=None):
    """[{codigo, modelo, color, desc, precio_lista, pagina, linea, medida, luces}] de la lista completa."""
    import pdfplumber
    filas = []
    linea = ""
    with pdfplumber.open(ruta) as pdf:
        total = len(pdf.pages)
        for n, pg in enumerate(pdf.pages, 1):
            if avance:
                avance(f"Leyendo la lista: página {n} de {total}", n, total)
            ultima, ultima_top = None, 0
            for top, ws in _renglones(pg.extract_words(x_tolerance=1.5)):
                texto = " ".join(w["text"] for w in ws)
                m = LINEA.search(texto)
                if m and "Medidas" not in texto[:20]:
                    linea = titulo((m.group(1) or m.group(2) or "").replace("-", " ").strip())
                    ultima = None
                    continue
                cod = ws[0]["text"] if ws[0]["x0"] < 80 else ""
                mc = CODIGO_TABLA.match(cod)
                precio = [w["text"] for w in ws if w["x0"] >= 545 and re.fullmatch(r"[\d.]+(,\d+)?", w["text"])]
                if mc and precio:
                    izq = " ".join(w["text"] for w in ws[1:] if w["x0"] < X_OBS)
                    obs = " ".join(w["text"] for w in ws if X_OBS <= w["x0"] < X_PRECIO and w["text"] != "$")
                    col = PARTES.match(izq).groupdict(default="")
                    col["obs"] = obs
                    ultima = {"cod": cod, "mc": mc, "col": col, "precio": precio[-1]}
                    ultima_top = top
                    filas.append((n, linea, ultima))
                elif ultima and not cod and top - ultima_top <= 12 and "$" not in texto:
                    # segundo renglon de la misma fila ("LAMPARA" / "DE PIE")
                    for w in ws:
                        k = "obs" if w["x0"] >= X_OBS else "aplicacion" if w["x0"] < 130 else "acabados"
                        ultima["col"][k] = f"{ultima['col'][k]} {w['text']}".strip()
                    ultima_top = top
                else:
                    ultima = None
    salida = []
    for n, linea, f in filas:
        col, mc = f["col"], f["mc"]
        modelo, suf = mc.group(1), mc.group(2)
        col = {k: (v or "").strip() for k, v in col.items()}
        # "CROMO POR PLAQUETA 4,5W" / "BLANCO O NEGRO E27 Y LED C/PANTALLA": el color es lo primero
        m = re.search(r"\s+(POR|CADA|PORT\.?|E-?27|C/|CON)(?=\s|$|\.)", col["acabados"])
        if m:
            col["obs"] = f"{col['acabados'][m.start():].strip()} {col['obs']}".strip()
            col["acabados"] = col["acabados"][:m.start()].strip()
        col["obs"] = col["obs"].replace("NO AUMENTA", "").strip()
        medidas = re.sub(r"\s*:\s*", ":", col["medidas"]).replace("Ø:", "Ø")
        aplic = re.sub(r"\bplafon\b", "plafón", re.sub(r"\blampara\b", "lámpara", col["aplicacion"].lower()))
        desc = ", ".join(x for x in (aplic.capitalize(), medidas, col["luces"].lower(),
                                     col["acabados"].lower(), col["obs"].lower()) if x)
        base = {"modelo": modelo, "desc": desc, "pagina": n, "linea": linea, "medida": _medida(col["medidas"]),
                "luces": luces_de(col["luces"]), "aplicacion": col["aplicacion"], "redondo": "Ø" in col["medidas"],
                "cuadrado": _cuadrado(col["medidas"]), "ancho": _ancho(col["medidas"]),
                "sin_medida": not re.search(r"[ØøLA]\s?:", col["medidas"]),
                "precio_lista": float(f["precio"].replace(".", "").replace(",", "."))}
        if suf:
            salida.append(dict(base, codigo=f["cod"], color=COLOR_SUFIJO.get(suf) or COLORES.get(suf, suf)))
        elif _colores(col["acabados"]):
            for c in _colores(col["acabados"]):
                salida.append(dict(base, codigo=modelo + SUFIJO[c], color=c.capitalize()))
        else:
            salida.append(dict(base, codigo=f["cod"], color=col["acabados"].title().replace(" ", "")
                               if "/" in col["acabados"] else col["acabados"].capitalize()))
    return salida


def ficha(modelo):
    """{nombre, linea, texto, fotos: [url], por_sku: {sku: [url]}} de la pagina del modelo, o None.

    La pagina trae un JSON (ficha-datos-color) con las fotos de cada color y
    sus tamaños (srcset): se usa siempre la mas grande."""
    try:
        t = pagina(f"{WEB}/producto/{modelo}/")
    except Exception:        # noqa: BLE001  (404: no esta en la web)
        return None
    titulo = re.search(r"<title>(.*?)</title>", t)
    nombre = html.unescape(titulo.group(1)).split("·")[0].strip() if titulo else ""
    linea = re.search(r'class="ficha-linea"[^>]*>(.*?)</a>', t)
    texto = re.search(r'class="ficha-linea-texto".*?<p[^>]*>(.*?)</p>', t, re.S)
    datos = re.search(r'<script type="application/json" id="ficha-datos-color">(.*?)</script>', t, re.S)
    por_sku, fotos = {}, []
    if datos:
        d = json.loads(datos.group(1))
        srcset = d.get("srcset") or {}

        def grande(u):
            tam = [(int(w), x) for x, w in re.findall(r"(\S+\.webp)\s+(\d+)w", srcset.get(u, ""))]
            u = max(tam)[1] if tam else u
            return WEB + u if u.startswith("/") else u
        for c in d.get("colores") or []:
            us = [grande(u) for u in c.get("fotos") or []]
            por_sku[c.get("sku", "")] = us
            fotos += [u for u in us if u not in fotos]
        for u in d.get("generales") or []:
            if isinstance(u, str) and grande(u) not in fotos:
                fotos.append(grande(u))
    return {"nombre": nombre, "linea": limpiar_html(linea.group(1)).replace("Línea ", "") if linea else "",
            "texto": limpiar_html(texto.group(1)) if texto else "", "fotos": fotos, "por_sku": por_sku}


def _por_forma(grupos):
    """Los redondos (Ø) van aparte de los cuadrados o lineales de la misma linea y tipo:
    Plafón Patagonia redondo / Plafón Patagonia cuadrado."""
    salida = {}
    for (nombre, tipo), fs in grupos.items():
        redondos = [f for f in fs if f.get("redondo")]
        otros = [f for f in fs if not f.get("redondo") and not f.get("sin_medida")]
        if redondos and otros:
            salida[(f"{nombre} redondo", tipo)] = redondos + [f for f in fs if f.get("sin_medida")]
            forma = ("cuadrado" if any(f.get("cuadrado") for f in otros)
                     else "rectangular" if all(f.get("ancho", 0) > 0.3 for f in otros) else "lineal")
            salida[(f"{nombre} {forma}", tipo)] = otros
        else:
            salida[(nombre, tipo)] = fs
    return salida


def leer(ruta, existentes, avance, carpeta=None):
    avisos = []
    tabla = es_tabla(ruta)
    filas = leer_tabla(ruta, avance) if tabla else leer_pdf(ruta, avance)
    nuevas = [f for f in filas if compacto(f["codigo"]) not in existentes]
    avance(f"La lista tiene {len(filas)} códigos; {len(nuevas)} no están en la tienda. Buscando en la web de Ronda…")
    if not nuevas:
        return [], avisos
    modelos = list(dict.fromkeys(f["modelo"] for f in nuevas))
    hechas = [0]

    def traer(m):
        r = ficha(m)
        hechas[0] += 1
        avance(f"Fichas de la web: {hechas[0]} de {len(modelos)}", hechas[0], len(modelos))
        return m, r
    web = dict(en_paralelo(traer, modelos, hilos=4))
    sin_web = [m for m in modelos if not (web.get(m) or {}).get("fotos")]
    de_la_lista = {}
    if sin_web and tabla and carpeta:
        avance("Sacando de la lista las fotos de los modelos que no están en la web…")
        de_la_lista = fotos_de_la_lista(ruta, carpeta)
    if sin_web:
        con = [m for m in sin_web if m in de_la_lista]
        sin = [m for m in sin_web if m not in de_la_lista]
        if con:
            avisos.append(f"{len(con)} modelos no están en la web de Ronda: van con la foto chica de la lista "
                          f"({', '.join(con)})")
        if sin:
            avisos.append(f"{len(sin)} modelos no están en la web de Ronda (sin foto): {', '.join(sin)}")

    # mismo nombre en la web = mismo diseño (los tamaños son otro modelo)
    grupos = {}
    for f in nuevas:
        w = web.get(f["modelo"]) or {}
        tipo = tipo_de(f.get("aplicacion") or f["desc"]) or tipo_de(w.get("nombre", ""))
        if tabla and w.get("nombre") and " y " not in w["nombre"] and tipo_de(w["nombre"]):
            tipo = tipo_de(w["nombre"])         # "Aplique Lio" aunque la lista diga plafon
        if tabla and not tipo and "SISTEMA" in (f.get("aplicacion") or "").upper():
            tipo = "plafon"
        if tabla:
            # en la lista completa cada linea trae todos sus tipos: Colgante Mandala / Plafón Mandala
            linea = w.get("linea") or f["linea"]
            nombre = " ".join(x for x in (NOMBRE_TIPO.get(tipo, ""), linea) if x)
        else:
            nombre = w.get("nombre") or f["desc"][:40]
        grupos.setdefault((nombre, tipo), []).append(f)
    if tabla:
        grupos = _por_forma(grupos)

    disenos = []
    for (nombre, tipo), fs in grupos.items():
        variantes = []
        for f in fs:
            w = web.get(f["modelo"]) or {}
            # la foto de su color; si la web no la separa por color, la primera del modelo
            propia = ((w.get("por_sku") or {}).get(f["codigo"]) or w.get("fotos")
                      or [de_la_lista.get(f["codigo"]) or de_la_lista.get(f["modelo"])])[0]
            variantes.append({"codigo": f["codigo"], "precio_lista": f["precio_lista"],
                              # en la lista completa la medida y las luces vienen en su columna (la potencia
                              # no se usa: a veces es "por plaqueta" y confunde el desplegable)
                              "partes": {"luces": f.get("luces", ""), "medida": f.get("medida") or medida_de(f["desc"]),
                                         "potencia": "" if tabla else potencia_de(f["desc"])},
                              "color": f["color"], "foto": propia, "detalle": f["desc"], "modelo": f["modelo"]})
        for d in separar("", tipo, variantes, nombre_base=nombre):
            d["linea"] = (web.get(fs[0]["modelo"]) or {}).get("linea") or nombre
            vs = d["variantes"]
            w = web.get(vs[0]["modelo"]) or {}
            if len({forma_de(v["detalle"]) for v in vs}) == 1 and len(grupos) > 1 and d["nombre"] == nombre \
                    and sum(1 for x in disenos if x["nombre"] == nombre):
                d["nombre"] = f"{nombre} {forma_de(vs[0]['detalle'])}".strip()
            opciones = "".join(f"<li>{html.escape(v['detalle'])} ({html.escape(v['codigo'])})</li>" for v in vs)
            d["descripcion"] = ((f"<p>{html.escape(w['texto'])}</p>" if w.get("texto") else "")
                                + (f"<p><strong>Opciones:</strong></p><ul>{opciones}</ul>" if len(vs) > 1
                                   else ul([("Detalle", vs[0]["detalle"]), ("Código", vs[0]["codigo"])])))
            fotos = []
            for v in vs:
                if v["foto"] and v["foto"] not in fotos:
                    fotos.append(v["foto"])
            for m in dict.fromkeys(v["modelo"] for v in vs):
                for u in (web.get(m) or {}).get("fotos", []):
                    if u not in fotos:
                        fotos.append(u)
            d["fotos"] = fotos[:8]
            d["fuente"] = f"{WEB}/producto/{vs[0]['modelo']}/"
            for v in vs:
                v.pop("modelo", None)
            disenos.append(d)
    return disenos, avisos
