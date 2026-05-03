"""VoicePipeline — the core orchestrator.

Wires STT → LLM → TTS with streaming at every stage, latency tracking,
cost metering, interruption handling, and language-aware provider routing.

This is the main class customers interact with.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import AsyncIterator, Callable, Awaitable

from voicepipe.core.cost import SessionCost
from voicepipe.core.latency import LatencyStats, LatencyTimer
from voicepipe.core.turn import LatencyBreakdown, Turn, TurnCost
from voicepipe.language.router import LanguageRouter
from voicepipe.providers.llm.base import LLMChunk, LLMProvider
from voicepipe.providers.stt.base import STTEvent, STTEventType, STTProvider
from voicepipe.providers.tts.base import TTSProvider

log = logging.getLogger("voicepipe.pipeline")


# ── Event types emitted by the pipeline ─────────────────────────────────────

@dataclass
class PipelineEvent:
    """Base event emitted by VoicePipeline."""
    type: str
    session_id: str = ""
    timestamp: float = field(default_factory=time.time)


@dataclass
class TranscriptEvent(PipelineEvent):
    """User speech transcribed."""
    type: str = "transcript"
    text: str = ""
    is_final: bool = False


@dataclass
class AgentTextEvent(PipelineEvent):
    """Agent generated text (streamed token by token)."""
    type: str = "agent_text"
    text: str = ""
    is_complete: bool = False


@dataclass
class AgentAudioEvent(PipelineEvent):
    """Agent audio chunk ready for playback."""
    type: str = "agent_audio"
    audio: bytes = b""
    sample_rate: int = 24000


@dataclass
class TurnCompleteEvent(PipelineEvent):
    """A full turn (user speech → agent response) completed."""
    type: str = "turn_complete"
    turn: Turn | None = None


@dataclass
class ErrorEvent(PipelineEvent):
    """An error occurred in the pipeline."""
    type: str = "error"
    error: str = ""
    stage: str = ""


# ── Pipeline configuration ──────────────────────────────────────────────────

@dataclass
class PipelineConfig:
    """Tunable parameters for the voice pipeline."""
    system_prompt: str = "You are a helpful voice assistant. Respond concisely."
    language: str = "en"
    allow_interruptions: bool = True
    interrupt_silence_ms: int = 400
    interrupt_min_words: int = 2
    min_endpointing_delay_ms: int = 300
    llm_temperature: float = 0.6
    llm_max_tokens: int = 80
    session_id: str = ""

    def __post_init__(self):
        if not self.session_id:
            self.session_id = str(uuid.uuid4())


# ── Callback types ──────────────────────────────────────────────────────────

EventCallback = Callable[[PipelineEvent], Awaitable[None] | None]
AudioSink = Callable[[bytes], Awaitable[None] | None]


# ── The pipeline ────────────────────────────────────────────────────────────

class VoicePipeline:
    """Orchestrates STT → LLM → TTS with full streaming and latency tracking.

    Usage::

        pipe = VoicePipeline(
            stt=DeepgramSTT(api_key="..."),
            llm=GroqLLM(api_key="..."),
            tts=CartesiaTTS(api_key="..."),
            config=PipelineConfig(
                system_prompt="You are a customer support agent for Acme Corp.",
                language="hi",
            ),
        )

        # Set up audio output
        pipe.on_audio(speaker.write)

        # Set up event handlers
        pipe.on_event(my_event_handler)

        # Start the pipeline
        await pipe.start()

        # Feed audio from microphone
        async for chunk in mic_stream:
            await pipe.feed_audio(chunk)

        # When done
        await pipe.stop()
    """

    def __init__(
        self,
        stt: STTProvider,
        llm: LLMProvider,
        tts: TTSProvider,
        *,
        config: PipelineConfig | None = None,
    ):
        self.stt = stt
        self.llm = llm
        self.tts = tts
        self.config = config or PipelineConfig()

        self._history: list[dict] = [
            {"role": "system", "content": self.config.system_prompt}
        ]
        self._turn_number = 0
        self._muted = False
        self._running = False

        # Tracking
        self._session_cost = SessionCost(session_id=self.config.session_id)
        self._latency_stats = LatencyStats()

        # Callbacks
        self._event_callbacks: list[EventCallback] = []
        self._audio_sinks: list[AudioSink] = []

        # Internal state
        self._listen_task: asyncio.Task | None = None
        self._current_timer: LatencyTimer | None = None

    # ── Public API ──────────────────────────────────────────────────────

    def on_event(self, callback: EventCallback) -> None:
        """Register a callback for pipeline events."""
        self._event_callbacks.append(callback)

    def on_audio(self, sink: AudioSink) -> None:
        """Register an audio output sink (receives PCM s16le bytes)."""
        self._audio_sinks.append(sink)

    async def start(self) -> None:
        """Connect providers and begin listening."""
        await self.stt.connect()
        self._running = True
        self._listen_task = asyncio.create_task(self._listen_loop())
        log.info(
            "pipeline started: session=%s stt=%s llm=%s/%s tts=%s lang=%s",
            self.config.session_id, self.stt.name, self.llm.name,
            self.llm.model_id, self.tts.name, self.config.language,
        )

    async def stop(self) -> None:
        """Shut down the pipeline gracefully."""
        self._running = False
        if self._listen_task:
            self._listen_task.cancel()
            try:
                await self._listen_task
            except asyncio.CancelledError:
                pass
        await self.stt.close()
        log.info("pipeline stopped: session=%s", self.config.session_id)

    async def feed_audio(self, chunk: bytes) -> None:
        """Push audio from the transport into the STT provider."""
        if self._muted:
            # Send silence to keep connection alive
            await self.stt.feed_audio(bytes(len(chunk)))
        else:
            await self.stt.feed_audio(chunk)

    async def say(self, text: str) -> None:
        """Speak a prewritten line (e.g., greeting) without going through LLM."""
        self._muted = True
        self._history.append({"role": "assistant", "content": text})
        await self._emit(AgentTextEvent(
            session_id=self.config.session_id,
            text=text,
            is_complete=True,
        ))
        async for audio_chunk in self.tts.stream(text):
            await self._emit_audio(audio_chunk)
        self._muted = False

    @property
    def session_id(self) -> str:
        return self.config.session_id

    @property
    def cost_summary(self) -> dict:
        return self._session_cost.summary()

    @property
    def latency_summary(self) -> dict:
        return self._latency_stats.summary()

    @property
    def turn_count(self) -> int:
        return self._turn_number

    @property
    def history(self) -> list[dict]:
        return list(self._history)

    def update_system_prompt(self, prompt: str) -> None:
        """Update the system prompt (e.g., for stage transitions)."""
        self._history[0] = {"role": "system", "content": prompt}

    def clear_history(self, keep_system: bool = True) -> None:
        """Clear conversation history."""
        if keep_system and self._history:
            self._history = [self._history[0]]
        else:
            self._history = []

    # ── Internal: listen loop ───────────────────────────────────────────

    async def _listen_loop(self) -> None:
        """Continuously listen for user speech and process turns."""
        try:
            while self._running:
                user_text, timer = await self._wait_for_speech()
                if not user_text:
                    continue
                await self._process_turn(user_text, timer)
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception("listen loop error")

    async def _wait_for_speech(self) -> tuple[str, LatencyTimer]:
        """Wait for a complete user utterance from the STT stream."""
        timer = LatencyTimer()
        final_text = ""
        last_final = ""
        last_interim = ""
        armed = False

        async for evt in self.stt.events():
            if not self._running:
                break

            if evt.type == STTEventType.INTERIM:
                armed = True
                last_interim = evt.text
                await self._emit(TranscriptEvent(
                    session_id=self.config.session_id,
                    text=evt.text,
                    is_final=False,
                ))

            elif evt.type == STTEventType.FINAL:
                armed = True
                last_final = evt.text

            elif evt.type == STTEventType.SPEECH_ENDED:
                # Accept if armed (had interim results) OR if event carries text
                if armed or evt.text:
                    final_text = evt.text or last_final or last_interim
                    timer.mark("speech_end")
                    break

            elif evt.type == STTEventType.UTTERANCE_END:
                if armed and (last_final or last_interim):
                    final_text = last_final or last_interim
                    timer.mark("speech_end")
                    break

        if final_text:
            await self._emit(TranscriptEvent(
                session_id=self.config.session_id,
                text=final_text,
                is_final=True,
            ))

        return final_text, timer

    async def _process_turn(self, user_text: str, timer: LatencyTimer) -> None:
        """Run one full turn: user text → LLM → TTS → audio output."""
        turn_number = self._turn_number + 1  # compute but don't increment yet
        self._history.append({"role": "user", "content": user_text})

        # ── LLM streaming ───────────────────────────────────────────
        timer.mark("llm_start")
        full_response = ""
        llm_ttft_marked = False
        usage_data: dict = {}

        async for chunk in self.llm.stream(
            self._history,
            temperature=self.config.llm_temperature,
            max_tokens=self.config.llm_max_tokens,
        ):
            if chunk.text:
                if not llm_ttft_marked:
                    timer.mark("llm_first_token")
                    llm_ttft_marked = True
                full_response += chunk.text
                await self._emit(AgentTextEvent(
                    session_id=self.config.session_id,
                    text=chunk.text,
                ))
            if chunk.usage:
                usage_data = chunk.usage

        timer.mark("llm_done")
        self._history.append({"role": "assistant", "content": full_response})

        await self._emit(AgentTextEvent(
            session_id=self.config.session_id,
            text=full_response,
            is_complete=True,
        ))

        # ── TTS streaming ───────────────────────────────────────────
        self._muted = True
        timer.mark("tts_start")
        tts_ttfb_marked = False
        total_audio_bytes = 0

        try:
            async for audio_chunk in self.tts.stream(full_response):
                if not tts_ttfb_marked:
                    timer.mark("tts_first_byte")
                    tts_ttfb_marked = True
                await self._emit_audio(audio_chunk)
                total_audio_bytes += len(audio_chunk)
        except Exception as e:
            log.error("TTS error: %s", e)
            await self._emit(ErrorEvent(
                session_id=self.config.session_id,
                error=str(e),
                stage="tts",
            ))

        # Wait for audio to finish playing before unmuting mic.
        # Audio is streamed to sinks as it arrives, so we need to wait
        # for the full duration minus time already elapsed during streaming.
        if total_audio_bytes > 0 and tts_ttfb_marked:
            sr = self.tts.config.sample_rate
            audio_duration_s = (total_audio_bytes / 2) / sr  # 16-bit = 2 bytes/sample
            elapsed_s = time.perf_counter() - timer._marks.get("tts_first_byte", time.perf_counter())
            remaining = audio_duration_s - elapsed_s + 0.15  # 150ms buffer
            if remaining > 0:
                await asyncio.sleep(remaining)

        self._muted = False

        # ── Latency + cost tracking ─────────────────────────────────
        breakdown = timer.breakdown()
        self._latency_stats.add(breakdown)

        in_cost, out_cost = self.llm.cost_per_token()
        turn = Turn(
            number=turn_number,
            user_text=user_text,
            agent_text=full_response,
            language=self.config.language,
            latency=breakdown,
            cost=TurnCost(
                stt=0.0,  # STT cost tracked by duration at session level
                llm=(
                    usage_data.get("prompt_tokens", 0) * in_cost
                    + usage_data.get("completion_tokens", 0) * out_cost
                ),
                tts=len(full_response) * self.tts.cost_per_character(),
            ),
            llm_usage=usage_data,
        )
        self._session_cost.record(turn)

        # Increment turn count AFTER everything is done — so callers
        # checking turn_count know the turn is fully complete.
        self._turn_number = turn_number

        await self._emit(TurnCompleteEvent(
            session_id=self.config.session_id,
            turn=turn,
        ))

        log.info(
            "turn %d: latency=%dms cost=$%.4f text=%s",
            turn_number,
            int(breakdown.total_ms),
            turn.cost.total,
            full_response[:60],
        )

    # ── Internal: event dispatch ────────────────────────────────────────

    async def _emit(self, event: PipelineEvent) -> None:
        for cb in self._event_callbacks:
            try:
                result = cb(event)
                if asyncio.iscoroutine(result):
                    await result
            except Exception:
                log.exception("event callback error")

    async def _emit_audio(self, chunk: bytes) -> None:
        for sink in self._audio_sinks:
            try:
                result = sink(chunk)
                if asyncio.iscoroutine(result):
                    await result
            except Exception:
                log.exception("audio sink error")
        await self._emit(AgentAudioEvent(
            session_id=self.config.session_id,
            audio=chunk,
            sample_rate=self.tts.config.sample_rate,
        ))
