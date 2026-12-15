"""
El servidor local que usa la interfaz. Solo escucha en 127.0.0.1.

Seguridad: el token de la tienda vive aca, asi que cualquier pagina web que
el usuario tenga abierta podria intentar pegarle a http://127.0.0.1:<puerto>.
Para que no pueda:
    - cada pedido a /api/ tiene que traer el header X-Clave con una clave
      aleatoria que se genera al arrancar y solo conoce la pagina de la app
      (un sitio ajeno no la puede leer ni mandar headers propios sin CORS);
    - el Host tiene que ser 127.0.0.1:<puerto> (evita el DNS rebinding).
"""

import json
import logging
import os
import secrets
import tempfile
import threading
import time
import uuid
import webbrowser
from datetime import datetime
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.serving import make_server

from . import NOMBRE, VERSION, alta, config, dolar, excel, fotos, marcas, portadas, precios, respaldos, tareas
from .productos import caminos_categorias, compacto, cuerpo_stock, nombre, numero, precio, resumen, slug
from .tiendanube import ErrorApi, Tiendanube, canjear_codigo, limpiar_conexion, link_autorizar


def carpeta_web():
    # <raiz>\app\web instalado, o la carpeta web del codigo fuente
    return Path(__file__).resolve().parent.parent / "web"


class Estado:
    def __init__(self):
        self.candado = threading.RLock()
        self.tn = None
        self.tienda = None
        self.productos = []
        self.categorias = []
        self.cargado = 0.0
        self.listas = {}        # id -> {"ruta", "nombre", "doc"}
        self.vistas = {}        # id -> vista previa de precios
        self.planillas = {}     # id -> comparacion de excel
        self.altas = {}         # id -> {"ruta", "nombre", "clave", "marca", "disenos", "avisos", "plan"}
        self.conectar_guardada()

    def conectar_guardada(self):
        t = config.tienda()
        if t:
            self.tn = Tiendanube(t["id"], t["token"])
            self.tienda = t

    def requiere_tn(self):
        if not self.tn:
            raise ErrorApi("Primero conectá tu tienda (Configuración → Conectar tienda).", 401)
        return self.tn

    def cargar(self, forzar=False):
        with self.candado:
            if forzar or not self.cargado:
                tn = self.requiere_tn()
                self.productos = tn.productos()
                self.categorias = tn.categorias()
                self.cargado = time.time()
            return self.productos

    def caminos(self):
        return caminos_categorias(self.categorias)

    def reemplazar(self, p):
        with self.candado:
            self.productos = [p if x["id"] == p["id"] else x for x in self.productos]
            if not any(x["id"] == p["id"] for x in self.productos):
                self.productos.append(p)

    def quitar(self, pid):
        with self.candado:
            self.productos = [x for x in self.productos if x["id"] != pid]


def crear_app(actualizador=None, al_cerrar=None):
    """actualizador: el de actualizador.py (o None); al_cerrar: corta el servidor."""
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 80 * 1024 * 1024
    app.config["JSON_AS_ASCII"] = False
    clave = secrets.token_urlsafe(24)
    app.config["CLAVE"] = clave
    est = Estado()
    temporales = Path(tempfile.gettempdir()) / f"{NOMBRE.lower()}-subidas"
    temporales.mkdir(exist_ok=True)

    # ------------------------------------------------------------ seguridad
    @app.before_request
    def controlar():
        permitido = app.config.get("HOST_PERMITIDO")
        if permitido and request.host != permitido:
            abort(403)
        if request.path.startswith("/api/") and request.headers.get("X-Clave") != clave:
            abort(403)

    @app.errorhandler(ErrorApi)
    def error_api(e):
        return jsonify(error=str(e), detalle=e.detalle), 401 if e.codigo == 401 else 502

    @app.errorhandler(ValueError)
    def error_valor(e):
        return jsonify(error=str(e)), 400

    @app.errorhandler(413)
    def muy_grande(_e):
        return jsonify(error="El archivo es demasiado grande (máximo 80 MB)."), 413

    def cuerpo():
        return request.get_json(silent=True) or {}

    def tarea_json(t):
        return jsonify(tarea=t.id)

    # ------------------------------------------------------------ la pagina
    @app.get("/ping")
    def ping():
        # sin clave: lo usan una segunda copia (para no abrir dos) y la pagina
        # (para darse cuenta de que el programa se reinicio con otra version)
        return jsonify(app=NOMBRE, version=VERSION,
                       actualizacion=actualizador.estado.estado if actualizador else "desactivado")

    @app.get("/")
    def inicio():
        html = (carpeta_web() / "index.html").read_text(encoding="utf-8")
        html = html.replace("{{CLAVE}}", clave).replace("{{VERSION}}", VERSION).replace("{{NOMBRE}}", NOMBRE)
        return html, 200, {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store"}

    @app.get("/web/<path:archivo>")
    def estaticos(archivo):
        r = send_from_directory(carpeta_web(), archivo)
        r.headers["Cache-Control"] = "no-store"
        return r

    # ------------------------------------------------------------ conexion
    @app.get("/altafoto/<aid>/<archivo>")
    def alta_foto(aid, archivo):
        # fotos sacadas de los PDF de proveedores, para la vista previa (sin clave: <img> no manda headers;
        # solo sirve archivos de esa carpeta y el Host ya se controla arriba)
        carpeta = config.carpeta("altas") / "fotos" / Path(aid).name
        r = send_from_directory(carpeta, Path(archivo).name)
        r.headers["Cache-Control"] = "no-store"
        return r

    @app.get("/api/estado")
    def estado():
        if est.tn and not (est.tienda or {}).get("nombre"):
            # conexion vieja o por variables de entorno: completar el nombre una vez
            try:
                info = est.tn.tienda()
                nom = info.get("name")
                est.tienda = {**est.tienda, "nombre": (nom.get("es") if isinstance(nom, dict) else nom) or "",
                              "url": info.get("url_with_protocol") or est.tienda.get("url", "")}
            except ErrorApi:
                pass
        return jsonify(nombre=NOMBRE, version=VERSION, conectado=bool(est.tn),
                       actualizacion=estado_actualizacion(),
                       tienda={k: v for k, v in (est.tienda or {}).items() if k != "token"},
                       cargado=bool(est.cargado), carpeta_datos=str(config.carpeta_datos()))

    def guardar_conexion(tienda_id, token):
        tn = Tiendanube(tienda_id, token)
        try:
            info = tn.tienda()          # valida el token de paso
        except ErrorApi as e:
            if e.codigo in (401, 403, 404):
                raise ErrorApi("Tiendanube no reconoce esos datos. Revisá que el número de tienda y el "
                               "token estén bien copiados, completos y sean de la misma tienda.",
                               e.codigo, e.detalle) from e
            raise
        datos = {"id": str(tienda_id), "token": token,
                 "nombre": (info.get("name") or {}).get("es") if isinstance(info.get("name"), dict)
                 else info.get("name") or "",
                 "url": info.get("url_with_protocol") or (f"https://{info['original_domain']}"
                                                          if info.get("original_domain") else ""),
                 "email": info.get("email") or "", "conectada": datetime.now().isoformat(timespec="seconds")}
        config.guardar_tienda(datos)
        with est.candado:
            est.tn, est.tienda = tn, datos
            est.productos, est.categorias, est.cargado = [], [], 0.0
        return jsonify(ok=True, tienda={k: v for k, v in datos.items() if k != "token"})

    @app.post("/api/conexion/token")
    def conectar_token():
        d = cuerpo()
        tid, token = limpiar_conexion(d.get("tienda_id"), d.get("token"))
        if not tid and not token:
            raise ValueError("Pegá el número de tienda y el token que te pasaron.")
        if not tid:
            raise ValueError("Falta el número de tienda (son solo números, por ejemplo 1234567).")
        if not token:
            raise ValueError("Falta el token (es un texto largo de letras y números).")
        return guardar_conexion(tid, token)

    @app.post("/api/conexion/link")
    def conectar_link():
        app_id = str(cuerpo().get("app_id") or "").strip()
        if not app_id.isdigit():
            raise ValueError("El App ID son solo números.")
        return jsonify(url=link_autorizar(app_id))

    @app.post("/api/conexion/codigo")
    def conectar_codigo():
        d = cuerpo()
        tid, token = canjear_codigo(d.get("app_id", ""), d.get("secret", ""), d.get("codigo", ""))
        return guardar_conexion(tid, token)

    @app.post("/api/conexion/salir")
    def desconectar():
        config.olvidar_tienda()
        with est.candado:
            est.tn = est.tienda = None
            est.productos, est.categorias, est.cargado = [], [], 0.0
        return jsonify(ok=True)

    # ------------------------------------------------------------ productos
    def paquete_productos():
        caminos = est.caminos()
        return {
            "productos": [resumen(p, caminos) for p in est.productos],
            "categorias": sorted(({"id": i, "camino": c} for i, c in caminos.items()), key=lambda x: x["camino"]),
            "marcas": sorted({p.get("brand") or "" for p in est.productos} - {""}, key=str.lower),
            "actualizado": datetime.fromtimestamp(est.cargado).strftime("%H:%M") if est.cargado else "",
        }

    @app.get("/api/productos")
    def listar_productos():
        est.cargar(forzar=request.args.get("recargar") == "1")
        return jsonify(paquete_productos())

    @app.get("/api/inicio")
    def panel():
        est.cargar(forzar=request.args.get("recargar") == "1")
        rs = [resumen(p) for p in est.productos]
        return jsonify(
            total=len(rs),
            publicados=sum(r["publicado"] for r in rs),
            ocultos=sum(not r["publicado"] for r in rs),
            variantes=sum(len(r["variantes"]) for r in rs),
            sin_precio=sum(r["sin_precio"] for r in rs),
            sin_fotos=sum(r["fotos"] == 0 for r in rs),
            sin_stock=sum(r["sin_stock"] for r in rs),
            sin_categoria=sum(r["sin_categoria"] for r in rs),
            sin_descripcion=sum(r["sin_descripcion"] for r in rs),
            marcas=len({r["marca"] for r in rs if r["marca"]}),
            ultimos_respaldos=respaldos.listar()[:3],
            actualizado=datetime.fromtimestamp(est.cargado).strftime("%H:%M") if est.cargado else "",
        )

    @app.put("/api/productos/<int:pid>")
    def guardar_producto(pid):
        tn = est.requiere_tn()
        d = cuerpo()
        p = tn.producto(pid)
        variantes = {v["id"]: v for v in p.get("variants") or []}
        cambio = {}
        if d.get("nombre") is not None and d["nombre"].strip() and d["nombre"].strip() != nombre(p):
            cambio["name"] = {**(p.get("name") or {}), "es": d["nombre"].strip()}
        if d.get("marca") is not None and d["marca"].strip() != (p.get("brand") or ""):
            cambio["brand"] = d["marca"].strip()
        if d.get("publicado") is not None and bool(d["publicado"]) != bool(p.get("published")):
            cambio["published"] = bool(d["publicado"])
        if cambio:
            tn.put(f"products/{pid}", cambio)
        for dv in d.get("variantes") or []:
            v = variantes.get(int(dv["id"]))
            if not v:
                continue
            b = {}
            if "precio" in dv:
                x = numero(dv["precio"]) if dv["precio"] not in (None, "") else None
                if x is None or x < 0:
                    raise ValueError(f"Precio inválido en la variante {dv['id']}.")
                b["price"] = x
            if "promocional" in dv:
                x = numero(dv["promocional"]) if dv["promocional"] not in (None, "") else None
                b["promotional_price"] = x
            if "sku" in dv:
                b["sku"] = str(dv["sku"] or "").strip()
            if "stock" in dv:
                s = dv["stock"]
                b.update(cuerpo_stock(v, None if s in (None, "", "∞") else int(numero(s))))
            if b:
                tn.actualizar_variante(pid, v["id"], b)
        nuevo = tn.producto(pid)
        est.reemplazar(nuevo)
        return jsonify(producto=resumen(nuevo, est.caminos()))

    @app.post("/api/productos")
    def crear_producto():
        tn = est.requiere_tn()
        d = json.loads(request.form.get("datos") or "{}")
        archivos = request.files.getlist("fotos")
        nom = (d.get("nombre") or "").strip()
        if not nom:
            raise ValueError("Falta el nombre del producto.")
        desplegables = [x for x in d.get("desplegables") or [] if x.get("nombre") and x.get("valores")][:3]
        variantes = []
        for v in d.get("variantes") or [{"valores": []}]:
            x = {"values": [{"es": str(val)} for val in v.get("valores") or []]}
            try:
                x["price"] = numero(v.get("precio")) if v.get("precio") not in (None, "") else None
            except ValueError:
                raise ValueError(f"No entendí el precio «{v.get('precio')}».") from None
            s = v.get("stock")
            x["stock"] = None if s in (None, "", "∞") else int(numero(s))
            if v.get("sku"):
                x["sku"] = str(v["sku"]).strip()
            variantes.append(x)
        if len(variantes) > 1000:
            raise ValueError("Tiendanube acepta hasta 1000 variantes por producto.")
        cats = set()
        padres = {c["id"]: c.get("parent") for c in est.categorias}
        for cid in d.get("categorias") or []:
            cid = int(cid)
            while cid and cid not in cats:
                cats.add(cid)
                cid = padres.get(cid)
        desc = (d.get("descripcion") or "").strip()
        if desc and not desc.startswith("<"):
            desc = "".join(f"<p>{x.strip()}</p>".replace("\n", "<br>") for x in desc.split("\n\n") if x.strip())
        cuerpo_p = {"name": {"es": nom}, "description": {"es": desc}, "published": bool(d.get("publicado")),
                    "brand": (d.get("marca") or "").strip(), "tags": (d.get("tags") or "").strip(),
                    "categories": sorted(cats), "variants": variantes}
        if desplegables:
            cuerpo_p["attributes"] = [{"es": x["nombre"]} for x in desplegables]
        fotos_datos = [(f.filename or "foto.jpg", f.read()) for f in archivos]

        def trabajo(t):
            t.avance(0, 1 + len(fotos_datos), "Creando el producto…")
            p = tn.post("products", cuerpo_p)
            t.anotar(f"✓ Producto creado: {nombre(p)}")
            malas = []
            for pos, (fn, datos) in enumerate(fotos_datos, 1):
                t.avance(pos, 1 + len(fotos_datos), f"Subiendo foto {pos} de {len(fotos_datos)}…")
                try:
                    fotos.subir(tn, p["id"], datos, fn, posicion=pos)
                    t.anotar(f"✓ Foto {pos}: {fn}")
                except Exception as e:      # noqa: BLE001  (una foto rota no frena el resto)
                    malas.append(f"{fn}: {e}")
                    t.anotar(f"✗ Foto {pos}: {fn}: {e}")
            nuevo = tn.producto(p["id"])
            est.reemplazar(nuevo)
            return {"producto": resumen(nuevo, est.caminos()), "errores": malas}
        return tarea_json(tareas.lanzar(f"Crear «{nom}»", trabajo))

    @app.post("/api/masivo")
    def masivo():
        tn = est.requiere_tn()
        d = cuerpo()
        accion = d.get("accion")
        ids = [int(i) for i in d.get("ids") or []]
        if not ids:
            raise ValueError("No elegiste ningún producto.")
        por_id = {p["id"]: p for p in est.productos}
        elegidos = [por_id[i] for i in ids if i in por_id]
        titulos = {"publicar": "Publicar", "ocultar": "Ocultar", "infinito": "Stock infinito",
                   "precio": "Ajustar precios", "borrar": "Borrar productos", "categoria": "Cambiar categoría"}
        if accion not in titulos:
            raise ValueError("Acción desconocida.")
        pct = float(d.get("pct") or 0)
        paso = float(d.get("redondeo") or 0)
        modo = d.get("modo") or "mover"          # categoria: mover | agregar | sacar
        padres = {c["id"]: c.get("parent") for c in est.categorias}
        if accion == "categoria":
            cat = int(d.get("categoria") or 0)
            if cat not in padres or modo not in ("mover", "agregar", "sacar"):
                raise ValueError("Elegí una categoría.")

        def con_padres(cid):
            salida = []
            while cid and cid not in salida:
                salida.append(cid)
                cid = padres.get(cid)
            return salida

        def nuevas_categorias(p):
            actuales = [c["id"] for c in p.get("categories") or []]
            if modo == "mover":
                return sorted(con_padres(cat))
            if modo == "agregar":
                return sorted(set(actuales) | set(con_padres(cat)))
            # sacar: la categoria y sus subcategorias; el padre queda si le queda otra hija
            hijas = {cat} | {c for c in padres if cat in con_padres(c)}
            quedan = [c for c in actuales if c not in hijas]
            # los padres de la que se saca quedan solo si otra categoria del producto cuelga de ellos
            arriba = set(con_padres(cat)[1:])
            quedan = [c for c in quedan if c not in arriba or any(c in con_padres(o)[1:] for o in quedan)]
            return sorted({x for c in quedan for x in con_padres(c)})

        def trabajo(t):
            resp = None
            if accion in ("precio", "borrar", "infinito", "categoria"):
                t.avance(0, len(elegidos), "Guardando respaldo…")
                frescos = [tn.producto(p["id"]) for p in elegidos]
                resp = respaldos.crear(frescos, f"antes de {titulos[accion].lower()}")
                t.anotar(f"Respaldo guardado: {resp['nombre']}")
            hechos, errores = 0, []
            for i, p in enumerate(elegidos, 1):
                if t.cancelada:
                    break
                t.avance(i - 1, len(elegidos), nombre(p))
                try:
                    if accion in ("publicar", "ocultar"):
                        quiero = accion == "publicar"
                        if bool(p.get("published")) != quiero:
                            tn.put(f"products/{p['id']}", {"published": quiero})
                    elif accion == "infinito":
                        for v in p.get("variants") or []:
                            if not (v.get("stock_management") is False or v.get("stock") in (None, "")):
                                tn.actualizar_variante(p["id"], v["id"], cuerpo_stock(v, None))
                    elif accion == "precio":
                        for v in p.get("variants") or []:
                            if precio(v) > 0:
                                nuevo = precios.redondear(precio(v) * (1 + pct / 100), paso or 0.01)
                                tn.actualizar_variante(p["id"], v["id"], {"price": nuevo})
                    elif accion == "borrar":
                        tn.delete(f"products/{p['id']}")
                    elif accion == "categoria":
                        nuevas = nuevas_categorias(p)
                        if nuevas != sorted(c["id"] for c in p.get("categories") or []):
                            tn.put(f"products/{p['id']}", {"categories": nuevas})
                    hechos += 1
                    t.anotar(f"✓ {nombre(p)}")
                except Exception as e:      # noqa: BLE001
                    errores.append(f"{nombre(p)}: {e}")
                    t.anotar(f"✗ {nombre(p)}: {e}")
            t.avance(len(elegidos), len(elegidos), "Actualizando la lista…")
            for p in elegidos:
                if accion == "borrar":
                    est.quitar(p["id"])
                else:
                    try:
                        est.reemplazar(tn.producto(p["id"]))
                    except ErrorApi:
                        est.quitar(p["id"])
            return {"hechos": hechos, "errores": errores, "respaldo": resp["nombre"] if resp else None}
        return tarea_json(tareas.lanzar(f"{titulos[accion]} ({len(elegidos)})", trabajo))

    # ------------------------------------------------------------ precios
    def guardar_subida(archivo, permitidas):
        if not archivo or not archivo.filename:
            raise ValueError("No llegó ningún archivo.")
        ext = Path(archivo.filename).suffix.lower()
        if ext not in permitidas:
            raise ValueError(f"Formato no soportado ({ext or 'sin extensión'}). Usá: {', '.join(permitidas)}.")
        ruta = temporales / f"{uuid.uuid4().hex[:10]}{ext}"
        archivo.save(ruta)
        return ruta

    @app.post("/api/precios/archivo")
    def subir_lista():
        f = request.files.get("archivo")
        ruta = guardar_subida(f, (".xlsx", ".xlsm", ".csv", ".txt", ".tsv", ".pdf", ".xls"))
        doc = precios.leer(ruta)
        if not doc["hojas"] and not doc["lineas"]:
            raise ValueError("No pude leer nada de ese archivo. Si es un PDF escaneado (una foto), "
                             "no tiene texto para leer.")
        lid = uuid.uuid4().hex[:10]
        est.listas[lid] = {"ruta": ruta, "nombre": f.filename, "doc": doc}
        return jsonify(lista_id=lid, nombre=f.filename, **precios.muestra(doc))

    @app.post("/api/precios/vista")
    def vista_precios():
        d = cuerpo()
        lista = est.listas.get(d.get("lista_id"))
        if not lista:
            raise ValueError("La lista ya no está cargada. Volvé a subir el archivo.")
        productos = est.cargar()
        marca = d.get("marca") or None
        por = d.get("por") or "sku"
        if d.get("modo") == "buscar":
            claves = set()
            for p in productos:
                if marca and (p.get("brand") or "").lower() != marca.lower():
                    continue
                if por == "sku":
                    claves |= {v.get("sku") for v in p.get("variants") or [] if v.get("sku")}
                else:
                    claves.add(nombre(p))
            items = precios.items_de_texto(lista["doc"], sorted(claves, key=len, reverse=True))
        else:
            def col(k):
                return None if d.get(k) in (None, "") else int(d[k])
            if col("col_codigo") is None or col("col_precio") is None:
                raise ValueError("Elegí qué columna tiene el código y cuál el precio.")
            items = precios.items_de_columnas(lista["doc"], d.get("hoja"), col("col_codigo"), col("col_precio"),
                                              col("fila_encabezado"), col("col_desc"))
        regla = d.get("regla") or {}
        for k in ("multiplicador", "iva", "cotizacion", "redondeo"):
            if regla.get(k) not in (None, ""):
                regla[k] = numero(regla[k])
        regla["descuentos"] = [numero(x) for x in regla.get("descuentos") or [] if str(x).strip()]
        vista = precios.vista_previa(productos, items, regla, por=por, marca=marca,
                                     no_bajar=bool(d.get("no_bajar")))
        vid = uuid.uuid4().hex[:10]
        vista["regla"] = regla
        est.vistas[vid] = vista
        return jsonify(vista_id=vid, **vista)

    @app.post("/api/precios/aplicar")
    def aplicar_precios():
        tn = est.requiere_tn()
        d = cuerpo()
        vista = est.vistas.get(d.get("vista_id"))
        if not vista:
            raise ValueError("La vista previa venció. Volvé a generarla.")
        claves = set(d.get("claves") or [])
        elegidos = [c for c in vista["cambios"] if c["clave"] in claves and c["estado"] != "igual"]
        if not elegidos:
            raise ValueError("No hay ningún cambio elegido.")

        def trabajo(t):
            r = precios.aplicar(tn, elegidos, t)
            if dolar.es_en_dolares(vista.get("regla")):
                hechos = set(r["aplicados"])
                n = dolar.anotar([{"producto_id": c["producto_id"], "variante_id": c["variante_id"], "usd": c["precio_lista"],
                                   "sku": c["sku"], "producto": c["producto"], "codigo": c["codigo"]}
                                  for c in elegidos if c["clave"] in hechos], vista["regla"])
                t.anotar(f"{n} precios quedaron anotados en dólares (se recalculan desde Herramientas › Dólar)")
            est.cargar(forzar=True)
            return r
        return tarea_json(tareas.lanzar(f"Actualizar {len(elegidos)} precios", trabajo))

    # ------------------------------------------------------------ cargar marca
    def regla_de(d):
        regla = dict(d or {})
        for k in ("multiplicador", "iva", "cotizacion", "redondeo"):
            if regla.get(k) not in (None, ""):
                regla[k] = numero(regla[k])
        regla["descuentos"] = [numero(x) for x in regla.get("descuentos") or [] if str(x).strip()]
        return regla

    def alta_de(d):
        a = est.altas.get(d.get("alta_id"))
        if not a:
            raise ValueError("La lista ya no está cargada. Volvé a subir el archivo.")
        return a

    def marca_json(m):
        return {"clave": marcas.clave(m), "marca": m.MARCA, "titulo": getattr(m, "TITULO", m.MARCA),
                "puede_cargar": bool(m.leer)}

    @app.post("/api/alta/archivo")
    def alta_archivo():
        f = request.files.get("archivo")
        ruta = guardar_subida(f, (".pdf", ".xlsx", ".xlsm", ".csv"))
        m = marcas.detectar(ruta)
        aid = uuid.uuid4().hex[:10]
        est.altas[aid] = {"ruta": ruta, "nombre": f.filename, "disenos": None}
        return jsonify(alta_id=aid, nombre=f.filename, detectada=marca_json(m) if m else None,
                       opciones=marcas.lista_para_elegir(), contacto=marcas.CONTACTO,
                       reglas={x["clave"]: config.preferencia(f"regla_alta_{x['clave']}")
                               for x in marcas.lista_para_elegir()},
                       recorte=portadas.disponible())

    @app.post("/api/alta/leer")
    def alta_leer():
        d = cuerpo()
        aid = d.get("alta_id")
        a = alta_de(d)
        m = marcas.por_nombre(d.get("clave") or "")
        if not m.leer:
            raise ValueError(f"Mostrador todavía no sabe cargar productos de {m.MARCA}.")
        productos = est.cargar(forzar=True)
        existentes = {compacto(v.get("sku") or "") for p in productos for v in p.get("variants") or []} - {""}
        carpeta = config.carpeta("altas") / "fotos" / aid

        def trabajo(t):
            def avance(texto, hecho=None, total=None):
                t.avance(t.hecho if hecho is None else hecho, total, texto)
            disenos, avisos = m.leer(a["ruta"], existentes, avance, carpeta)
            a.update(disenos=disenos, avisos=avisos, clave=marcas.clave(m), marca=m.MARCA)
            t.anotar(f"{len(disenos)} publicaciones nuevas, {sum(len(x['variantes']) for x in disenos)} variantes")
            return {"publicaciones": len(disenos), "avisos": avisos}
        return tarea_json(tareas.lanzar(f"Leer la lista de {getattr(m, 'TITULO', m.MARCA)}", trabajo))

    @app.post("/api/alta/vista")
    def alta_vista():
        d = cuerpo()
        a = alta_de(d)
        if a.get("disenos") is None:
            raise ValueError("Primero hay que leer la lista.")
        if d.get("regla") is not None:
            config.guardar_preferencia(f"regla_alta_{a['clave']}", d["regla"])
        plan = alta.armar(a["disenos"], est.cargar(), est.categorias, regla_de(d.get("regla")),
                          d.get("asignacion") or None, config.preferencia(f"alta_descartados_{a['clave']}", []))
        a["plan"] = {p["id"]: p for p in plan["publicaciones"]}
        a["regla"] = regla_de(d.get("regla"))
        aid = d.get("alta_id")
        for p in plan["publicaciones"]:
            p["miniaturas"] = [f if f.startswith("http") else f"/altafoto/{aid}/{Path(f).name}" for f in p["fotos"][:4]]
        cats = sorted(({"id": cid, "nombre": camino} for cid, camino in est.caminos().items()),
                      key=lambda c: c["nombre"].lower())
        return jsonify(publicaciones=plan["publicaciones"], avisos=a["avisos"] + plan["avisos"], categorias=cats,
                       marca=a["marca"])

    @app.post("/api/alta/cargar")
    def alta_cargar():
        tn = est.requiere_tn()
        d = cuerpo()
        a = alta_de(d)
        padres = {c["id"]: c.get("parent") for c in est.categorias}
        elegidas = []
        for pid, cambios in (d.get("elegidas") or {}).items():
            p = (a.get("plan") or {}).get(pid)
            if not p:
                continue
            p = dict(p)
            if (cambios or {}).get("nombre", "").strip():
                p["nombre"] = cambios["nombre"].strip()
            if cambios and "categoria" in cambios:
                cats, cid = [], int(cambios["categoria"] or 0)
                while cid and cid not in cats:
                    cats.append(cid)
                    cid = padres.get(cid)
                p["categorias"] = sorted(cats)
            elegidas.append(p)
        if not elegidas:
            raise ValueError("No elegiste ninguna publicación.")
        # lo que no eligio queda anotado: la proxima vez de esta marca aparece sin elegir
        clave_d = f"alta_descartados_{a['clave']}"
        no_elegidas = {v["codigo"] for pid, p in a["plan"].items() if pid not in (d.get("elegidas") or {})
                       for v in p["variantes"]}
        config.guardar_preferencia(clave_d, sorted(set(config.preferencia(clave_d, [])) | no_elegidas))

        def trabajo(t):
            r = alta.crear(tn, elegidas, t, a["marca"], ocultos=bool(d.get("ocultos")))
            if dolar.es_en_dolares(a.get("regla")):
                dolar.anotar([x for c in r["creados"] for x in c.get("detalle") or []], a["regla"])
            est.cargar(forzar=True)
            return r
        return tarea_json(tareas.lanzar(f"Cargar {len(elegidas)} productos de {a['marca']}", trabajo))

    @app.post("/api/alta/enviar")
    def alta_enviar():
        """Deja una copia del archivo en Documentos/Mostrador/Para enviar, para mandarlo."""
        a = alta_de(cuerpo())
        destino = config.carpeta_exportaciones() / "Para enviar"
        destino.mkdir(exist_ok=True)
        copia = destino / Path(a["nombre"]).name
        copia.write_bytes(Path(a["ruta"]).read_bytes())
        return jsonify(ruta=str(copia))

    # ------------------------------------------------------------ dolar
    @app.get("/api/dolar")
    def dolar_estado():
        return jsonify(**dolar.estado(est.cargar()))

    @app.post("/api/dolar/vista")
    def dolar_vista():
        d = cuerpo()
        try:
            cot = numero(d.get("cotizacion"))
        except ValueError:
            cot = None
        if not cot or cot <= 1:
            raise ValueError("Poné el valor del dólar (por ejemplo 1450).")
        v = dolar.vista(est.cargar(forzar=True), cot)
        vid = uuid.uuid4().hex[:10]
        est.vistas[vid] = v
        return jsonify(vista_id=vid, **v)

    @app.post("/api/dolar/aplicar")
    def dolar_aplicar():
        tn = est.requiere_tn()
        d = cuerpo()
        v = est.vistas.get(d.get("vista_id"))
        if not v or "cotizacion" not in v:
            raise ValueError("La vista previa venció. Volvé a calcularla.")
        claves = set(d.get("claves") or [])
        elegidos = [c for c in v["cambios"] if c["clave"] in claves and c["estado"] != "igual"]

        def trabajo(t):
            r = precios.aplicar(tn, elegidos, t) if elegidos else {"hechos": 0, "errores": [], "respaldo": None}
            dolar.guardar_cotizacion(v["cotizacion"])
            t.anotar(f"Dólar guardado: ${v['cotizacion']:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
            est.cargar(forzar=True)
            return r
        return tarea_json(tareas.lanzar(f"Dólar a ${v['cotizacion']:g}: {len(elegidos)} precios", trabajo))

    # ------------------------------------------------------------ excel
    @app.post("/api/excel/exportar")
    def exportar_excel():
        productos = est.cargar(forzar=True)
        marca = cuerpo().get("marca") or None
        nombre_t = slug((est.tienda or {}).get("nombre") or "tienda", 30)
        ruta = config.carpeta_exportaciones() / f"{nombre_t}_{datetime.now():%Y-%m-%d_%H%M}" \
                                                f"{'_' + slug(marca, 20) if marca else ''}.xlsx"
        r = excel.exportar(productos, ruta, est.caminos(), marca)
        return jsonify(**r, carpeta=str(ruta.parent))

    @app.post("/api/excel/importar")
    def importar_excel():
        ruta = guardar_subida(request.files.get("archivo"), (".xlsx", ".xlsm"))
        productos = est.cargar(forzar=True)
        comp = excel.comparar(ruta, productos)
        iid = uuid.uuid4().hex[:10]
        est.planillas[iid] = comp
        return jsonify(importacion_id=iid, **comp)

    @app.post("/api/excel/aplicar")
    def aplicar_excel():
        tn = est.requiere_tn()
        d = cuerpo()
        comp = est.planillas.get(d.get("importacion_id"))
        if not comp:
            raise ValueError("La importación venció. Volvé a subir la planilla.")
        indices = set(int(i) for i in d.get("indices") or [])
        elegidos = [c for i, c in enumerate(comp["cambios"]) if i in indices]
        if not elegidos:
            raise ValueError("No hay ningún cambio elegido.")

        def trabajo(t):
            r = excel.aplicar(tn, elegidos, t)
            est.cargar(forzar=True)
            return r
        return tarea_json(tareas.lanzar(f"Importar planilla ({len(elegidos)} cambios)", trabajo))

    # ------------------------------------------------------------ respaldos
    @app.get("/api/respaldos")
    def listar_respaldos():
        return jsonify(respaldos=respaldos.listar(), carpeta=str(config.carpeta("respaldos")))

    @app.post("/api/respaldos")
    def crear_respaldo():
        tn = est.requiere_tn()

        def trabajo(t):
            t.avance(0, 0, "Leyendo todos los productos…")
            productos = tn.productos(al_avanzar=lambda n: t.avance(n, 0, f"{n} productos leídos…"))
            cats = tn.categorias()
            r = respaldos.crear(productos, "respaldo completo", cats, completo=True)
            t.anotar(f"✓ {r['productos']} productos y {r['variantes']} variantes guardados.")
            return r
        return tarea_json(tareas.lanzar("Copia de seguridad", trabajo))

    @app.post("/api/respaldos/borrar")
    def borrar_respaldo():
        respaldos.borrar(cuerpo().get("nombre", ""))
        return jsonify(ok=True)

    # ------------------------------------------------------------ tareas
    @app.get("/api/tareas/<tid>")
    def ver_tarea(tid):
        t = tareas.buscar(tid)
        if not t:
            return jsonify(error="Esa tarea ya no existe."), 404
        return jsonify(t.como_dict(int(request.args.get("desde") or 0)))

    @app.post("/api/tareas/<tid>/cancelar")
    def cancelar_tarea(tid):
        tareas.cancelar(tid)
        return jsonify(ok=True)

    # ------------------------------------------------------------ actualizaciones
    def estado_actualizacion():
        if not actualizador:
            return {"estado": "desactivado", "version_actual": VERSION, "mensaje": ""}
        return actualizador.estado.como_dict()

    @app.get("/api/actualizacion")
    def ver_actualizacion():
        return jsonify(estado_actualizacion())

    @app.post("/api/actualizacion/buscar")
    def buscar_actualizacion():
        if not actualizador or actualizador.estado.estado == "desactivado":
            raise ValueError("Esta copia no se actualiza sola (es la versión de desarrollo).")
        actualizador.buscar_ahora()
        return jsonify(estado_actualizacion())

    @app.post("/api/actualizacion/automatica")
    def actualizar_solo():
        activo = bool(cuerpo().get("activo"))
        config.guardar_preferencia("actualizar_solo", activo)
        if actualizador:
            actualizador.estado.automatica = activo
        return jsonify(estado_actualizacion())

    @app.post("/api/cerrar")
    def cerrar():
        if tareas.hay_en_curso():
            raise ValueError("Hay un trabajo en curso. Esperá a que termine (o cancelalo) antes de cerrar.")
        if al_cerrar:
            threading.Timer(0.5, al_cerrar).start()     # que la respuesta llegue antes de cortar
        return jsonify(ok=True)

    # ------------------------------------------------------------ abrir cosas
    @app.post("/api/abrir")
    def abrir():
        d = cuerpo()
        destino = d.get("ruta") or ""
        if destino.startswith("https://"):
            webbrowser.open(destino)
            return jsonify(ok=True)
        ruta = Path(destino).resolve()
        permitidas = [config.carpeta_exportaciones().resolve(), config.carpeta_datos().resolve()]
        if not any(ruta == b or b in ruta.parents for b in permitidas) or not ruta.exists():
            raise ValueError("No se puede abrir esa ubicación.")
        if d.get("carpeta") and ruta.is_file():
            ruta = ruta.parent
        if hasattr(os, "startfile"):
            os.startfile(ruta)       # noqa: S606  (ruta validada arriba)
        else:
            webbrowser.open(ruta.as_uri())
        return jsonify(ok=True)

    return app


def crear_servidor(puerto, actualizador=None, al_cerrar=None):
    """El servidor listo para serve_forever(). Levanta OSError si el puerto esta ocupado."""
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    app = crear_app(actualizador, al_cerrar)
    srv = make_server("127.0.0.1", puerto, app, threaded=True)
    app.config["HOST_PERMITIDO"] = f"127.0.0.1:{srv.server_port}"
    return srv
