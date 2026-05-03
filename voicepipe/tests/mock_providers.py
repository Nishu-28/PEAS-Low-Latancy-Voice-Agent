"""Mock providers for testing — no API keys needed."""
from __future__ import annotations

import asyncio
import time
from typing import AsyncIterator

from voicepipe.providers.stt.base import STTEvent, STTEventType, STTProvider
from voicepipe.providers.llm.base import LLMChunk, LLMProvider
from voicepipe.providers.tts.base import TTSConfig, TTSProvider


class MockSTT(STTProvider):
    """Mock STT that yields pre-scripted transcripts on demand."""

    def __init__(self, responses: list[str] | None = None):
        self._responses = responses or ["Hello, how are you?"]
        self._idx = 0
        self._connected = False
        self._event_queue: asyncio.Queue[STTEvent] = asyncio.Queue()
        self._closed = False

    @property
    def sample_rate(self) -> int:
        return 16000

    @property
    def name(self) -> str:
        return "mock"

    async def connect(self) -> None:
        self._connected = True
        self._closed = False

    async def feed_audio(self, chunk: bytes) -> None:
        pass  # ignored in mock

    def inject_speech(self, text: str | None = None) -> None:
        """Simulate user speaking. Call from test code."""
        if text is None:
            text = self._responses[self._idx % len(self._responses)]
            self._idx += 1
        self._event_queue.put_nowait(
            STTEvent(type=STTEventType.SPEECH_ENDED, text=text, is_final=True)
        )

    async def events(self) -> AsyncIterator[STTEvent]:
        while not self._closed:
            try:
                evt = await asyncio.wait_for(self._event_queue.get(), timeout=0.1)
                yield evt
            except asyncio.TimeoutError:
                continue

    async def close(self) -> None:
        self._closed = True


class MockLLM(LLMProvider):
    """Mock LLM that returns pre-scripted responses."""

    def __init__(self, responses: list[str] | None = None, delay_ms: float = 10):
        self._responses = responses or ["That sounds great! Tell me more about that."]
        self._idx = 0
        self._delay_ms = delay_ms

    @property
    def name(self) -> str:
        return "mock"

    @property
    def model_id(self) -> str:
        return "mock-v1"

    def cost_per_token(self) -> tuple[float, float]:
        return (0.001e-6, 0.002e-6)

    async def stream(
        self,
        messages: list[dict],
        *,
        temperature: float = 0.6,
        max_tokens: int = 80,
    ) -> AsyncIterator[LLMChunk]:
        text = self._responses[self._idx % len(self._responses)]
        self._idx += 1

        # Simulate streaming delay
        await asyncio.sleep(self._delay_ms / 1000)

        # Stream word by word
        words = text.split()
        for i, word in enumerate(words):
            token = word + (" " if i < len(words) - 1 else "")
            yield LLMChunk(text=token)
            await asyncio.sleep(0.001)

        yield LLMChunk(
            text="",
            finish_reason="stop",
            usage={"prompt_tokens": len(str(messages)) // 4, "completion_tokens": len(words)},
        )


class MockTTS(TTSProvider):
    """Mock TTS that returns fake PCM audio bytes."""

    def __init__(self, delay_ms: float = 10):
        self._delay_ms = delay_ms
        self._config = TTSConfig(
            voice_id="mock-voice",
            model="mock-v1",
            sample_rate=24000,
            encoding="pcm_s16le",
        )
        self.last_text: str = ""

    @property
    def config(self) -> TTSConfig:
        return self._config

    @property
    def name(self) -> str:
        return "mock"

    def cost_per_character(self) -> float:
        return 0.0001

    async def stream(self, text: str) -> AsyncIterator[bytes]:
        self.last_text = text
        if not text.strip():
            return
        await asyncio.sleep(self._delay_ms / 1000)
        # Generate minimal fake PCM: 10ms per chunk, just enough to test the flow
        yield bytes(480)  # 10ms at 24kHz, 16-bit = 480 bytes

    async def synthesize(self, text: str) -> bytes:
        self.last_text = text
        chunks = []
        async for chunk in self.stream(text):
            chunks.append(chunk)
        return b"".join(chunks)
