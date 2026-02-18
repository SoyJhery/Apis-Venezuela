"""
main.py
-------
SENIAT RIF QR Scraper — Entry Point

Usage:
  python main.py <path_to_rif_document> [options]

Options:
  --visible       Show browser window (useful for CAPTCHAs)
  --output FILE   Save results to a JSON file (default: output/result.json)
  --csv           Also save results as CSV

Examples:
  python main.py rif.pdf
  python main.py rif.jpg --visible
  python main.py rif.pdf --output results/my_rif.json --csv
"""

import sys
import os
import json
import argparse
from datetime import datetime
from pathlib import Path

from qr_scanner import scan_qr
from seniat_scraper import scrape_rif_info


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

def print_banner():
    print("=" * 60)
    print("   SENIAT RIF QR Scraper")
    print("   Extractor de Información Fiscal")
    print("=" * 60)
    print()


def print_results(data: dict):
    """Print extracted data in a clean, readable format."""
    print()
    print("=" * 60)
    print("  RESULTADO / RESULT")
    print("=" * 60)

    if "error" in data:
        print(f"  [ERROR] {data['error']}")
        return

    print(f"  URL: {data.get('url', 'N/A')}")
    print(f"  Título de Página: {data.get('page_title', 'N/A')}")
    if "elapsed_seconds" in data:
        print(f"  Tiempo de petición: {data['elapsed_seconds']}s")

    url_params = data.get("url_params", {})
    if url_params:
        print()
        print("  Parámetros del QR:")
        for k, v in url_params.items():
            print(f"    {k}: {v}")

    extracted = data.get("data", {})
    if extracted:
        print()
        print("  Datos Extraídos:")
        print("-" * 60)

        if "raw_content" in extracted:
            # Raw fallback
            for line in extracted["raw_content"]:
                print(f"  {line}")
        else:
            for key, value in extracted.items():
                print(f"  {key:<35} {value}")

    print("=" * 60)


def save_json(data: dict, output_path: str):
    """Save results to a JSON file."""
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"\n[INFO] Results saved to: {output_path}")


def save_csv(data: dict, output_path: str):
    """Save the extracted fields to a CSV file."""
    import csv
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    extracted = data.get("data", {})

    if "raw_content" in extracted:
        print("[WARN] Raw content cannot be saved as CSV. Use JSON instead.")
        return

    with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["Campo", "Valor"])
        writer.writerow(["URL", data.get("url", "")])
        writer.writerow(["Título", data.get("page_title", "")])
        for k, v in data.get("url_params", {}).items():
            writer.writerow([f"QR Param: {k}", v])
        for k, v in extracted.items():
            writer.writerow([k, v])

    print(f"[INFO] CSV saved to: {output_path}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print_banner()

    parser = argparse.ArgumentParser(
        description="SENIAT RIF QR Scraper — Extrae información fiscal del código QR del RIF"
    )
    parser.add_argument(
        "document",
        help="Ruta al documento RIF (PDF o imagen JPG/PNG)"
    )
    parser.add_argument(
        "--visible",
        action="store_true",
        help="Mostrar ventana del navegador (útil si hay CAPTCHA)"
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Ruta del archivo JSON de salida (por defecto: output/result_<timestamp>.json)"
    )
    parser.add_argument(
        "--csv",
        action="store_true",
        help="También guardar resultados en formato CSV"
    )
    parser.add_argument(
        "--url",
        default=None,
        help="Usar esta URL directamente (omitir escaneo de QR)"
    )

    args = parser.parse_args()

    # -----------------------------------------------------------------------
    # Step 1: QR Scan (or use provided URL)
    # -----------------------------------------------------------------------
    if args.url:
        qr_url = args.url
        print(f"[INFO] Using provided URL: {qr_url}")
    else:
        print(f"[STEP 1] Scanning QR code from: {args.document}")
        print("-" * 60)
        try:
            qr_url = scan_qr(args.document)
        except FileNotFoundError as e:
            print(f"[ERROR] {e}")
            sys.exit(1)
        except ValueError as e:
            print(f"[ERROR] {e}")
            sys.exit(1)

    # -----------------------------------------------------------------------
    # Step 2: Scrape SENIAT website
    # -----------------------------------------------------------------------
    print()
    print("[STEP 2] Scraping SENIAT verification page...")
    print("-" * 60)

    headless = not args.visible
    result = scrape_rif_info(qr_url, headless=headless)

    # -----------------------------------------------------------------------
    # Step 3: Output
    # -----------------------------------------------------------------------
    print_results(result)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_json = args.output or f"output/result_{timestamp}.json"
    save_json(result, output_json)

    if args.csv:
        csv_path = output_json.replace(".json", ".csv")
        save_csv(result, csv_path)

    print()
    print("[DONE] Proceso completado.")


if __name__ == "__main__":
    main()
