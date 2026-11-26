"""
Productos con precio en dolares: cambiar el dolar y que se recalculen solos.

La tienda vende en pesos, asi que no sabe que precios salieron de una lista
en dolares. Por eso cada vez que se aplica una lista en dolares (Actualizar
precios con cotizacion) o se carga una marca en dolares, se anota por
variante el precio en USD y la regla con la que se calculo (descuentos,
margen, IVA, redondeo). Despues, con un dolar nuevo, se rehace la cuenta:

    precio = USD x descuentos x margen x IVA x dolar, redondeado

El registro esta en %APPDATA%\\Mostrador\\dolar.json:
    {"cotizacion": 1450, "actualizado": "2026-11-25T18:00:00",
     "variantes": {"<producto>:<variante>": {"usd": 700, "regla": {...}, "sku", "producto", "codigo"}}}
"""

import json
import threading
from datetime import datetime

from . import config
from .precios import aplicar_regla
from .productos import nombre, precio, valores

_candado = threading.Lock()
CAMPOS_REGLA = ("descuentos", "multiplicador", "iva", "redondeo", "modo_redondeo")


def _archivo():
    return config.carpeta_datos() / "dolar.json"


def leer():
    try:
        return json.loads(_archivo().read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {"cotizacion": None, "actualizado": None, "variantes": {}}


def _guardar(d):
    ruta = _archivo()
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(ruta)


def es_en_dolares(regla):
    try:
        return float((regla or {}).get("cotizacion") or 0) > 1
    except (TypeError, ValueError):
        return False


def anotar(items, regla):
    """items: [{producto_id, variante_id, usd, sku, producto, codigo}] recien aplicados con esa regla."""
    if not items or not es_en_dolares(regla):
        return 0
    sin_dolar = {k: regla.get(k) for k in CAMPOS_REGLA if regla.get(k) not in (None, "")}
    with _candado:
        d = leer()
        for it in items:
            d["variantes"][f"{it['producto_id']}:{it['variante_id']}"] = {
                "usd": float(it["usd"]), "regla": sin_dolar, "sku": it.get("sku") or "",
                "producto": it.get("producto") or "", "codigo": it.get("codigo") or ""}
        d["cotizacion"] = float(regla["cotizacion"])
        d["actualizado"] = datetime.now().isoformat(timespec="seconds")
        _guardar(d)
    return len(items)


def olvidar(claves):
    with _candado:
        d = leer()
        for k in claves:
            d["variantes"].pop(k, None)
        _guardar(d)


def guardar_cotizacion(valor):
    with _candado:
        d = leer()
        d["cotizacion"] = float(valor)
        d["actualizado"] = datetime.now().isoformat(timespec="seconds")
        _guardar(d)


def _en_tienda(productos, d):
    por_clave = {f"{p['id']}:{v['id']}": (p, v) for p in productos for v in p.get("variants") or []}
    return [(k, r, por_clave.get(k)) for k, r in d["variantes"].items()]


def estado(productos):
    """Cuanto hay en dolares, por marca, y el dolar con el que se calculo."""
    d = leer()
    vivos = [(k, r, pv) for k, r, pv in _en_tienda(productos, d) if pv]
    marcas = {}
    for _, _, (p, _) in vivos:
        m = p.get("brand") or "Sin marca"
        marcas[m] = marcas.get(m, 0) + 1
    return {"cotizacion": d["cotizacion"], "actualizado": d["actualizado"], "variantes": len(vivos),
            "productos": len({p["id"] for _, _, (p, _) in vivos}),
            "marcas": sorted(({"marca": m, "variantes": n} for m, n in marcas.items()), key=lambda x: -x["variantes"]),
            "borrados": len(d["variantes"]) - len(vivos)}


def vista(productos, cotizacion):
    """Los precios recalculados con el dolar nuevo, en el formato de precios.vista_previa."""
    d = leer()
    cambios, borrados = [], []
    for clave, r, pv in _en_tienda(productos, d):
        if not pv:
            borrados.append(clave)
            continue
        p, v = pv
        nuevo = aplicar_regla(r["usd"], dict(r["regla"], cotizacion=cotizacion))
        actual = precio(v)
        if actual <= 0:
            estado_, dif = "nuevo", None
        elif abs(nuevo - actual) < 0.01:
            estado_, dif = "igual", 0.0
        else:
            estado_, dif = ("sube" if nuevo > actual else "baja"), round((nuevo - actual) / actual * 100, 1)
        cambios.append({
            "clave": clave, "producto_id": p["id"], "variante_id": v["id"], "producto": nombre(p),
            "variante": valores(v) or "Única", "sku": v.get("sku") or "", "marca": p.get("brand") or "",
            "codigo": r.get("codigo") or "", "usd": r["usd"], "precio_lista": r["usd"],
            "precio_actual": actual, "precio_nuevo": nuevo, "dif_pct": dif, "estado": estado_,
            "avisos": [], "elegido": estado_ != "igual", "origen": f"USD {r['usd']:g}"})
    cambios.sort(key=lambda c: (c["marca"].lower(), c["producto"].lower()))
    if borrados:
        olvidar(borrados)            # productos que ya no estan en la tienda
    return {"cotizacion": cotizacion, "anterior": d["cotizacion"], "cambios": cambios,
            "resumen": {"suben": sum(c["estado"] == "sube" for c in cambios),
                        "bajan": sum(c["estado"] == "baja" for c in cambios),
                        "iguales": sum(c["estado"] == "igual" for c in cambios)}}
