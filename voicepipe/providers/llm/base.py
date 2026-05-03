"""Abstract base for LLM providers."""
from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import AsyncIterator


@dataclass
class LLMChunk:
    text: str = ""
    finish_reason: str | None = None
    usage: dict = field(default_factory=dict)


@dataclass
class LLMUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0


@dataclass
class LLMResponse:
    """Accumulated result after a full streaming completion."""
    text: str = ""
    usage: LLMUsage = field(default_factory=LLMUsage)
    model: str = ""


class LLMProvider(abc.ABC):
    """Streaming LLM provider.

    Designed for low-latency voice: short max_tokens, high temperature,
    streaming output so TTS can start on the first sentence.
    """

    @abc.abstractmethod
    async def stream(
        self,
        messages: list[dict],
        *,
        temperature: float = 0.6,
        max_tokens: int = 80,
    ) -> AsyncIterator[LLMChunk]:
        """Stream completion chunks for the given message history."""

    @property
    @abc.abstractmethod
    def name(self) -> str:
        """Provider name for logging and billing."""

    @property
    @abc.abstractmethod
    def model_id(self) -> str:
        """Model identifier."""

    @abc.abstractmethod
    def cost_per_token(self) -> tuple[float, float]:
        """Return (input_cost_per_token, output_cost_per_token) in USD."""
