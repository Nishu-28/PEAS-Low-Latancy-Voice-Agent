"""Deepgram Aura streaming TTS provider.

Deepgram Aura is a low-latency TTS from the same vendor as the STT,
enabling tighter integration and potentially lower network hops.
"""
from __future__ import annotations

import logging
from typing import AsyncIterator

import httpx

from voicepipe.providers.tts.base import TTSConfig, TTSProvider

log = logging.getLogger("voicepipe.tts.deepgram")

API_URL = "https://api.deepgram.com/v1/speak"

# Deepgram Aura: $0.0135 / 1k chars
COST_PER_CHAR = 0.0135 / 1000

VOICES = {
    "asteria": "aura-asteria-en",
    "luna": "aura-luna-en",
    "stella": "aura-stella-en",
    "athena": "aura-athena-en",
    "hera": "aura-hera-en",
    "orion": "aura-orion-en",
    "arcas": "aura-arcas-en",
    "perseus": "aura-perseus-en",
    "angus": "aura-angus-en",
    "orpheus": "aura-orpheus-en",
    "helios": "aura-helios-en",
    "zeus": "aura-zeus-en",
}


class DeepgramTTS(TTSProvider):
    """Streaming TTS via Deepgram Aura API.

    Very competitive pricing ($0.0135/1k chars) with good quality.
    Pairs well with Deepgram STT for a single-vendor solution.
    TTFB typically ~150-250ms.
    """

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "aura-asteria-en",
        sample_rate: int = 24000,
        encoding: str = "linear16",
    ):
        self._api_key = api_key
        self._encoding = encoding
        self._config = TTSConfig(
            voice_id=model,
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
        return "deepgram-tts"

    def cost_per_character(self) -> float:
        return COST_PER_CHAR

    def _headers(self) -> dict:
        return {
            "Authorization": f"Token {self._api_key}",
            "Content-Type": "application/json",
        }

    def _url(self) -> str:
        return (
            f"{API_URL}?"
            f"model={self._config.model}"
            f"&encoding={self._encoding}"
            f"&sample_rate={self._config.sample_rate}"
            f"&container=none"
        )

    async def stream(self, text: str) -> AsyncIterator[bytes]:
        if not text.strip():
            return
        async with self._http.stream(
            "POST", self._url(),
            json={"text": text},
            headers=self._headers(),
        ) as resp:
            resp.raise_for_status()
            async for chunk in resp.aiter_bytes():
                yield chunk

    async def synthesize(self, text: str) -> bytes:
        if not text.strip():
            return b""
        resp = await self._http.post(
            self._url(),
            json={"text": text},
            headers=self._headers(),
        )
        resp.raise_for_status()
        return resp.content

    async def close(self) -> None:
        await self._http.aclose()
