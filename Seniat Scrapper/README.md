# SENIAT RIF QR Scraper

Herramienta Python que escanea el **código QR** de un documento RIF del SENIAT, extrae la URL de verificación y raspa la información del contribuyente desde el portal web.

---

## Requisitos

- Python 3.9+
- Google Chrome instalado
- **Poppler** (solo si usas archivos PDF)

### Instalar Poppler en Windows

1. Descarga desde: https://github.com/oschwartz10612/poppler-windows/releases
2. Extrae y agrega la carpeta `bin/` al PATH del sistema

---

## Instalación

```bash
pip install -r requirements.txt
```

---

## Uso

### Escanear un PDF
```bash
python main.py rif.pdf
```

### Escanear una imagen (JPG/PNG)
```bash
python main.py rif.jpg
```

### Con navegador visible (si hay CAPTCHA)
```bash
python main.py rif.pdf --visible
```

### Guardar en CSV también
```bash
python main.py rif.pdf --csv
```

### Usar una URL directamente (sin escanear QR)
```bash
python main.py rif.pdf --url "https://www.seniat.gob.ve/..."
```

---

## Archivos del Proyecto

| Archivo | Descripción |
|---|---|
| `main.py` | Punto de entrada CLI |
| `qr_scanner.py` | Escanea el QR del documento RIF |
| `seniat_scraper.py` | Visita la URL y extrae los datos |
| `requirements.txt` | Dependencias Python |
| `output/` | Resultados guardados aquí (JSON/CSV) |

---

## Flujo de Trabajo

```
Documento RIF (PDF/Imagen)
        ↓
  [qr_scanner.py]
  Decodifica el QR → URL
        ↓
  [seniat_scraper.py]
  Visita la URL → Extrae datos
        ↓
  Consola + output/result.json
```

---

## Notas

- Si el portal SENIAT muestra un **CAPTCHA**, el navegador se abrirá en modo visible automáticamente para que lo resuelvas manualmente.
- Los resultados se guardan en `output/result_<timestamp>.json`.
- Usa `--csv` para exportar también en formato CSV.
