from __future__ import annotations

import base64
from pathlib import Path

import requests
from loguru import logger


class OCRParser:
    """Extract raw text from PDFs using the OCR.space REST API."""

    _ENDPOINT = "https://api.ocr.space/parse/image"

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def extract_text(self, pdf_path: Path) -> str:
        """Send PDF to OCR.space and return concatenated plain text."""
        raw_bytes = pdf_path.read_bytes()
        b64 = base64.b64encode(raw_bytes).decode()

        payload = {
            "apikey": self.api_key,
            "base64Image": f"data:application/pdf;base64,{b64}",
            "language": "eng",
            "isOverlayRequired": "false",
            "filetype": "PDF",
            "detectOrientation": "true",
            "scale": "true",
            "OCREngine": "2",
        }

        logger.debug(f"Sending {pdf_path.name} to OCR.space …")
        resp = requests.post(self._ENDPOINT, data=payload, timeout=60)
        resp.raise_for_status()

        data = resp.json()
        if data.get("IsErroredOnProcessing"):
            msg = data.get("ErrorMessage") or data.get("ErrorDetails", "unknown OCR error")
            raise RuntimeError(f"OCR.space error: {msg}")

        pages = data.get("ParsedResults") or []
        if not pages:
            raise RuntimeError("OCR.space returned no parsed results")

        text = "\n".join(p["ParsedText"] for p in pages if p.get("ParsedText"))
        logger.debug(f"OCR extracted {len(text)} chars from {pdf_path.name}")
        return text
