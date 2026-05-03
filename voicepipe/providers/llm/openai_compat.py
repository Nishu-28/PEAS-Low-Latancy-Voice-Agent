"""OpenAI-compatible LLM provider (works with OpenAI, Azure, local servers)."""
from __future__ import annotations

import logging
from typing import AsyncIterator

import httpx

from voicepipe.providers.llm.base import LLMChunk, LLMProvider

log = logging.getLogger("voicepipe.llm.openai")

PRICING = {
    "gpt-4o-mini": (0.15e-6, 0.60e-6),
    "gpt-4o": (2.50e-6, 10.0e-6),
    "gpt-4.1-mini": (0.40e-6, 1.60e-6),
    "gpt-4.1-nano": (0.10e-6, 0.40e-6),
}


class OpenAILLM(LLMProvider):
    """Streaming LLM via any OpenAI-compatible API."""

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "gpt-4o-mini",
        base_url: str = "https://api.openai.com/v1",
    ):
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._http = httpx.AsyncClient(timeout=30)

    @property
    def name(self) -> str:
        return "openai"

    @property
    def model_id(self) -> str:
        return self._model

    def cost_per_token(self) -> tuple[float, float]:
        return PRICING.get(self._model, (0.15e-6, 0.60e-6))

    async def stream(
        self,
        messages: list[dict],
        *,
        temperature: float = 0.6,
        max_tokens: int = 80,
    ) -> AsyncIterator[LLMChunk]:
        import json

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }

        async with self._http.stream(
            "POST",
            f"{self._base_url}/chat/completions",
            json=payload,
            headers=headers,
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                data_str = line[6:]
                if data_str.strip() == "[DONE]":
                    break
                data = json.loads(data_str)
                delta = data["choices"][0].get("delta", {})
                text = delta.get("content", "")
                finish = data["choices"][0].get("finish_reason")
                usage = data.get("usage", {})
                if text or finish:
                    yield LLMChunk(text=text or "", finish_reason=finish, usage=usage)
