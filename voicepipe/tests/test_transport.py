"""Tests for WebSocket transport layer."""
from __future__ import annotations

import asyncio
import base64
import json

import pytest

from voicepipe.core.pipeline import PipelineConfig
from voicepipe.transport.websocket import (
    WebSocketSession,
    FastAPIWSAdapter,
    RawWSAdapter,
    wrap_ws,
)
from voicepipe.tests.mock_providers import MockSTT, MockLLM, MockTTS


# ── Fake WebSocket for testing ──────────────────────────────────────────────

class FakeWebSocket:
    """Simulates a FastAPI-style WebSocket for testing."""

    def __init__(self):
        self._inbox: asyncio.Queue = asyncio.Queue()
        self._outbox: asyncio.Queue = asyncio.Queue()
        self._closed = False

    # Client-side methods (for test code)
    async def client_send(self, data: str | bytes):
        """Simulate client sending a message."""
        if isinstance(data, bytes):
            await self._inbox.put({"type": "websocket.receive", "bytes": data})
        else:
            await self._inbox.put({"type": "websocket.receive", "text": data})

    async def client_recv(self, timeout: float = 2.0) -> dict:
        """Read a message sent by the server."""
        msg = await asyncio.wait_for(self._outbox.get(), timeout=timeout)
        return json.loads(msg)

    async def client_recv_all(self, timeout: float = 1.0) -> list[dict]:
        """Read all pending messages."""
        messages = []
        while True:
            try:
                msg = await asyncio.wait_for(self._outbox.get(), timeout=timeout)
                messages.append(json.loads(msg))
            except asyncio.TimeoutError:
                break
        return messages

    async def client_disconnect(self):
        await self._inbox.put({"type": "websocket.disconnect"})

    # Server-side methods (FastAPI WebSocket interface)
    async def receive(self) -> dict:
        return await self._inbox.get()

    async def send_text(self, data: str):
        if not self._closed:
            await self._outbox.put(data)

    async def accept(self):
        pass

    async def close(self, code: int = 1000, reason: str = ""):
        self._closed = True


# ── Adapter Tests ───────────────────────────────────────────────────────────

class TestAdapters:
    def test_wrap_fastapi_ws(self):
        ws = FakeWebSocket()
        adapter = wrap_ws(ws)
        assert isinstance(adapter, FastAPIWSAdapter)

    def test_wrap_unknown_raises(self):
        with pytest.raises(TypeError):
            wrap_ws(object())


# ── WebSocketSession Tests ──────────────────────────────────────────────────

class TestWebSocketSession:
    def _make_session(self) -> tuple[WebSocketSession, FakeWebSocket, MockSTT]:
        ws = FakeWebSocket()
        stt = MockSTT()
        llm = MockLLM(responses=["Got it, thanks!"])
        tts = MockTTS()
        config = PipelineConfig(system_prompt="Test agent")
        session = WebSocketSession(ws, stt, llm, tts, config)
        return session, ws, stt

    @pytest.mark.asyncio
    async def test_session_started_event(self):
        session, ws, stt = self._make_session()

        async def run_and_stop():
            await asyncio.sleep(0.2)
            await ws.client_disconnect()

        task = asyncio.create_task(session.run())
        asyncio.create_task(run_and_stop())

        # First message should be session_started
        msg = await ws.client_recv()
        assert msg["type"] == "session_started"
        assert "session_id" in msg

        await task

    @pytest.mark.asyncio
    async def test_ping_pong(self):
        session, ws, stt = self._make_session()

        async def interact():
            await asyncio.sleep(0.2)
            # Skip session_started
            await ws.client_recv()

            # Send ping
            await ws.client_send(json.dumps({"type": "ping"}))
            pong = await ws.client_recv()
            assert pong["type"] == "pong"
            assert "timestamp" in pong

            await ws.client_disconnect()

        task = asyncio.create_task(session.run())
        await interact()
        await task

    @pytest.mark.asyncio
    async def test_audio_processing(self):
        session, ws, stt = self._make_session()

        async def interact():
            await asyncio.sleep(0.2)
            await ws.client_recv()  # session_started

            # Send base64 audio
            fake_audio = bytes(1600)  # 100ms of silence at 16kHz
            await ws.client_send(json.dumps({
                "type": "audio",
                "data": base64.b64encode(fake_audio).decode(),
            }))

            # Also test binary frames
            await ws.client_send(fake_audio)

            # Inject speech via mock STT to trigger a turn
            stt.inject_speech("Test message")

            # Collect messages until we get turn_complete or timeout
            all_messages = []
            for _ in range(100):  # up to 10s
                batch = await ws.client_recv_all(timeout=0.1)
                all_messages.extend(batch)
                if any(m["type"] == "turn_complete" for m in all_messages):
                    break

            types = [m["type"] for m in all_messages]
            assert "transcript" in types
            assert "agent_text" in types
            assert "turn_complete" in types

            # Verify turn_complete data
            tc = next(m for m in all_messages if m["type"] == "turn_complete")
            assert tc["turn"]["turn"] == 1
            assert tc["turn"]["user_text"] == "Test message"
            assert "latency" in tc["turn"]
            assert "cost" in tc["turn"]

            await ws.client_disconnect()

        task = asyncio.create_task(session.run())
        await interact()
        await task

    @pytest.mark.asyncio
    async def test_say_command(self):
        session, ws, stt = self._make_session()

        async def interact():
            await asyncio.sleep(0.2)
            await ws.client_recv()  # session_started

            await ws.client_send(json.dumps({
                "type": "say",
                "text": "Welcome to the demo!",
            }))

            messages = await ws.client_recv_all(timeout=2.0)
            types = [m["type"] for m in messages]

            # Should get agent_text and agent_audio events
            assert "agent_text" in types
            assert "agent_audio" in types

            await ws.client_disconnect()

        task = asyncio.create_task(session.run())
        await interact()
        await task
