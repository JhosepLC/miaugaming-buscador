"""Busca un producto en varias tiendas peruanas y reporta coincidencias.

Uso:
    python buscar_stock.py "RTX 4060"
    python buscar_stock.py "Ryzen 5 5600" --csv resultados.csv --visible

Requiere:
    pip install -r requirements.txt
    playwright install chromium
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import os
import re
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import quote_plus, urljoin

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path(__file__).parent / ".playwright-browsers"))

from playwright.async_api import Browser, Page, async_playwright


@dataclass
class Resultado:
    tienda: str
    producto: str
    precio: str
    stock: str
    url: str
    detalle: str = ""
    imagen: str = ""


TIENDAS = [
    {
        "nombre": "Caleta",
        "url": "https://caleta.pe/",
        "search_url": "https://caleta.pe/buscador.php?cateee=&q={q}",
    },
    {
        "nombre": "Impacto",
        "url": "https://www.impacto.com.pe/",
        "search_url": "https://www.impacto.com.pe/search?q={q}",
    },
    {
        "nombre": "Corporación Luana",
        "url": "https://corporacionluana.pe/",
        "search_url": "https://corporacionluana.pe/buscar?query={q}",
    },
    {
        "nombre": "Sercoplus",
        "url": "https://sercoplus.com/",
        "search_url": "https://sercoplus.com/busqueda?controller=search&s={q}",
    },
    {
        "nombre": "Computer Shopper",
        "url": "https://computershopperu.com/",
        "search_url": "https://computershopperu.com/busqueda?controller=search&s={q}",
    },
    {
        "nombre": "Pegasus 5000",
        "url": "https://pegasus5000.com.pe/",
        "search_url": "https://pegasus5000.com.pe/busqueda?controller=search&s={q}",
    },
    {
        "nombre": "CPP Store",
        "url": "https://cppstore.pe/",
        "search_url": "https://cppstore.pe/?search={q}",
    },
    {
        "nombre": "Banana Store",
        "url": "https://bananastore.com.pe/",
        "search_url": "https://bananastore.com.pe/productos/?sch={q}",
    },
    {
        "nombre": "Compuvision",
        "url": "https://compuvisionperu.pe/CYM/",
        "search_url": "https://compuvisionperu.pe/CYM/shop-list-prod.php?search={q}",
    },
    {
        "nombre": "Ace Advance",
        "url": "https://aceadvance.pe/public_html/CYM/",
        "search_url": "https://aceadvance.pe/public_html/CYM/shop-list-prod.php?search={q}",
    },
    {
        "nombre": "Infotec",
        "url": "https://infotec.com.pe/",
        "search_url": "https://infotec.com.pe/busqueda?controller=search&orderby=position&orderway=desc&ssa_submit=&search_query={q}",
    },
    {
        "nombre": "Compu Army",
        "url": "https://compuarmy.com/",
        "search_url": "https://compuarmy.com/?s={q}&post_type=product",
    },
]

SELECTORES_TARJETA = [
    "li.product",
    ".product-item",
    ".product-card",
    ".product-grid-item",
    "article.product",
    "article",
]

PALABRAS_SIN_STOCK = ("agotado", "sin stock", "no disponible", "sold out", "out of stock")
PALABRAS_CON_STOCK = ("en stock", "disponible", "agregar al carrito", "añadir al carrito", "comprar")


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", texto).strip()


def detectar_stock(texto: str) -> str:
    t = normalizar(texto)
    if any(p in t for p in PALABRAS_SIN_STOCK):
        return "SIN STOCK"
    if re.search(r"\bstock\s*:\s*(?:>\s*)?\d+", t):
        return "DISPONIBLE"
    if any(p in t for p in PALABRAS_CON_STOCK):
        return "DISPONIBLE"
    return "REVISAR"


async def aceptar_cookies(page: Page) -> None:
    for selector in (
        "button:has-text('Aceptar')",
        "button:has-text('Accept')",
        "button:has-text('OK')",
        "#cookie_action_close_header",
    ):
        try:
            await page.locator(selector).first.click(timeout=700)
            return
        except Exception:
            pass


async def buscar_tienda(browser: Browser, tienda: dict, producto: str) -> list[Resultado]:
    page = await browser.new_page()
    url_busqueda = tienda["search_url"].format(q=quote_plus(producto))
    try:
        await page.goto(url_busqueda, wait_until="domcontentloaded", timeout=35000)
        await aceptar_cookies(page)
        await page.wait_for_timeout(1800)

        tarjetas = None
        # Banana Store organiza cada producto alrededor del enlace de detalle,
        # no dentro de una tarjeta con clase product-item.
        if tienda["nombre"] == "Banana Store":
            enlaces_banana = page.locator("a[href*='/productos/detalle/']")
            if await enlaces_banana.count() > 0:
                tarjetas = enlaces_banana.locator("xpath=..").locator("xpath=..")
        if tarjetas is None:
            for selector in SELECTORES_TARJETA:
                loc = page.locator(selector)
                if await loc.count() > 0:
                    tarjetas = loc
                    break

        if tarjetas is None:
            return [Resultado(tienda["nombre"], "No se encontraron tarjetas", "", "REVISAR", page.url,
                              "La tienda puede usar otro formato de búsqueda.")]

        resultados: list[Resultado] = []
        urls_vistos: set[str] = set()
        for i in range(min(await tarjetas.count(), 80)):
            card = tarjetas.nth(i)
            texto = (await card.inner_text()).strip()
            if not texto:
                continue
            enlace = card.locator("a[href]").first
            href = await enlace.get_attribute("href") if await enlace.count() else page.url
            href = urljoin(page.url, href or page.url)
            if tienda["nombre"] == "Banana Store" and href in urls_vistos:
                continue
            urls_vistos.add(href)
            nombre_loc = card.locator("h2, h3, h4, .product-title, .woocommerce-loop-product__title, a[href*='/productos/detalle/']")
            nombres = [t.strip() for t in await nombre_loc.all_text_contents() if t.strip()]
            nombre = nombres[0] if nombres else texto.splitlines()[0]
            precio_loc = card.locator(".price, .product-price, [class*='precio'], [class*='price']").first
            precio = (await precio_loc.inner_text()).strip() if await precio_loc.count() else ""
            imagen_loc = card.locator("img").first
            imagen_src = await imagen_loc.get_attribute("src") if await imagen_loc.count() else ""
            imagen = urljoin(page.url, imagen_src) if imagen_src else ""
            resultados.append(Resultado(tienda["nombre"], nombre, precio, detectar_stock(texto), href or page.url,
                                        " ".join(texto.split())[:400], imagen))
        return resultados or [Resultado(tienda["nombre"], "Sin coincidencias", "", "NO ENCONTRADO", page.url)]
    except Exception as exc:
        return [Resultado(tienda["nombre"], "Error de consulta", "", "ERROR", url_busqueda, str(exc)[:250])]
    finally:
        await page.close()


async def main() -> None:
    parser = argparse.ArgumentParser(description="Busca productos y stock en tiendas de cómputo.")
    parser.add_argument("producto", nargs="?", help="Nombre o modelo del producto")
    parser.add_argument("--csv", type=Path, help="Guardar resultados en un archivo CSV")
    parser.add_argument("--visible", action="store_true", help="Mostrar el navegador durante la consulta")
    args = parser.parse_args()
    producto = args.producto or input("Producto a buscar: ").strip()
    if not producto:
        parser.error("Debes indicar un producto")

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=not args.visible)
        tareas = [buscar_tienda(browser, tienda, producto) for tienda in TIENDAS]
        grupos = await asyncio.gather(*tareas)
        await browser.close()

    resultados = [r for grupo in grupos for r in grupo]
    print(f"\nResultados para: {producto}\n" + "=" * 80)
    for r in resultados:
        print(f"[{r.stock:12}] {r.tienda:15} | {r.producto} | {r.precio}")
        print(f"  {r.url}")

    if args.csv:
        with args.csv.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=asdict(resultados[0]).keys())
            writer.writeheader()
            writer.writerows(asdict(r) for r in resultados)
        print(f"\nCSV guardado en: {args.csv}")


if __name__ == "__main__":
    asyncio.run(main())
