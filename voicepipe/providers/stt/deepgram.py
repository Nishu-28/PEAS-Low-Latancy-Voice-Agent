"""Deepgram Nova-3 streaming STT provider."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import AsyncIterator

import websockets

from voicepipe.providers.stt.base import STTEvent, STTEventType, STTProvider

log = logging.getLogger("voicepipe.stt.deepgram")

# Deepgram Nova-3: $0.0043 / minute (pay-as-you-go)
COST_PER_MINUTE = 0.0043


class DeepgramSTT(STTProvider):
    """Streaming STT via Deepgram Nova-3 WebSocket API.

    Maintains a persistent WebSocket connection for the session lifetime.
    Audio is pushed via feed_audio(); transcription events are yielded
    from events().
    """

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "nova-3",
        language: str = "en",
        sample_rate_hz: int = 16000,
        endpointing_ms: int = 300,
        utterance_end_ms: int = 1000,
        smart_format: bool = True,
        interim_results: bool = True,
    ):
        self._api_key = api_key
        self._model = model
        self._language = language
        self._sample_rate_hz = sample_rate_hz
        self._endpointing_ms = endpointing_ms
        self._utterance_end_ms = utterance_end_ms
        self._smart_format = smart_format
        self._interim_results = interim_results

        self._ws: websockets.WebSocketClientProtocol | None = None
        self._event_queue: asyncio.Queue[STTEvent] = asyncio.Queue()
        self._reader_task: asyncio.Task | None = None
        self._closed = False

    @property
    def sample_rate(self) -> int:
        return self._sample_rate_hz

    @property
    def name(self) -> str:
        return "deepgram"

    def _build_url(self) -> str:
        return (
            f"wss://api.deepgram.com/v1/listen?"
            f"model={self._model}"
            f"&encoding=linear16&sample_rate={self._sample_rate_hz}&channels=1"
            f"&language={self._language}"
            f"&interim_results={'true' if self._interim_results else 'false'}"
            f"&endpointing={self._endpointing_ms}"
            f"&utterance_end_ms={self._utterance_end_ms}"
            f"&smart_format={'true' if self._smart_format else 'false'}"
            f"&punctuate=true&vad_events=true"
        )

    async def connect(self) -> None:
        url = self._build_url()
        headers = {"Authorization": f"Token {self._api_key}"}
        try:
            self._ws = await websockets.connect(url, additional_headers=headers)
        except TypeError:
            self._ws = await websockets.connect(url, extra_headers=headers)
        self._closed = False
        self._reader_task = asyncio.create_task(self._read_loop())
        log.info("deepgram connected: model=%s lang=%s", self._model, self._language)

    async def feed_audio(self, chunk: bytes) -> None:
        if self._ws and not self._closed:
            try:
                await self._ws.send(chunk)
            except Exception:
                log.warning("deepgram send failed, connection may be closed")

    async def feed_silence(self, duration_ms: int = 50) -> None:
        """Push silence frames to keep the connection alive."""
        n_bytes = int(self._sample_rate_hz * 2 * duration_ms / 1000)
        await self.feed_audio(bytes(n_bytes))

    async def _read_loop(self) -> None:
        try:
            async for msg in self._ws:
                data = json.loads(msg)
                msg_type = data.get("type")

                if msg_type == "Results":
                    alt = (data.get("channel", {}).get("alternatives") or [{}])[0]
                    text = (alt.get("transcript") or "").strip()
                    confidence = alt.get("confidence", 0.0)

                    if text:
                        if data.get("speech_final"):
                            evt = STTEvent(
                                type=STTEventType.SPEECH_ENDED,
                                text=text,
                                confidence=confidence,
                                language=self._language,
                                is_final=True,
                            )
                        elif data.get("is_final"):
                            evt = STTEvent(
                                type=STTEventType.FINAL,
                                text=text,
                                confidence=confidence,
                                language=self._language,
                                is_final=True,
                            )
                        else:
                            evt = STTEvent(
                                type=STTEventType.INTERIM,
                                text=text,
                                confidence=confidence,
                                language=self._language,
                            )
                        await self._event_queue.put(evt)

                    elif data.get("speech_final"):
                        await self._event_queue.put(
                            STTEvent(type=STTEventType.SPEECH_ENDED, is_final=True)
                        )

                elif msg_type == "UtteranceEnd":
                    await self._event_queue.put(
                        STTEvent(type=STTEventType.UTTERANCE_END)
                    )

                elif msg_type == "SpeechStarted":
                    await self._event_queue.put(
                        STTEvent(type=STTEventType.SPEECH_STARTED)
                    )

        except websockets.exceptions.ConnectionClosed:
            log.info("deepgram websocket closed")
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception("deepgram reader error")

    async def events(self) -> AsyncIterator[STTEvent]:
        while not self._closed:
            try:
                evt = await asyncio.wait_for(self._event_queue.get(), timeout=0.1)
                yield evt
            except asyncio.TimeoutError:
                continue

    async def close(self) -> None:
        self._closed = True
        if self._reader_task:
            self._reader_task.cancel()
            try:
                await self._reader_task
            except asyncio.CancelledError:
                pass
        if self._ws:
            try:
                await self._ws.close()
            except Exception:
                pass
        log.info("deepgram closed")
