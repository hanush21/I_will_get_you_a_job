from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from loguru import logger


@dataclass
class CVFile:
    path: Path
    hash: str
    filename: str


class CVLoader:
    """Scan a directory for PDF CVs and compute their content hashes."""

    def __init__(self, cvs_dir: str) -> None:
        self.cvs_dir = Path(cvs_dir)

    def scan(self) -> list[CVFile]:
        if not self.cvs_dir.exists():
            logger.warning(f"CVs directory not found: {self.cvs_dir}")
            return []

        found: list[CVFile] = []
        for pdf in sorted(self.cvs_dir.glob("*.pdf")):
            try:
                content = pdf.read_bytes()
                file_hash = hashlib.sha256(content).hexdigest()
                found.append(CVFile(path=pdf, hash=file_hash, filename=pdf.name))
                logger.info(f"Found CV: {pdf.name} ({len(content)//1024} KB)")
            except OSError as exc:
                logger.error(f"Cannot read {pdf}: {exc}")

        if not found:
            logger.warning(f"No PDF files found in {self.cvs_dir}")
        return found
