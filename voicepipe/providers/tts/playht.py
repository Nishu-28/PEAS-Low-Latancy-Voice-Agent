"""PlayHT streaming TTS provider.

PlayHT offers ultra-realistic voices with very low latency streaming.
Their PlayHT 2.0 turbo model targets sub-300ms TTFB.
"""
from __future__ import annotations

import logging
from typing import AsyncIterator

import httpx

from voicepipe.providers.tts.base import TTSConfig, TTSProvider

log = logging.getLogger("voicepipe.tts.playht")

API_URL = "https://api.play.ht/api/v2/tts/stream"

# PlayHT: ~$0.05 / 1k chars (Creator plan)
COST_PER_CHAR = 0.05 / 1000


class PlayHTTTS(TTSProvider):
    """Streaming TTS via PlayHT API.

    PlayHT 2.0 turbo model offers sub-300ms TTFB with natural voices.
    Good balance of quality and speed.
    """

    def __init__(
        self,
        api_key: str,
        user_id: str,
        *,
        voice: str = "s3://voice-cloning-zero-shot/775ae416-49bb-4fb6-bd45-740f205d20a1/jennifersaad/manifest.json",
        model: str = "PlayHT2.0-turbo",
        sample_rate: int = 24000,
        speed: float = 1.0,
    ):
        self._api_key = api_key
        self._user_id = user_id
        self._speed = speed
        self._config = TTSConfig(
            voice_id=voice,
            model=model,
            sample_rate=sample_rate,
            encoding="pcm_s16le",
            speed=speed,
        )
        self._http = httpx.AsyncClient(timeout=30)

    @property
    def config(self) -> TTSConfig:
        return self._config

    @property
    def name(self) -> str:
        return "playht"

    def cost_per_character(self) -> float:
        return COST_PER_CHAR

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "X-User-ID": self._user_id,
            "Content-Type": "application/json",
            "Accept": "audio/raw",
        }

    def _payload(self, text: str) -> dict:
        return {
            "text": text,
            "voice": self._config.voice_id,
            "voice_engine": self._config.model,
            "output_format": "raw",
            "sample_rate": self._config.sample_rate,
            "speed": self._speed,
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
            async for chunk in resp.aiter_bytes():
                yield chunk

    async def synthesize(self, text: str) -> bytes:
        if not text.strip():
            return b""
        audio = bytearray()
        async for chunk in self.stream(text):
            audio.extend(chunk)
        return bytes(audio)

    async def close(self) -> None:
        await self._http.aclose()
