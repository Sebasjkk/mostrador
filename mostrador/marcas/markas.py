"""
MARKAS: la lista en PDF trae codigo | descripcion | precio. La web agrupa
los codigos por "linea" (Lenka, Seema...) y tiene una ficha por codigo con
la foto en alta (PNG sin fondo).

La lista se lee por posicion en la pagina porque la descripcion ocupa varias
lineas y el texto plano las mezcla.
"""

import html
import re

from .comun import (COLORES, compacto, en_paralelo, luces_de, pagina, potencia_de, separar, sin_tildes,
                    titulo, ul)

MARCA = "Markas"
WEB = "https://markasiluminacion.com/"

# primera palabra de la descripcion -> tipo
TIPOS = [
    (r"^spot", "spot"), (r"^aplique|^aolique", "aplique"), (r"^plaf[oó]n", "plafon"),
    (r"^colgante|^\.colgante|^ara[ñn]a", "colgante"),
    (r"^v(el|le)ador|^\"?l[aá]mpara (de mesa|de escritorio|pinza|port[aá]til)", "mesa"),
    (r"^l[aá]mpara de (pie|arco)", "pie"), (r"^cabezal", "spot"),
]
# lineas de la web que no son un modelo sino un rubro
GENERICAS = {"plafones led": "LED Markas", "spots": "Markas", "lámparas led": "LED Markas"}
NO_SON_LUMINARIAS = {"accesorios", "difusores"}


def reconoce(texto):
    t = texto.lower()
    return (20 if "markasiluminacion" in t else 0) + (10 if "markas iluminaci" in t else 0)


def leer_pdf(ruta, avance=None):
    """compacto(codigo) -> (codigo, descripcion, precio de lista)."""
    import pdfplumber
    filas = {}
    cod_re = re.compile(r"^[A-Z0-9][A-Z0-9/.\- ]{2,20}$")
    with pdfplumber.open(ruta) as pdf:
        total = len(pdf.pages)
        for n, pg in enumerate(pdf.pages[1:], 2):
            if avance and n % 5 == 0:
                avance(f"Leyendo la lista: página {n} de {total}", n, total)
            ws = pg.extract_words(keep_blank_chars=True, x_tolerance=2, y_tolerance=2)
            codigos, textos = [], []
            for w in ws:
                t = w["text"].strip()
                if 180 <= w["x0"] < 250 and cod_re.match(t) and not t.startswith("LÍNEA"):
                    codigos.append({"y": w["top"], "codigo": t.replace(" ", ""), "precio": None, "desc": []})
                elif 250 <= w["x0"] < 500 and not t.startswith("Descripci"):
                    # los titulos en mayuscula ("LÍNEA LED APLIQUES") no son descripcion
                    if not (t == t.upper() and len(re.sub(r"[^A-Z]", "", sin_tildes(t))) > 3):
                        textos.append((w["top"], t))
            for w in ws:
                m = re.search(r"\$\s*([\d.]+,\d{2})", w["text"])
                if w["x0"] >= 500 and m and codigos:
                    c = min(codigos, key=lambda c: abs(c["y"] - w["top"]))
                    if abs(c["y"] - w["top"]) < 4:
                        c["precio"] = float(m.group(1).replace(".", "").replace(",", "."))
            # la descripcion de cada codigo son varias lineas alrededor de su fila:
            # un bloque empieza con el tipo ("Plafón LED...") y termina en "Por cartón"
            bloques, actual = [], []
            for y, t in sorted(textos):
                if re.match(r"^(Por cart|Por caja)", t, re.I):
                    if actual:
                        bloques.append(actual)
                    actual = []
                    continue
                if actual and re.match(r"^\W?(Spot|Aplique|Plaf|Colgante|V(el|le)ador|L[aá]mpara|Cabezal|Ara|"
                                       r"Parrilla|Difusor|Base|Conjunto)", t):
                    bloques.append(actual)
                    actual = []
                actual.append((y, t))
            if actual:
                bloques.append(actual)
            pares = sorted(((abs(sum(y for y, _ in b) / len(b) - c["y"]), i, j)
                            for i, b in enumerate(bloques) for j, c in enumerate(codigos)))
            usados_b, usados_c = set(), set()
            for d, i, j in pares:
                if i in usados_b or j in usados_c or d > 40:
                    continue
                usados_b.add(i)
                usados_c.add(j)
                codigos[j]["desc"] = bloques[i]
            for c in codigos:
                if c["precio"] is not None:
                    desc = " ".join(t for _, t in sorted(c["desc"]))
                    filas.setdefault(compacto(c["codigo"]),
                                     (c["codigo"], re.sub(r"\s+", " ", desc).strip(), c["precio"]))
    return filas


def lineas_web():
    """compacto(codigo) -> {"linea", "url"} de todos los codigos de la web."""
    t = pagina(WEB + "codigo/1748")
    nombres = dict(re.findall(r'href="https://markasiluminacion.com/linea/([^"]+)">([^<]+)</a>', t))
    lineas = list(dict.fromkeys(re.findall(r'href="https://markasiluminacion.com/linea/([^"]+)"', t)))

    def de_linea(l):
        try:
            return l, pagina(WEB + "linea/" + l)
        except Exception:        # noqa: BLE001  (una linea caida no frena el resto)
            return l, ""
    salida = {}
    for l, t in en_paralelo(de_linea, lineas):
        nombre = html.unescape(nombres.get(l, l)).strip()
        for url, cod in re.findall(r'<figcaption>\s*<a href="([^"]+)">(.*?)</a>', t):
            salida.setdefault(compacto(html.unescape(cod)), {"linea": nombre, "url": url})
    return salida


def ficha(url):
    t = pagina(url)
    bc = re.search(r'<ol class="breadcrumb">(.*?)</ol>', t, re.S)
    migas = [html.unescape(re.sub(r"<[^>]+>", "", x)).strip()
             for x in re.findall(r"<li[^>]*>(.*?)</li>", bc.group(1), re.S)] if bc else []
    img = re.search(r'<div class="col-xs-12 col-md-8">\s*<img src="([^"]+)"', t)
    datos = re.search(r'<div class="datos-ficha">(.*?)</div>', t, re.S)
    par = re.search(r"<p>(.*?)</p>", datos.group(1), re.S) if datos else None
    texto = [html.unescape(re.sub(r"<[^>]+>", "", x)).strip()
             for x in re.split(r"<br\s*/?>", par.group(1))] if par else []
    return {"aplicacion": migas[1] if len(migas) > 2 else "", "foto": img.group(1) if img else None,
            "texto": [x for x in texto if x]}


def color_de(desc):
    """Lo que queda de cada frase despues de sacarle tipo, lampara, potencia y
    medidas: 'Velador 1×E27 Cromo Pantalla Cónica Lino' -> 'Cromo pantalla cónica lino'."""
    med = r"Ø?\s?\d+(?:[.,]\d+)?(?:\s?[x×+]\s?\d+(?:[.,]\d+)?)*\s?(?:cm|mm)"
    colores = []
    for f in re.split(r"\.\s+|\.$", desc):
        g = re.sub(r"(?i)^\W*(v(el|le)ador( bocha)?|l[aá]mpara( de (mesa|pie|escritorio|arco)| pinza| port[aá]til)?|"
                   r"colgante|aplique(/plaf[oó]n)?|plaf[oó]n|spot(/plaf[oó]n)?|cabezal|ara[ñn]a)\b", "", f)
        g = re.sub(r"\d+\s*[x×]\s*[A-Z0-9/]+|\bLED\b|\d+(?:[.,]\d+)?(?:\s*\+\s*\d+)?\s*W\b|\d{4}(/\d{4})*\s*K\b"
                   rf"|(Base\s+)?{med}|\bH\s?\d+(?:[.,]\d+)?\s?cm|\(Hueco[^)]*\)|No incluye.*$"
                   r"|Luz (C[aá]lida|Fr[ií]a|Neutra)|Temperatura[^.]*|Por cart[oó]n.*$|\d+\s*aros?", "", g, flags=re.I)
        g = re.sub(r"\b(GU10|GZ10|E27|E14|G9|AR111|MR16)\b|\bØ?\s?mm\b", "", g, flags=re.I)
        g = re.sub(r"\s+", " ", g).strip(" .,")
        if g and re.search(COLORES, g, re.I):
            colores.append(g)
    color = ", ".join(colores[:2])
    return color[:1].upper() + color[1:].lower() if color else ""


def partes(desc, texto_web):
    lampara = next((x for x in texto_web if x.upper().startswith("LÁMPARA")), "")
    d = re.sub(r"\s*\([^)]*incluye[^)]*\)", "", desc.replace("Ø ", "Ø"), flags=re.I)
    luces = re.search(r"x\s*(\d+)\s*$", lampara) or re.search(r"(\d+)\s*[×x]\s*(?:GZ10|GU10|E27|E14|G9|AR111|MR16)", d)
    n = int(luces.group(1)) if luces else None
    base = re.search(r"Base\s+(Ø?\s?\d+(?:[.,]\d+)?(?:\s?[x×+]\s?\d+(?:[.,]\d+)?)*\s?(?:cm|mm))", d)
    sin_base = d.replace(base.group(0), "") if base else d
    med = re.search(r"(Ø\s?\d+(?:[.,]\d+)?(?:\s?[x×+]\s?\d+(?:[.,]\d+)?)*\s?(?:cm|mm))", sin_base) \
        or re.search(r"(\d+(?:[.,]\d+)?(?:\s?[x×]\s?\d+(?:[.,]\d+)?)+\s?(?:cm|mm))", sin_base)
    medida = re.sub(r"\s+", "", med.group(1)).replace("cm", " cm").replace("mm", " mm") if med else ""
    return {"luces": (f"{n} luz" if n == 1 else f"{n} luces") if n else luces_de(d) if not med else "",
            "medida": medida, "potencia": potencia_de(d)}


def leer(ruta, existentes, avance, carpeta=None):
    avisos = []
    lista = leer_pdf(ruta, avance)
    nuevos = {c: v for c, v in lista.items() if c not in existentes}
    avance(f"La lista tiene {len(lista)} códigos; {len(nuevos)} no están en la tienda. Buscando en la web de Markas…")
    if not nuevos:
        return [], avisos
    web = lineas_web()
    sin_web = [nuevos[c] for c in nuevos if c not in web]
    if sin_web:
        avisos.append(f"{len(sin_web)} códigos nuevos no están en la web de Markas (sin foto ni línea): "
                      + ", ".join(x[0] for x in sin_web[:20]) + (" …" if len(sin_web) > 20 else ""))
    con_web = [c for c in nuevos if c in web]
    hechas = [0]

    def traer(c):
        try:
            f = ficha(web[c]["url"])
        except Exception:        # noqa: BLE001
            f = {"aplicacion": "", "foto": None, "texto": []}
        hechas[0] += 1
        avance(f"Fichas de la web: {hechas[0]} de {len(con_web)}", hechas[0], len(con_web))
        return c, f
    fichas = dict(en_paralelo(traer, con_web))

    grupos = {}
    for c in con_web:
        cod, desc, precio = nuevos[c]
        f = fichas[c]
        if sin_tildes(f["aplicacion"]).lower() in NO_SON_LUMINARIAS:
            continue
        base = desc or (f["texto"][0] if f["texto"] else "")
        tipo = next((t for pat, t in TIPOS if re.search(pat, sin_tildes(base).lower())), None)
        if not tipo:
            avisos.append(f"Sin tipo (no se carga): {cod} {base[:60]}")
            continue
        linea = web[c]["linea"]
        grupos.setdefault((linea, tipo), []).append({
            "codigo": cod, "precio_lista": precio, "partes": partes(base, f["texto"]),
            "color": color_de(base), "foto": f["foto"], "detalle": base, "texto_web": f["texto"]})

    disenos = []
    for (linea, tipo), vs in grupos.items():
        nombre_linea = GENERICAS.get(linea.lower(), titulo(linea))
        for d in separar(nombre_linea, tipo, sorted(vs, key=lambda v: v["codigo"])):
            lampara = sorted({x.split(":", 1)[1].strip() for v in d["variantes"] for x in v["texto_web"]
                              if x.upper().startswith("LÁMPARA") and ":" in x and x.split(":", 1)[1].strip(" -0")})
            opciones = "".join(f"<li>{html.escape(v['detalle'])}</li>" for v in d["variantes"])
            d["descripcion"] = (f"<p>{html.escape(d['nombre'])}, de la línea {html.escape(nombre_linea)} de Markas.</p>"
                                + (f"<p><strong>Lámpara:</strong> {html.escape(' / '.join(lampara))} (no incluida)</p>"
                                   if lampara else "")
                                + (f"<p><strong>Opciones:</strong></p><ul>{opciones}</ul>"
                                   if len(d["variantes"]) > 1 else ul([("Detalle", d["variantes"][0]["detalle"])]))
                                + ul([("Código", ", ".join(v["codigo"] for v in d["variantes"]))]))
            d["fotos"] = list(dict.fromkeys(v["foto"] for v in d["variantes"] if v["foto"]))
            d["fuente"] = "markasiluminacion.com"
            for v in d["variantes"]:
                v.pop("texto_web", None)
            disenos.append(d)
    return disenos, avisos
