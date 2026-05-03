"""Azure Cognitive Services Text-to-Speech provider.

Azure TTS supports 400+ voices across 140+ languages and can run
on-premise via containers for data-sensitive customers.
"""
from __future__ import annotations

import logging
from typing import AsyncIterator

import httpx

from voicepipe.providers.tts.base import TTSConfig, TTSProvider

log = logging.getLogger("voicepipe.tts.azure")

# Azure TTS: $16 / 1M chars (neural) = $0.016 / 1k chars
COST_PER_CHAR = 0.016 / 1000

# Popular neural voices
VOICES = {
    "en-US-JennyNeural": "en-US",
    "en-US-GuyNeural": "en-US",
    "en-US-AriaNeural": "en-US",
    "en-IN-NeerjaNeural": "en-IN",
    "hi-IN-SwaraNeural": "hi-IN",
    "hi-IN-MadhurNeural": "hi-IN",
    "ta-IN-PallaviNeural": "ta-IN",
    "te-IN-ShrutiNeural": "te-IN",
    "kn-IN-SapnaNeural": "kn-IN",
    "ml-IN-SobhanaNeural": "ml-IN",
    "bn-IN-TanishaaNeural": "bn-IN",
    "gu-IN-DhwaniNeural": "gu-IN",
    "mr-IN-AarohiNeural": "mr-IN",
}


class AzureTTS(TTSProvider):
    """TTS via Azure Cognitive Services Speech REST API.

    Supports 400+ neural voices across 140+ languages. Good for
    enterprise customers who need Azure compliance certifications.
    TTFB is typically 200-500ms.
    """

    def __init__(
        self,
        subscription_key: str,
        region: str = "eastus",
        *,
        voice: str = "en-US-JennyNeural",
        sample_rate: int = 24000,
        rate: str = "+0%",
    ):
        self._subscription_key = subscription_key
        self._region = region
        self._voice = voice
        self._rate = rate
        self._config = TTSConfig(
            voice_id=voice,
            model="neural",
            sample_rate=sample_rate,
            encoding="pcm_s16le",
        )
        self._http = httpx.AsyncClient(timeout=30)
        self._token: str | None = None

    @property
    def config(self) -> TTSConfig:
        return self._config

    @property
    def name(self) -> str:
        return "azure"

    def cost_per_character(self) -> float:
        return COST_PER_CHAR

    async def _get_token(self) -> str:
        if self._token:
            return self._token
        resp = await self._http.post(
            f"https://{self._region}.api.cognitive.microsoft.com"
            f"/sts/v1.0/issueToken",
            headers={"Ocp-Apim-Subscription-Key": self._subscription_key},
            content=b"",
        )
        resp.raise_for_status()
        self._token = resp.text
        return self._token

    def _build_ssml(self, text: str) -> str:
        lang = VOICES.get(self._voice, "en-US")
        return (
            f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{lang}">'
            f'<voice name="{self._voice}">'
            f'<prosody rate="{self._rate}">{text}</prosody>'
            f'</voice></speak>'
        )

    async def stream(self, text: str) -> AsyncIterator[bytes]:
        if not text.strip():
            return
        token = await self._get_token()
        ssml = self._build_ssml(text)

        sr = self._config.sample_rate
        output_format = f"raw-{sr // 1000}khz-16bit-mono-pcm"

        async with self._http.stream(
            "POST",
            f"https://{self._region}.tts.speech.microsoft.com"
            f"/cognitiveservices/v1",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/ssml+xml",
                "X-Microsoft-OutputFormat": output_format,
            },
            content=ssml.encode(),
        ) as resp:
            resp.raise_for_status()
            async for chunk in resp.aiter_bytes():
                yield chunk

    async def synthesize(self, text: str) -> bytes:
        audio = bytearray()
        async for chunk in self.stream(text):
            audio.extend(chunk)
        return bytes(audio)

    async def close(self) -> None:
        await self._http.aclose()
