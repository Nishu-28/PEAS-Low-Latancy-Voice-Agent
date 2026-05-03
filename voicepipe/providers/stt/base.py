"""Abstract base for Speech-to-Text providers."""
from __future__ import annotations

import abc
from dataclasses import dataclass, field
from enum import Enum
from typing import AsyncIterator


class STTEventType(str, Enum):
    INTERIM = "interim"
    FINAL = "final"
    SPEECH_STARTED = "speech_started"
    SPEECH_ENDED = "speech_ended"
    UTTERANCE_END = "utterance_end"


@dataclass
class STTEvent:
    type: STTEventType
    text: str = ""
    confidence: float = 0.0
    language: str = ""
    is_final: bool = False
    metadata: dict = field(default_factory=dict)


class STTProvider(abc.ABC):
    """Streaming speech-to-text provider.

    Lifecycle:
        1. connect() — open a persistent streaming session
        2. feed_audio(chunk) — push PCM audio frames
        3. async iterate events() — yields STTEvent as transcription arrives
        4. close() — tear down the session
    """

    @abc.abstractmethod
    async def connect(self) -> None: ...

    @abc.abstractmethod
    async def feed_audio(self, chunk: bytes) -> None:
        """Push a chunk of PCM s16le audio at the configured sample rate."""

    @abc.abstractmethod
    def events(self) -> AsyncIterator[STTEvent]:
        """Yield transcription events as they arrive."""

    @abc.abstractmethod
    async def close(self) -> None: ...

    @property
    @abc.abstractmethod
    def sample_rate(self) -> int:
        """Expected input sample rate in Hz."""

    @property
    @abc.abstractmethod
    def name(self) -> str:
        """Provider name for logging and billing."""
