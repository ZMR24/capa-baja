# Capa Baja

Rastreador **personal** de precios de impresoras 3D multicolor en Chile. Corre localmente en mi computador
(Python, solo librería estándar) y muestra un panel en `http://localhost:8766`.

> **English summary:** personal, read-only price tracker for multicolor 3D printers in Chile. It runs locally on my
> own computer, reads public Mercado Libre Chile listings (search + item details: price, stock, condition) a few times
> per hour, and notifies me when a printer I want to buy drops in price. It does not create or edit listings,
> manage sales, orders or shipments, or access other users' data.

## Qué hace

- **Mercado Libre Chile (API oficial, solo lectura):** busca cada modelo configurado, filtra solo vendedores en Chile y
  producto nuevo, y confirma cada precio en la ficha de la publicación (`/items`) antes de considerarlo.
- **Tiendas chilenas:** sigue links de páginas de producto (Todotoner, Imperio3D, Horus3D, Makers Chile, Falabella)
  leyendo el precio publicado en datos estructurados (JSON-LD / WooCommerce / Shopify).
- **Historial y alertas:** guarda el historial de precios en un archivo local y avisa al celular (ntfy) cuando una
  publicación baja de precio, un modelo marca un nuevo mínimo o aparece una oferta más barata.

## Qué NO hace

- No publica, edita ni pausa publicaciones.
- No gestiona ventas, órdenes, envíos, preguntas ni mensajes.
- No accede a datos de otros usuarios ni de compradores.
- No es un servicio público: lo uso solo yo, desde mi computador.

## Uso de la API de Mercado Libre

| Recurso | Uso |
|---|---|
| `GET /sites/MLC/search` | Buscar publicaciones de cada modelo (≤ 2 páginas por modelo) |
| `GET /items?ids=…` | Confirmar precio, stock y condición (lotes de 20) |
| `POST /oauth/token` | Obtener y renovar el token de acceso |

Volumen estimado: menos de 100 consultas por hora, con pausas entre cada una.

## Cómo se ejecuta

1. Instalar Python 3.9 o superior.
2. Ejecutar `iniciar_capabaja.bat` (o `python capabaja_motor.py`).
3. Se abre el panel en `http://localhost:8766`. Las credenciales de Mercado Libre se ingresan en **Ajustes** y se
   guardan solo en el computador local (`datos_capabaja.json`, excluido del repositorio).
