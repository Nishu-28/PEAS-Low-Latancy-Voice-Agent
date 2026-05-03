"""Azure Cognitive Services Speech-to-Text provider."""
from __future__ import annotations

import asyncio
import logging
from typing import AsyncIterator

from voicepipe.providers.stt.base import STTEvent, STTEventType, STTProvider

log = logging.getLogger("voicepipe.stt.azure")

# Azure STT: $1.00 / hour = ~$0.0167 / minute (standard tier)
COST_PER_MINUTE = 0.0167


class AzureSpeechSTT(STTProvider):
    """STT via Azure Cognitive Services Speech SDK.

    Requires: pip install azure-cognitiveservices-speech

    Azure Speech offers excellent multilingual support and can run
    on-premise for data-sensitive customers.
    """

    def __init__(
        self,
        subscription_key: str,
        region: str = "eastus",
        *,
        language: str = "en-US",
        sample_rate_hz: int = 16000,
    ):
        self._subscription_key = subscription_key
        self._region = region
        self._language = language
        self._sample_rate_hz = sample_rate_hz

        self._recognizer = None
        self._push_stream = None
        self._event_queue: asyncio.Queue[STTEvent] = asyncio.Queue()
        self._closed = False
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def sample_rate(self) -> int:
        return self._sample_rate_hz

    @property
    def name(self) -> str:
        return "azure"

    async def connect(self) -> None:
        import azure.cognitiveservices.speech as speechsdk

        self._loop = asyncio.get_event_loop()

        audio_format = speechsdk.audio.AudioStreamFormat(
            samples_per_second=self._sample_rate_hz,
            bits_per_sample=16,
            channels=1,
        )
        self._push_stream = speechsdk.audio.PushAudioInputStream(stream_format=audio_format)
        audio_config = speechsdk.audio.AudioConfig(stream=self._push_stream)

        speech_config = speechsdk.SpeechConfig(
            subscription=self._subscription_key,
            region=self._region,
        )
        speech_config.speech_recognition_language = self._language

        self._recognizer = speechsdk.SpeechRecognizer(
            speech_config=speech_config,
            audio_config=audio_config,
        )

        def on_recognizing(evt):
            text = evt.result.text.strip()
            if text:
                self._loop.call_soon_threadsafe(
                    self._event_queue.put_nowait,
                    STTEvent(type=STTEventType.INTERIM, text=text),
                )

        def on_recognized(evt):
            text = evt.result.text.strip()
            if text:
                self._loop.call_soon_threadsafe(
                    self._event_queue.put_nowait,
                    STTEvent(type=STTEventType.SPEECH_ENDED, text=text, is_final=True),
                )

        def on_session_stopped(evt):
            log.info("azure speech session stopped")

        self._recognizer.recognizing.connect(on_recognizing)
        self._recognizer.recognized.connect(on_recognized)
        self._recognizer.session_stopped.connect(on_session_stopped)

        self._recognizer.start_continuous_recognition()
        self._closed = False
        log.info("azure speech connected: lang=%s region=%s", self._language, self._region)

    async def feed_audio(self, chunk: bytes) -> None:
        if self._push_stream and not self._closed:
            self._push_stream.write(chunk)

    async def events(self) -> AsyncIterator[STTEvent]:
        while not self._closed:
            try:
                evt = await asyncio.wait_for(self._event_queue.get(), timeout=0.1)
                yield evt
            except asyncio.TimeoutError:
                continue

    async def close(self) -> None:
        self._closed = True
        if self._recognizer:
            self._recognizer.stop_continuous_recognition()
        if self._push_stream:
            self._push_stream.close()
        log.info("azure speech closed")
