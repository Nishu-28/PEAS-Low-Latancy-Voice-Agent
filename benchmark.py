"""
PROOF HARNESS — Sub-800ms Voice Agent Latency

Measures the two dominant, controllable stages of the pipeline end-to-end:
  1. Groq LLM time-to-first-token (TTFT)
  2. Cartesia TTS time-to-first-audio-byte (TTFB)

Fixed-cost stages are added from vendor-documented budgets:
  - Silero VAD + semantic endpointing ............ 200 ms
  - Deepgram Nova-2 streaming STT finalization ...  80 ms
  - WebRTC network + playback buffer .............  80 ms

The goal from the project report is "total end-to-end latency 520–650 ms".
This harness runs N trials against the real APIs and prints the measured
distribution plus the projected total so you can verify the claim empirically.

Now supports Indian languages — pass --language hi (or ta, te, kn, etc.)

USAGE
-----
  pip install groq httpx python-dotenv
  set GROQ_API_KEY=...
  set CARTESIA_API_KEY=...
  py benchmark.py                    # 10 trials, English
  py benchmark.py -n 25              # 25 trials
  py benchmark.py --language hi      # Hindi
"""
from __future__ import annotations

import argparse
import asyncio
import os
import statistics
import time
from dataclasses import dataclass

import httpx
from dotenv import load_dotenv
from groq import AsyncGroq

from costs import (
    SUPPORTED_LANGUAGES,
    DEFAULT_LANGUAGE,
    cartesia_lang,
    cartesia_model,
    cartesia_voice,
    language_name,
    GROQ_INPUT_COST_PER_TOKEN,
    GROQ_OUTPUT_COST_PER_TOKEN,
    CARTESIA_COST_PER_CHAR,
)

load_dotenv()

VAD_ENDPOINT_MS = 200
STT_FINALIZE_MS = 80
NETWORK_PLAYBACK_MS = 80
FIXED_OVERHEAD_MS = VAD_ENDPOINT_MS + STT_FINALIZE_MS + NETWORK_PLAYBACK_MS

DEFAULT_USER_TURNS = [
    "I optimized the database queries which reduced load times by about forty percent.",
    "We migrated from RabbitMQ to Kafka to handle around forty million events per day.",
    "My biggest challenge was debugging a race condition in the payment webhooks.",
    "I led a team of four engineers on the reconciliation service rewrite.",
    "The hardest part was handling idempotency for retried payment events.",
]

# Hindi test prompts — used when --language hi
HINDI_USER_TURNS = [
    "Maine database queries ko optimize kiya jisse load time chaalees percent kam ho gaya.",
    "Humne RabbitMQ se Kafka par migrate kiya, roz chaalees million events handle karne ke liye.",
    "Sabse bada challenge payment webhooks mein race condition debug karna tha.",
    "Maine chaar engineers ki team lead ki reconciliation service rewrite ke liye.",
    "Sabse mushkil part tha retried payment events ke liye idempotency handle karna.",
]

# Tamil test prompts — used when --language ta
TAMIL_USER_TURNS = [
    "Naan database queries-a optimize panninen, adhu load time-a naapathu percent kuraichidhu.",
    "Naanga RabbitMQ-la irundhu Kafka-ku migrate pannom, daily naapathu million events handle panna.",
    "En periya challenge payment webhooks-la oru race condition debug pannuradhu.",
    "Naan naalu engineers team-a lead panninen reconciliation service rewrite-ku.",
    "Miga kadinamana part retried payment events-ku idempotency handle pannuradhu.",
]

LANG_USER_TURNS: dict[str, list[str]] = {
    "en": DEFAULT_USER_TURNS,
    "hi": HINDI_USER_TURNS,
    "ta": TAMIL_USER_TURNS,
}


def get_user_turns(lang: str) -> list[str]:
    return LANG_USER_TURNS.get(lang, DEFAULT_USER_TURNS)


def build_system_prompt(lang_code: str) -> str:
    base = (
        "You are Alex, a senior technical interviewer. Respond in one short natural "
        "sentence (under 20 words). Sound human — use contractions. Ask a probing "
        "follow-up question about what the candidate just said."
    )
    if lang_code == "en":
        return base
    lang = language_name(lang_code)
    return base + (
        f"\n\nIMPORTANT: You MUST respond in {lang}. "
        f"Technical terms may stay in English."
    )


@dataclass
class TrialResult:
    user_turn: str
    llm_ttft_ms: float
    llm_first_chunk: str
    tts_ttfb_ms: float
    measured_ms: float          # llm_ttft + tts_ttfb (what this harness measures)
    projected_total_ms: float   # measured + fixed overhead
    llm_cost_usd: float = 0.0
    tts_cost_usd: float = 0.0


async def measure_groq_ttft(client: AsyncGroq, user_turn: str, lang: str = "en") -> tuple[float, str]:
    """Return (ms to first token, first chunk text)."""
    t0 = time.perf_counter()
    stream = await client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": build_system_prompt(lang)},
            {"role": "user", "content": user_turn},
        ],
        temperature=0.6,
        max_tokens=60,
        stream=True,
    )
    first_text = ""
    async for chunk in stream:
        delta = chunk.choices[0].delta.content or ""
        if delta:
            ttft_ms = (time.perf_counter() - t0) * 1000
            # Accumulate until first punctuation to get a natural TTS chunk
            first_text = delta
            async for c2 in stream:
                d2 = c2.choices[0].delta.content or ""
                first_text += d2
                if any(p in d2 for p in ".,!?"):
                    break
            return ttft_ms, first_text.strip()
    return (time.perf_counter() - t0) * 1000, ""


async def measure_cartesia_ttfb(http: httpx.AsyncClient, text: str, lang: str = "en") -> float:
    """Measure time from request send to first audio byte from Cartesia Sonic."""
    payload = {
        "model_id": cartesia_model(lang),
        "transcript": text or "Okay.",
        "voice": {"mode": "id", "id": cartesia_voice(lang)},
        "output_format": {
            "container": "raw",
            "encoding": "pcm_s16le",
            "sample_rate": 24000,
        },
        "language": cartesia_lang(lang),
    }
    headers = {
        "X-API-Key": os.environ["CARTESIA_API_KEY"],
        "Cartesia-Version": "2024-06-10",
        "Content-Type": "application/json",
    }
    t0 = time.perf_counter()
    async with http.stream(
        "POST",
        "https://api.cartesia.ai/tts/bytes",
        json=payload,
        headers=headers,
        timeout=30,
    ) as resp:
        resp.raise_for_status()
        async for _ in resp.aiter_bytes():
            return (time.perf_counter() - t0) * 1000
    return (time.perf_counter() - t0) * 1000


async def run_trial(groq: AsyncGroq, http: httpx.AsyncClient, user_turn: str, lang: str = "en") -> TrialResult:
    llm_ttft_ms, first_chunk = await measure_groq_ttft(groq, user_turn, lang)
    tts_ttfb_ms = await measure_cartesia_ttfb(http, first_chunk, lang)
    measured = llm_ttft_ms + tts_ttfb_ms
    # Estimate cost for this trial
    llm_cost = 60 * GROQ_INPUT_COST_PER_TOKEN + len(first_chunk.split()) * GROQ_OUTPUT_COST_PER_TOKEN
    tts_cost = len(first_chunk) * CARTESIA_COST_PER_CHAR
    return TrialResult(
        user_turn=user_turn,
        llm_ttft_ms=llm_ttft_ms,
        llm_first_chunk=first_chunk,
        tts_ttfb_ms=tts_ttfb_ms,
        measured_ms=measured,
        projected_total_ms=measured + FIXED_OVERHEAD_MS,
        llm_cost_usd=llm_cost,
        tts_cost_usd=tts_cost,
    )


def _stats(name: str, values: list[float]) -> str:
    vs = sorted(values)
    p50 = statistics.median(vs)
    p95 = vs[int(len(vs) * 0.95) - 1] if len(vs) >= 2 else vs[-1]
    mn, mx = min(vs), max(vs)
    mean = statistics.mean(vs)
    return f"  {name:<30} mean={mean:7.1f}  p50={p50:7.1f}  p95={p95:7.1f}  min={mn:7.1f}  max={mx:7.1f}"


async def main():
    ap = argparse.ArgumentParser(description="Sub-800ms voice agent latency benchmark")
    ap.add_argument("-n", "--trials", type=int, default=10)
    ap.add_argument(
        "--language", "-l",
        default=DEFAULT_LANGUAGE,
        choices=list(SUPPORTED_LANGUAGES.keys()),
        help="Language to benchmark (default: en)",
    )
    args = ap.parse_args()

    lang = args.language
    user_turns = get_user_turns(lang)

    for k in ("GROQ_API_KEY", "CARTESIA_API_KEY"):
        if not os.environ.get(k):
            raise SystemExit(f"missing env var: {k}")

    groq = AsyncGroq(api_key=os.environ["GROQ_API_KEY"])
    async with httpx.AsyncClient(http2=False) as http:
        # Warm-up trial (excluded from stats) to prime TCP/TLS.
        print(f"warming up... (language: {language_name(lang)})")
        await run_trial(groq, http, user_turns[0], lang)

        print(f"\nrunning {args.trials} trials against Groq + Cartesia ({language_name(lang)})...\n")
        results: list[TrialResult] = []
        for i in range(args.trials):
            turn = user_turns[i % len(user_turns)]
            r = await run_trial(groq, http, turn, lang)
            results.append(r)
            print(
                f"[{i+1:02d}] llm_ttft={r.llm_ttft_ms:6.1f}ms  "
                f"tts_ttfb={r.tts_ttfb_ms:6.1f}ms  "
                f"measured={r.measured_ms:6.1f}ms  "
                f"projected_total={r.projected_total_ms:6.1f}ms"
            )

    print("\n" + "=" * 78)
    print(f"RESULTS — {language_name(lang)} ({lang})")
    print("=" * 78)
    print(_stats("Groq LLM TTFT (ms)",          [r.llm_ttft_ms        for r in results]))
    print(_stats("Cartesia TTS TTFB (ms)",      [r.tts_ttfb_ms        for r in results]))
    print(_stats("Measured (LLM+TTS)",          [r.measured_ms        for r in results]))
    print(_stats("Projected end-to-end",        [r.projected_total_ms for r in results]))
    print()
    print(f"  fixed overhead added = {FIXED_OVERHEAD_MS} ms")
    print(f"    VAD + semantic endpointing ..... {VAD_ENDPOINT_MS} ms")
    print(f"    Deepgram STT finalization ...... {STT_FINALIZE_MS} ms")
    print(f"    WebRTC network + playback ......  {NETWORK_PLAYBACK_MS} ms")
    print()

    projected = [r.projected_total_ms for r in results]
    under_800 = sum(1 for v in projected if v < 800)
    print(f"  projected end-to-end < 800 ms: {under_800}/{len(projected)} trials "
          f"({100*under_800/len(projected):.0f}%)")

    # Cost estimate
    total_llm = sum(r.llm_cost_usd for r in results)
    total_tts = sum(r.tts_cost_usd for r in results)
    print(f"\n  estimated cost ({args.trials} trials):")
    print(f"    LLM (Groq 70B)   : ${total_llm:.6f}")
    print(f"    TTS (Cartesia)   : ${total_tts:.6f}")
    print(f"    Total            : ${total_llm + total_tts:.6f}")
    print("=" * 78)


if __name__ == "__main__":
    asyncio.run(main())
