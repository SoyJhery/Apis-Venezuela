"""
seniat_scraper.py
-----------------
Visits the SENIAT verification URL (extracted from a RIF QR code) and
scrapes the taxpayer information from the page.

The SENIAT portal may require:
  - A "número de comprobante" (comprobante number)
  - A "firma autorizada" (authorized signature)
These are typically embedded as query parameters in the QR URL.

If a CAPTCHA is detected, the browser window will be shown so the user
can solve it manually.

Usage:
  from seniat_scraper import scrape_rif_info
  data = scrape_rif_info("https://www.seniat.gob.ve/...")
"""

import time
import sys
from urllib.parse import urlparse, parse_qs

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _build_driver(headless: bool = True) -> webdriver.Chrome:
    """Create and return a configured Chrome WebDriver."""
    options = Options()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1280,900")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
    service = Service(ChromeDriverManager().install())
    return webdriver.Chrome(service=service, options=options)


def _parse_url_params(url: str) -> dict:
    """Extract query parameters from the QR URL."""
    parsed = urlparse(url)
    params = parse_qs(parsed.query)
    # Flatten single-value lists
    return {k: v[0] if len(v) == 1 else v for k, v in params.items()}


def _has_captcha(driver: webdriver.Chrome) -> bool:
    """Check if the current page contains a CAPTCHA."""
    page_source = driver.page_source.lower()
    captcha_indicators = ["captcha", "recaptcha", "código de seguridad", "codigo de seguridad"]
    return any(indicator in page_source for indicator in captcha_indicators)


def _extract_seniat_data(soup: BeautifulSoup) -> dict:
    """
    Parse the SENIAT RIF certificate page and return a clean structured dict.
    Handles the specific layout of contribuyente.seniat.gob.ve certificate pages.
    """
    import re

    data = {}

    # Get all visible text as a single normalised string (space-joined, no newlines)
    raw = soup.get_text(separator=" ", strip=True)
    # Collapse excessive whitespace/tabs
    raw = re.sub(r"[ \t]+", " ", raw)

    # 1. RIF  (e.g. "V297390909" or "J123456789")
    # Note: no trailing \b because the RIF may be immediately followed by the name (no space)
    m = re.search(r'([VEJPG]\d{9})', raw)
    if m:
        data["rif"] = m.group(1)

    # 2. Nombre / Razon Social — appears right after the RIF, ends at DOMICILIO FISCAL
    if data.get("rif"):
        after_rif = raw[raw.find(data["rif"]) + len(data["rif"]):]
        name_match = re.match(
            r"\s*([A-Z\u00c1\u00c9\u00cd\u00d3\u00da\u00d1][A-Z\u00c1\u00c9\u00cd\u00d3\u00da\u00d1 ,.\'\-]{3,80})\s*(?:DOMICILIO|FECHA|GERENCIA|Este Contribuyente)",
            after_rif,
            re.IGNORECASE,
        )
        if name_match:
            data["nombre"] = name_match.group(1).strip()

    # 3. Domicilio Fiscal — text between DOMICILIO FISCAL and ZONA POSTAL (or next section)
    dom_match = re.search(
        r'DOMICILIO FISCAL\s*(.+?)\s*(?:ZONA POSTAL|Este Contribuyente|FECHA DE INSCRIPCI)',
        raw,
        re.IGNORECASE,
    )
    if dom_match:
        data["domicilio_fiscal"] = dom_match.group(1).strip()

    # 4. Zona Postal
    zp_match = re.search(r'ZONA POSTAL\s*(\d{4,6})', raw, re.IGNORECASE)
    if zp_match:
        data["zona_postal"] = zp_match.group(1)

    # 5. Fechas (DD/MM/YYYY)
    # SENIAT concatenates all three labels then all three values:
    # "FECHA DE INSCRIPCION:FECHA DE ULTIMA ACTUALIZACION:FECHA DE VENCIMIENTO:21/07/202103/04/202403/04/2027"
    dates_block = re.search(
        r'FECHA DE INSCRIPCI[O\u00d3]N[:\s]*'
        r'(?:FECHA DE [\u00daU]LTIMA ACTUALIZACI[O\u00d3]N[:\s]*)?'
        r'(?:FECHA DE VENCIMIENTO[:\s]*)?'
        r'(\d{2}/\d{2}/\d{4})\s*'
        r'(\d{2}/\d{2}/\d{4})?\s*'
        r'(\d{2}/\d{2}/\d{4})?',
        raw,
        re.IGNORECASE,
    )
    if dates_block:
        d1, d2, d3 = dates_block.group(1), dates_block.group(2), dates_block.group(3)
        if d3:
            data["fecha_inscripcion"] = d1
            data["fecha_ultima_actualizacion"] = d2
            data["fecha_vencimiento"] = d3
        elif d2:
            data["fecha_inscripcion"] = d1
            data["fecha_vencimiento"] = d2
        else:
            data["fecha_inscripcion"] = d1
    else:
        fi = re.search(r'FECHA DE INSCRIPCI[O\u00d3]N[:\s]+(\d{2}/\d{2}/\d{4})', raw, re.IGNORECASE)
        if fi:
            data["fecha_inscripcion"] = fi.group(1)
        fa = re.search(r'FECHA DE [\u00daU]LTIMA ACTUALIZACI[O\u00d3]N[:\s]+(\d{2}/\d{2}/\d{4})', raw, re.IGNORECASE)
        if fa:
            data["fecha_ultima_actualizacion"] = fa.group(1)
        fv = re.search(r'FECHA DE VENCIMIENTO[:\s]+(\d{2}/\d{2}/\d{4})', raw, re.IGNORECASE)
        if fv:
            data["fecha_vencimiento"] = fv.group(1)

    # 6. Firma Autorizada  (e.g. "1297390909-EZS")
    firma_match = re.search(r'(\d{7,12}-[A-Z]{2,5})\s*FIRMA AUTORIZADA', raw, re.IGNORECASE)
    if firma_match:
        data["firma_autorizada"] = firma_match.group(1)

    # 7. Gerencia Regional — stop before the firma code (digits-LETTERS)
    gerencia_match = re.search(
        r'(GERENCIA REGIONAL.+?)(?:\s*\d{7,12}-[A-Z]{2,5}|\s{2,}|$)',
        raw,
        re.IGNORECASE,
    )
    if gerencia_match:
        data["gerencia_regional"] = re.sub(r'\s+', ' ', gerencia_match.group(1)).strip()

    # 8. Condicion especial (agente de retencion, etc.)
    condicion_match = re.search(
        r'(La condici[o\u00f3]n de este contribuyente.+?)(?:\s{2,}|$)',
        raw, re.IGNORECASE,
    )
    if condicion_match:
        data["condicion_especial"] = re.sub(r'\s+', ' ', condicion_match.group(1)).strip()

    # 9. Firmas personales
    if re.search(r'no posee firmas personales', raw, re.IGNORECASE):
        data["firmas_personales"] = "No posee"

    # 10. Fallback: if nothing was extracted, return raw lines
    if not data:
        lines = [l.strip() for l in soup.get_text(separator="\n").splitlines() if l.strip()]
        return {"raw_content": lines}

    return data


def _extract_all_text_blocks(soup: BeautifulSoup) -> dict:
    """Fallback: return all visible text content as a raw dump."""
    text = soup.get_text(separator="\n")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return {"raw_content": lines}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def scrape_rif_info(url: str, headless: bool = True, timeout: int = 30) -> dict:
    """
    Visit the SENIAT verification URL and extract taxpayer information.

    Args:
        url:      The URL extracted from the RIF QR code.
        headless: Run Chrome in headless mode (no visible window).
                  Set to False if you need to interact with a CAPTCHA.
        timeout:  Seconds to wait for page elements to load.

    Returns:
        A dict with the extracted taxpayer data.
    """
    print(f"[INFO] Opening URL: {url}")
    url_params = _parse_url_params(url)
    if url_params:
        print(f"[INFO] URL parameters found: {list(url_params.keys())}")

    driver = _build_driver(headless=headless)
    result = {}
    _start_time = time.time()

    try:
        driver.get(url)
        print(f"[INFO] Page loaded. Title: {driver.title}")

        # Wait for body to be present
        WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((By.TAG_NAME, "body"))
        )
        time.sleep(2)  # Extra wait for JS-rendered content

        # Check for CAPTCHA
        if _has_captcha(driver):
            if headless:
                print("[WARN] CAPTCHA detected! Switching to visible browser mode...")
                driver.quit()
                driver = _build_driver(headless=False)
                driver.get(url)
                print("[ACTION] Please solve the CAPTCHA in the browser window.")
                print("[ACTION] Waiting up to 120 seconds for you to complete it...")
                # Wait until CAPTCHA is gone or page changes
                for _ in range(120):
                    time.sleep(1)
                    if not _has_captcha(driver):
                        print("[INFO] CAPTCHA solved! Continuing...")
                        break
                else:
                    print("[WARN] CAPTCHA timeout. Attempting to extract whatever is available.")

        # Try to submit form if URL params contain comprobante/firma data
        _try_submit_form(driver, url_params, timeout)

        # Wait a moment for any form submission to process
        time.sleep(2)

        # Parse the page
        soup = BeautifulSoup(driver.page_source, "html.parser")

        # Extract data using multiple strategies
        result["url"] = url
        result["page_title"] = driver.title
        result["url_params"] = url_params

        # Primary extraction: SENIAT-specific structured parser
        extracted = _extract_seniat_data(soup)
        result["data"] = extracted
        if "raw_content" in extracted:
            print("[WARN] No structured data found. Saving raw page text.")
        else:
            print(f"[INFO] Extracted {len(extracted)} structured fields.")

    except TimeoutException:
        print(f"[ERROR] Page timed out after {timeout} seconds.")
        result["error"] = "Page load timeout"
    except Exception as e:
        print(f"[ERROR] Unexpected error: {e}")
        result["error"] = str(e)
    finally:
        driver.quit()

    result["elapsed_seconds"] = round(time.time() - _start_time, 2)
    print(f"[INFO] Tiempo total: {result['elapsed_seconds']}s")
    return result


def _try_submit_form(driver: webdriver.Chrome, url_params: dict, timeout: int):
    """
    Attempt to auto-fill and submit the SENIAT verification form
    using parameters extracted from the QR URL.
    """
    # Common parameter names used by SENIAT
    comprobante_keys = ["nrocomprobante", "comprobante", "nro_comprobante", "numero", "cod"]
    firma_keys = ["firma", "firmaautorizada", "firma_autorizada", "signature"]
    rif_keys = ["rif", "nrorif", "nro_rif"]

    comprobante = next((url_params[k] for k in comprobante_keys if k in url_params), None)
    firma = next((url_params[k] for k in firma_keys if k in url_params), None)
    rif_val = next((url_params[k] for k in rif_keys if k in url_params), None)

    try:
        # Try to find and fill input fields
        inputs = driver.find_elements(By.TAG_NAME, "input")
        for inp in inputs:
            inp_type = inp.get_attribute("type") or ""
            inp_name = (inp.get_attribute("name") or "").lower()
            inp_id = (inp.get_attribute("id") or "").lower()

            if inp_type in ("hidden", "submit", "button", "image"):
                continue

            identifier = inp_name + inp_id

            if comprobante and any(k in identifier for k in comprobante_keys):
                inp.clear()
                inp.send_keys(comprobante)
                print(f"[INFO] Filled comprobante field: {comprobante}")

            elif firma and any(k in identifier for k in firma_keys):
                inp.clear()
                inp.send_keys(firma)
                print(f"[INFO] Filled firma field: {firma}")

            elif rif_val and any(k in identifier for k in rif_keys):
                inp.clear()
                inp.send_keys(rif_val)
                print(f"[INFO] Filled RIF field: {rif_val}")

        # Try to submit the form
        try:
            submit_btn = driver.find_element(
                By.XPATH,
                "//input[@type='submit'] | //button[@type='submit'] | //button[contains(text(),'Consultar')] | //input[contains(@value,'Consultar')]"
            )
            submit_btn.click()
            print("[INFO] Form submitted.")
            time.sleep(2)
        except NoSuchElementException:
            pass  # No form to submit, URL might load data directly

    except Exception as e:
        print(f"[WARN] Could not auto-fill form: {e}")
