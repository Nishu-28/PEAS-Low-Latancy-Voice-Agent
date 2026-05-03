"""Sarvam AI Bulbul TTS provider — native Indian language voices."""
from __future__ import annotations

import base64
import logging
from typing import AsyncIterator

import httpx

from voicepipe.providers.tts.base import TTSConfig, TTSProvider

log = logging.getLogger("voicepipe.tts.sarvam")

API_URL = "https://api.sarvam.ai/text-to-speech"

# ~$0.00036 / 1k characters (INR 30 / 10k chars)
COST_PER_CHAR = 0.00036 / 1000


class SarvamTTS(TTSProvider):
    """TTS via Sarvam AI Bulbul — native Indian language voices.

    Sarvam's API is batch (generates full audio before responding).
    Uses MP3 codec for smallest payload, decoded to PCM for playback.
    Latency is ~200-400ms TTFB depending on text length.
    """

    def __init__(
        self,
        api_key: str,
        *,
        language_code: str = "hi-IN",
        speaker: str = "shubh",
        model: str = "bulbul:v2",
        sample_rate: int = 24000,
        pace: float = 1.15,
    ):
        self._api_key = api_key
        self._language_code = language_code
        self._speaker = speaker
        self._model = model
        self._pace = pace
        self._config = TTSConfig(
            voice_id=speaker,
            language=language_code,
            model=model,
            sample_rate=sample_rate,
            encoding="pcm_s16le",
            speed=pace,
        )
        self._http = httpx.AsyncClient(timeout=30)

    @property
    def config(self) -> TTSConfig:
        return self._config

    @property
    def name(self) -> str:
        return "sarvam"

    def cost_per_character(self) -> float:
        return COST_PER_CHAR

    def _headers(self) -> dict:
        return {
            "api-subscription-key": self._api_key,
            "Content-Type": "application/json",
        }

    def _payload(self, text: str) -> dict:
        return {
            "text": text,
            "target_language_code": self._language_code,
            "model": self._model,
            "speaker": self._speaker,
            "speech_sample_rate": self._config.sample_rate,
            "output_audio_codec": "mp3",
            "pace": self._pace,
        }

    def _decode_mp3(self, mp3_bytes: bytes) -> bytes:
        """Decode MP3 to PCM s16le."""
        import miniaudio
        decoded = miniaudio.decode(
            mp3_bytes,
            output_format=miniaudio.SampleFormat.SIGNED16,
            nchannels=1,
            sample_rate=self._config.sample_rate,
        )
        return bytes(decoded.samples)

    async def stream(self, text: str) -> AsyncIterator[bytes]:
        """Sarvam is batch — 'streaming' yields the full audio as one chunk."""
        pcm = await self.synthesize(text)
        if pcm:
            yield pcm

    async def synthesize(self, text: str) -> bytes:
        if not text.strip():
            return b""
        resp = await self._http.post(
            API_URL,
            json=self._payload(text),
            headers=self._headers(),
        )
        if resp.status_code != 200:
            log.error("sarvam TTS error: %d %s", resp.status_code, resp.text[:200])
            return b""

        data = resp.json()
        audio_b64 = (data.get("audios") or [""])[0]
        if not audio_b64:
            return b""
        mp3_bytes = base64.b64decode(audio_b64)
        return self._decode_mp3(mp3_bytes)

    async def close(self) -> None:
        await self._http.aclose()
