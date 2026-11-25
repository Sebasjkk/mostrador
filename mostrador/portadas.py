"""
La portada de cada producto: el producto recortado sobre fondo gris piedra,
1280 x 1280, en JPG. Asi se ve parejo y con contraste sobre la tienda oscura.

El recorte lo hace rembg (un modelo que corre en la PC, sin internet ni
costo). Si rembg no esta instalado, o la foto es de ambiente (el fondo no es
parejo) o el recorte sale cortado, la portada es la foto original cuadrada.
"""

import io
import statistics
import threading

from PIL import Image, ImageFilter, ImageOps

from . import fotos

LADO, MARGEN = 1280, 0.06
CENTRO, BORDE = (222, 220, 216), (196, 193, 188)      # #DEDCD8 -> #C4C1BC
_sesion = None
_candado = threading.Lock()


def disponible():
    try:
        import rembg  # noqa: F401
        return True
    except Exception:        # noqa: BLE001  (no instalado o sin las librerias que necesita)
        return False


def fondo():
    g = Image.radial_gradient("L").resize((LADO, LADO), Image.BICUBIC).point(lambda v: min(255, int(v * 1.25)))
    return Image.composite(Image.new("RGB", (LADO, LADO), BORDE), Image.new("RGB", (LADO, LADO), CENTRO), g)


def encuadrar(im):
    """El recorte centrado en 1280 x 1280 con 6% de margen (transparente)."""
    im = ImageOps.exif_transpose(im).convert("RGBA")
    caja = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if caja:
        im = im.crop(caja)
    util = round(LADO * (1 - 2 * MARGEN))
    esc = util / max(im.size)
    im = im.resize((max(1, round(im.width * esc)), max(1, round(im.height * esc))), Image.LANCZOS)
    lienzo = Image.new("RGBA", (LADO, LADO), (0, 0, 0, 0))
    lienzo.paste(im, ((LADO - im.width) // 2, (LADO - im.height) // 2), im)
    return lienzo


def _transparente(im):
    if im.mode not in ("RGBA", "LA", "P"):
        return False
    h = im.convert("RGBA").getchannel("A").histogram()
    return sum(h[:10]) / sum(h) > 0.05


def _fondo_parejo(rgb):
    w, h = rgb.size
    px = rgb.load()
    paso = max(1, max(w, h) // 200)
    borde = [px[x, 0] for x in range(0, w, paso)] + [px[x, h - 1] for x in range(0, w, paso)]
    borde += [px[0, y] for y in range(0, h, paso)] + [px[w - 1, y] for y in range(0, h, paso)]
    return all(statistics.pstdev(c) <= 18 for c in zip(*borde))


def recortar(im):
    """La imagen sin fondo (RGBA) o None si no conviene (ambiente, cortada, vacia)."""
    global _sesion
    if _transparente(im):
        return im.convert("RGBA")
    rgb = ImageOps.exif_transpose(im).convert("RGB")
    if not _fondo_parejo(rgb):
        return None
    from rembg import new_session, remove
    with _candado:
        if _sesion is None:
            _sesion = new_session("birefnet-general")
        rec = remove(rgb, session=_sesion)
    a = rec.getchannel("A")
    caja = a.point(lambda v: 255 if v > 128 else 0).getbbox()
    w, h = rgb.size
    if not caja or sum((caja[0] <= 2, caja[1] <= 2, caja[2] >= w - 2, caja[3] >= h - 2)) >= 2:
        return None
    rec.putalpha(a.filter(ImageFilter.GaussianBlur(0.6)))
    return rec


def portada(datos):
    """bytes de la foto -> (bytes de la portada, True si quedo sobre gris piedra).
    Las fotos que ya vienen sin fondo (PNG transparente, como las de Markas) no
    necesitan rembg: van directo sobre el gris."""
    try:
        im = Image.open(io.BytesIO(datos))
        transparente = _transparente(im)
    except Exception:        # noqa: BLE001
        return fotos.normalizar(datos), False
    if transparente or disponible():
        try:
            rec = recortar(im)
            if rec is not None:
                im = encuadrar(rec)
                out = fondo()
                out.paste(im, (0, 0), im)
                b = io.BytesIO()
                out.save(b, "JPEG", quality=92, optimize=True)
                return b.getvalue(), True
        except Exception:        # noqa: BLE001  (si el recorte falla, va la original)
            pass
    return fotos.normalizar(datos), False
