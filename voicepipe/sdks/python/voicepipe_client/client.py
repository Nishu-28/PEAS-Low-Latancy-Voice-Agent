"""VoicePipe Client — the only file customers need to care about.

Usage:
    from voicepipe_client import VoicePipeClient

    agent = VoicePipeClient(
        api_key="vp_xxx",
        system_prompt="You are a helpful support agent.",
        language="hi",
    )

    @agent.on("turn")
    def on_turn(turn):
        print(f"Latency: {turn['latency']['total_ms']}ms")

    agent.start()   # blocks until Ctrl+C
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

import httpx
import websockets

log = logging.getLogger("voicepipe")

DEFAULT_API_URL = "http://localhost:8080"
SR_IN = 16000
SR_OUT = 24000
BLOCK_MS = 50


@dataclass
class VoicePipeConfig:
    api_key: str = ""
    system_prompt: str = "You are a helpful voice assistant."
    language: str = "en"
    api_url: str = ""
    # Optional overrides (customers rarely need these)
    llm_provider: str = "groq"
    llm_model: str = "llama-3.3-70b-versatile"
    tts_provider: str = "cartesia"
    stt_provider: str = "deepgram"
    stt_model: str = "nova-3"
    temperature: float = 0.6
    max_tokens: int = 80
    allow_interruptions: bool = True


class VoicePipeClient:
    """One-line voice AI agent. Just provide your API key and system prompt.

    Usage::

        agent = VoicePipeClient(
            api_key="vp_xxx",
            system_prompt="You are a support agent for Acme Corp.",
            language="hi",
        )
        agent.start()
    """

    def __init__(
        self,
        api_key: str = "",
        system_prompt: str = "You are a helpful voice assistant.",
        language: str = "en",
        api_url: str = "",
        *,
        config: VoicePipeConfig | None = None,
    ):
        if config:
            self._cfg = config
        else:
            self._cfg = VoicePipeConfig(
                api_key=api_key,
                system_prompt=system_prompt,
                language=language,
                api_url=api_url,
            )

        if not self._cfg.api_key:
            raise ValueError("api_key is required. Get one at https://voicepipe.io/api-keys")

        self._api_url = (self._cfg.api_url or DEFAULT_API_URL).rstrip("/")
        self._callbacks: dict[str, list[Callable]] = {}
        self._session_id: str = ""
        self._ws_url: str = ""
        self._running = False
        self._turn_count = 0

    # ── Event system ────────────────────────────────────────────────

    def on(self, event: str, callback: Callable | None = None):
        """Register event callback. Use as decorator or direct call.

        Events:
            "ready"      — agent is connected and listening
            "transcript" — user speech transcribed (interim or final)
            "agent_text" — agent generated text
            "turn"       — full turn complete with latency + cost
            "error"      — something went wrong

        Usage::

            @agent.on("turn")
            def on_turn(data):
                print(f"Latency: {data['latency']['total_ms']}ms")

            # or
            agent.on("turn", my_callback)
        """
        def decorator(fn):
            self._callbacks.setdefault(event, []).append(fn)
            return fn

        if callback:
            self._callbacks.setdefault(event, []).append(callback)
            return callback
        return decorator

    def _emit(self, event: str, data=None):
        for cb in self._callbacks.get(event, []):
            try:
                cb(data)
            except Exception as e:
                log.error("callback error on %s: %s", event, e)

    # ── Public API ──────────────────────────────────────────────────

    def start(self):
        """Start the voice agent. Blocks until Ctrl+C or stop() is called.

        Handles everything: microphone capture, WebSocket connection,
        audio playback. The customer doesn't need to manage any of this.
        """
        print(f"\033[1mVoicePipe\033[0m starting...")
        try:
            asyncio.run(self._run())
        except KeyboardInterrupt:
            print("\nStopping...")

    async def start_async(self):
        """Async version of start(). Use in existing async apps."""
        await self._run()

    def stop(self):
        """Stop the voice agent."""
        self._running = False

    @property
    def session_id(self) -> str:
        return self._session_id

    @property
    def turn_count(self) -> int:
        return self._turn_count

    # ── Internal ────────────────────────────────────────────────────

    async def _run(self):
        """Main loop: create session → connect WebSocket → stream audio."""
        # 1. Create session via REST API
        await self._create_session()

        # 2. Connect WebSocket
        self._running = True
        await self._stream()

    async def _create_session(self):
        """POST /v1/sessions to get a WebSocket URL."""
        async with httpx.AsyncClient(timeout=15) as http:
            resp = await http.post(
                f"{self._api_url}/v1/sessions",
                headers={
                    "X-API-Key": self._cfg.api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "system_prompt": self._cfg.system_prompt,
                    "language": self._cfg.language,
                    "llm_provider": self._cfg.llm_provider,
                    "llm_model": self._cfg.llm_model,
                    "tts_provider": self._cfg.tts_provider,
                    "stt_provider": self._cfg.stt_provider,
                    "stt_model": self._cfg.stt_model,
                    "temperature": self._cfg.temperature,
                    "max_tokens": self._cfg.max_tokens,
                    "allow_interruptions": self._cfg.allow_interruptions,
                },
            )
            if resp.status_code == 401:
                raise ValueError("Invalid API key. Check your key at https://voicepipe.io/api-keys")
            if resp.status_code == 402:
                raise ValueError("Usage limit reached. Upgrade your plan at https://voicepipe.io/plans")
            if resp.status_code == 429:
                raise ValueError("Too many concurrent sessions. Upgrade your plan for more.")
            resp.raise_for_status()

            data = resp.json()
            self._session_id = data["session_id"]
            self._ws_url = data["websocket_url"]
            log.info("session created: %s", self._session_id)

    async def _stream(self):
        """Connect to WebSocket, capture mic, play audio, handle events."""
        import sounddevice as sd
        import numpy as np

        # Audio output
        out_stream = sd.RawOutputStream(
            samplerate=SR_OUT, channels=1, dtype="int16", blocksize=0,
        )
        out_stream.start()

        # Audio input
        loop = asyncio.get_event_loop()
        mic_q: asyncio.Queue[bytes] = asyncio.Queue()

        def mic_cb(indata, frames, time_info, status):
            try:
                loop.call_soon_threadsafe(mic_q.put_nowait, bytes(indata))
            except RuntimeError:
                pass

        in_stream = sd.RawInputStream(
            samplerate=SR_IN, channels=1, dtype="int16",
            blocksize=int(SR_IN * BLOCK_MS / 1000),
            callback=mic_cb,
        )

        # Connect WebSocket
        try:
            ws = await websockets.connect(self._ws_url)
        except TypeError:
            ws = await websockets.connect(self._ws_url)

        # Auth handshake
        await ws.send(json.dumps({
            "api_key": self._cfg.api_key,
            "config": {
                "system_prompt": self._cfg.system_prompt,
                "language": self._cfg.language,
            },
        }))

        # Wait for session_started
        init = json.loads(await ws.recv())
        if init.get("type") == "session_started":
            print(f"\033[92mReady.\033[0m Session: {init['session_id'][:8]}")
            print(f"\033[90mSpeak into your mic. Ctrl+C to stop.\033[0m\n")
            self._emit("ready", init)

        # Start mic
        in_stream.start()

        # Sender task: mic → WebSocket
        async def send_audio():
            try:
                while self._running:
                    try:
                        chunk = await asyncio.wait_for(mic_q.get(), timeout=0.1)
                        await ws.send(chunk)
                    except asyncio.TimeoutError:
                        continue
            except asyncio.CancelledError:
                pass

        # Receiver task: WebSocket → speaker + events
        async def receive_events():
            try:
                async for msg in ws:
                    data = json.loads(msg)
                    event_type = data.get("type")

                    if event_type == "agent_audio":
                        audio = base64.b64decode(data["data"])
                        await asyncio.to_thread(out_stream.write, audio)

                    elif event_type == "transcript":
                        if data.get("is_final"):
                            print(f"\033[96myou:\033[0m {data['text']}")
                        self._emit("transcript", data)

                    elif event_type == "agent_text":
                        if data.get("is_complete"):
                            print(f"\033[92magent:\033[0m {data['text']}")
                        self._emit("agent_text", data)

                    elif event_type == "turn_complete":
                        turn = data.get("turn", {})
                        self._turn_count += 1
                        lat = turn.get("latency", {})
                        cost = turn.get("cost", {})
                        total_ms = lat.get("total_ms", 0)
                        color = "\033[92m" if total_ms < 800 else "\033[93m"
                        print(f"\033[90m  latency: {color}{total_ms:.0f}ms\033[0m"
                              f"\033[90m  cost: ${cost.get('total_usd', 0):.4f}\033[0m\n")
                        self._emit("turn", turn)

                    elif event_type == "error":
                        print(f"\033[91merror:\033[0m {data.get('error')}")
                        self._emit("error", data)

            except websockets.exceptions.ConnectionClosed:
                log.info("websocket closed")
            except asyncio.CancelledError:
                pass

        sender = asyncio.create_task(send_audio())
        receiver = asyncio.create_task(receive_events())

        try:
            # Wait until stopped or disconnected
            done, pending = await asyncio.wait(
                [sender, receiver],
                return_when=asyncio.FIRST_COMPLETED,
            )
            for t in pending:
                t.cancel()
        finally:
            self._running = False
            in_stream.stop()
            in_stream.close()
            out_stream.stop()
            out_stream.close()
            try:
                await ws.close()
            except Exception:
                pass
            print(f"\n\033[1mSession ended.\033[0m {self._turn_count} turns.")
