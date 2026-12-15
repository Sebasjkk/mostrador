"""
Alta de productos nuevos a partir de lo que arma el lector de cada marca
(ver marcas/__init__.py).

    plan = armar(disenos, productos, categorias, regla, marca)
        las publicaciones listas para revisar: desplegables, precios,
        categorias y fotos, con las reglas de la tienda.
    crear(tn, plan_elegido, tarea, marca)
        las crea en la tienda.

LAS REGLAS (las mismas para todas las marcas)
    - Una publicacion = un diseño. Las variantes son solo Tamaño y/o Color;
      mas luces de la misma lampara cuenta como tamaño.
    - Los desplegables se llaman "Tamaño" y "Color", con valores que se
      entienden ("Ø40 cm · 24W", "6 luces"), nunca el codigo.
    - La variante mas barata va primera (es el precio que muestra la tarjeta
      de la tienda) y su foto es la portada.
    - La portada va recortada sobre gris piedra (portadas.py), salvo las marcas
      de ORIGINAL_PRIMERO (Magnalum), que van con su foto original primera.
    - Si hay mas de una variante, la descripcion termina con
      "El precio varía según el tamaño o color elegido."
    - Sin foto, el producto se crea oculto para completarlo a mano.
"""

import json
import re
from datetime import datetime
from pathlib import Path

from . import config, fotos, portadas
from .precios import aplicar_regla
from .productos import compacto, nombre, sin_tildes, slug

NOTA = "<p>El precio varía según el tamaño o color elegido.</p>"
NOTA_CONTROL = "<p><strong>Incluye control remoto.</strong></p>"
CATEGORIA_DE_TIPO = {"colgante": "colgantes", "plafon": "plafones", "aplique": "apliques",
                     "mesa": "lamparas de mesa", "pie": "lamparas de pie", "embutido": "embutidos",
                     "spot": "spots", "espejo": "espejos"}
ORDEN_PARTES = ("luces", "medida", "potencia")


# ============================================================ armar

def _categorias(tipo, categorias):
    """Los ids de la categoria del tipo y de sus padres ("Interior" > "Colgantes")."""
    buscado = CATEGORIA_DE_TIPO.get(tipo)
    if not buscado:
        return []
    por_id = {c["id"]: c for c in categorias}
    candidatas = [c for c in categorias
                  if sin_tildes((c.get("name") or {}).get("es", "")).strip().lower() == buscado]
    if not candidatas:
        return []
    # si hay varias (Interior > Apliques y Exterior > Apliques), la de Interior
    def es_interior(c):
        padre = por_id.get(c.get("parent"))
        return padre is not None and "interior" in sin_tildes((padre.get("name") or {}).get("es", "")).lower()
    c = sorted(candidatas, key=lambda c: not es_interior(c))[0]
    ids = []
    while c and c["id"] not in ids:
        ids.append(c["id"])
        c = por_id.get(c.get("parent"))
    return sorted(ids)


def _valores(variantes):
    """Desplegables y el valor de cada variante, segun lo que cambia entre ellas."""
    varia = [k for k in ORDEN_PARTES if len({(v.get("partes") or {}).get(k, "") for v in variantes}) > 1]
    for v in variantes:
        partes = v.get("partes") or {}
        v["_tam"] = " · ".join(partes[k] for k in varia if partes.get(k))
        v["_col"] = (v.get("color") or "").strip()
    atributos = []
    if len({v["_tam"] for v in variantes}) > 1:
        atributos.append("Tamaño")
    if len({v["_col"] for v in variantes}) > 1 and all(v["_col"] for v in variantes):
        atributos.append("Color")
    if len(variantes) > 1 and not atributos:
        atributos = ["Tamaño"]
    for v in variantes:
        v["valores"] = [(v["_tam"] if a == "Tamaño" else v["_col"]) for a in atributos]
    # dos variantes que quedan iguales: se les agrega el codigo
    vistos = {}
    for v in variantes:
        vistos.setdefault(tuple(v["valores"]), []).append(v)
    for grupo in vistos.values():
        if len(grupo) > 1:
            for v in grupo:
                v["valores"][0] = f"{v['valores'][0]} ({v['codigo']})".strip() if v["valores"][0] else v["codigo"]
    for v in variantes:
        v.pop("_tam", None)
        v.pop("_col", None)
    return atributos


def _publicacion(n, d, categorias, regla, nombres_tienda, descartados=frozenset()):
    vs = sorted(d["variantes"], key=lambda v: v["precio_lista"])
    for v in vs:
        v["precio"] = aplicar_regla(v["precio_lista"], regla)
    atributos = _valores(vs)
    # la portada es la foto de la variante mas barata; despues las demas
    fotos_p = list(dict.fromkeys([v["foto"] for v in vs if v.get("foto")][:1] + list(d.get("fotos") or [])
                                 + [v["foto"] for v in vs if v.get("foto")]))
    desc = d.get("descripcion") or ""
    if all(re.search(r"control remoto", v.get("detalle") or "", re.I) for v in vs) and "control remoto" not in desc[:200].lower():
        desc = NOTA_CONTROL + desc
    if len(vs) > 1:
        desc += NOTA
    motivo = ("No es una luminaria o no se reconoce el tipo" if not d.get("tipo")
              else "Sin foto: se crearía oculto" if not fotos_p else "")
    parecido = nombres_tienda.get(compacto(d["nombre"]), "")
    if not motivo and descartados and all(compacto(v["codigo"]) in descartados for v in vs):
        motivo = "La última vez que cargaste esta marca no la elegiste"
    return {"id": f"p{n}", "nombre": d["nombre"], "linea": d.get("linea", ""), "tipo": d.get("tipo", ""),
            "categorias": _categorias(d.get("tipo"), categorias), "descripcion": desc, "atributos": atributos,
            "variantes": [{k: v.get(k) for k in ("codigo", "precio_lista", "precio", "valores", "foto",
                                                 "detalle", "partes", "color")} for v in vs],
            "fotos": fotos_p[:10], "fuente": d.get("fuente", ""),
            "elegido": not motivo and not parecido,
            "motivo": motivo or (f"Ya hay un producto con ese nombre: «{parecido}»" if parecido else "")}


def armar(disenos, productos, categorias, regla, asignacion=None, descartados=None):
    """disenos (de un lector) -> publicaciones para revisar.

    descartados: codigos que la persona no quiso cargar la vez anterior
    (quedan sin elegir, con el motivo a la vista).

    asignacion: {codigo: nombre de publicacion} si la persona movio variantes
    de una publicacion a otra (o le cambio el nombre) en la pantalla."""
    avisos = []
    # cada codigo una sola vez
    vistos, limpios = set(), []
    for d in disenos:
        vs = []
        for v in d["variantes"]:
            c = compacto(v["codigo"])
            if c in vistos:
                avisos.append(f"Código repetido en la lista (va una sola vez): {v['codigo']}")
                continue
            vistos.add(c)
            vs.append(dict(v))
        if vs:
            limpios.append(dict(d, variantes=vs))
    if asignacion:
        limpios = _reagrupar(limpios, asignacion)
    # nombres que no se repitan (ni entre si)
    cuenta = {}
    for d in limpios:
        cuenta[compacto(d["nombre"])] = cuenta.get(compacto(d["nombre"]), 0) + 1
    for d in limpios:
        if cuenta[compacto(d["nombre"])] > 1:
            d["nombre"] = f"{d['nombre']} {d['variantes'][0]['codigo']}"
    nombres_tienda = {compacto(nombre(p)): nombre(p) for p in productos}
    descartados = frozenset(compacto(c) for c in descartados or [])
    plan = [_publicacion(n, d, categorias, regla, nombres_tienda, descartados) for n, d in enumerate(limpios, 1)]
    return {"publicaciones": plan, "avisos": avisos}


def _reagrupar(disenos, asignacion):
    """Las variantes van a la publicacion que dice la asignacion (por nombre)."""
    salida = {}
    for d in disenos:
        for v in d["variantes"]:
            destino = (asignacion.get(v["codigo"]) or d["nombre"]).strip() or d["nombre"]
            if destino not in salida:
                salida[destino] = dict(d, nombre=destino, variantes=[])
            salida[destino]["variantes"].append(v)
    return list(salida.values())


# ============================================================ crear

def _bytes(foto):
    if isinstance(foto, str) and foto.startswith("http"):
        return fotos.bajar(foto)
    return Path(foto).read_bytes()


# Marcas cuya foto original queda de portada: Magnalum son casi todas de cristal
# sobre fondo negro y en el gris piedra el cristal se pierde.
ORIGINAL_PRIMERO = {"Magnalum"}


def crear(tn, publicaciones, tarea, marca, ocultos=False):
    """Crea las publicaciones en la tienda. Devuelve {creados, errores, registro}.
    ocultos: se crean sin publicar, para revisarlos en la tienda antes."""
    creados, errores = [], []
    total = len(publicaciones)
    registro = config.carpeta("altas") / f"{datetime.now():%Y%m%d_%H%M%S}_{slug(marca, 30)}.json"
    for n, p in enumerate(publicaciones, 1):
        if tarea.cancelada:
            break
        tarea.avance(n - 1, total, f"Creando «{p['nombre']}» ({n} de {total})…")
        try:
            creados.append(_crear_una(tn, p, marca, tarea, ocultos))
        except Exception as e:        # noqa: BLE001  (uno que falla no frena el resto)
            errores.append(f"{p['nombre']}: {e}")
            tarea.anotar(f"✗ {p['nombre']}: {e}")
        registro.write_text(json.dumps({"marca": marca, "creados": creados, "errores": errores},
                                       ensure_ascii=False, indent=1), encoding="utf-8")
    tarea.avance(total, total, "Listo")
    return {"creados": creados, "errores": errores, "registro": str(registro)}


def _crear_una(tn, p, marca, tarea, ocultos=False):
    # bajar las fotos antes de crear el producto: si ninguna anda, queda oculto
    datos_fotos = []
    for f in p.get("fotos") or []:
        try:
            datos_fotos.append((f, _bytes(f)))
        except Exception as e:        # noqa: BLE001
            tarea.anotar(f"   foto que no bajó ({e}): {f}")
    cuerpo = {
        "name": {"es": p["nombre"]}, "description": {"es": p["descripcion"]}, "brand": marca,
        "published": bool(datos_fotos) and not ocultos, "categories": p.get("categorias") or [],
        "variants": [{"price": str(v["precio"]), "sku": v["codigo"], "stock": None,
                      "values": [{"es": str(x)} for x in v["valores"]]} for v in p["variantes"]],
    }
    if p.get("atributos"):
        cuerpo["attributes"] = [{"es": a} for a in p["atributos"]]
    nuevo = tn.post("products", cuerpo)
    pid = nuevo["id"]
    id_de_foto, gris, pos = {}, False, 1
    for i, (origen, datos) in enumerate(datos_fotos):
        try:
            if i == 0 and marca in ORIGINAL_PRIMERO:
                # la foto original de la marca va primera y la recortada sobre gris despues
                r = fotos.subir(tn, pid, datos, f"{slug(p['nombre'], 40)}-{pos}.jpg", posicion=pos,
                                normalizar_esta=True)
                id_de_foto[origen] = r["id"]
                pos += 1
                tapa, gris = portadas.portada(datos)
                if gris:
                    fotos.subir(tn, pid, tapa, f"{slug(p['nombre'], 40)}-portada.jpg", posicion=pos,
                                normalizar_esta=False)
                    pos += 1
                continue
            if i == 0:
                # la portada (de la variante mas barata) y, si quedo sobre gris, la original despues
                tapa, gris = portadas.portada(datos)
                r = fotos.subir(tn, pid, tapa, f"{slug(p['nombre'], 40)}-portada.jpg", posicion=pos,
                                normalizar_esta=False)
                id_de_foto[origen] = r["id"]
                pos += 1
                if not gris:
                    continue
            r = fotos.subir(tn, pid, datos, f"{slug(p['nombre'], 40)}-{pos}.jpg", posicion=pos,
                            normalizar_esta=True)
            id_de_foto.setdefault(origen, r["id"])
            pos += 1
        except Exception as e:        # noqa: BLE001
            tarea.anotar(f"   foto {i + 1} no subió: {e}")
    # cada variante con su foto (si hay mas de una foto)
    if len(id_de_foto) > 1:
        por_sku = {v.get("sku"): v for v in nuevo.get("variants") or []}
        for v in p["variantes"]:
            creada = por_sku.get(v["codigo"])
            if creada and v.get("foto") in id_de_foto:
                try:
                    tn.actualizar_variante(pid, creada["id"], {"image_id": id_de_foto[v["foto"]]})
                except Exception:        # noqa: BLE001
                    pass
    estado = "oculto (sin foto)" if not datos_fotos else "oculto" if ocultos else "publicado"
    tarea.anotar(f"✓ {p['nombre']}: {len(p['variantes'])} variantes, {pos - 1} fotos, {estado}"
                 + ("" if gris or not datos_fotos else " · portada sin recortar"))
    lista = {v["codigo"]: v["precio_lista"] for v in p["variantes"]}
    return {"id": pid, "nombre": p["nombre"], "variantes": len(p["variantes"]), "fotos": pos - 1,
            "publicado": bool(datos_fotos) and not ocultos, "gris": gris,
            "detalle": [{"producto_id": pid, "variante_id": v["id"], "sku": v.get("sku"), "producto": p["nombre"],
                         "codigo": v.get("sku"), "usd": lista.get(v.get("sku"))}
                        for v in nuevo.get("variants") or [] if lista.get(v.get("sku")) is not None]}


def resumen_publicacion(p):
    """Texto corto para mostrar (pruebas y registros)."""
    vs = p["variantes"]
    return (f"{p['nombre']} [{', '.join(p['atributos'])}] " +
            " | ".join(f"{v['codigo']} ${v['precio']:,.0f} {'/'.join(v['valores'])}" for v in vs))

