"""Tests for provider interfaces and implementations."""
from __future__ import annotations

import pytest

from voicepipe.providers.stt.base import STTProvider, STTEvent, STTEventType
from voicepipe.providers.llm.base import LLMProvider, LLMChunk
from voicepipe.providers.tts.base import TTSProvider, TTSConfig
from voicepipe.tests.mock_providers import MockSTT, MockLLM, MockTTS


# ── STT Provider Interface ─────────────────────────────────────────────────

class TestSTTProvider:
    def test_mock_implements_interface(self):
        stt = MockSTT()
        assert isinstance(stt, STTProvider)
        assert stt.name == "mock"
        assert stt.sample_rate == 16000

    @pytest.mark.asyncio
    async def test_mock_connect_close(self):
        stt = MockSTT()
        await stt.connect()
        assert stt._connected
        await stt.close()
        assert stt._closed

    @pytest.mark.asyncio
    async def test_mock_inject_and_receive(self):
        stt = MockSTT()
        await stt.connect()
        stt.inject_speech("hello world")

        events = []
        async for evt in stt.events():
            events.append(evt)
            break  # just get the one we injected

        assert len(events) == 1
        assert events[0].type == STTEventType.SPEECH_ENDED
        assert events[0].text == "hello world"
        assert events[0].is_final is True
        await stt.close()

    def test_deepgram_implements_interface(self):
        from voicepipe.providers.stt.deepgram import DeepgramSTT
        stt = DeepgramSTT(api_key="test")
        assert isinstance(stt, STTProvider)
        assert stt.name == "deepgram"
        assert stt.sample_rate == 16000

    def test_assemblyai_implements_interface(self):
        from voicepipe.providers.stt.assemblyai import AssemblyAISTT
        stt = AssemblyAISTT(api_key="test")
        assert isinstance(stt, STTProvider)
        assert stt.name == "assemblyai"

    def test_whisper_implements_interface(self):
        from voicepipe.providers.stt.whisper_live import WhisperSTT
        stt = WhisperSTT(api_key="test")
        assert isinstance(stt, STTProvider)
        assert stt.name == "whisper"


# ── LLM Provider Interface ─────────────────────────────────────────────────

class TestLLMProvider:
    def test_mock_implements_interface(self):
        llm = MockLLM()
        assert isinstance(llm, LLMProvider)
        assert llm.name == "mock"
        assert llm.model_id == "mock-v1"

    def test_mock_cost(self):
        llm = MockLLM()
        in_cost, out_cost = llm.cost_per_token()
        assert in_cost > 0
        assert out_cost > 0

    @pytest.mark.asyncio
    async def test_mock_stream(self):
        llm = MockLLM(responses=["Hello world!"])
        chunks = []
        async for chunk in llm.stream([{"role": "user", "content": "hi"}]):
            chunks.append(chunk)

        # Should get word chunks + final usage chunk
        assert len(chunks) >= 2
        full_text = "".join(c.text for c in chunks)
        assert "Hello" in full_text

        # Last chunk should have usage
        last = chunks[-1]
        assert last.finish_reason == "stop"
        assert "prompt_tokens" in last.usage

    def test_groq_implements_interface(self):
        from voicepipe.providers.llm.groq import GroqLLM
        llm = GroqLLM(api_key="test")
        assert isinstance(llm, LLMProvider)
        assert llm.name == "groq"
        assert "llama" in llm.model_id

    def test_openai_implements_interface(self):
        from voicepipe.providers.llm.openai_compat import OpenAILLM
        llm = OpenAILLM(api_key="test")
        assert isinstance(llm, LLMProvider)
        assert llm.name == "openai"

    def test_cerebras_implements_interface(self):
        from voicepipe.providers.llm.cerebras import CerebrasLLM
        llm = CerebrasLLM(api_key="test")
        assert isinstance(llm, LLMProvider)
        assert llm.name == "cerebras"

    def test_together_implements_interface(self):
        from voicepipe.providers.llm.together import TogetherLLM
        llm = TogetherLLM(api_key="test")
        assert isinstance(llm, LLMProvider)
        assert llm.name == "together"


# ── TTS Provider Interface ─────────────────────────────────────────────────

class TestTTSProvider:
    def test_mock_implements_interface(self):
        tts = MockTTS()
        assert isinstance(tts, TTSProvider)
        assert tts.name == "mock"
        assert tts.config.sample_rate == 24000

    def test_mock_cost(self):
        tts = MockTTS()
        assert tts.cost_per_character() > 0

    @pytest.mark.asyncio
    async def test_mock_stream(self):
        tts = MockTTS()
        chunks = []
        async for chunk in tts.stream("Hello world"):
            chunks.append(chunk)
        assert len(chunks) > 0
        assert all(isinstance(c, bytes) for c in chunks)
        assert tts.last_text == "Hello world"

    @pytest.mark.asyncio
    async def test_mock_stream_empty(self):
        tts = MockTTS()
        chunks = []
        async for chunk in tts.stream(""):
            chunks.append(chunk)
        assert len(chunks) == 0

    @pytest.mark.asyncio
    async def test_mock_synthesize(self):
        tts = MockTTS()
        audio = await tts.synthesize("Hello world")
        assert isinstance(audio, bytes)
        assert len(audio) > 0

    def test_cartesia_implements_interface(self):
        from voicepipe.providers.tts.cartesia import CartesiaTTS
        tts = CartesiaTTS(api_key="test")
        assert isinstance(tts, TTSProvider)
        assert tts.name == "cartesia"
        assert tts.config.sample_rate == 24000

    def test_sarvam_implements_interface(self):
        from voicepipe.providers.tts.sarvam import SarvamTTS
        tts = SarvamTTS(api_key="test")
        assert isinstance(tts, TTSProvider)
        assert tts.name == "sarvam"

    def test_elevenlabs_implements_interface(self):
        from voicepipe.providers.tts.elevenlabs import ElevenLabsTTS
        tts = ElevenLabsTTS(api_key="test")
        assert isinstance(tts, TTSProvider)
        assert tts.name == "elevenlabs"

    def test_playht_implements_interface(self):
        from voicepipe.providers.tts.playht import PlayHTTTS
        tts = PlayHTTTS(api_key="test", user_id="test")
        assert isinstance(tts, TTSProvider)
        assert tts.name == "playht"

    def test_deepgram_tts_implements_interface(self):
        from voicepipe.providers.tts.deepgram_tts import DeepgramTTS
        tts = DeepgramTTS(api_key="test")
        assert isinstance(tts, TTSProvider)
        assert tts.name == "deepgram-tts"
