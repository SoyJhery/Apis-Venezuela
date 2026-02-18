#!/usr/bin/env python3
"""
BCV UVC Exchange Rate Scraper
==============================
Scrapes the "Indice de Inversion (UVC)" table from the Banco Central de
Venezuela website and exports the data to CSV and/or XLSX.

The BCV server ignores URL date-range parameters, so this scraper fetches
all available pages and then filters by date in Python.

Usage:
    python bcv_scraper.py [options]

Options:
    --date-from   Start date  (default: 28 Oct 2019)  Format: "DD Mon YYYY"
    --date-to     End date    (default: today)         Format: "DD Mon YYYY"
    --output      Output filename without extension    (default: uvc_data)
    --format      Output format: csv | xlsx | both    (default: both)

Examples:
    python bcv_scraper.py
    python bcv_scraper.py --date-from "01 Jan 2025" --date-to "18 Feb 2026"
    python bcv_scraper.py --format xlsx --output mi_reporte
    python bcv_scraper.py --format csv --output datos_bcv
"""

import argparse
import ssl
import sys
import time
import urllib.request
from datetime import datetime

from bs4 import BeautifulSoup
import pandas as pd

# Force UTF-8 output on Windows terminals
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
BASE_URL = "https://www.bcv.org.ve/estadisticas/indice-de-inversion"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/121.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-VE,es;q=0.9,en;q=0.8",
}
COLUMNS = [
    "Fecha",
    "Tipo de Cambio de Venta (Bs/USD)",
    "Indice de Inversion",
    "Indice Nueva Expresion (UVC)",
]
REQUEST_DELAY = 0.8   # seconds between page requests
MAX_RETRIES   = 3

# SSL context — BCV's certificate chain is not trusted by the default bundle
_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def parse_number(text: str):
    """Convert a Venezuelan-formatted number (comma decimal) to float."""
    text = text.strip()
    if not text or text.upper() in ("N/A", "-", ""):
        return None
    # Remove thousands separator (period) and replace decimal comma with dot
    text = text.replace(".", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def build_url(page: int = 0) -> str:
    """Build the BCV URL for the given page number (0-indexed).

    No date filter is applied in the URL — the BCV server ignores it.
    Date filtering is done in Python after fetching all data.
    """
    if page > 0:
        return f"{BASE_URL}?page={page}"
    return BASE_URL


def fetch_page(url: str) -> BeautifulSoup | None:
    """Fetch a URL and return a BeautifulSoup object, with retries."""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=20, context=_SSL_CTX) as resp:
                content = resp.read()
            return BeautifulSoup(content, "html.parser")
        except Exception as exc:
            print(f"  [!] Attempt {attempt}/{MAX_RETRIES} failed: {exc}")
            if attempt < MAX_RETRIES:
                time.sleep(2 * attempt)
    return None


def parse_table(soup: BeautifulSoup) -> list[dict]:
    """Extract rows from the UVC data table (cols-4) on the page."""
    rows = []
    # The UVC table has class 'cols-4'; the bank rates table has 'cols-3'
    table = soup.find("table", class_="cols-4")
    if not table:
        return rows

    tbody = table.find("tbody")
    if not tbody:
        return rows

    for tr in tbody.find_all("tr"):
        cells = tr.find_all("td")
        if len(cells) < 4:
            continue

        # Date: prefer the ISO content attribute for reliability
        date_span = cells[0].find("span", class_="date-display-single")
        if date_span and date_span.get("content"):
            raw_date = date_span["content"][:10]          # "YYYY-MM-DD"
            try:
                fecha = datetime.strptime(raw_date, "%Y-%m-%d").date()
            except ValueError:
                fecha = None
        else:
            # Fallback: parse DD-MM-YYYY text
            raw_text = cells[0].get_text(strip=True)
            try:
                fecha = datetime.strptime(raw_text, "%d-%m-%Y").date()
            except ValueError:
                fecha = None

        tipo_cambio  = parse_number(cells[1].get_text(strip=True))
        indice_inv   = parse_number(cells[2].get_text(strip=True))
        indice_nueva = parse_number(cells[3].get_text(strip=True))

        rows.append({
            "_fecha_dt":  fecha,
            COLUMNS[0]:   fecha.strftime("%d/%m/%Y") if fecha else "",
            COLUMNS[1]:   tipo_cambio,
            COLUMNS[2]:   indice_inv,
            COLUMNS[3]:   indice_nueva,
        })
    return rows


def has_next_page(soup: BeautifulSoup) -> bool:
    """Return True if there is a 'next' pagination link."""
    pager = soup.find("li", class_="next")
    return pager is not None and pager.find("a") is not None


def parse_date_arg(date_str: str) -> datetime.date:
    """Parse a date string in 'DD Mon YYYY' format to a date object."""
    try:
        return datetime.strptime(date_str, "%d %b %Y").date()
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"Invalid date format: '{date_str}'. Use 'DD Mon YYYY' (e.g. '28 Oct 2019')"
        )


# ---------------------------------------------------------------------------
# Main scraping logic
# ---------------------------------------------------------------------------

def scrape(date_from_str: str, date_to_str: str) -> pd.DataFrame:
    """Scrape all pages and return a DataFrame filtered by date range."""
    date_from = parse_date_arg(date_from_str)
    date_to   = parse_date_arg(date_to_str)

    print(f"\n  Date range : {date_from_str}  ->  {date_to_str}")
    print(f"  Source     : {BASE_URL}\n")

    all_rows: list[dict] = []
    page = 0
    stop_early = False

    while not stop_early:
        url = build_url(page)
        print(f"  Page {page + 1:>3} -> fetching...")

        soup = fetch_page(url)
        if soup is None:
            print("  [!] Could not fetch page. Stopping.")
            break

        rows = parse_table(soup)
        if not rows:
            print("  [!] No UVC rows found on this page. Stopping.")
            break

        # The table is sorted newest-first. Once we pass the date_from
        # boundary, we can stop fetching more pages.
        for row in rows:
            fd = row["_fecha_dt"]
            if fd is None:
                continue
            if fd > date_to:
                continue   # skip rows newer than date_to
            if fd < date_from:
                stop_early = True
                break      # all remaining rows will be older — stop
            all_rows.append(row)

        fetched_in_range = len([r for r in rows if r["_fecha_dt"] is not None
                                and date_from <= r["_fecha_dt"] <= date_to])
        print(f"         {len(rows)} rows on page, {fetched_in_range} in range "
              f"(total: {len(all_rows)})")

        if not has_next_page(soup):
            break

        page += 1
        time.sleep(REQUEST_DELAY)

    if not all_rows:
        print("\n  [!] No data found for the specified date range.")
        return pd.DataFrame(columns=COLUMNS)

    df = pd.DataFrame(all_rows)
    df = df.drop(columns=["_fecha_dt"])
    df = df.reset_index(drop=True)
    return df


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def save_csv(df: pd.DataFrame, filename: str):
    path = filename if filename.endswith(".csv") else filename + ".csv"
    df.to_csv(path, index=False, encoding="utf-8-sig")   # utf-8-sig for Excel compat
    print(f"  [OK] CSV  saved : {path}")


def save_xlsx(df: pd.DataFrame, filename: str):
    path = filename if filename.endswith(".xlsx") else filename + ".xlsx"
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="UVC")
        ws = writer.sheets["UVC"]

        # Auto-fit column widths
        for col in ws.columns:
            max_len = max(
                len(str(cell.value)) if cell.value is not None else 0
                for cell in col
            )
            ws.column_dimensions[col[0].column_letter].width = max_len + 4

    print(f"  [OK] XLSX saved : {path}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args():
    today = datetime.now().strftime("%d %b %Y")   # e.g. "18 Feb 2026"
    parser = argparse.ArgumentParser(
        description="BCV Indice de Inversion (UVC) Scraper",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--date-from",
        default="28 Oct 2019",
        metavar="DATE",
        help='Start date, format "DD Mon YYYY" (default: "28 Oct 2019")',
    )
    parser.add_argument(
        "--date-to",
        default=today,
        metavar="DATE",
        help=f'End date, format "DD Mon YYYY" (default: today = "{today}")',
    )
    parser.add_argument(
        "--output",
        default="uvc_data",
        metavar="FILE",
        help='Output filename without extension (default: "uvc_data")',
    )
    parser.add_argument(
        "--format",
        choices=["csv", "xlsx", "both"],
        default="both",
        dest="fmt",
        help="Output format: csv | xlsx | both (default: both)",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    print("=" * 60)
    print("  BCV - Indice de Inversion (UVC) Scraper")
    print("=" * 60)

    df = scrape(args.date_from, args.date_to)

    if df.empty:
        print("\n  No data to save.")
        sys.exit(1)

    print(f"\n  Total records: {len(df)}\n")
    print(df.head(10).to_string(index=False))
    if len(df) > 10:
        print(f"  ... ({len(df) - 10} more rows)\n")

    print()
    if args.fmt in ("csv", "both"):
        save_csv(df, args.output)
    if args.fmt in ("xlsx", "both"):
        save_xlsx(df, args.output)

    print("\n  Done!\n")


if __name__ == "__main__":
    main()
