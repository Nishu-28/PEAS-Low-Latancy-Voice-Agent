"""Cerebras LLM provider — fastest inference available.

Cerebras WSE (Wafer-Scale Engine) delivers the lowest latency of any
cloud LLM provider, often beating Groq on TTFT. OpenAI-compatible API.
"""
from __future__ import annotations

import logging
from typing import AsyncIterator

import httpx

from voicepipe.providers.llm.base import LLMChunk, LLMProvider

log = logging.getLogger("voicepipe.llm.cerebras")

PRICING = {
    "llama-3.3-70b": (0.85e-6, 1.20e-6),
    "llama-3.1-8b": (0.10e-6, 0.10e-6),
}

API_URL = "https://api.cerebras.ai/v1/chat/completions"


class CerebrasLLM(LLMProvider):
    """Streaming LLM via Cerebras inference API.

    Cerebras offers the fastest LLM inference globally (~50-100ms TTFT)
    using their Wafer-Scale Engine. OpenAI-compatible API format.
    """

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "llama-3.3-70b",
    ):
        self._api_key = api_key
        self._model = model
        self._http = httpx.AsyncClient(timeout=30)

    @property
    def name(self) -> str:
        return "cerebras"

    @property
    def model_id(self) -> str:
        return self._model

    def cost_per_token(self) -> tuple[float, float]:
        return PRICING.get(self._model, (0.85e-6, 1.20e-6))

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
            "POST", API_URL, json=payload, headers=headers,
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                data_str = line[6:]
                if data_str.strip() == "[DONE]":
                    break
                data = json.loads(data_str)
                choice = data["choices"][0]
                delta = choice.get("delta", {})
                text = delta.get("content", "")
                finish = choice.get("finish_reason")
                usage = data.get("usage", {})
                if text or finish:
                    yield LLMChunk(
                        text=text or "",
                        finish_reason=finish,
                        usage={
                            "prompt_tokens": usage.get("prompt_tokens", 0),
                            "completion_tokens": usage.get("completion_tokens", 0),
                        } if usage else {},
                    )
