from __future__ import annotations

import json
import re
from typing import Any

from openai import AsyncOpenAI

from config.settings import LLMSettings


class LLMClient:
    """Unified async LLM wrapper for OpenAI and DeepSeek."""

    def __init__(self, settings: LLMSettings) -> None:
        self.settings = settings
        kwargs: dict[str, Any] = {"api_key": settings.api_key}
        if settings.base_url:
            kwargs["base_url"] = settings.base_url
        self._client = AsyncOpenAI(**kwargs)
        self.model = settings.model

    async def complete(
        self,
        system: str,
        user: str,
        temperature: float = 0.3,
        max_tokens: int = 1500,
    ) -> str:
        response = await self._client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content.strip()

    async def complete_json(
        self,
        system: str,
        user: str,
        temperature: float = 0.2,
        max_tokens: int = 1500,
    ) -> dict:
        """Call LLM and parse JSON response. Strips markdown fences if present."""
        raw = await self.complete(system, user, temperature, max_tokens)
        return _parse_json(raw)


def _parse_json(text: str) -> dict:
    # Strip ```json ... ``` fences
    cleaned = re.sub(r"^```(?:json)?\s*", "", text.strip(), flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"LLM returned invalid JSON: {exc}\n---\n{text}") from exc
