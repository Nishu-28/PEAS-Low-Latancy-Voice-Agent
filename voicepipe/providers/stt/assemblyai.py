"""AssemblyAI real-time STT provider."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import AsyncIterator

import websockets

from voicepipe.providers.stt.base import STTEvent, STTEventType, STTProvider

log = logging.getLogger("voicepipe.stt.assemblyai")

# AssemblyAI: $0.65 / hour = ~$0.0108 / minute
COST_PER_MINUTE = 0.0108

WS_URL = "wss://api.assemblyai.com/v2/realtime/ws"


class AssemblyAISTT(STTProvider):
    """Streaming STT via AssemblyAI real-time WebSocket API.

    Good alternative to Deepgram with strong punctuation and
    formatting. Supports English and several other languages.
    """

    def __init__(
        self,
        api_key: str,
        *,
        sample_rate_hz: int = 16000,
        word_boost: list[str] | None = None,
        encoding: str = "pcm_s16le",
    ):
        self._api_key = api_key
        self._sample_rate_hz = sample_rate_hz
        self._word_boost = word_boost or []
        self._encoding = encoding

        self._ws: websockets.WebSocketClientProtocol | None = None
        self._event_queue: asyncio.Queue[STTEvent] = asyncio.Queue()
        self._reader_task: asyncio.Task | None = None
        self._closed = False

    @property
    def sample_rate(self) -> int:
        return self._sample_rate_hz

    @property
    def name(self) -> str:
        return "assemblyai"

    async def connect(self) -> None:
        params = f"?sample_rate={self._sample_rate_hz}&encoding={self._encoding}"
        if self._word_boost:
            import urllib.parse
            boost = urllib.parse.quote(json.dumps(self._word_boost))
            params += f"&word_boost={boost}"

        headers = {"Authorization": self._api_key}
        try:
            self._ws = await websockets.connect(
                WS_URL + params, additional_headers=headers
            )
        except TypeError:
            self._ws = await websockets.connect(
                WS_URL + params, extra_headers=headers
            )
        self._closed = False
        self._reader_task = asyncio.create_task(self._read_loop())
        log.info("assemblyai connected: sr=%d", self._sample_rate_hz)

    async def feed_audio(self, chunk: bytes) -> None:
        if self._ws and not self._closed:
            import base64
            payload = json.dumps({"audio_data": base64.b64encode(chunk).decode()})
            try:
                await self._ws.send(payload)
            except Exception:
                log.warning("assemblyai send failed")

    async def _read_loop(self) -> None:
        try:
            async for msg in self._ws:
                data = json.loads(msg)
                msg_type = data.get("message_type")

                if msg_type == "PartialTranscript":
                    text = (data.get("text") or "").strip()
                    if text:
                        await self._event_queue.put(STTEvent(
                            type=STTEventType.INTERIM,
                            text=text,
                            confidence=data.get("confidence", 0.0),
                        ))

                elif msg_type == "FinalTranscript":
                    text = (data.get("text") or "").strip()
                    if text:
                        await self._event_queue.put(STTEvent(
                            type=STTEventType.SPEECH_ENDED,
                            text=text,
                            confidence=data.get("confidence", 0.0),
                            is_final=True,
                        ))

                elif msg_type == "SessionBegins":
                    log.info("assemblyai session started: %s", data.get("session_id"))

                elif msg_type == "SessionTerminated":
                    log.info("assemblyai session terminated")
                    break

        except websockets.exceptions.ConnectionClosed:
            log.info("assemblyai websocket closed")
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception("assemblyai reader error")

    async def events(self) -> AsyncIterator[STTEvent]:
        while not self._closed:
            try:
                evt = await asyncio.wait_for(self._event_queue.get(), timeout=0.1)
                yield evt
            except asyncio.TimeoutError:
                continue

    async def close(self) -> None:
        self._closed = True
        if self._ws:
            try:
                await self._ws.send(json.dumps({"terminate_session": True}))
                await asyncio.sleep(0.1)
                await self._ws.close()
            except Exception:
                pass
        if self._reader_task:
            self._reader_task.cancel()
            try:
                await self._reader_task
            except asyncio.CancelledError:
                pass
        log.info("assemblyai closed")
