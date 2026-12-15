"""
Lectores de listas de proveedores: reconocen de que marca es un archivo y
arman los productos nuevos.

CADA MARCA es un modulo de esta carpeta con:

    MARCA = "Markas"                     el nombre que va en la tienda
    def reconoce(texto) -> int           que tan seguro esta de que el archivo es
                                         suyo (0 = no es; 10+ = seguro), mirando el
                                         texto de las primeras paginas/filas
    def leer(ruta, existentes, avance, carpeta) -> (disenos, avisos)
                                         o leer = None si todavia no sabe armar
                                         productos (solo la reconoce)

    existentes  codigos que ya estan en la tienda (compactos): esos no hace
                falta buscarlos en la web ni devolverlos
    avance      avance(texto, hecho=None, total=None)
    carpeta     donde guardar fotos que salen del mismo PDF

UN DISENO es una publicacion (una sola forma o modelo; las variantes son solo
tamaño o color):

    {"linea": "Lenka", "tipo": "colgante", "nombre": "Colgante Lenka 1 aro",
     "descripcion": "<p>...</p>",          sin la nota de precio (la pone alta.py)
     "fotos": ["https://..." o "C:/.../foto.jpg"],
     "fuente": "pagina 12",
     "variantes": [{"codigo": "L8624", "precio_lista": 123261.0,
                    "partes": {"luces": "", "medida": "Ø40 cm", "potencia": "24W"},
                    "color": "Negro", "foto": "https://...", "detalle": "texto de la lista"}]}

PARA SUMAR UNA MARCA: crear su modulo, agregarlo a LECTORES y sumar su prueba.
"""

from pathlib import Path

from . import dabor, gmge, magnalum_importado, magnalum_nacional, markas, ronda, sin_lector

LECTORES = [markas, magnalum_nacional, magnalum_importado, gmge, dabor, ronda] + sin_lector.TODAS
MINIMO = 10          # puntaje para darla por reconocida
# a quien escribirle cuando una marca no se puede cargar todavia
CONTACTO = "Sebastián"


def texto_inicial(ruta, paginas=5, filas=80):
    """El texto de las primeras paginas (PDF) o filas (Excel/CSV), para reconocer la marca."""
    ruta = Path(ruta)
    ext = ruta.suffix.lower()
    if ext == ".pdf":
        import pdfplumber
        partes = []
        with pdfplumber.open(ruta) as pdf:
            for pg in pdf.pages[:paginas]:
                partes.append(pg.extract_text() or "")
        return "\n".join(partes)
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
        partes = []
        for ws in wb.worksheets:
            partes.append(ws.title)
            for i, f in enumerate(ws.iter_rows(values_only=True)):
                if i >= filas:
                    break
                partes.append("  ".join(str(c) for c in f if c not in (None, "")))
        wb.close()
        return "\n".join(partes)
    if ext in (".csv", ".txt", ".tsv"):
        return ruta.read_bytes()[:20000].decode("utf-8", "ignore")
    raise ValueError("Formato no soportado. Usá PDF, Excel (.xlsx) o CSV.")


def puntajes(texto):
    return sorted(((m.reconoce(texto), m) for m in LECTORES), key=lambda x: -x[0])


def detectar(ruta):
    """El modulo de la marca del archivo, o None si no la reconoce (o si hay duda)."""
    lista = puntajes(texto_inicial(ruta))
    (mejor, modulo), segundo = lista[0], (lista[1][0] if len(lista) > 1 else 0)
    if mejor < MINIMO or mejor == segundo:
        return None
    return modulo


def por_nombre(nombre):
    """El lector elegido a mano (por si el detector se equivoca)."""
    for m in LECTORES:
        if m.__name__.rsplit(".", 1)[-1] == nombre:
            return m
    raise ValueError(f"No conozco el lector «{nombre}».")


def clave(modulo):
    return modulo.__name__.rsplit(".", 1)[-1]


def lista_para_elegir():
    """[{clave, marca, lista}] para el selector de la pantalla (solo las que saben cargar)."""
    return [{"clave": clave(m), "marca": m.MARCA, "titulo": getattr(m, "TITULO", m.MARCA)}
            for m in LECTORES if m.leer]
