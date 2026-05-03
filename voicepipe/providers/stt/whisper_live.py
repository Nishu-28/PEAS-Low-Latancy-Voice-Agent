"""OpenAI Whisper-compatible streaming STT provider.

Works with any Whisper-compatible server (faster-whisper, whisper.cpp,
Groq Whisper) by accumulating audio chunks and sending them in batches.
"""
from __future__ import annotations

import asyncio
import logging
from typing import AsyncIterator

import httpx

from voicepipe.providers.stt.base import STTEvent, STTEventType, STTProvider

log = logging.getLogger("voicepipe.stt.whisper")

# Groq Whisper: $0.011 / minute
# OpenAI Whisper: $0.006 / minute
COST_PER_MINUTE = {
    "groq": 0.011,
    "openai": 0.006,
}


class WhisperSTT(STTProvider):
    """Pseudo-streaming STT via Whisper-compatible REST APIs.

    Accumulates audio chunks and sends them in batches when silence
    is detected (simple energy-based VAD). Not true streaming —
    latency is higher than Deepgram/AssemblyAI, but useful for
    self-hosted or cost-sensitive deployments.

    Supports:
      - Groq Whisper (fastest): base_url="https://api.groq.com/openai/v1"
      - OpenAI Whisper: base_url="https://api.openai.com/v1"
      - Local faster-whisper: base_url="http://localhost:8000/v1"
    """

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = "https://api.groq.com/openai/v1",
        model: str = "whisper-large-v3-turbo",
        language: str = "en",
        sample_rate_hz: int = 16000,
        chunk_duration_ms: int = 2000,
        silence_threshold: float = 500.0,
    ):
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._language = language
        self._sample_rate_hz = sample_rate_hz
        self._chunk_duration_ms = chunk_duration_ms
        self._silence_threshold = silence_threshold

        self._http = httpx.AsyncClient(timeout=30)
        self._buffer = bytearray()
        self._event_queue: asyncio.Queue[STTEvent] = asyncio.Queue()
        self._closed = False
        self._processor_task: asyncio.Task | None = None

    @property
    def sample_rate(self) -> int:
        return self._sample_rate_hz

    @property
    def name(self) -> str:
        return "whisper"

    async def connect(self) -> None:
        self._closed = False
        self._processor_task = asyncio.create_task(self._process_loop())
        log.info("whisper STT connected: model=%s url=%s", self._model, self._base_url)

    async def feed_audio(self, chunk: bytes) -> None:
        if not self._closed:
            self._buffer.extend(chunk)

    async def _process_loop(self) -> None:
        """Periodically check buffer and transcribe when enough audio is collected."""
        chunk_bytes = int(self._sample_rate_hz * 2 * self._chunk_duration_ms / 1000)

        try:
            while not self._closed:
                if len(self._buffer) >= chunk_bytes:
                    audio_data = bytes(self._buffer[:chunk_bytes])
                    self._buffer = self._buffer[chunk_bytes:]

                    if self._has_speech(audio_data):
                        text = await self._transcribe(audio_data)
                        if text:
                            await self._event_queue.put(STTEvent(
                                type=STTEventType.SPEECH_ENDED,
                                text=text,
                                is_final=True,
                                language=self._language,
                            ))
                else:
                    await asyncio.sleep(0.05)
        except asyncio.CancelledError:
            pass

    def _has_speech(self, audio: bytes) -> bool:
        """Simple energy-based VAD to skip silence."""
        import struct
        samples = struct.unpack(f"<{len(audio)//2}h", audio)
        energy = sum(abs(s) for s in samples) / len(samples)
        return energy > self._silence_threshold

    async def _transcribe(self, audio: bytes) -> str:
        """Send audio to Whisper API and return transcription."""
        import io
        import wave

        # Wrap raw PCM in WAV container
        wav_buf = io.BytesIO()
        with wave.open(wav_buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(self._sample_rate_hz)
            wf.writeframes(audio)
        wav_bytes = wav_buf.getvalue()

        try:
            resp = await self._http.post(
                f"{self._base_url}/audio/transcriptions",
                headers={"Authorization": f"Bearer {self._api_key}"},
                files={"file": ("audio.wav", wav_bytes, "audio/wav")},
                data={"model": self._model, "language": self._language},
            )
            resp.raise_for_status()
            return resp.json().get("text", "").strip()
        except Exception as e:
            log.error("whisper transcription failed: %s", e)
            return ""

    async def events(self) -> AsyncIterator[STTEvent]:
        while not self._closed:
            try:
                evt = await asyncio.wait_for(self._event_queue.get(), timeout=0.1)
                yield evt
            except asyncio.TimeoutError:
                continue

    async def close(self) -> None:
        self._closed = True
        if self._processor_task:
            self._processor_task.cancel()
            try:
                await self._processor_task
            except asyncio.CancelledError:
                pass
        await self._http.aclose()
        log.info("whisper STT closed")
