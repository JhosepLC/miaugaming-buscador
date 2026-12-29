"""Interfaz web local para buscar productos y stock en las tiendas configuradas."""

import asyncio
import os
from pathlib import Path

# Guarda Chromium dentro del proyecto para evitar problemas de permisos en Windows.
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path(__file__).parent / ".playwright-browsers"))

from flask import Flask, jsonify, render_template_string, request, send_from_directory

from buscar_stock import TIENDAS, buscar_tienda
from playwright.async_api import async_playwright

if not any(t["nombre"] == "Ace Advance" for t in TIENDAS):
    TIENDAS.append({
        "nombre": "Ace Advance",
        "url": "https://aceadvance.pe/public_html/CYM/",
        "search_url": "https://aceadvance.pe/public_html/CYM/shop-list-prod.php?search={q}",
    })
if not any(t["nombre"] == "Infotec" for t in TIENDAS):
    TIENDAS.append({
        "nombre": "Infotec",
        "url": "https://infotec.com.pe/",
        "search_url": "https://infotec.com.pe/busqueda?controller=search&orderby=position&orderway=desc&ssa_submit=&search_query={q}",
    })

app = Flask(__name__)

HTML = """<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Buscador de productos | Miau Gaming</title>
<link rel="icon" type="image/png" href="/assets/miau-logo-tab.png">
<style>
*{box-sizing:border-box}body{font-family:Inter,system-ui,Segoe UI,sans-serif;background:#eef3f8;color:#172033;margin:0}.wrap{max-width:1280px;margin:auto;padding:30px 20px}.hero{background:linear-gradient(135deg,#211b2b,#493550);color:white;border-radius:24px;padding:26px 32px;margin-bottom:24px;box-shadow:0 14px 35px #211b2b35;position:relative;overflow:hidden}.brand{height:64px;max-width:190px;object-fit:contain;object-position:left center}.hero h1{margin:0 0 8px;font-size:34px}.hero p{margin:0;color:#f5eaff}.cat{position:absolute;right:26px;bottom:-44px;height:190px}.search{display:flex;gap:12px;margin-top:24px;position:relative;z-index:1}.search input{flex:1;padding:16px 18px;border:0;border-radius:13px;font-size:16px;outline:0}.search button{padding:0 28px;border:0;border-radius:13px;background:#ffe500;color:#211b2b;font-weight:800;cursor:pointer}.search button:disabled{opacity:.6}.layout{display:grid;grid-template-columns:235px 1fr;gap:22px}.filters{background:white;border:1px solid #dde6f0;border-radius:18px;padding:18px;height:max-content;position:sticky;top:18px;box-shadow:0 5px 18px #1720330b}.filters h3{margin:0 0 14px}.filter{display:flex;gap:9px;align-items:center;padding:8px 0;color:#46566d;font-size:14px}.filter input{accent-color:#6d3fd1}.price-filter{border-top:1px solid #e5eaf0;margin-top:12px;padding-top:14px}.price-filter input{width:100%;padding:9px;border:1px solid #dce3ec;border-radius:8px;margin:5px 0;font-size:13px}.price-filter button{width:100%;padding:9px;border:0;border-radius:8px;background:#211b2b;color:white;font-weight:700;cursor:pointer}.status{margin:0 0 15px;color:#526078}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:18px}.card{background:white;border:1px solid #e0e7ef;border-radius:18px;overflow:hidden;box-shadow:0 5px 18px #1720330d;transition:.2s}.card:hover{transform:translateY(-3px);box-shadow:0 12px 25px #17203318}.pic{height:175px;background:#f6f8fb;display:flex;align-items:center;justify-content:center;padding:14px}.pic img{max-width:100%;max-height:150px;object-fit:contain}.noimg{color:#9aa8ba;font-size:13px}.info{padding:16px}.store{font-weight:800;color:#6d3fd1;font-size:13px;margin-bottom:9px}.product{font-size:16px;font-weight:700;line-height:1.3;min-height:42px}.price{color:#15803d;font-size:18px;font-weight:800;margin:12px 0}.badge{display:inline-block;padding:5px 10px;border-radius:99px;font-size:12px;font-weight:800}.ok{background:#dcfce7;color:#166534}.no{background:#fee2e2;color:#991b1b}.review{background:#fef3c7;color:#92400e}.link{display:block;margin-top:14px;color:#2563eb;text-decoration:none;font-weight:700}.empty{text-align:center;padding:36px;background:#fff;border-radius:14px;color:#64748b}@media(max-width:760px){.layout{grid-template-columns:1fr}.filters{position:static}.search{flex-direction:column}.search button{height:48px}.cat{height:120px;right:-20px;bottom:-25px}}
</style></head><body><main class="wrap"><section class="hero"><img class="brand" src="/assets/miau-logo.png" alt="Miau Gaming"><img class="cat" src="/assets/miau-gato.png" alt="Gato Miau Gaming"><h1>Buscar productos</h1><p>Compara productos y stock actualizado en las tiendas.</p><form class="search" onsubmit="buscar(event)"><input id="q" placeholder="Ej.: RTX 4060, Ryzen 5 5600..." required><button id="btn">Buscar ahora</button></form></section><div class="layout"><aside class="filters"><h3>Tiendas</h3><label class="filter"><input type="checkbox" id="all" checked onchange="toggleAll(this)"> Todas</label><div id="filterList"></div></aside><section><div id="status" class="status">Escribe un producto para comenzar.</div><section id="results" class="grid"></section></section></div></main>
<script>
document.querySelector('.cat')?.remove();
new MutationObserver(()=>document.querySelectorAll('img[src*="miau-gato"]').forEach(img=>img.remove())).observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:['src']});
let resultados=[];let tiendas=[];
function esc(v){return String(v||'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function toggleAll(el){document.querySelectorAll('.shop').forEach(x=>x.checked=el.checked);render()}
function render(){const selected=[...document.querySelectorAll('.shop:checked')].map(x=>x.value);const data=resultados.filter(x=>selected.includes(x.tienda));document.getElementById('results').innerHTML=data.map(x=>`<article class="card"><div class="pic"><img src="${esc(x.imagen||'/assets/miau-gato.png')}" onerror="this.onerror=null;this.src='/assets/miau-gato.png'" loading="lazy" alt="${esc(x.producto)}"></div><div class="info"><div class="store">${esc(x.tienda)}</div><div class="product">${esc(x.producto)}</div><div class="price">${esc(x.precio||'Precio no publicado')}</div><span class="badge ${x.stock==='DISPONIBLE'?'ok':x.stock==='SIN STOCK'?'no':'review'}">${esc(x.stock)}</span><a class="link" href="${esc(x.url)}" target="_blank" rel="noopener">Ver producto →</a></div></article>`).join('')||'<div class="empty">No hay resultados para las tiendas seleccionadas.</div>'}
function crearFiltros(){tiendas=[...new Set([...tiendas,'Ace Advance'])];document.getElementById('filterList').innerHTML=tiendas.map(t=>`<label class="filter"><input class="shop" type="checkbox" value="${esc(t)}" checked onchange="render()"> ${esc(t)}</label>`).join('')}
async function buscar(e){e.preventDefault();const q=document.getElementById('q').value.trim(),btn=document.getElementById('btn'),status=document.getElementById('status');btn.disabled=true;status.textContent='Consultando las tiendas en tiempo real...';document.getElementById('results').innerHTML='';try{const r=await fetch('/api/buscar?q='+encodeURIComponent(q));const data=await r.json();if(!r.ok)throw Error(data.error||'Error');resultados=data;tiendas=[...new Set(data.map(x=>x.tienda))];crearFiltros();document.getElementById('all').checked=true;status.textContent=`${data.length} resultado(s) para “${q}”`;render()}catch(err){status.textContent='No se pudo completar la búsqueda: '+err.message}finally{btn.disabled=false}}
</script></body></html>"""


@app.get("/assets/<path:nombre>")
def assets(nombre):
    return send_from_directory(Path(__file__).parent, nombre)


@app.get("/")
def index():
    return render_template_string(HTML)


@app.get("/api/buscar")
def api_buscar():
    producto = request.args.get("q", "").strip()
    if not producto:
        return jsonify({"error": "Indica un producto"}), 400

    async def consultar():
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            grupos = await asyncio.gather(*(buscar_tienda(browser, t, producto) for t in TIENDAS))
            await browser.close()
            return [r.__dict__ for grupo in grupos for r in grupo]

    try:
        return jsonify(asyncio.run(consultar()))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5001")), debug=False)
