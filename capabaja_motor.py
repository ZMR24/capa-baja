# -*- coding: utf-8 -*-
"""
Capa Baja — motor local de rastreo de precios de impresoras 3D multicolor.
Solo librería estándar de Python 3.9+.

Fuentes:
  1. Mercado Libre Chile (API oficial): busca cada modelo, solo vendedores en Chile y producto nuevo,
     y confirma cada publicación contra su ficha (/items) antes de alertar.
  2. Links de tiendas que pegues en el panel: lee precio y stock desde los datos estructurados
     de la página (JSON-LD), Shopify o metadatos de precio.

Panel: http://localhost:8766   ·   Alertas al celular vía ntfy.sh
"""
import datetime, hashlib, html, json, os, re, threading, time, unicodedata, urllib.error, urllib.parse, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DIR = os.path.dirname(os.path.abspath(__file__))
F_DATOS = os.path.join(DIR, "datos_capabaja.json")
F_HTML = os.path.join(DIR, "panel.html")
PUERTO = 8766
ML_API = "https://api.mercadolibre.com"
ML_AUTH = "https://auth.mercadolibre.cl/authorization"
PAUSA = 1.5                      # segundos entre consultas
ESPERAS_REINTENTO = (5, 15, 40)
UA_NAVEGADOR = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0 Safari/537.36")

EXCLUIR_COMUN = ["repuesto", "repuestos", "hotend", "boquilla", "boquillas", "nozzle", "placa", "cama", "pei",
                 "filamento", "extrusor", "correa", "ptfe", "cuchilla", "funda", "cubierta", "compatible",
                 "reacondicionado", "reacondicionada", "refurbished", "usado", "usada", "seminuevo", "caja abierta"]

MODELOS_DEF = [
    {"id": "a1c", "nombre": "Bambu Lab A1 Combo", "busqueda": "bambu lab a1 combo",
     "incluye": ["a1", "combo"], "excluye": ["mini"], "precio_min": 300000, "objetivo": None},
    {"id": "a1m", "nombre": "Bambu Lab A1 mini Combo", "busqueda": "bambu lab a1 mini combo",
     "incluye": ["a1", "mini", "combo"], "excluye": [], "precio_min": 200000, "objetivo": None},
    {"id": "p2s", "nombre": "Bambu Lab P2S Combo", "busqueda": "bambu lab p2s combo",
     "incluye": ["p2s", "combo"], "excluye": [], "precio_min": 600000, "objetivo": None},
    {"id": "k2c", "nombre": "Creality K2 Combo", "busqueda": "creality k2 combo",
     "incluye": ["k2", "combo"], "excluye": ["plus", "pro", "se"], "precio_min": 450000, "objetivo": None},
    {"id": "hic", "nombre": "Creality Hi Combo", "busqueda": "creality hi combo",
     "incluye": ["hi", "combo"], "excluye": [], "precio_min": 250000, "objetivo": None},
    {"id": "ecc", "nombre": "Elegoo Centauri Carbon 2 Combo", "busqueda": "elegoo centauri carbon 2 combo",
     "incluye": ["centauri", "combo"], "excluye": [], "precio_min": 300000, "objetivo": None},
    {"id": "a2l", "nombre": "Bambu Lab A2L Combo", "busqueda": "bambu lab a2l combo",
     "incluye": ["a2l", "combo"], "excluye": [], "precio_min": 400000, "objetivo": None},
]

# Links de tiendas chilenas precargados (revisados el 05-12-2026). Se agregan una sola vez;
# si quitas uno desde el panel, no vuelve a aparecer.
LINKS_DEF = [
    ("a1c", "https://www.todotoner.cl/impresoras/impresoras-3d/impresoras/multicolor-a1-combo-con-ams-4-colores"),
    ("a1c", "https://imperio3d.com/producto/impresora-3d-bambu-lab-a1-combo-ams-lite/"),
    ("a1c", "https://horus3d.cl/producto/bambulab-a1-combo/"),
    ("a1c", "https://makerschile.cl/producto/impresora-3d-bambu-lab-a1-combo-ams-lite/"),
    ("a1c", "https://makerschile.cl/producto/pre-order-bambu-lab-a1-combo-ams-lite/"),
    ("a1m", "https://www.todotoner.cl/impresoras/impresoras-3d/impresoras/a1-mini-combo-multifilamento"),
    ("a1m", "https://imperio3d.com/producto/impresora-3d-bambu-lab-a1-mini-combo-ams-lite/"),
    ("a1m", "https://horus3d.cl/producto/bl-a1mc/"),
    ("a1m", "https://makerschile.cl/producto/bambu-lab-a1-mini-combo-ams-lite/"),
    ("a1m", "https://makerschile.cl/producto/pre-order-bambu-lab-a1-mini-combo-ams-lite/"),
    ("p2s", "https://www.todotoner.cl/impresoras/impresoras-3d/impresoras/p2s-combo-multicolor-bambu-lab"),
    ("p2s", "https://imperio3d.com/producto/impresora-3d-bambu-lab-p2s-combo-con-ams-2-pro/"),
    ("p2s", "https://horus3d.cl/producto/bl-p2s-c/"),
    ("p2s", "https://makerschile.cl/producto/pre-order-bambu-lab-p2s-combo/"),
    ("p2s", "https://www.falabella.com/falabella-cl/product/151939763/p2s-combo-multicolor-bambu-lab-impresora-3d/151939764"),
    ("k2c", "https://www.todotoner.cl/impresoras/impresoras-3d/impresoras/k2-combo-multicolor-creality"),
    ("hic", "https://www.todotoner.cl/impresoras/impresoras-3d/impresoras/creality-hi-combo-multicolor"),
    ("ecc", "https://www.todotoner.cl/impresoras/impresoras-3d/impresoras/centauri-carbon-2-combo-multicolor-elegoo"),
    ("a2l", "https://www.todotoner.cl/impresoras-3d/impresoras/a2l-combo-multicolor-bambu-lab"),
    ("a2l", "https://imperio3d.com/producto/impresora-3d-bambu-lab-a2l-combo/"),
    ("a2l", "https://horus3d.cl/producto/impresora-bambulab-a2l/"),
    ("a2l", "https://makerschile.cl/producto/pre-order-bambu-lab-a2l/"),
]


def sembrar():
    """Agrega los modelos y links precargados que falten (una sola vez por cada uno)."""
    with lock:
        cfg = datos["config"]
        ids = {m["id"] for m in cfg["modelos"]}
        sembrados = set(datos.setdefault("sembrados", []))
        for m in MODELOS_DEF:
            if m["id"] not in ids and "modelo:" + m["id"] not in sembrados:
                cfg["modelos"].append(json.loads(json.dumps(m)))
            sembrados.add("modelo:" + m["id"])
        actuales = {L["url"] for L in datos.setdefault("links", [])}
        n = 0
        for mid, url in LINKS_DEF:
            if url not in actuales and url not in sembrados:
                datos["links"].append({"id": "url:" + hashlib.sha1(url.encode()).hexdigest()[:12], "url": url,
                                       "modelo": mid, "agregado": ahora()})
                n += 1
            sembrados.add(url)
        datos["sembrados"] = sorted(sembrados)
    if n:
        log(f"Se precargaron {n} links de tiendas chilenas.")
        guardar()

CONFIG_DEF = {
    "modelos": MODELOS_DEF,
    "umbral": 8,                 # % de baja de una publicación (vs su primer precio) para alertar
    "umbral_fav": 3,             # % para publicaciones favoritas
    "alerta_minimo": True,       # alertar cuando un modelo marca un nuevo precio mínimo
    "alerta_nueva": True,        # alertar cuando aparece una publicación más barata que la mejor actual
    "intervalo_min": 30,
    "ntfy_tema": "",
    "ml_activo": True,
    "ml_paginas": 2,             # páginas de 50 resultados por modelo
    "vendedores_ocultos": [],    # nicknames de Mercado Libre que no quieres ver
    "evento": {"nombre": "", "inicio": "", "fin": ""},
    "fin": "",
}

lock = threading.RLock()
despertar = threading.Event()
datos = {"config": json.loads(json.dumps(CONFIG_DEF)), "productos": {}, "links": [], "favoritos": [],
         "ocultos": [], "alertas": [], "modelos_estado": {}, "ultima": None, "proxima": None, "revisando": False,
         "fase": "", "error": None, "sec_alerta": 0, "inicio": None, "ml": {}, "ml_estado": "sin_probar",
         "base_lista": False}


# ------------------------------------------------------------------ utilidades
def log(m):
    print(f"[{datetime.datetime.now():%d-%m %H:%M:%S}] {m}", flush=True)


def ahora():
    return datetime.datetime.now().isoformat(timespec="minutes")


def horas_desde(iso):
    try:
        return (datetime.datetime.now() - datetime.datetime.fromisoformat(iso)).total_seconds() / 3600
    except Exception:
        return 999


def sin_tildes(t):
    return "".join(ch for ch in unicodedata.normalize("NFD", str(t or "").lower()) if unicodedata.category(ch) != "Mn")


def tokens(t):
    return re.findall(r"[a-z0-9]+", sin_tildes(t))


def clp(n):
    return "$" + f"{n:,.0f}".replace(",", ".") if n is not None else "—"


def entero(v):
    try:
        if isinstance(v, str):
            v = v.strip().replace("$", "").replace(" ", "")
            if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", v):        # 689.990 / 689.990,00
                v = v.replace(".", "").replace(",", ".")
            elif re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", v):      # 689,990.00
                v = v.replace(",", "")
            else:
                v = v.replace(",", ".")
        return int(round(float(v)))
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ persistencia
def cargar():
    if not os.path.exists(F_DATOS):
        return
    try:
        with open(F_DATOS, encoding="utf-8") as fh:
            d = json.load(fh)
        cfg = json.loads(json.dumps(CONFIG_DEF))
        cfg.update({k: v for k, v in d.get("config", {}).items() if k in CONFIG_DEF})
        # migración: modelos por defecto de la primera versión (K2 sin variantes, Centauri sin combo)
        nuevos = {m["id"]: m for m in MODELOS_DEF}
        for i, m in enumerate(cfg.get("modelos", [])):
            if (m.get("id") == "ecc" and m.get("busqueda") == "elegoo centauri carbon") or \
               (m.get("id") == "k2c" and not m.get("excluye") and m.get("precio_min") == 600000):
                cfg["modelos"][i] = dict(nuevos[m["id"]], objetivo=m.get("objetivo"))
        d["config"] = cfg
        d["revisando"], d["fase"] = False, ""
        datos.update(d)
        log("Datos cargados.")
    except Exception as e:
        log(f"No se pudo leer {F_DATOS}: {e}")


def guardar():
    with lock:
        tmp = F_DATOS + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in datos.items() if k not in ("revisando", "fase")}, f, ensure_ascii=False)
        os.replace(tmp, F_DATOS)


# ------------------------------------------------------------------ HTTP con reintentos
def pedir(url, headers=None, data=None, reintentos=True, timeout=40):
    ultimo = None
    esperas = ESPERAS_REINTENTO if reintentos else ()
    for i in range(len(esperas) + 1):
        try:
            req = urllib.request.Request(url, data=data, headers=headers or {})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                raise
            ultimo = e
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as e:
            ultimo = e
        if i < len(esperas):
            log(f"  Sin respuesta ({ultimo.__class__.__name__}); reintento en {esperas[i]} s…")
            time.sleep(esperas[i])
    raise ultimo


# ------------------------------------------------------------------ Mercado Libre: token
def ml_token():
    """Devuelve un access token válido si hay credenciales; None si se usará la API sin token."""
    with lock:
        ml = datos.setdefault("ml", {})
        if ml.get("access_token") and horas_desde(ml.get("expira", "2000-01-01T00:00")) < -0.1:
            return ml["access_token"]
        cid, sec, ref = ml.get("client_id"), ml.get("client_secret"), ml.get("refresh_token")
    if not (cid and sec):
        return None
    form = {"client_id": cid, "client_secret": sec}
    form.update({"grant_type": "refresh_token", "refresh_token": ref} if ref else {"grant_type": "client_credentials"})
    try:
        _, body = pedir(f"{ML_API}/oauth/token", {"Content-Type": "application/x-www-form-urlencoded",
                                                   "Accept": "application/json"},
                        urllib.parse.urlencode(form).encode(), reintentos=False)
        t = json.loads(body)
        guardar_token(t)
        return t.get("access_token")
    except Exception as e:
        log(f"Mercado Libre: no se pudo renovar el acceso ({e}).")
        return None


def guardar_token(t):
    with lock:
        ml = datos.setdefault("ml", {})
        ml["access_token"] = t.get("access_token")
        if t.get("refresh_token"):
            ml["refresh_token"] = t["refresh_token"]
        ml["expira"] = (datetime.datetime.now() + datetime.timedelta(seconds=int(t.get("expires_in", 21600)))
                        ).isoformat(timespec="minutes")
    guardar()


def ml_canjear_codigo(code):
    with lock:
        ml = datos.get("ml", {})
        cid, sec, red = ml.get("client_id"), ml.get("client_secret"), ml.get("redirect_uri")
    code = code.strip()
    m = re.search(r"code=([^&\s]+)", code)
    if m:
        code = urllib.parse.unquote(m.group(1))
    form = {"grant_type": "authorization_code", "client_id": cid, "client_secret": sec, "code": code,
            "redirect_uri": red}
    _, body = pedir(f"{ML_API}/oauth/token", {"Content-Type": "application/x-www-form-urlencoded",
                                               "Accept": "application/json"},
                    urllib.parse.urlencode(form).encode(), reintentos=False)
    guardar_token(json.loads(body))


def ml_get(path):
    h = {"Accept": "application/json", "User-Agent": "CapaBaja/1.0 (uso personal)"}
    tok = ml_token()
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    try:
        _, body = pedir(ML_API + path, h)
        return json.loads(body)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            with lock:
                datos["ml_estado"] = "requiere_acceso"
            raise RuntimeError("Mercado Libre pide autorización: conéctalo desde Ajustes del panel") from e
        raise


# ------------------------------------------------------------------ Mercado Libre: búsqueda y verificación
def coincide(titulo, modelo):
    tk = set(tokens(titulo))
    norm = " ".join(tokens(titulo))
    def esta(p):
        p = " ".join(tokens(p))
        return (p in tk) if " " not in p else (f" {p} " in f" {norm} ")
    if not all(esta(w) for w in modelo.get("incluye", [])):
        return False
    if any(esta(w) for w in modelo.get("excluye", []) + EXCLUIR_COMUN):
        return False
    return True


def ml_buscar(modelo, cfg):
    """Publicaciones nuevas de Mercado Libre Chile que coinciden con el modelo (sin verificar todavía)."""
    out = {}
    q = modelo.get("busqueda") or modelo["nombre"]
    for pag in range(int(cfg.get("ml_paginas", 2))):
        params = urllib.parse.urlencode({"q": q, "condition": "new", "limit": 50, "offset": pag * 50})
        d = ml_get(f"/sites/MLC/search?{params}")
        res = d.get("results", [])
        for it in res:
            titulo = it.get("title", "")
            precio = entero(it.get("price"))
            if it.get("currency_id") not in (None, "CLP") or not precio:
                continue
            if precio < int(modelo.get("precio_min") or 0) or not coincide(titulo, modelo):
                continue
            tags = set(it.get("tags") or [])
            if tags & {"cbt_item", "cbt_fulfillment"} or "internacional" in sin_tildes(titulo):
                continue
            out["ml:" + it["id"]] = {"fuente": "Mercado Libre", "ml_id": it["id"], "modelo": modelo["id"],
                                     "titulo": titulo, "precio": precio,
                                     "vendedor": (it.get("seller") or {}).get("nickname") or it.get("official_store_name") or "",
                                     "url": it.get("permalink"), "img": (it.get("thumbnail") or "").replace("http://", "https://")}
        total = (d.get("paging") or {}).get("total", 0)
        if (pag + 1) * 50 >= total or not res:
            break
        time.sleep(PAUSA)
    return out


def ml_verificar(ids):
    """Ficha de cada publicación (lotes de 20): precio vigente, stock, condición, país del vendedor."""
    res = {}
    for i in range(0, len(ids), 20):
        lote = ids[i:i + 20]
        d = ml_get("/items?ids=" + ",".join(lote) +
                   "&attributes=id,title,price,original_price,currency_id,available_quantity,condition,status,"
                   "permalink,thumbnail,seller_address,seller_id,international_delivery_mode,tags,sub_status")
        for r in d if isinstance(d, list) else []:
            b = r.get("body") or {}
            if r.get("code") != 200 or not b.get("id"):
                continue
            pais = (((b.get("seller_address") or {}).get("country") or {}).get("id")) or ""
            intl = str(b.get("international_delivery_mode") or "none").lower() not in ("none", "")
            tags = set(b.get("tags") or [])
            motivo = None
            if b.get("status") != "active":
                motivo = "Publicación pausada o terminada"
            elif (b.get("available_quantity") or 0) <= 0:
                motivo = "Sin stock"
            elif b.get("condition") not in (None, "new"):
                motivo = "No es nuevo"
            elif pais and pais != "CL":
                motivo = f"Vendedor fuera de Chile ({pais})"
            elif intl or tags & {"cbt_item", "cbt_fulfillment"}:
                motivo = "Envío internacional"
            elif b.get("currency_id") not in (None, "CLP"):
                motivo = "Otra moneda"
            res[b["id"]] = {"precio": entero(b.get("price")), "normal": entero(b.get("original_price")),
                            "valida": motivo is None, "motivo": motivo, "titulo": b.get("title"),
                            "url": b.get("permalink"), "img": (b.get("thumbnail") or "").replace("http://", "https://")}
        time.sleep(PAUSA)
    return res


# ------------------------------------------------------------------ Links de tiendas
RX_LDJSON = re.compile(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.S | re.I)
RX_META = re.compile(r'<meta[^>]+(?:property|name|itemprop)=["\']([^"\']+)["\'][^>]*content=["\']([^"\']*)["\']', re.I)
RX_META2 = re.compile(r'<meta[^>]+content=["\']([^"\']*)["\'][^>]*(?:property|name|itemprop)=["\']([^"\']+)["\']', re.I)
RX_ML_ID = re.compile(r"(MLC)-?(\d{6,})", re.I)


def _recorrer(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _recorrer(v)
    elif isinstance(o, list):
        for v in o:
            yield from _recorrer(v)


def leer_link(url):
    """Precio, stock y título de una página de producto. Devuelve dict con 'ok' y 'motivo' si falla."""
    m = RX_ML_ID.search(url)
    if "mercadolibre" in url and m:
        iid = (m.group(1) + m.group(2)).upper()
        try:
            v = ml_verificar([iid]).get(iid)
            if v:
                return {"ok": True, "precio": v["precio"], "disponible": v["valida"], "titulo": v["titulo"],
                        "img": v["img"], "tienda": "Mercado Libre", "via": "API Mercado Libre", "motivo": v["motivo"]}
        except Exception as e:
            log(f"  API de Mercado Libre no disponible para {iid} ({e}); se lee la página directamente.")
        # sin API: se lee la página pública de la publicación, como cualquier tienda
    host = urllib.parse.urlparse(url).netloc.replace("www.", "")
    if "mercadolibre" in host:
        host = "Mercado Libre"
    h = {"User-Agent": UA_NAVEGADOR, "Accept": "text/html,application/xhtml+xml", "Accept-Language": "es-CL,es;q=0.9"}
    try:
        _, body = pedir(url, h, timeout=30)
    except urllib.error.HTTPError as e:
        return {"ok": False, "motivo": f"La tienda respondió {e.code}" + (" (bloquea consultas automáticas)" if e.code in (403, 429) else "")}
    except Exception as e:
        return {"ok": False, "motivo": f"No se pudo abrir la página ({e.__class__.__name__})"}
    page = body.decode("utf-8", "replace")
    titulo, precio, disp, img, via = None, None, None, None, None
    # 1) JSON-LD (schema.org Product / Offer)
    for bloque in RX_LDJSON.findall(page):
        try:
            j = json.loads(html.unescape(bloque.strip()))
        except Exception:
            continue
        for o in _recorrer(j):
            t = o.get("@type")
            t = t if isinstance(t, list) else [t]
            if "Product" in t and not titulo:
                titulo = o.get("name")
                im = o.get("image")
                img = im[0] if isinstance(im, list) and im else (im.get("url") if isinstance(im, dict) else im)
            if ("Offer" in t or "AggregateOffer" in t) and precio is None:
                p = entero(o.get("price") or o.get("lowPrice"))
                alto = entero(o.get("highPrice"))
                if "AggregateOffer" in t and alto and p and p < alto * 0.5:
                    p = alto        # rango tipo "reserva $45.999 – total $459.990": se usa el precio completo
                cur = o.get("priceCurrency") or "CLP"
                if p and cur.upper() == "CLP":
                    precio, via = p, "datos estructurados"
                    av = str(o.get("availability") or "")
                    disp = (None if not av else "instock" in av.lower() or "limitedavailability" in av.lower()
                            or "preorder" in av.lower())
    # 2) Shopify (/products/<handle>.js)
    if precio is None and "/products/" in url:
        try:
            _, b = pedir(url.split("?")[0].rstrip("/") + ".js", {"User-Agent": UA_NAVEGADOR}, reintentos=False, timeout=20)
            j = json.loads(b)
            vs = j.get("variants") or []
            disponibles = [v for v in vs if v.get("available")]
            base = disponibles or vs
            if base:
                precio = min(entero(v.get("price")) for v in base) // 100   # Shopify entrega centavos
                disp, via = bool(disponibles), "Shopify"
                titulo = titulo or j.get("title")
                img = img or (j.get("featured_image") or "")
        except Exception:
            pass
    # 3) Metadatos de precio (WooCommerce, Open Graph, microdatos)
    if precio is None:
        metas = {k.lower(): v for k, v in RX_META.findall(page)}
        metas.update({k.lower(): v for v, k in RX_META2.findall(page)})
        for k in ("product:price:amount", "og:price:amount", "price"):
            if metas.get(k) and entero(metas[k]):
                precio, via = entero(metas[k]), "metadatos"
                break
        av = metas.get("product:availability") or metas.get("og:availability") or ""
        disp = None if not av else ("instock" in av.replace(" ", "").lower() or "in stock" in av.lower())
        titulo = titulo or metas.get("og:title")
        img = img or metas.get("og:image")
    if not titulo:
        mt = re.search(r"<title>(.*?)</title>", page, re.S | re.I)
        titulo = html.unescape(mt.group(1).strip()) if mt else host
    if precio is None:
        return {"ok": False, "motivo": "La página no publica su precio en un formato legible", "titulo": titulo}
    if isinstance(img, str) and img.startswith("//"):
        img = "https:" + img
    return {"ok": True, "precio": precio, "disponible": disp if disp is not None else True, "titulo": titulo,
            "img": img or "", "tienda": host, "via": via, "motivo": None if disp is not False else "Sin stock"}


# ------------------------------------------------------------------ alertas
def alertar(titulo, msg, url, pid):
    with lock:
        datos["sec_alerta"] += 1
        datos["alertas"].append({"id": datos["sec_alerta"], "ts": ahora(), "pid": pid,
                                 "titulo": titulo, "msg": msg, "url": url})
        datos["alertas"] = datos["alertas"][-200:]
        tema = re.sub(r"^(https?://)?(www\.)?ntfy\.sh/", "", str(datos["config"].get("ntfy_tema", "")).strip()).strip("/ ")
    log(f"*** {titulo}: {msg.splitlines()[0]}")
    try:
        import winsound
        threading.Thread(target=lambda: [winsound.Beep(1050, 200) for _ in range(3)], daemon=True).start()
    except Exception:
        pass
    if tema:
        def enviar():
            try:
                h = {"Title": titulo.encode("ascii", "ignore").decode(), "Tags": "printer,moneybag", "Priority": "high"}
                if url:
                    h["Click"] = url
                urllib.request.urlopen(urllib.request.Request(f"https://ntfy.sh/{urllib.parse.quote(tema)}",
                                                              data=msg.encode("utf-8"), headers=h), timeout=20)
            except Exception as e:
                log(f"ntfy falló: {e}")
        threading.Thread(target=enviar, daemon=True).start()


def modelo_por_id(cfg, mid):
    return next((m for m in cfg["modelos"] if m["id"] == mid), None)


def registrar(P, precio, t):
    P["ultimo"] = precio
    P["min"] = min(P.get("min") or precio, precio)
    h = P.setdefault("hist", [])
    if not h or h[-1][1] != precio or horas_desde(h[-1][0]) >= 6:
        P["hist"] = (h + [[t, precio]])[-500:]


def evaluar(pid, P, cfg, estado_modelo, mejor_previo, base_lista):
    """Decide si una publicación confirmada merece alerta. Se junta todo en un solo aviso."""
    if not P.get("confirmado") or not P.get("disponible") or pid in datos.get("ocultos", []):
        return
    if P.get("vendedor") and P["vendedor"] in cfg.get("vendedores_ocultos", []):
        return
    m = modelo_por_id(cfg, P["modelo"])
    if not m:
        return
    precio, motivos = P["ultimo"], []
    fav = pid in datos.get("favoritos", [])
    umbral = cfg["umbral_fav"] if fav else cfg["umbral"]
    baja = (P["ref"] - precio) / P["ref"] * 100 if P.get("ref") else 0
    if baja >= umbral:
        motivos.append(f"bajó {baja:.0f}% (antes {clp(P['ref'])})")
    if m.get("objetivo") and precio <= int(m["objetivo"]):
        motivos.append(f"bajo tu objetivo de {clp(m['objetivo'])}")
    if base_lista and cfg.get("alerta_minimo") and estado_modelo.get("min") and precio < estado_modelo["min"]:
        motivos.append(f"nuevo mínimo del modelo (antes {clp(estado_modelo['min'])})")
    if (base_lista and cfg.get("alerta_nueva") and P.get("nueva") and mejor_previo and precio < mejor_previo):
        motivos.append(f"publicación nueva más barata que la mejor actual ({clp(mejor_previo)})")
    if not motivos:
        if baja < umbral:
            P["alertado"] = None
        return
    if P.get("alertado") and precio >= P["alertado"] * 0.99:
        return
    P["alertado"] = precio
    alertar(f"{m['nombre']}: {clp(precio)}",
            f"{P['titulo']}\n{P.get('vendedor') or P.get('tienda') or ''} · " + "; ".join(motivos), P.get("url"), pid)


# ------------------------------------------------------------------ ciclo de revisión
def revisar():
    with lock:
        datos["revisando"], datos["fase"] = True, "Iniciando"
        datos["inicio"] = datos.get("inicio") or ahora()
        cfg = json.loads(json.dumps(datos["config"]))
        links = list(datos.get("links", []))
    t, errores, hallados = ahora(), [], {}

    # 1) Mercado Libre: descubrir
    if cfg.get("ml_activo"):
        for i, m in enumerate(cfg["modelos"], 1):
            with lock:
                datos["fase"] = f"Buscando en Mercado Libre: {m['nombre']} ({i}/{len(cfg['modelos'])})"
            try:
                r = ml_buscar(m, cfg)
                hallados.update(r)
                log(f"  {m['nombre']}: {len(r)} publicaciones candidatas en Mercado Libre")
                with lock:
                    datos["ml_estado"] = "ok"
            except Exception as e:
                errores.append(f"Mercado Libre ({m['nombre']}): {e}")
                log(f"  {m['nombre']}: {e}")
                if "autorización" in str(e):
                    break
            time.sleep(PAUSA)

    # 2) Mercado Libre: confirmar contra la ficha (incluye las ya conocidas)
    with lock:
        conocidos = [P["ml_id"] for P in datos["productos"].values() if P.get("ml_id")]
    ids = sorted(set(conocidos) | {h["ml_id"] for h in hallados.values()})
    fichas = {}
    if ids and cfg.get("ml_activo"):
        with lock:
            datos["fase"] = f"Confirmando {len(ids)} publicaciones en su ficha"
        try:
            fichas = ml_verificar(ids)
        except Exception as e:
            errores.append(f"Verificación Mercado Libre: {e}")

    # 3) Links de tiendas
    lecturas = {}
    for i, L in enumerate(links, 1):
        with lock:
            datos["fase"] = f"Leyendo links de tiendas ({i}/{len(links)})"
        try:
            lecturas[L["id"]] = leer_link(L["url"])
        except Exception as e:
            lecturas[L["id"]] = {"ok": False, "motivo": str(e)}
        time.sleep(PAUSA)

    # 4) Aplicar y evaluar
    with lock:
        prods, est = datos["productos"], datos.setdefault("modelos_estado", {})
        base_lista = datos.get("base_lista", False)
        mejor_previo = {}
        for P in prods.values():
            if P.get("confirmado") and P.get("disponible") and P.get("ultimo"):
                mejor_previo[P["modelo"]] = min(mejor_previo.get(P["modelo"], 10 ** 12), P["ultimo"])
        # Mercado Libre
        for pid, h in hallados.items():
            if pid not in prods:
                prods[pid] = {**{k: v for k, v in h.items() if k != "precio"}, "ref": None, "min": None, "ultimo": None,
                              "hist": [], "alertado": None, "disponible": False, "confirmado": False,
                              "nueva": base_lista, "visto": t}
            else:
                prods[pid].update({k: v for k, v in h.items() if k not in ("precio", "modelo")})
        for pid, P in prods.items():
            if not P.get("ml_id") or not cfg.get("ml_activo") or not fichas and errores:
                continue
            f = fichas.get(P["ml_id"])
            if not f:
                P["disponible"], P["motivo"] = False, "Ya no aparece en Mercado Libre"
                continue
            P.update(titulo=f["titulo"] or P.get("titulo"), url=f["url"] or P.get("url"), img=f["img"] or P.get("img"),
                     normal=f["normal"], disponible=f["valida"], motivo=f["motivo"], confirmado=True, verificado=t)
            if f["valida"] and f["precio"]:
                if P.get("ref") is None:
                    P["ref"] = f["precio"]
                registrar(P, f["precio"], t)
        # Links
        for L in links:
            r, pid = lecturas.get(L["id"]) or {}, L["id"]
            P = prods.setdefault(pid, {"fuente": "Tienda", "modelo": L["modelo"], "url": L["url"], "titulo": L["url"],
                                       "ref": None, "min": None, "ultimo": None, "hist": [], "alertado": None,
                                       "disponible": False, "confirmado": False, "nueva": False, "visto": t})
            P["modelo"] = L["modelo"]
            if not r.get("ok"):
                P.update(confirmado=False, motivo=r.get("motivo"), error_lectura=True)
                if r.get("titulo") and P.get("titulo") == L["url"]:
                    P["titulo"] = r["titulo"]
                continue
            P.update(titulo=r["titulo"] or P["titulo"], img=r.get("img") or P.get("img"), tienda=r.get("tienda"),
                     vendedor=r.get("tienda"), via=r.get("via"), disponible=bool(r.get("disponible")),
                     motivo=r.get("motivo"), confirmado=True, verificado=t, error_lectura=False)
            m_cfg = modelo_por_id(cfg, L["modelo"]) or {}
            if r["precio"] and r["precio"] < int(m_cfg.get("precio_min") or 0):
                P.update(disponible=False, motivo=f"Precio leído {clp(r['precio'])} es menor al mínimo del modelo (¿abono o reserva?)")
                continue
            if r["precio"] and P["disponible"]:
                if P.get("ref") is None:
                    P["ref"] = r["precio"]
                registrar(P, r["precio"], t)
        # Evaluación y resumen por modelo
        for pid, P in prods.items():
            evaluar(pid, P, cfg, est.get(P.get("modelo"), {}), mejor_previo.get(P.get("modelo")), base_lista)
            P["nueva"] = False
        for m in cfg["modelos"]:
            vig = [(P["ultimo"], pid) for pid, P in prods.items()
                   if P.get("modelo") == m["id"] and P.get("confirmado") and P.get("disponible") and P.get("ultimo")
                   and pid not in datos.get("ocultos", []) and P.get("vendedor") not in cfg.get("vendedores_ocultos", [])]
            e = est.setdefault(m["id"], {"min": None, "min_ts": None, "hist": []})
            if vig:
                mejor, pid_mejor = min(vig)
                e.update(mejor=mejor, mejor_pid=pid_mejor, n=len(vig))
                if e["min"] is None or mejor < e["min"]:
                    e.update(min=mejor, min_ts=t, min_pid=pid_mejor)
                if not e["hist"] or e["hist"][-1][1] != mejor or horas_desde(e["hist"][-1][0]) >= 6:
                    e["hist"] = (e["hist"] + [[t, mejor]])[-500:]
            else:
                e.update(mejor=None, mejor_pid=None, n=0)
        datos["base_lista"] = True
        datos["ultima"], datos["error"] = t, ("; ".join(errores) or None)
        datos["revisando"], datos["fase"] = False, ""
    guardar()


def bucle():
    while True:
        with lock:
            cfg = datos["config"]
            fin = datetime.datetime.fromisoformat(cfg.get("fin") or "2099-01-01T00:00")
            intervalo = max(10, int(cfg.get("intervalo_min", 30)))
        if datetime.datetime.now() < fin:
            with lock:
                datos["detenido"] = False
            try:
                revisar()
            except Exception as e:
                log(f"Error inesperado: {e}")
                with lock:
                    datos["revisando"], datos["error"] = False, str(e)
            with lock:
                datos["proxima"] = (datetime.datetime.now() + datetime.timedelta(minutes=intervalo)).isoformat(timespec="minutes")
        else:
            with lock:
                ya, datos["detenido"], datos["proxima"] = datos.get("detenido"), True, None
            if not ya:
                log("Seguimiento DETENIDO por fecha límite: cámbiala o bórrala en Ajustes.")
        despertar.wait(intervalo * 60)
        despertar.clear()


# ------------------------------------------------------------------ servidor web
def ligero(pid, P):
    return {**{k: v for k, v in P.items() if k != "hist"}, "id": pid, "fav": pid in datos.get("favoritos", []),
            "oculto": pid in datos.get("ocultos", []), "spark": [v for _, v in (P.get("hist") or [])][-30:],
            "n_hist": len(P.get("hist") or [])}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            with open(F_HTML, "rb") as f:
                b = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        elif u.path == "/api/estado":
            with lock:
                ml = datos.get("ml", {})
                self._json({"config": datos["config"], "productos": [ligero(k, P) for k, P in datos["productos"].items()],
                            "links": datos.get("links", []), "alertas": datos["alertas"][-40:],
                            "modelos_estado": datos.get("modelos_estado", {}), "ultima": datos["ultima"],
                            "proxima": datos["proxima"], "inicio": datos.get("inicio"), "revisando": datos["revisando"],
                            "fase": datos.get("fase", ""), "error": datos["error"], "detenido": bool(datos.get("detenido")),
                            "ml_estado": datos.get("ml_estado"), "ml_config": {
                                "client_id": ml.get("client_id", ""), "redirect_uri": ml.get("redirect_uri", ""),
                                "conectado": bool(ml.get("access_token") or ml.get("refresh_token"))}})
        elif u.path == "/api/producto":
            pid = q.get("id", [""])[0]
            with lock:
                P = datos["productos"].get(pid)
                self._json({"ok": bool(P), "producto": {**P, "id": pid} if P else None})
        elif u.path == "/api/ml/url_autorizar":
            with lock:
                ml = datos.get("ml", {})
            if not (ml.get("client_id") and ml.get("redirect_uri")):
                self._json({"ok": False, "error": "Primero guarda el App ID y la URL de redirección"})
            else:
                self._json({"ok": True, "url": ML_AUTH + "?" + urllib.parse.urlencode(
                    {"response_type": "code", "client_id": ml["client_id"], "redirect_uri": ml["redirect_uri"]})})
        elif u.path == "/api/ml/probar":
            try:
                d = ml_get("/sites/MLC/search?" + urllib.parse.urlencode({"q": "bambu lab a1 combo", "limit": 3}))
                with lock:
                    datos["ml_estado"] = "ok"
                self._json({"ok": True, "total": (d.get("paging") or {}).get("total"),
                            "ejemplo": [r.get("title") for r in d.get("results", [])][:3]})
            except Exception as e:
                self._json({"ok": False, "error": str(e)})
        else:
            self._json({"error": "no encontrado"}, 404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        b = json.loads(self.rfile.read(n) or b"{}")
        p = self.path
        if p in ("/api/favorito", "/api/ocultar"):
            clave = "favoritos" if p == "/api/favorito" else "ocultos"
            with lock:
                s = set(datos.get(clave, []))
                (s.add if b.get("on") else s.discard)(str(b.get("id")))
                datos[clave] = sorted(s)
            guardar()
            self._json({"ok": True})
        elif p == "/api/vendedor_oculto":
            with lock:
                cfg = datos["config"]
                s = set(cfg.get("vendedores_ocultos", []))
                (s.add if b.get("on") else s.discard)(str(b.get("vendedor")))
                cfg["vendedores_ocultos"] = sorted(s)
            guardar()
            self._json({"ok": True})
        elif p == "/api/links":
            url, modelo = str(b.get("url", "")).strip(), str(b.get("modelo", ""))
            if not re.match(r"https?://", url):
                return self._json({"ok": False, "error": "El link debe empezar con http:// o https://"})
            lid = "url:" + hashlib.sha1(url.encode()).hexdigest()[:12]
            with lock:
                if any(L["id"] == lid for L in datos["links"]):
                    return self._json({"ok": True, "repetido": True, "lectura": {"ok": True, "titulo": url}})
                cfg = json.loads(json.dumps(datos["config"]))
            r = leer_link(url)
            if modelo == "auto":
                titulo = r.get("titulo") or urllib.parse.unquote(url.rstrip("/").split("/")[-1]).replace("-", " ")
                m = next((m for m in cfg["modelos"] if coincide(titulo.replace("|", " "), {**m, "excluye": m.get("excluye", [])})), None)
                if not m:
                    return self._json({"ok": False, "error": "No pude reconocer el modelo por el título; agrégalo eligiendo el modelo a mano",
                                       "lectura": r})
                modelo = m["id"]
            with lock:
                datos["links"].append({"id": lid, "url": url, "modelo": modelo, "agregado": ahora()})
            guardar()
            despertar.set()
            self._json({"ok": True, "lectura": r, "modelo": modelo})
        elif p == "/api/links/quitar":
            lid = str(b.get("id"))
            with lock:
                datos["links"] = [L for L in datos["links"] if L["id"] != lid]
                datos["productos"].pop(lid, None)
            guardar()
            self._json({"ok": True})
        elif p == "/api/config":
            with lock:
                cfg = datos["config"]
                for k in ("umbral", "umbral_fav", "intervalo_min", "ml_paginas"):
                    if k in b:
                        cfg[k] = max(1, int(b[k]))
                for k in ("ntfy_tema", "fin"):
                    if k in b:
                        cfg[k] = str(b[k]).strip()
                for k in ("alerta_minimo", "alerta_nueva", "ml_activo"):
                    if k in b:
                        cfg[k] = bool(b[k])
                if isinstance(b.get("evento"), dict):
                    cfg["evento"] = {k: str(b["evento"].get(k) or "").strip() for k in ("nombre", "inicio", "fin")}
                if isinstance(b.get("modelos"), list) and b["modelos"]:
                    nuevos = []
                    for m in b["modelos"]:
                        if not str(m.get("nombre", "")).strip():
                            continue
                        mid = m.get("id") or re.sub(r"[^a-z0-9]", "", sin_tildes(m["nombre"]))[:12] or f"m{len(nuevos)}"
                        nuevos.append({"id": mid, "nombre": str(m["nombre"]).strip(), "busqueda": str(m.get("busqueda") or m["nombre"]).strip(),
                                       "incluye": [w for w in (m.get("incluye") or []) if str(w).strip()],
                                       "excluye": [w for w in (m.get("excluye") or []) if str(w).strip()],
                                       "precio_min": entero(m.get("precio_min")) or 0,
                                       "objetivo": entero(m.get("objetivo")) if m.get("objetivo") not in (None, "") else None})
                    cfg["modelos"] = nuevos
            guardar()
            self._json({"ok": True})
        elif p == "/api/ml/credenciales":
            with lock:
                ml = datos.setdefault("ml", {})
                for k in ("client_id", "client_secret", "redirect_uri"):
                    if b.get(k):
                        ml[k] = str(b[k]).strip()
                ml.pop("access_token", None)
            guardar()
            tok = ml_token()       # intenta acceso directo de la app (client_credentials)
            self._json({"ok": True, "conectado": bool(tok)})
        elif p == "/api/ml/codigo":
            try:
                ml_canjear_codigo(str(b.get("codigo", "")))
                with lock:
                    datos["ml_estado"] = "ok"
                despertar.set()
                self._json({"ok": True})
            except Exception as e:
                msg = str(e)
                if hasattr(e, "read"):
                    try:
                        msg = e.read().decode("utf-8", "replace")[:300]
                    except Exception:
                        pass
                self._json({"ok": False, "error": msg})
        elif p == "/api/revisar":
            despertar.set()
            self._json({"ok": True})
        elif p == "/api/probar":
            alertar("Prueba de Capa Baja", "Si ves esto en tu celular, las alertas funcionan.", "https://ntfy.sh", None)
            self._json({"ok": True})
        else:
            self._json({"error": "no encontrado"}, 404)


def main():
    cargar()
    sembrar()
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PUERTO), Handler)
    except OSError:
        log(f"El puerto {PUERTO} está ocupado: probablemente Capa Baja ya está abierto en otra ventana.")
        input("Presiona Enter para salir...")
        return
    threading.Thread(target=bucle, daemon=True).start()
    url = f"http://localhost:{PUERTO}"
    log(f"Capa Baja en marcha: {url}  (deja esta ventana abierta; Ctrl+C para detener)")
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        guardar()
        log("Detenido.")


if __name__ == "__main__":
    main()
