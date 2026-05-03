"""Cartesia Sonic streaming TTS provider."""
from __future__ import annotations

import logging
from typing import AsyncIterator

import httpx

from voicepipe.providers.tts.base import TTSConfig, TTSProvider

log = logging.getLogger("voicepipe.tts.cartesia")

API_URL = "https://api.cartesia.ai/tts/bytes"
API_VERSION = "2024-06-10"

# $0.085 / 1k characters
COST_PER_CHAR = 0.085 / 1000


class CartesiaTTS(TTSProvider):
    """Streaming TTS via Cartesia Sonic API.

    Streams raw PCM audio bytes as they're generated — typically
    ~100-150ms time-to-first-byte.
    """

    def __init__(
        self,
        api_key: str,
        *,
        voice_id: str = "a0e99841-438c-4a64-b679-ae501e7d6091",
        model: str = "sonic-2",
        language: str = "en",
        sample_rate: int = 24000,
    ):
        self._api_key = api_key
        self._config = TTSConfig(
            voice_id=voice_id,
            language=language,
            model=model,
            sample_rate=sample_rate,
            encoding="pcm_s16le",
        )
        self._http = httpx.AsyncClient(timeout=30)

    @property
    def config(self) -> TTSConfig:
        return self._config

    @property
    def name(self) -> str:
        return "cartesia"

    def cost_per_character(self) -> float:
        return COST_PER_CHAR

    def _headers(self) -> dict:
        return {
            "X-API-Key": self._api_key,
            "Cartesia-Version": API_VERSION,
            "Content-Type": "application/json",
        }

    def _payload(self, text: str) -> dict:
        return {
            "model_id": self._config.model,
            "transcript": text,
            "voice": {"mode": "id", "id": self._config.voice_id},
            "output_format": {
                "container": "raw",
                "encoding": self._config.encoding,
                "sample_rate": self._config.sample_rate,
            },
            "language": self._config.language,
        }

    async def stream(self, text: str) -> AsyncIterator[bytes]:
        if not text.strip():
            return
        async with self._http.stream(
            "POST", API_URL,
            json=self._payload(text),
            headers=self._headers(),
        ) as resp:
            resp.raise_for_status()
            async for block in resp.aiter_bytes():
                yield block

    async def synthesize(self, text: str) -> bytes:
        if not text.strip():
            return b""
        resp = await self._http.post(
            API_URL,
            json=self._payload(text),
            headers=self._headers(),
        )
        resp.raise_for_status()
        return resp.content

    async def close(self) -> None:
        await self._http.aclose()
