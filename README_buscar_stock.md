# Buscador de stock

## Instalación

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
playwright install chromium
```

## Uso

```powershell
python buscar_stock.py "RTX 4060"
python buscar_stock.py "Ryzen 5 5600" --csv resultados.csv
python buscar_stock.py "laptop Lenovo" --visible
```

Estados posibles: `DISPONIBLE`, `SIN STOCK`, `NO ENCONTRADO`, `REVISAR` o `ERROR`.

El estado es una señal automática basada en el texto que publica cada tienda. Conviene confirmar el stock directamente antes de comprar, porque puede cambiar y algunas tiendas requieren sesión o muestran disponibilidad solo al abrir el producto.

## Abrir la web

```powershell
pip install -r requirements.txt
python web_stock.py
```

Luego abre [http://127.0.0.1:5000](http://127.0.0.1:5000) en tu navegador.
