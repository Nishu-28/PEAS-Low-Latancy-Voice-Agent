"""WebSocket transport — serves the pipeline over a WebSocket connection.

Compatible with both FastAPI WebSocket and the `websockets` library.
Clients connect, send audio frames, and receive events + audio back.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from typing import Protocol, runtime_checkable

from voicepipe.core.pipeline import (
    AgentAudioEvent,
    AgentTextEvent,
    PipelineConfig,
    PipelineEvent,
    TranscriptEvent,
    TurnCompleteEvent,
    VoicePipeline,
    ErrorEvent,
)
from voicepipe.providers.llm.base import LLMProvider
from voicepipe.providers.stt.base import STTProvider
from voicepipe.providers.tts.base import TTSProvider

log = logging.getLogger("voicepipe.transport.ws")


# ── WebSocket adapter ──────────────────────────────────────────────────────

@runtime_checkable
class WSAdapter(Protocol):
    """Minimal WebSocket interface used by WebSocketSession."""
    async def recv(self) -> str | bytes: ...
    async def send_text(self, data: str) -> None: ...


class FastAPIWSAdapter:
    """Adapts a FastAPI WebSocket to the WSAdapter interface."""

    def __init__(self, ws):
        self._ws = ws
        self._closed = False

    async def recv(self) -> str | bytes:
        msg = await self._ws.receive()
        if msg["type"] == "websocket.receive":
            return msg.get("text") or msg.get("bytes", b"")
        if msg["type"] == "websocket.disconnect":
            self._closed = True
            raise StopAsyncIteration("client disconnected")
        return ""

    async def send_text(self, data: str) -> None:
        if not self._closed:
            await self._ws.send_text(data)


class RawWSAdapter:
    """Adapts a `websockets` library connection to WSAdapter."""

    def __init__(self, ws):
        self._ws = ws

    async def recv(self) -> str | bytes:
        return await self._ws.recv()

    async def send_text(self, data: str) -> None:
        await self._ws.send(data)


def wrap_ws(ws) -> WSAdapter:
    """Auto-detect WebSocket type and wrap it."""
    # FastAPI WebSocket has send_text as a method
    if hasattr(ws, "send_text") and hasattr(ws, "receive"):
        return FastAPIWSAdapter(ws)
    # websockets library has send/recv
    if hasattr(ws, "send") and hasattr(ws, "recv"):
        return RawWSAdapter(ws)
    raise TypeError(f"unsupported WebSocket type: {type(ws)}")


# ── Session ────────────────────────────────────────────────────────────────

class WebSocketSession:
    """Manages one WebSocket client's voice pipeline session.

    Protocol (JSON messages):

    Client -> Server:
        {"type": "audio", "data": "<base64 PCM s16le>"}
        Binary frames (raw PCM bytes — preferred for performance)
        {"type": "config", "system_prompt": "..."}
        {"type": "say", "text": "..."}
        {"type": "ping"}

    Server -> Client:
        {"type": "transcript", "text": "...", "is_final": bool}
        {"type": "agent_text", "text": "...", "is_complete": bool}
        {"type": "agent_audio", "data": "<base64 PCM s16le>", "sample_rate": int}
        {"type": "turn_complete", "turn": {...}}
        {"type": "error", "error": "...", "stage": "..."}
        {"type": "session_started", "session_id": "..."}
        {"type": "pong"}
    """

    def __init__(
        self,
        ws,
        stt: STTProvider,
        llm: LLMProvider,
        tts: TTSProvider,
        config: PipelineConfig,
    ):
        self._ws = wrap_ws(ws)
        self._pipeline = VoicePipeline(stt=stt, llm=llm, tts=tts, config=config)
        self._pipeline.on_event(self._on_event)
        self._pipeline.on_audio(self._on_audio)

    @property
    def session_id(self) -> str:
        return self._pipeline.session_id

    async def run(self) -> None:
        """Run the session until the WebSocket closes."""
        await self._send({"type": "session_started", "session_id": self.session_id})
        await self._pipeline.start()

        try:
            while True:
                try:
                    message = await self._ws.recv()
                except (StopAsyncIteration, Exception) as e:
                    log.info("session %s: ws closed (%s)", self.session_id, type(e).__name__)
                    break

                if isinstance(message, bytes):
                    await self._pipeline.feed_audio(message)
                    continue

                if not message:
                    continue

                try:
                    data = json.loads(message)
                except json.JSONDecodeError:
                    continue

                msg_type = data.get("type")

                if msg_type == "audio":
                    audio = base64.b64decode(data["data"])
                    await self._pipeline.feed_audio(audio)

                elif msg_type == "config":
                    if "system_prompt" in data:
                        self._pipeline.update_system_prompt(data["system_prompt"])

                elif msg_type == "say":
                    await self._pipeline.say(data.get("text", ""))

                elif msg_type == "ping":
                    await self._send({"type": "pong", "timestamp": time.time()})

        finally:
            await self._pipeline.stop()
            log.info(
                "session %s ended: %d turns, $%.4f",
                self.session_id,
                self._pipeline.turn_count,
                self._pipeline._session_cost.total_usd,
            )

    async def _on_event(self, event: PipelineEvent) -> None:
        if isinstance(event, TranscriptEvent):
            await self._send({
                "type": "transcript",
                "text": event.text,
                "is_final": event.is_final,
            })
        elif isinstance(event, AgentTextEvent):
            await self._send({
                "type": "agent_text",
                "text": event.text,
                "is_complete": event.is_complete,
            })
        elif isinstance(event, TurnCompleteEvent) and event.turn:
            await self._send({
                "type": "turn_complete",
                "turn": event.turn.to_dict(),
            })
        elif isinstance(event, ErrorEvent):
            await self._send({
                "type": "error",
                "error": event.error,
                "stage": event.stage,
            })

    async def _on_audio(self, chunk: bytes) -> None:
        await self._send({
            "type": "agent_audio",
            "data": base64.b64encode(chunk).decode(),
            "sample_rate": self._pipeline.tts.config.sample_rate,
        })

    async def _send(self, data: dict) -> None:
        try:
            await self._ws.send_text(json.dumps(data))
        except Exception:
            pass
