"""Abstract base for Voice Activity Detection providers."""
from __future__ import annotations

import abc
from dataclasses import dataclass
from enum import Enum


class VADEventType(str, Enum):
    SPEECH_START = "speech_start"
    SPEECH_END = "speech_end"


@dataclass
class VADEvent:
    type: VADEventType
    timestamp_ms: float = 0.0
    confidence: float = 0.0


class VADProvider(abc.ABC):
    """Voice activity detection provider."""

    @abc.abstractmethod
    async def process(self, chunk: bytes) -> VADEvent | None:
        """Process an audio chunk and return a VAD event if state changed."""

    @abc.abstractmethod
    def reset(self) -> None:
        """Reset internal state for a new utterance."""

    @property
    @abc.abstractmethod
    def name(self) -> str:
        """Provider name."""
