"""Tests for core pipeline, latency tracking, cost tracking, and language routing."""
from __future__ import annotations

import asyncio
import time

import pytest

from voicepipe.core.turn import Turn, TurnCost, LatencyBreakdown
from voicepipe.core.cost import SessionCost
from voicepipe.core.latency import LatencyTimer, LatencyStats
from voicepipe.core.pipeline import (
    VoicePipeline,
    PipelineConfig,
    TranscriptEvent,
    AgentTextEvent,
    TurnCompleteEvent,
)
from voicepipe.language.router import LanguageRouter, LanguageConfig
from voicepipe.tests.mock_providers import MockSTT, MockLLM, MockTTS


# ── Turn / TurnCost / LatencyBreakdown ──────────────────────────────────────

class TestTurnModels:
    def test_turn_cost_total(self):
        c = TurnCost(stt=0.001, llm=0.002, tts=0.003)
        assert abs(c.total - 0.006) < 1e-9

    def test_turn_cost_to_dict(self):
        c = TurnCost(stt=0.001, llm=0.002, tts=0.003)
        d = c.to_dict()
        assert d["total_usd"] == 0.006

    def test_latency_breakdown_under_target(self):
        lb = LatencyBreakdown(total_ms=500)
        assert lb.under_target is True
        lb2 = LatencyBreakdown(total_ms=900)
        assert lb2.under_target is False

    def test_turn_to_dict(self):
        t = Turn(number=1, user_text="hello", agent_text="hi there")
        d = t.to_dict()
        assert d["turn"] == 1
        assert d["user_text"] == "hello"
        assert "latency" in d
        assert "cost" in d


# ── LatencyTimer ────────────────────────────────────────────────────────────

class TestLatencyTimer:
    def test_basic_timing(self):
        timer = LatencyTimer()
        timer.mark("speech_end")
        time.sleep(0.01)
        timer.mark("llm_start")
        timer.mark("llm_first_token")
        timer.mark("llm_done")
        timer.mark("tts_start")
        timer.mark("tts_first_byte")

        bd = timer.breakdown()
        assert bd.total_ms > 0
        assert isinstance(bd.to_dict(), dict)

    def test_missing_marks(self):
        timer = LatencyTimer()
        bd = timer.breakdown()
        assert bd.total_ms == 0.0

    def test_elapsed_ms(self):
        timer = LatencyTimer()
        timer.mark("a")
        time.sleep(0.02)
        timer.mark("b")
        ms = timer.elapsed_ms("a", "b")
        assert ms >= 15  # at least 15ms (allowing for system jitter)


# ── LatencyStats ────────────────────────────────────────────────────────────

class TestLatencyStats:
    def test_percentile(self):
        stats = LatencyStats()
        for i in range(100):
            stats.add(LatencyBreakdown(total_ms=float(i * 10)))
        assert stats.percentile("total_ms", 50) == 500.0
        assert stats.count == 100

    def test_under_800_pct(self):
        stats = LatencyStats()
        stats.add(LatencyBreakdown(total_ms=500))
        stats.add(LatencyBreakdown(total_ms=600))
        stats.add(LatencyBreakdown(total_ms=900))
        assert abs(stats.under_800_pct - 66.7) < 1.0

    def test_empty_summary(self):
        stats = LatencyStats()
        assert stats.summary() == {}


# ── SessionCost ─────────────────────────────────────────────────────────────

class TestSessionCost:
    def test_accumulation(self):
        sc = SessionCost(session_id="test")
        for i in range(3):
            t = Turn(
                number=i + 1,
                cost=TurnCost(stt=0.001, llm=0.002, tts=0.003),
            )
            sc.record(t)

        assert sc.total_turns == 3
        assert abs(sc.total_usd - 0.018) < 1e-9

        s = sc.summary()
        assert s["total_turns"] == 3
        assert s["total_cost_usd"] == 0.018


# ── LanguageRouter ──────────────────────────────────────────────────────────

class TestLanguageRouter:
    def test_supported_languages(self):
        router = LanguageRouter()
        langs = router.supported
        assert "en" in langs
        assert "hi" in langs
        assert "ta" in langs
        assert len(langs) == 9

    def test_get_language(self):
        router = LanguageRouter()
        cfg = router.get("hi")
        assert cfg.name == "Hindi"
        assert cfg.tts_provider == "cartesia"
        assert cfg.deepgram_code == "hi"

    def test_fallback_to_english(self):
        router = LanguageRouter()
        cfg = router.get("xx")  # unknown
        assert cfg.name == "English"

    def test_add_custom_language(self):
        router = LanguageRouter()
        router.add(LanguageConfig(
            name="Japanese", code="ja", deepgram_code="ja",
            tts_provider="azure",
        ))
        assert "ja" in router.supported
        assert router.get("ja").name == "Japanese"

    def test_tts_provider_routing(self):
        router = LanguageRouter()
        assert router.tts_provider("en") == "cartesia"
        assert router.tts_provider("ta") == "sarvam"
        assert router.tts_provider("hi") == "cartesia"


# ── PipelineConfig ──────────────────────────────────────────────────────────

class TestPipelineConfig:
    def test_auto_session_id(self):
        c1 = PipelineConfig()
        c2 = PipelineConfig()
        assert c1.session_id != c2.session_id
        assert len(c1.session_id) > 10

    def test_custom_session_id(self):
        c = PipelineConfig(session_id="my-session")
        assert c.session_id == "my-session"


# ── VoicePipeline (with mocks) ─────────────────────────────────────────────

class TestVoicePipeline:
    def _make_pipeline(self, **kwargs) -> tuple[VoicePipeline, MockSTT, MockLLM, MockTTS]:
        stt = MockSTT(responses=["Tell me about your experience"])
        llm = MockLLM(responses=["That's really interesting!"])
        tts = MockTTS()
        config = PipelineConfig(system_prompt="You are a test assistant.", **kwargs)
        pipe = VoicePipeline(stt=stt, llm=llm, tts=tts, config=config)
        return pipe, stt, llm, tts

    @pytest.mark.asyncio
    async def test_pipeline_start_stop(self):
        pipe, stt, llm, tts = self._make_pipeline()
        await pipe.start()
        assert pipe.turn_count == 0
        assert stt._connected
        await pipe.stop()
        assert stt._closed

    @pytest.mark.asyncio
    async def test_pipeline_single_turn(self):
        pipe, stt, llm, tts = self._make_pipeline()
        events_received = []
        pipe.on_event(lambda e: events_received.append(e))

        audio_received = []
        pipe.on_audio(lambda chunk: audio_received.append(chunk))

        await pipe.start()

        # Simulate user speech after a short delay
        await asyncio.sleep(0.05)
        stt.inject_speech("I worked on a payment system")

        # Wait for the turn to complete (TurnCompleteEvent is emitted after audio drain)
        for _ in range(100):  # max 10 seconds
            await asyncio.sleep(0.1)
            if any(type(e).__name__ == "TurnCompleteEvent" for e in events_received):
                break

        await pipe.stop()

        # Verify events
        event_types = [type(e).__name__ for e in events_received]
        assert "TranscriptEvent" in event_types
        assert "AgentTextEvent" in event_types
        assert "TurnCompleteEvent" in event_types

        # Verify turn completed
        assert pipe.turn_count == 1

        # Verify turn data
        turn_events = [e for e in events_received if isinstance(e, TurnCompleteEvent)]
        assert len(turn_events) == 1
        turn = turn_events[0].turn
        assert turn.number == 1
        assert turn.user_text == "I worked on a payment system"
        assert "interesting" in turn.agent_text.lower()
        assert turn.latency.total_ms >= 0
        assert turn.cost.total >= 0

        # Verify audio was produced
        assert len(audio_received) > 0

        # Verify history
        hist = pipe.history
        assert hist[0]["role"] == "system"
        assert hist[1]["role"] == "user"
        assert hist[2]["role"] == "assistant"

    @pytest.mark.asyncio
    async def test_pipeline_say(self):
        pipe, stt, llm, tts = self._make_pipeline()
        audio_received = []
        pipe.on_audio(lambda chunk: audio_received.append(chunk))

        await pipe.start()
        await pipe.say("Hello! Welcome.")
        await pipe.stop()

        # say() should produce audio but not increment turn count
        assert pipe.turn_count == 0
        assert len(audio_received) > 0
        assert tts.last_text == "Hello! Welcome."

        # History should include the greeting
        assert pipe.history[-1]["content"] == "Hello! Welcome."

    @pytest.mark.asyncio
    async def test_pipeline_update_prompt(self):
        pipe, stt, llm, tts = self._make_pipeline()
        await pipe.start()
        pipe.update_system_prompt("New prompt")
        assert pipe.history[0]["content"] == "New prompt"
        await pipe.stop()

    @pytest.mark.asyncio
    async def test_pipeline_clear_history(self):
        pipe, stt, llm, tts = self._make_pipeline()
        await pipe.start()
        await pipe.say("Hello")
        assert len(pipe.history) > 1
        pipe.clear_history(keep_system=True)
        assert len(pipe.history) == 1
        assert pipe.history[0]["role"] == "system"
        await pipe.stop()

    async def _wait_for_turns(self, pipe, n: int, timeout: float = 15.0):
        """Wait until pipeline has completed n turns."""
        for _ in range(int(timeout / 0.05)):
            await asyncio.sleep(0.05)
            if pipe.turn_count >= n:
                return

    @pytest.mark.asyncio
    async def test_pipeline_cost_tracking(self):
        pipe, stt, llm, tts = self._make_pipeline()
        await pipe.start()

        await asyncio.sleep(0.15)  # let listen loop start
        stt.inject_speech("Hello")
        await self._wait_for_turns(pipe, 1)

        await pipe.stop()

        summary = pipe.cost_summary
        assert summary["total_turns"] == 1
        assert summary["total_cost_usd"] > 0

    @pytest.mark.asyncio
    async def test_pipeline_latency_tracking(self):
        pipe, stt, llm, tts = self._make_pipeline()
        await pipe.start()

        await asyncio.sleep(0.15)
        stt.inject_speech("Hello")
        await self._wait_for_turns(pipe, 1)

        await pipe.stop()

        summary = pipe.latency_summary
        assert "total_p50_ms" in summary
        assert "under_800ms_pct" in summary

    @pytest.mark.asyncio
    async def test_pipeline_multiple_turns(self):
        pipe, stt, llm, tts = self._make_pipeline()
        await pipe.start()

        for i in range(3):
            await asyncio.sleep(0.15)
            stt.inject_speech(f"Turn {i + 1}")
            await self._wait_for_turns(pipe, i + 1)

        await pipe.stop()
        assert pipe.turn_count == 3
        assert pipe._session_cost.total_turns == 3
