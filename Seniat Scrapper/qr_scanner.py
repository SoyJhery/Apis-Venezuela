"""
qr_scanner.py
-------------
Scans a QR code from a RIF document (PDF or image) and returns the embedded URL.

Supports:
  - PDF files  (each page is rendered and scanned)
  - Image files (JPG, PNG, BMP, TIFF, etc.)

Usage:
  from qr_scanner import scan_qr
  url = scan_qr("path/to/rif.pdf")
"""

import os
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from pyzbar import pyzbar


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _decode_image(pil_image: Image.Image) -> str | None:
    """Try to decode a QR code from a PIL Image. Returns the data string or None."""
    # Convert PIL → numpy array (BGR for OpenCV)
    img_np = np.array(pil_image.convert("RGB"))
    img_bgr = cv2.cvtColor(img_np, cv2.COLOR_RGB2BGR)

    # 1) Try pyzbar first (handles most QR formats)
    decoded = pyzbar.decode(img_np)
    for obj in decoded:
        if obj.type == "QRCODE":
            return obj.data.decode("utf-8")

    # 2) Fallback: OpenCV QRCodeDetector
    detector = cv2.QRCodeDetector()
    data, _, _ = detector.detectAndDecode(img_bgr)
    if data:
        return data

    return None


def _enhance_image(pil_image: Image.Image) -> Image.Image:
    """Apply basic enhancements to improve QR detection on low-quality scans."""
    img = pil_image.convert("L")          # grayscale
    img_np = np.array(img)
    # Adaptive threshold to handle uneven lighting
    thresh = cv2.adaptiveThreshold(
        img_np, 255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY, 11, 2
    )
    return Image.fromarray(thresh)


def _scan_image_file(path: str) -> str | None:
    """Scan a single image file for a QR code."""
    img = Image.open(path)

    # Try original
    result = _decode_image(img)
    if result:
        return result

    # Try enhanced (grayscale + threshold)
    enhanced = _enhance_image(img)
    return _decode_image(enhanced)


def _scan_pdf_file(path: str) -> str | None:
    """Convert each PDF page to an image and scan for a QR code."""
    try:
        from pdf2image import convert_from_path
    except ImportError:
        print("[ERROR] pdf2image is not installed. Run: pip install pdf2image")
        print("        Also make sure Poppler is installed and in your PATH.")
        sys.exit(1)

    print(f"[INFO] Converting PDF to images: {path}")
    try:
        pages = convert_from_path(path, dpi=200)
    except Exception as e:
        print(f"[ERROR] Could not convert PDF: {e}")
        print("        Make sure Poppler is installed: https://github.com/oschwartz10612/poppler-windows/releases")
        sys.exit(1)

    for i, page in enumerate(pages, start=1):
        print(f"[INFO] Scanning page {i}/{len(pages)} ...")
        result = _decode_image(page)
        if result:
            return result
        # Try enhanced version
        enhanced = _enhance_image(page)
        result = _decode_image(enhanced)
        if result:
            return result

    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def scan_qr(file_path: str) -> str:
    """
    Scan a QR code from a RIF document (PDF or image).

    Args:
        file_path: Absolute or relative path to the RIF document.

    Returns:
        The URL string embedded in the QR code.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If no QR code is found in the document.
    """
    path = Path(file_path).resolve()

    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    ext = path.suffix.lower()
    print(f"[INFO] Processing file: {path}")

    if ext == ".pdf":
        result = _scan_pdf_file(str(path))
    elif ext in {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".webp"}:
        result = _scan_image_file(str(path))
    else:
        raise ValueError(f"Unsupported file type: {ext}. Use PDF or an image file.")

    if not result:
        raise ValueError(
            "No QR code found in the document. "
            "Make sure the document contains a valid SENIAT QR code."
        )

    print(f"[INFO] QR code decoded successfully.")
    print(f"[INFO] URL: {result}")
    return result


# ---------------------------------------------------------------------------
# CLI usage
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python qr_scanner.py <path_to_rif_document>")
        sys.exit(1)

    url = scan_qr(sys.argv[1])
    print(f"\nQR URL: {url}")
