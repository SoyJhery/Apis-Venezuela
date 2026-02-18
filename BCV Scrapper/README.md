# BCV UVC Exchange Rate Scraper

Scraper del **Indice de Inversión (UVC)** del Banco Central de Venezuela.  
Descarga la tabla histórica de tasas de cambio y la guarda en CSV y/o XLSX.

---

## Instalación

```powershell
pip install -r requirements.txt
```

---

## Uso

```powershell
python bcv_scraper.py [opciones]
```

### Opciones

| Opción | Descripción | Default |
|---|---|---|
| `--date-from` | Fecha de inicio (`"DD Mon YYYY"`) | `"28 Oct 2019"` |
| `--date-to` | Fecha de fin (`"DD Mon YYYY"`) | Hoy |
| `--output` | Nombre del archivo (sin extensión) | `uvc_data` |
| `--format` | Formato: `csv`, `xlsx` o `both` | `both` |

### Ejemplos

```powershell
# Descargar todo el histórico (desde el origen hasta hoy)
python bcv_scraper.py

# Rango personalizado
python bcv_scraper.py --date-from "01 Jan 2025" --date-to "18 Feb 2026"

# Solo XLSX con nombre personalizado
python bcv_scraper.py --format xlsx --output reporte_uvc

# Solo CSV
python bcv_scraper.py --format csv --output datos_bcv
```

---

## Columnas del archivo de salida

| Columna | Descripción |
|---|---|
| Fecha | Fecha del registro (DD/MM/YYYY) |
| Tipo de Cambio de Venta (Bs/USD) | Tasa de cambio de venta |
| Indice de Inversion | Índice de inversión (puede ser N/A) |
| Indice Nueva Expresion (UVC) | Índice UVC (Unidad de Valor de Cuenta) |

---

## Fuente

[Banco Central de Venezuela — Indice de Inversión](https://www.bcv.org.ve/estadisticas/indice-de-inversion)
