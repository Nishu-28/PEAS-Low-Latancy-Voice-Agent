"""Groq LLM provider — optimized for ultra-low-latency inference."""
from __future__ import annotations

import logging
from typing import AsyncIterator

from groq import AsyncGroq as GroqClient

from voicepipe.providers.llm.base import LLMChunk, LLMProvider

log = logging.getLogger("voicepipe.llm.groq")

# Groq pricing per token (USD)
PRICING = {
    "llama-3.3-70b-versatile": (0.59e-6, 0.79e-6),
    "llama-3.1-70b-versatile": (0.59e-6, 0.79e-6),
    "llama-3.1-8b-instant": (0.05e-6, 0.08e-6),
    "mixtral-8x7b-32768": (0.24e-6, 0.24e-6),
    "gemma2-9b-it": (0.20e-6, 0.20e-6),
}


class GroqLLM(LLMProvider):
    """Streaming LLM via Groq's inference API.

    Groq's custom LPU hardware delivers ~100-200ms TTFT, making it
    the fastest option for voice agent pipelines.
    """

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "llama-3.3-70b-versatile",
    ):
        self._api_key = api_key
        self._model = model
        self._client = GroqClient(api_key=api_key)

    @property
    def name(self) -> str:
        return "groq"

    @property
    def model_id(self) -> str:
        return self._model

    def cost_per_token(self) -> tuple[float, float]:
        return PRICING.get(self._model, (0.59e-6, 0.79e-6))

    async def stream(
        self,
        messages: list[dict],
        *,
        temperature: float = 0.6,
        max_tokens: int = 80,
    ) -> AsyncIterator[LLMChunk]:
        stream_resp = await self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
        )
        usage = {}
        async for chunk in stream_resp:
            delta = chunk.choices[0].delta.content or ""
            finish = chunk.choices[0].finish_reason

            # Groq includes usage in x_groq extension
            if hasattr(chunk, "x_groq") and chunk.x_groq and hasattr(chunk.x_groq, "usage") and chunk.x_groq.usage:
                usage = {
                    "prompt_tokens": chunk.x_groq.usage.prompt_tokens,
                    "completion_tokens": chunk.x_groq.usage.completion_tokens,
                }

            if delta or finish:
                yield LLMChunk(
                    text=delta,
                    finish_reason=finish,
                    usage=usage if finish else {},
                )
