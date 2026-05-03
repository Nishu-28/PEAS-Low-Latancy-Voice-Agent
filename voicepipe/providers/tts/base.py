"""Abstract base for Text-to-Speech providers."""
from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import AsyncIterator


@dataclass
class TTSConfig:
    voice_id: str = ""
    language: str = "en"
    model: str = ""
    sample_rate: int = 24000
    encoding: str = "pcm_s16le"
    speed: float = 1.0


class TTSProvider(abc.ABC):
    """Streaming text-to-speech provider.

    Returns raw PCM s16le audio bytes as an async iterator for
    immediate playback — no waiting for the full audio to generate.
    """

    @abc.abstractmethod
    async def stream(self, text: str) -> AsyncIterator[bytes]:
        """Stream PCM audio bytes for the given text."""

    @abc.abstractmethod
    async def synthesize(self, text: str) -> bytes:
        """Generate full audio for the given text (batch mode)."""

    @property
    @abc.abstractmethod
    def config(self) -> TTSConfig:
        """Current TTS configuration."""

    @property
    @abc.abstractmethod
    def name(self) -> str:
        """Provider name for logging and billing."""

    @abc.abstractmethod
    def cost_per_character(self) -> float:
        """Return cost per character in USD."""
