from __future__ import annotations

from loguru import logger

from core.llm import LLMClient
from core.memory import Memory
from core.prompts import Prompts
from cv.loader import CVFile
from cv.parser import OCRParser


class CVNormalizer:
    """Pipeline: PDF → OCR text → LLM structured JSON → cache."""

    def __init__(self, llm: LLMClient, ocr: OCRParser, memory: Memory) -> None:
        self.llm = llm
        self.ocr = ocr
        self.memory = memory

    async def process(self, cv_file: CVFile) -> dict:
        # Check cache first
        cached = await self.memory.get_cv(cv_file.hash)
        if cached:
            logger.info(f"CV cache hit: {cv_file.filename}")
            return cached

        logger.info(f"Processing CV: {cv_file.filename}")

        # OCR extraction
        raw_text = self.ocr.extract_text(cv_file.path)
        if not raw_text.strip():
            raise RuntimeError(f"No text extracted from {cv_file.filename}")

        # LLM structuring
        user_prompt = Prompts.CV_USER.format(raw_text=raw_text[:8000])
        structured = await self.llm.complete_json(
            Prompts.CV_SYSTEM, user_prompt, temperature=0.1, max_tokens=2000
        )

        # Validate minimally
        if not structured.get("name") and not structured.get("email"):
            logger.warning(f"LLM returned sparse CV data for {cv_file.filename}")

        await self.memory.save_cv(cv_file.hash, cv_file.filename, raw_text, structured)
        logger.success(f"CV structured: {structured.get('name', '?')} | {cv_file.filename}")
        return structured

    async def process_all(self, cv_files: list[CVFile]) -> list[dict]:
        results: list[dict] = []
        for cv_file in cv_files:
            try:
                cv_data = await self.process(cv_file)
                results.append(cv_data)
            except Exception as exc:
                logger.error(f"Failed to process {cv_file.filename}: {exc}")
        return results
