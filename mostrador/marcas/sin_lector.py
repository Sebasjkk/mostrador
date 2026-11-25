"""
Marcas que Mostrador reconoce pero todavia no sabe convertir en productos
(no tienen lector). Sirve para decirle a la persona "es de Leuk, pero
todavia no se puede cargar: contactate con Sebastian", en vez de un
"no se de que marca es".

Cuando una de estas tenga lector, se saca de aca y va a su propio modulo.
"""

import re
import types


def _marca(clave, nombre, *patrones):
    def reconoce(texto):
        t = texto.lower()
        return sum(10 for p in patrones if re.search(p, t))
    return types.SimpleNamespace(__name__=f"{__name__}.{clave}", MARCA=nombre, TITULO=nombre,
                                 reconoce=reconoce, leer=None)


TODAS = [
    _marca("leuk", "Leuk", r"leukiluminacion", r"\bleuk\b", r"colecci[oó]n (pocket|fieltro|cielo|dyna)"),
    _marca("ara", "Ara", r"arailuminacion", r"\bara iluminaci"),
    _marca("delta", "Delta", r"iluminaciondelta", r"delta@"),
    _marca("vonderk", "Vonderk", r"mentrau s\.?a", r"vonderk"),
    _marca("imdi", "IMDI", r"imdi\.com\.ar", r"\blpd-\d+"),
    _marca("nikel", "Nikel", r"nikeliluminacion", r"\bnikel"),
    _marca("perfecta", "Perfecta", r"perfecta iluminaci"),
    _marca("fiumine", "Fiumine", r"fiumine"),
]
