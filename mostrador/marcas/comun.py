"""Ayudas que usan todos los lectores de marcas."""

import hashlib
import html
import io
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from ..productos import compacto, sin_tildes, slug  # noqa: F401  (los lectores los importan de aca)

H = {"User-Agent": "Mozilla/5.0 (compatible; Mostrador)"}
_sesion = requests.Session()
_sesion.headers.update(H)


def pagina(url, **kw):
    r = _sesion.get(url, timeout=60, **kw)
    r.raise_for_status()
    return r.text


def en_paralelo(funcion, items, hilos=8):
    with ThreadPoolExecutor(hilos) as ex:
        return list(ex.map(funcion, items))


def limpiar_html(t):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()


def numero(t):
    """'1.221.000,00' / '27,50' / '203500.00' / 12416.39 -> float."""
    if isinstance(t, (int, float)):
        return float(t)
    t = str(t).strip().replace("$", "").replace(" ", "")
    if re.fullmatch(r"\d+\.\d{2}", t):          # 203500.00 (punto decimal)
        return float(t)
    return float(t.replace(".", "").replace(",", "."))


def ul(datos):
    items = "".join(f"<li><strong>{html.escape(k)}:</strong> {html.escape(v)}</li>" for k, v in datos if v)
    return f"<ul>{items}</ul>" if items else ""


ROMANOS = re.compile(r"^(I|II|III|IV|V|VI|VII|VIII|IX|X|XI|XII|XV|XX)$")
SIGLAS = {"TRIAC", "DALI", "CCT", "LED", "RGB", "RGBW", "GU10", "AR111", "E27", "E14", "G9"}


def titulo(nombre):
    """'POCKET XII TRIAC' -> 'Pocket XII TRIAC'."""
    out = []
    for w in str(nombre).split():
        if ROMANOS.match(w) or w.upper() in SIGLAS or re.fullmatch(r"[\d.,]+\w{0,3}", w):
            out.append(w.upper() if w.upper() in SIGLAS else w)
        elif len(w) <= 2 and w.isupper():
            out.append(w.lower() if w in ("DE", "LA", "EL", "Y", "EN", "X") else w)
        else:
            out.append("-".join(x.capitalize() if x.isalpha() else x for x in w.split("-")))
    return " ".join(out)


# ------------------------------------------------------------- tipo y nombre

# (patron sobre el texto sin tildes y en minuscula, tipo)
TIPOS = [
    (r"\bespejo", "espejo"),
    (r"\bsemi ?embutido|\bembutido|\bembu\b", "embutido"),
    (r"\blampara de (pie|arco)|\blamp\.? pie\b|\bde pie\b", "pie"),
    (r"\bv(el|le)ador|\blampara de (mesa|escritorio)|\blamp\.? mesa\b|\bde mesa\b|\blampara pinza|\bde pinza\b", "mesa"),
    (r"\barana|\bcolgante|\bcolg\b|\bsuspendid", "colgante"),
    (r"\bplaf", "plafon"),
    (r"\baplique|\bapl\b|\bapliq", "aplique"),
    (r"\bspot|\bcabezal|\bproyector", "spot"),
]
NOMBRE_TIPO = {"colgante": "Colgante", "plafon": "Plafón", "aplique": "Aplique", "mesa": "Lámpara de mesa",
               "pie": "Lámpara de pie", "embutido": "Embutido", "spot": "Spot", "espejo": "Espejo LED", "": ""}


def tipo_de(texto):
    t = sin_tildes(texto).lower()
    for pat, tipo in TIPOS:
        if re.search(pat, t):
            return tipo
    return ""


# ----------------------------------------------------- partes de una variante

MEDIDA = re.compile(r"(?:Ø|ø|ǿ|Ǿ)\s?\d+(?:[.,]\d+)?(?:\s?[x×*]\s?h?\d+(?:[.,]\d+)?)*\s?(?:cm|mm|mts?)?"
                    r"|\d+(?:[.,]\d+)?(?:\s?[x×*]\s?\d+(?:[.,]\d+)?)+\s?(?:cm|mm)?", re.I)


def medida_de(texto, unidad="cm"):
    """'Plafón ø40cm de 33w' -> 'Ø40 cm'. Si viene en mm la pasa a cm.
    unidad: en que vienen los numeros que no dicen nada (GMGE los escribe en mm)."""
    for m in MEDIDA.finditer(texto or ""):
        crudo = m.group(0).strip()
        if not re.search(r"cm|mm|mt|Ø|ø|ǿ|Ǿ|[x×]", crudo, re.I):
            continue
        en_mm = bool(re.search(r"mm\b", crudo, re.I)) or (unidad == "mm" and not re.search(r"cm|mt", crudo, re.I))
        en_mt = bool(re.search(r"mts?\b", crudo, re.I))
        diam = bool(re.match(r"[Øøǿ Ǿ]", crudo))
        nums = re.findall(r"\d+(?:[.,]\d+)?", crudo)
        if not nums:
            continue

        def cm(x):
            v = float(x.replace(",", "."))
            v = v / 10 if en_mm else v * 100 if en_mt else v
            return f"{v:g}".replace(".", ",")
        partes = [cm(x) for x in nums]
        return ("Ø" if diam else "") + "×".join(partes) + " cm"
    return ""


def potencia_de(texto):
    m = re.search(r"(\d+(?:[.,]\d+)?(?:\s*\+\s*\d+)?)\s*w\b", texto or "", re.I)
    return re.sub(r"\s+", "", m.group(1)) + "W" if m else ""


def luces_de(texto):
    t = sin_tildes(texto or "").lower()
    m = re.search(r"(\d+)\s*luz|(\d+)\s*luces|x\s*(\d+)\s*luces", t)
    if not m:
        return ""
    n = int(next(g for g in m.groups() if g))
    return "1 luz" if n == 1 else f"{n} luces"


def aros_de(texto):
    m = re.search(r"(\d+)\s*aros?\b", sin_tildes(texto or "").lower())
    return int(m.group(1)) if m else None


FORMAS = [(r"\bredond|\bcircular", "redondo"), (r"\bcuadrad", "cuadrado"),
          (r"\brectang", "rectangular"), (r"\boval", "ovalado"), (r"\bcilindric", "cilíndrico"),
          (r"\bconic", "cónico")]


def forma_de(texto):
    t = sin_tildes(texto or "").lower()
    return next((f for pat, f in FORMAS if re.search(pat, t)), "")


COLORES = (r"blanc|negr|cromo|platil|dorad|\boro\b|cobre|bronce|gris|madera|plate|roj|azul|verde|"
           r"lino|arpillera|taupe|beige|rosa|[aá]mbar|transparente|satinad|fum[eé]|natural|"
           r"marr[oó]n|amarill|celeste|champa|n[ií]quel|acero|peltre|grafito|ocre|terracota|"
           r"mostaza|opal|cristal|bamb[uú]|mimbre|rat[aá]n|cobriz|nude|violeta|lila|"
           r"chocolate|crema|vis[oó]n|topo|salm[oó]n|turquesa|fucsia|naranja|tiza")


def firma(texto):
    """El texto sin medidas, numeros ni signos: dos codigos con la misma firma
    son el mismo diseño en otro tamaño ('ø370*h700mm de 40w' / 'ø550*h700mm de 60w')."""
    t = sin_tildes(texto or "").lower().replace("luces", "luz")
    t = MEDIDA.sub(" ", t)
    t = re.sub(r"\d+(?:[.,]\d+)?\s*(w|k|lm|mts?|cm|mm|u)?\b|[^a-z ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


# -------------------------------------------------------- separar en disenos

def separar(linea, tipo, variantes, nombre_base=None):
    """Una linea de un tipo -> una publicacion por diseño. Van aparte las
    distintas formas (redondo/cuadrado) y la distinta cantidad de aros; el
    resto (medidas, luces, potencia, color) queda como variantes."""
    base = nombre_base or " ".join(x for x in (NOMBRE_TIPO.get(tipo, ""), linea) if x)
    grupos = {}
    for v in variantes:
        txt = v.get("detalle", "")
        grupos.setdefault((forma_de(txt) if _hay_varias(variantes, forma_de) else "",
                           aros_de(txt) if _hay_varias(variantes, aros_de) else None), []).append(v)
    salida = []
    for (forma, aros), vs in grupos.items():
        sufijo = " ".join(x for x in (forma, (f"{aros} aro" + ("s" if aros != 1 else "")) if aros else "") if x)
        salida.append({"linea": linea, "tipo": tipo, "nombre": f"{base} {sufijo}".strip(), "variantes": vs})
    return salida


def _hay_varias(variantes, funcion):
    return len({funcion(v.get("detalle", "")) for v in variantes}) > 1


# ------------------------------------------------------------ fotos del PDF

def foto_del_pdf(im):
    """La foto embebida (pdfplumber) como bytes: JPEG tal cual o PNG armado de los pixeles."""
    s = im["stream"]
    filtros = [str(f[0]) for f in s.get_filters()]
    if any("DCT" in f for f in filtros):
        return s.get_rawdata()
    from PIL import Image
    ancho, alto = (int(x) for x in im["srcsize"])
    datos = s.get_data()
    modo = {ancho * alto * 3: "RGB", ancho * alto: "L", ancho * alto * 4: "CMYK"}.get(len(datos))
    if not modo:
        return None
    imagen = Image.frombytes(modo, (ancho, alto), datos)
    if modo == "CMYK":
        imagen = imagen.convert("RGB")
    salida = io.BytesIO()
    imagen.save(salida, "PNG", optimize=True)
    return salida.getvalue()


def slug_foto(t):
    return slug(t, 40)


def guardar_foto(datos, carpeta, nombre):
    """Guarda bytes de una foto (sin repetir) y devuelve la ruta."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    ext = "png" if datos[:4] == b"\x89PNG" else "jpg"
    ruta = carpeta / f"{nombre}-{hashlib.md5(datos).hexdigest()[:8]}.{ext}"
    if not ruta.exists():
        ruta.write_bytes(datos)
    return str(ruta)
