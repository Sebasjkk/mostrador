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

from .comun import (compacto, en_paralelo, forma_de, limpiar_html, medida_de, pagina, potencia_de, separar,
                    tipo_de, ul)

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


def leer(ruta, existentes, avance, carpeta=None):
    avisos = []
    filas = leer_pdf(ruta, avance)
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
    sin_web = [m for m in modelos if not web.get(m)]
    if sin_web:
        avisos.append(f"{len(sin_web)} modelos no están en la web de Ronda (sin foto): {', '.join(sin_web)}")

    # mismo nombre en la web = mismo diseño (los tamaños son otro modelo)
    grupos = {}
    for f in nuevas:
        w = web.get(f["modelo"]) or {}
        tipo = tipo_de(f["desc"]) or tipo_de(w.get("nombre", ""))
        grupos.setdefault((w.get("nombre") or f["desc"][:40], tipo), []).append(f)

    disenos = []
    for (nombre, tipo), fs in grupos.items():
        variantes = []
        for f in fs:
            w = web.get(f["modelo"]) or {}
            # la foto de su color; si la web no la separa por color, la primera del modelo
            propia = ((w.get("por_sku") or {}).get(f["codigo"]) or w.get("fotos") or [None])[0]
            variantes.append({"codigo": f["codigo"], "precio_lista": f["precio_lista"],
                              "partes": {"luces": "", "medida": medida_de(f["desc"]), "potencia": potencia_de(f["desc"])},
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
