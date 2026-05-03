"""ElevenLabs streaming TTS provider.

ElevenLabs offers the most natural-sounding voices with excellent
streaming support. Higher cost but best quality for premium use cases.
"""
from __future__ import annotations

import logging
from typing import AsyncIterator

import httpx

from voicepipe.providers.tts.base import TTSConfig, TTSProvider

log = logging.getLogger("voicepipe.tts.elevenlabs")

API_URL = "https://api.elevenlabs.io/v1/text-to-speech"

# ElevenLabs pricing varies by tier: ~$0.30 / 1k chars (Creator plan)
COST_PER_CHAR = 0.30 / 1000

# Popular voice IDs
VOICES = {
    "rachel": "21m00Tcm4TlvDq8ikWAM",
    "drew": "29vD33N1CtxCmqQRPOHJ",
    "clyde": "2EiwWnXFnvU5JabPnv8n",
    "paul": "5Q0t7uMcjvnagumLfvZi",
    "domi": "AZnzlk1XvdvUeBnXmlld",
    "bella": "EXAVITQu4vr4xnSDxMaL",
    "antoni": "ErXwobaYiN019PkySvjV",
    "josh": "TxGEqnHWrfWFTfGW9XjX",
    "arnold": "VR6AewLTigWG4xSOukaG",
    "sam": "yoZ06aMxZJJ28mfd3POQ",
}


class ElevenLabsTTS(TTSProvider):
    """Streaming TTS via ElevenLabs API.

    Produces the most natural-sounding speech. Supports streaming
    with ~200-400ms TTFB. Voice cloning available on paid tiers.
    """

    def __init__(
        self,
        api_key: str,
        *,
        voice_id: str = "21m00Tcm4TlvDq8ikWAM",  # Rachel
        model: str = "eleven_turbo_v2_5",
        sample_rate: int = 24000,
        stability: float = 0.5,
        similarity_boost: float = 0.75,
        style: float = 0.0,
    ):
        self._api_key = api_key
        self._voice_id = voice_id
        self._stability = stability
        self._similarity_boost = similarity_boost
        self._style = style
        self._config = TTSConfig(
            voice_id=voice_id,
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
        return "elevenlabs"

    def cost_per_character(self) -> float:
        return COST_PER_CHAR

    def _headers(self) -> dict:
        return {
            "xi-api-key": self._api_key,
            "Content-Type": "application/json",
        }

    def _url(self) -> str:
        return (
            f"{API_URL}/{self._voice_id}/stream?"
            f"output_format=pcm_{self._config.sample_rate}"
        )

    def _payload(self, text: str) -> dict:
        return {
            "text": text,
            "model_id": self._config.model,
            "voice_settings": {
                "stability": self._stability,
                "similarity_boost": self._similarity_boost,
                "style": self._style,
            },
        }

    async def stream(self, text: str) -> AsyncIterator[bytes]:
        if not text.strip():
            return
        async with self._http.stream(
            "POST", self._url(),
            json=self._payload(text),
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
            json=self._payload(text),
            headers=self._headers(),
        )
        resp.raise_for_status()
        return resp.content

    async def close(self) -> None:
        await self._http.aclose()
