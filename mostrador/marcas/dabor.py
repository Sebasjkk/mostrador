"""
DABOR: la lista es un Excel. En la hoja de artefactos cada linea empieza con
su nombre en una fila sola (DAKAR) y abajo van los codigos: DAKAR-PS (1u) |
descripcion | precio. Algunas filas tienen un precio por color (con una fila
de titulos de color arriba).

Dentro de una linea:
    - S/M/L/XL al final del codigo (DAKAR-PS/PM/PL) son tamaños;
    - si la descripcion es la misma salvo medidas y potencia (HILO-1 / HILO-2)
      tambien son tamaños del mismo diseño;
    - si cambia el texto (EMBU-1 redondo / EMBU-2 cuadrado) o el tipo
      (plafon / colgante) son publicaciones aparte.

La ficha de la web (daboriluminacion.com.ar, se busca por codigo) trae las
fotos, la lampara y los colores.
"""

import html
import re

from .comun import (NOMBRE_TIPO, compacto, en_paralelo, firma, forma_de, limpiar_html, luces_de, medida_de, numero,
                    pagina, potencia_de, sin_tildes, tipo_de, ul, _sesion)

MARCA = "Dabor"
WEB = "https://www.daboriluminacion.com.ar/"
TALLES = {"s": "Chico", "m": "Mediano", "l": "Grande", "xl": "Extra grande"}
COLOR_ABREV = {"DOR": "Dorado", "PELTRE": "Peltre", "DOR-PELTRE": "Dorado peltre", "CROMO": "Cromo",
               "PLATIL": "Platil", "BRONCE": "Bronce", "COLOR PASTEL": "Pastel", "NEGRO": "Negro",
               "BLANCO": "Blanco"}


def reconoce(texto):
    t = texto.upper()
    return (20 if "DABOR" in t else 0) + (5 if "ARTEFACTOS ILUMINACION" in t else 0)


def sin_cantidad(cod):
    """'DAKAR-PS (1u)' -> 'DAKAR-PS'."""
    return re.sub(r"\s*\(\s*\d+\s*u\s*\)\s*$", "", str(cod).strip(), flags=re.I).strip()


def _es_precio(x):
    if isinstance(x, (int, float)):
        return x > 0
    try:
        return numero(x) > 0
    except (ValueError, TypeError):
        return False


def leer_excel(ruta):
    """[{linea, codigo, desc, precio_lista, color}] y avisos."""
    import openpyxl
    wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
    filas, avisos = [], []
    for ws in wb.worksheets:
        if re.search(r"indice|lampara|reflector|tubo", sin_tildes(ws.title).lower()):
            continue
        linea, colores = "", []
        for r in ws.iter_rows(values_only=True):
            celdas = [c for c in r if c not in (None, "") and str(c).strip()]
            if not celdas:
                continue
            textos = [str(c).strip() for c in celdas]
            # titulo de linea: una sola celda, en mayusculas (o un numero: "115"), sin precio.
            # Los subtitulos de columna en dos renglones ("VEL.\nC/PANT.") no cuentan.
            if len(celdas) == 1:
                if (isinstance(celdas[0], (int, float)) or re.fullmatch(r"[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9 .\-/]{2,29}", textos[0])) \
                        and "COLOR" not in textos[0]:
                    linea, colores = textos[0].rstrip("."), []
                continue
            # titulos de color de las columnas de precio
            if all(isinstance(c, str) for c in celdas) and (textos[0].upper() == "COLOR" or all(
                    t.upper().replace("\n", " ") in COLOR_ABREV or re.fullmatch(r"[A-Z\-\n ]{3,20}", t)
                    for t in textos)) and len(celdas) <= 5:
                colores = [COLOR_ABREV.get(t.upper().replace("\n", " "), t.replace("\n", " ").capitalize())
                           for t in textos if t.upper() != "COLOR"]
                continue
            if len(celdas) < 2 or not isinstance(celdas[1], str):
                continue
            cod, desc = sin_cantidad(textos[0]), re.sub(r"\s+", " ", textos[1])
            # un codigo de otra linea que quedo sin su titulo (HAYES-CX1 debajo de SIDNEY)
            prefijo = cod.split("-")[0] if "-" in cod else ""
            linea_cod = (prefijo.upper() if re.fullmatch(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{3,}", prefijo)
                         and not compacto(linea).startswith(compacto(prefijo)) else linea)
            precios = [numero(c) for c in celdas[2:] if _es_precio(c)]
            if not precios:
                if any("STOCK" in t.upper() for t in textos[2:]):
                    avisos.append(f"Sin stock (no se carga): {cod}")
                continue
            if len(precios) > 1 and len(colores) >= len(precios):
                for p, col in zip(precios, colores[-len(precios):]):
                    filas.append({"linea": linea_cod, "codigo": f"{cod} {col}", "desc": desc,
                                  "precio_lista": p, "color": col, "base": cod})
            else:
                filas.append({"linea": linea_cod, "codigo": cod, "desc": desc, "precio_lista": precios[0],
                              "color": "", "base": cod})
    wb.close()
    return filas, avisos


def buscar_ficha(cod):
    """El id de la ficha en la web para ese codigo (o None)."""
    r = _sesion.post(WEB + "resultados.php", data={"buscar": cod}, timeout=60)
    r.raise_for_status()
    pares = re.findall(r'alt="([^"]*)"\s*/?>\s*<figcaption>.*?ficha\.php\?id=(\d+)', r.text, re.S)
    for alt, fid in pares:
        if compacto(alt) == compacto(cod):
            return fid
    return pares[0][1] if len(pares) == 1 else None


def ficha(fid):
    t = re.sub(r"\s+", " ", pagina(WEB + f"ficha.php?id={fid}"))
    cod = re.search(r"<h1>.*?</h1>\s*<h4>(.*?)</h4>", t)
    base = re.sub(r"[^a-z0-9]", "", (cod.group(1) if cod else "").lower())

    def seccion(nombre):
        m = re.search(rf"<h4>{nombre}</h4>(.*?)(?:<h4>|</div>)", t, re.I)
        if not m:
            return ""
        items = re.findall(r"<li>(.*?)</li>", m.group(1))
        return ", ".join(limpiar_html(x) for x in items) if items else limpiar_html(m.group(1))
    fotos = []
    for carpeta in ("fichas", "productos", "ambientes", "dibujos-tecnicos"):
        for f in re.findall(rf'(?:src|href)="(img/{carpeta}/([^"/]+))"', t):
            nombre = f[1].lower()
            if base and re.match(rf"{re.escape(base)}(?:[_.]|$)", nombre) and WEB + f[0] not in fotos:
                fotos.append(WEB + f[0])
    return {"descripcion": seccion("DESCRIPCIÓN") or seccion("DESCRIPCION"), "colores": seccion("COLORES"),
            "lampara": seccion("LÁMPARA") or seccion("LAMPARA"), "fotos": fotos}


def talle_de(cod):
    suf = cod.split("-")[-1].lower() if "-" in cod else ""
    suf = suf[1:] if len(suf) in (2, 3) and suf[0] in "cp" and suf[1:] in TALLES else suf
    return TALLES.get(suf, "")


def leer(ruta, existentes, avance, carpeta=None):
    avance("Leyendo la lista de Dabor…")
    filas, avisos = leer_excel(ruta)
    nuevas = [f for f in filas if compacto(f["codigo"]) not in existentes and compacto(f["base"]) not in existentes]
    avance(f"La lista tiene {len(filas)} códigos; {len(nuevas)} no están en la tienda. Buscando en la web de Dabor…")
    if not nuevas:
        return [], avisos
    bases = list(dict.fromkeys(f["base"] for f in nuevas))
    hechas = [0]

    def traer(cod):
        try:
            fid = buscar_ficha(cod)
            r = ficha(fid) if fid else None
        except Exception:        # noqa: BLE001
            r = None
        hechas[0] += 1
        avance(f"Fichas de la web: {hechas[0]} de {len(bases)}", hechas[0], len(bases))
        return cod, r
    web = dict(en_paralelo(traer, bases, hilos=4))
    sin_web = [b for b in bases if not web.get(b)]
    if sin_web:
        avisos.append(f"{len(sin_web)} códigos no están en la web de Dabor (sin foto): "
                      + ", ".join(sin_web[:20]) + (" …" if len(sin_web) > 20 else ""))

    grupos = {}
    for f in nuevas:
        tipo = tipo_de(f["desc"]) or tipo_de(f["linea"])
        grupos.setdefault((f["linea"], tipo, firma(f["desc"])), []).append(f)
    por_linea = {}
    for (linea, tipo, _), fs in grupos.items():
        # misma descripcion y nada que los distinga (EMBU-5 / EMBU-10): son modelos distintos
        distintos = {(medida_de(f["desc"]), potencia_de(f["desc"]), luces_de(f["desc"]), talle_de(f["base"]),
                      f["color"]) for f in fs}
        if len(distintos) < len(fs):
            for f in fs:
                por_linea.setdefault(linea, []).append((tipo, [f]))
        else:
            por_linea.setdefault(linea, []).append((tipo, fs))

    disenos = []
    for linea, gs in por_linea.items():
        nombre_linea = linea.upper() if linea else gs[0][1][0]["codigo"].split("-")[0].upper()
        tipos_distintos = len({t for t, _ in gs}) > 1
        for tipo, fs in gs:
            cod = fs[0]["base"]
            forma = forma_de(fs[0]["desc"])
            numero_modelo = re.fullmatch(rf"{re.escape(nombre_linea)}\s*-\s*(\d+)", cod, re.I)
            if len(gs) == 1:
                nombre = nombre_linea
            elif tipos_distintos and sum(1 for t, _ in gs if t == tipo) == 1:
                nombre = f"{nombre_linea} {NOMBRE_TIPO.get(tipo, '').lower()}".strip()
            elif len(fs) == 1 and numero_modelo:
                nombre = f"{nombre_linea} {numero_modelo.group(1)}"           # EMBU-8 -> EMBU 8
            elif forma and sum(1 for _, g in gs if forma_de(g[0]["desc"]) == forma) == 1:
                nombre = f"{nombre_linea} {forma}"                            # HILO cilíndrico
            elif compacto(cod).startswith(compacto(nombre_linea)):
                nombre = cod.upper()
            else:
                nombre = f"{nombre_linea} {cod}".upper()
            w = next((web[f["base"]] for f in fs if web.get(f["base"])), None) or {}
            variantes = []
            for f in sorted(fs, key=lambda f: f["precio_lista"]):
                wf = web.get(f["base"]) or {}
                medida = medida_de(f["desc"])
                variantes.append({"codigo": f["codigo"], "precio_lista": f["precio_lista"],
                                  "partes": {"luces": "", "medida": medida or talle_de(f["base"]),
                                             "potencia": potencia_de(f["desc"])},
                                  "color": f["color"], "foto": (wf.get("fotos") or [None])[0], "detalle": f["desc"]})
            texto = w.get("descripcion") or fs[0]["desc"]
            disenos.append({
                "linea": nombre_linea, "tipo": tipo, "nombre": nombre,
                "descripcion": f"<p>{html.escape(texto.strip('. '))}.</p>" + ul([
                    ("Lámpara", w.get("lampara", "")), ("Acabado", w.get("colores", "")),
                    ("Medidas", medida_de(fs[0]["desc"]) if len(fs) == 1 else ""),
                    ("Código", ", ".join(f["codigo"] for f in fs))]),
                "fotos": list(dict.fromkeys(x for f in fs for x in (web.get(f["base"]) or {}).get("fotos", [])))[:8],
                "fuente": "daboriluminacion.com.ar" if w else "lista de Dabor",
                "variantes": variantes})
    return disenos, avisos
