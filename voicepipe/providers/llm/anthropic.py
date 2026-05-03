"""Anthropic Claude LLM provider."""
from __future__ import annotations

import logging
from typing import AsyncIterator

from voicepipe.providers.llm.base import LLMChunk, LLMProvider

log = logging.getLogger("voicepipe.llm.anthropic")

PRICING = {
    "claude-sonnet-4-6": (3.0e-6, 15.0e-6),
    "claude-haiku-4-5-20251001": (0.80e-6, 4.0e-6),
    "claude-opus-4-6": (15.0e-6, 75.0e-6),
}


class AnthropicLLM(LLMProvider):
    """Streaming LLM via Anthropic Messages API.

    Claude excels at nuanced conversation, instruction following,
    and multilingual output. Higher latency than Groq but significantly
    better quality for complex agent behaviors.

    Best for: high-stakes conversations (sales, medical, legal)
    where response quality matters more than raw speed.
    """

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "claude-haiku-4-5-20251001",
    ):
        self._api_key = api_key
        self._model = model

        import anthropic
        self._client = anthropic.AsyncAnthropic(api_key=api_key)

    @property
    def name(self) -> str:
        return "anthropic"

    @property
    def model_id(self) -> str:
        return self._model

    def cost_per_token(self) -> tuple[float, float]:
        return PRICING.get(self._model, (3.0e-6, 15.0e-6))

    async def stream(
        self,
        messages: list[dict],
        *,
        temperature: float = 0.6,
        max_tokens: int = 80,
    ) -> AsyncIterator[LLMChunk]:
        # Separate system message from conversation
        system_text = ""
        conv_messages = []
        for m in messages:
            if m["role"] == "system":
                system_text = m["content"]
            else:
                conv_messages.append({"role": m["role"], "content": m["content"]})

        # Anthropic requires: starts with user, alternating roles
        if not conv_messages or conv_messages[0]["role"] != "user":
            conv_messages.insert(0, {"role": "user", "content": "Hello."})

        # Merge consecutive same-role messages
        merged = [conv_messages[0]]
        for msg in conv_messages[1:]:
            if msg["role"] == merged[-1]["role"]:
                merged[-1]["content"] += "\n" + msg["content"]
            else:
                merged.append(msg)
        conv_messages = merged

        async with self._client.messages.stream(
            model=self._model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system_text,
            messages=conv_messages,
        ) as stream:
            async for text in stream.text_stream:
                if text:
                    yield LLMChunk(text=text)

            # Get final message for usage
            msg = await stream.get_final_message()
            yield LLMChunk(
                text="",
                finish_reason="end_turn",
                usage={
                    "prompt_tokens": msg.usage.input_tokens,
                    "completion_tokens": msg.usage.output_tokens,
                },
            )
