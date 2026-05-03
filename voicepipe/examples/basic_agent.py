"""
Basic voice agent — the simplest possible VoicePipe usage.

This creates a voice agent with:
  - Deepgram Nova-3 for STT
  - Groq Llama-3.3-70B for LLM (ultra-fast)
  - Cartesia Sonic-2 for TTS

Audio is captured from the microphone and played through the speaker.
Latency and cost are printed after each turn.

Usage:
    pip install voicepipe[groq,demo]
    export DEEPGRAM_API_KEY=...
    export GROQ_API_KEY=...
    export CARTESIA_API_KEY=...
    python basic_agent.py
"""
import asyncio
import os
import sys

import numpy as np
import sounddevice as sd
from dotenv import load_dotenv

from voicepipe import VoicePipeline, PipelineConfig, TurnCompleteEvent
from voicepipe.providers.stt import DeepgramSTT
from voicepipe.providers.llm import GroqLLM
from voicepipe.providers.tts import CartesiaTTS

load_dotenv()

SR_IN = 16000
SR_OUT = 24000
BLOCK_MS = 50

GREEN = "\033[92m"
CYAN = "\033[96m"
YELLOW = "\033[93m"
BOLD = "\033[1m"
END = "\033[0m"


async def main():
    # ── Build providers ─────────────────────────────────────────────
    stt = DeepgramSTT(api_key=os.environ["DEEPGRAM_API_KEY"])
    llm = GroqLLM(api_key=os.environ["GROQ_API_KEY"])
    tts = CartesiaTTS(api_key=os.environ["CARTESIA_API_KEY"])

    # ── Build pipeline ──────────────────────────────────────────────
    pipe = VoicePipeline(
        stt=stt,
        llm=llm,
        tts=tts,
        config=PipelineConfig(
            system_prompt=(
                "You are a friendly voice assistant. "
                "Respond in one short natural sentence, under 25 words."
            ),
        ),
    )

    # ── Audio output ────────────────────────────────────────────────
    out_stream = sd.RawOutputStream(samplerate=SR_OUT, channels=1, dtype="int16")
    out_stream.start()

    async def play_audio(chunk: bytes):
        await asyncio.to_thread(out_stream.write, chunk)

    pipe.on_audio(play_audio)

    # ── Event logging ───────────────────────────────────────────────
    async def on_event(event):
        if isinstance(event, TurnCompleteEvent) and event.turn:
            t = event.turn
            lat = t.latency
            verdict = f"{GREEN}under 800ms{END}" if lat.under_target else f"{YELLOW}over 800ms{END}"
            print(f"\n{YELLOW}  latency: {lat.total_ms:.0f}ms ({verdict})")
            print(f"  llm_ttft={lat.llm_ttft_ms:.0f}ms  tts_ttfb={lat.tts_ttfb_ms:.0f}ms")
            print(f"  cost: ${t.cost.total:.4f}{END}")
            print(f"{GREEN}agent: {t.agent_text}{END}\n")

    pipe.on_event(on_event)

    # ── Audio input ─────────────────────────────────────────────────
    loop = asyncio.get_event_loop()
    mic_q: asyncio.Queue[bytes] = asyncio.Queue()

    def mic_callback(indata, frames, time_info, status):
        try:
            loop.call_soon_threadsafe(mic_q.put_nowait, bytes(indata))
        except RuntimeError:
            pass

    in_stream = sd.RawInputStream(
        samplerate=SR_IN, channels=1, dtype="int16",
        blocksize=int(SR_IN * BLOCK_MS / 1000),
        callback=mic_callback,
    )

    # ── Run ─────────────────────────────────────────────────────────
    print(f"{GREEN}{BOLD}VoicePipe basic agent running. Speak into your mic.{END}")
    print(f"{YELLOW}Press Ctrl+C to quit. Headphones recommended.{END}\n")

    in_stream.start()
    await pipe.start()
    await pipe.say("Hi there! I'm your voice assistant. How can I help you today?")

    try:
        while True:
            chunk = await mic_q.get()
            await pipe.feed_audio(chunk)
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        in_stream.stop()
        in_stream.close()
        out_stream.stop()
        out_stream.close()
        await pipe.stop()
        print(f"\n{YELLOW}Session summary:{END}")
        print(f"  Turns: {pipe.turn_count}")
        print(f"  Total cost: ${pipe._session_cost.total_usd:.4f}")
        print(f"  Latency p50: {pipe._latency_stats.percentile('total_ms', 50):.0f}ms")


if __name__ == "__main__":
    asyncio.run(main())
