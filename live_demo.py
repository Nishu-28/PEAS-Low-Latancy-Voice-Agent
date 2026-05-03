"""
LIVE DEMO — speak to the AI interviewer, watch latency in real time.

Pipeline (all streaming, all parallel where possible):
    Mic  ─▶  Deepgram Nova-3 (streaming STT, VAD, endpointing)
         ─▶  Groq Llama-3.1-70B (streaming LLM)
         ─▶  Cartesia Sonic-2 (streaming TTS)
         ─▶  Speaker

Supports Indian languages: Hindi, Tamil, Telugu, Kannada, Malayalam, Bengali,
Gujarati, Marathi, and English. Pass --language hi (or ta, te, etc.) to start.

After each turn the terminal prints a per-stage latency breakdown and the
total "speech-end → first-audio-byte-ready" number — the metric the candidate
actually perceives.

SETUP
    pip install sounddevice numpy websockets groq httpx python-dotenv
    (.env must have GROQ_API_KEY, CARTESIA_API_KEY, DEEPGRAM_API_KEY)

RUN
    py live_demo.py                  # English (default)
    py live_demo.py --language hi    # Hindi
    py live_demo.py --language ta    # Tamil

Press Ctrl+C to quit. Use a headset to avoid the AI hearing itself.
"""
import argparse
import asyncio
import json
import os
import sys
import time

import httpx
import numpy as np
import sounddevice as sd
import websockets
from dotenv import load_dotenv
from groq import AsyncGroq

from costs import (
    SUPPORTED_LANGUAGES,
    DEFAULT_LANGUAGE,
    SessionCostTracker,
    TurnCost,
    deepgram_lang,
    cartesia_lang,
    cartesia_model,
    cartesia_voice,
    cartesia_voice_name,
    sarvam_lang,
    sarvam_speaker,
    tts_provider,
    language_name,
    GROQ_INPUT_COST_PER_TOKEN,
    GROQ_OUTPUT_COST_PER_TOKEN,
    CARTESIA_COST_PER_CHAR,
)

load_dotenv()

SR_IN = 16000
SR_OUT = 24000
BLOCK_MS = 50

CARTESIA_URL = "https://api.cartesia.ai/tts/bytes"
SARVAM_URL = "https://api.sarvam.ai/text-to-speech"

GREEN = "\033[92m"; CYAN = "\033[96m"; YELLOW = "\033[93m"
GRAY = "\033[90m"; BOLD = "\033[1m"; END = "\033[0m"


def build_dg_url(lang_code: str) -> str:
    dg_lang = deepgram_lang(lang_code)
    return (
        f"wss://api.deepgram.com/v1/listen?"
        f"model=nova-3&encoding=linear16&sample_rate=16000&channels=1"
        f"&language={dg_lang}"
        f"&interim_results=true&endpointing=300&utterance_end_ms=1000"
        f"&smart_format=true&punctuate=true&vad_events=true"
    )


def build_system_prompt(lang_code: str) -> str:
    base = (
        "You are Alex, a warm senior technical interviewer at a tech company. "
        "Respond in ONE short natural sentence, under 25 words. Use contractions. "
        "Ask a probing follow-up question about what the candidate just said. "
        "Never list or use bullet points — this is a voice conversation."
    )
    if lang_code == "en":
        return base
    lang = language_name(lang_code)
    return base + (
        f"\n\nIMPORTANT — LANGUAGE: You MUST respond in {lang}. "
        f"If the candidate code-switches between {lang} and English, match their style. "
        f"Technical terms (API, database, cache, etc.) may stay in English."
    )


async def _safe_close(ws):
    try:
        await ws.close()
    except Exception:
        pass


def cartesia_payload(text: str, lang_code: str = "en") -> dict:
    return {
        "model_id": cartesia_model(lang_code),
        "transcript": text,
        "voice": {"mode": "id", "id": cartesia_voice(lang_code)},
        "output_format": {"container": "raw", "encoding": "pcm_s16le", "sample_rate": SR_OUT},
        "language": cartesia_lang(lang_code),
    }


def cartesia_headers() -> dict:
    return {
        "X-API-Key": os.environ["CARTESIA_API_KEY"],
        "Cartesia-Version": "2024-06-10",
        "Content-Type": "application/json",
    }


class LiveAgent:
    def __init__(self, language: str = DEFAULT_LANGUAGE):
        self.language = language
        self.loop = asyncio.get_event_loop()
        self.mic_q: asyncio.Queue[bytes] = asyncio.Queue()
        self.groq = AsyncGroq(api_key=os.environ["GROQ_API_KEY"])
        self.http = httpx.AsyncClient(timeout=30)
        self.history: list[dict] = [{"role": "system", "content": build_system_prompt(language)}]
        self.muted = False  # mute mic while AI speaks (prevent self-hearing)
        self.out: sd.RawOutputStream | None = None  # persistent output stream
        self.dg_ws = None
        self.dg_sender_task: asyncio.Task | None = None
        self.dg_url = build_dg_url(language)
        self.cost_tracker = SessionCostTracker(session_id="live-demo")
        self.turn_number = 0

    def _ensure_out(self):
        if self.out is None:
            self.out = sd.RawOutputStream(
                samplerate=SR_OUT, channels=1, dtype="int16", blocksize=0,
            )
            self.out.start()

    # ---- audio capture ----------------------------------------------------
    def _mic_cb(self, indata, frames, tinfo, status):
        # When muted, push silence so the persistent Deepgram socket stays
        # alive and doesn't invent a "user stopped speaking" event.
        payload = bytes(len(indata)) if self.muted else bytes(indata)
        try:
            self.loop.call_soon_threadsafe(self.mic_q.put_nowait, payload)
        except RuntimeError:
            pass

    def _drain_mic(self):
        while not self.mic_q.empty():
            try:
                self.mic_q.get_nowait()
            except Exception:
                break

    # ---- persistent Deepgram session -------------------------------------
    async def _open_deepgram(self):
        headers = {"Authorization": f"Token {os.environ['DEEPGRAM_API_KEY']}"}
        try:
            self.dg_ws = await websockets.connect(self.dg_url, additional_headers=headers)
        except TypeError:
            self.dg_ws = await websockets.connect(self.dg_url, extra_headers=headers)

        async def sender():
            try:
                while True:
                    chunk = await self.mic_q.get()
                    try:
                        await self.dg_ws.send(chunk)
                    except Exception:
                        return
            except asyncio.CancelledError:
                return

        self.dg_sender_task = asyncio.create_task(sender())

    # ---- one full turn ----------------------------------------------------
    async def run(self):
        stream = sd.RawInputStream(
            samplerate=SR_IN, channels=1, dtype="int16",
            blocksize=int(SR_IN * BLOCK_MS / 1000),
            callback=self._mic_cb,
        )
        stream.start()
        lang_label = language_name(self.language)
        voice_label = cartesia_voice_name(self.language)
        print(f"{GREEN}{BOLD}🎙  Listening ({lang_label}). Start speaking — Alex will respond.{END}")
        print(f"{GRAY}   Voice: {voice_label} | Model: {cartesia_model(self.language)}{END}")
        print(f"{GRAY}   (Ctrl+C to quit. Headphones recommended.){END}\n")
        try:
            await self._open_deepgram()
            # Kick off with a greeting so the candidate isn't stared at silently
            if self.language == "en":
                greeting = "Hi there, I'm Alex. Thanks for hopping on. How's your day going so far?"
            else:
                greeting = (
                    f"Hi there, I'm Alex. Thanks for joining today. "
                    f"Feel free to speak in {lang_label} — I'll follow your lead. How's your day going?"
                )
            await self._speak(greeting, lang_override="en")
            while True:
                await self._one_turn()
        finally:
            stream.stop(); stream.close()
            if self.dg_sender_task:
                self.dg_sender_task.cancel()
            if self.dg_ws is not None:
                asyncio.create_task(_safe_close(self.dg_ws))
            if self.out is not None:
                try:
                    self.out.stop(); self.out.close()
                except Exception:
                    pass
            await self.http.aclose()
            self._print_cost_summary()

    async def _one_turn(self):
        # 1. Listen — stream mic to Deepgram until speech_final
        final_text, t_speech_end = await self._listen()
        if not final_text:
            return
        print(f"\r{CYAN}you  : {final_text}{' ' * 30}{END}")
        self.turn_number += 1

        # 2. Think — stream full Groq response (it's fast enough that chunking hurts more than helps)
        self.history.append({"role": "user", "content": final_text})
        t_llm_start = time.perf_counter()
        stream_resp = await self.groq.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=self.history,
            temperature=0.6,
            max_tokens=80,
            stream=True,
        )
        full = ""
        t_llm_ttft: float | None = None
        usage_data = {"prompt_tokens": 0, "completion_tokens": 0}
        async for ck in stream_resp:
            d = ck.choices[0].delta.content or ""
            if not d:
                continue
            if t_llm_ttft is None:
                t_llm_ttft = time.perf_counter()
            full += d
            if hasattr(ck, "x_groq") and ck.x_groq and hasattr(ck.x_groq, "usage"):
                usage_data["prompt_tokens"] = ck.x_groq.usage.prompt_tokens
                usage_data["completion_tokens"] = ck.x_groq.usage.completion_tokens
        t_llm_done = time.perf_counter()
        self.history.append({"role": "assistant", "content": full})

        # 3. Speak — stream TTS bytes directly to the persistent output device
        self.muted = True
        self._drain_mic()
        self._ensure_out()

        t_tts_start = time.perf_counter()
        t_tts_ttfb, bytes_written = await self._stream_tts(
            full, self.language, t_speech_end, t_llm_start, t_llm_ttft, t_llm_done, t_tts_start,
        )

        # Wait for internal buffer to drain
        if bytes_written > 0 and t_tts_ttfb is not None:
            audio_s = (bytes_written // 2) / SR_OUT
            elapsed = time.perf_counter() - t_tts_ttfb
            await asyncio.sleep(max(0.0, audio_s - elapsed) + 0.15)
        self.muted = False
        self._drain_mic()

        # 4. Track cost for this turn
        turn_cost = TurnCost(
            turn_number=self.turn_number,
            llm_input_tokens=usage_data["prompt_tokens"],
            llm_output_tokens=usage_data["completion_tokens"],
            tts_characters=len(full),
        )
        self.cost_tracker.add(turn_cost)

    async def _stream_tts(self, text, lang, t_speech, t_llm_s, t_llm_t, t_llm_d, t_tts_s):
        """Stream TTS audio to the speaker using the best available provider."""
        provider = tts_provider(lang)
        if provider == "cartesia":
            return await self._stream_cartesia(text, lang, t_speech, t_llm_s, t_llm_t, t_llm_d, t_tts_s)
        return await self._stream_sarvam(text, lang, t_speech, t_llm_s, t_llm_t, t_llm_d, t_tts_s)

    async def _stream_cartesia(self, text, lang, t_speech, t_llm_s, t_llm_t, t_llm_d, t_tts_s):
        t_tts_ttfb = None
        bytes_written = 0
        leftover = b""
        reported = False
        async with self.http.stream(
            "POST", CARTESIA_URL,
            json=cartesia_payload(text, lang), headers=cartesia_headers(),
        ) as resp:
            resp.raise_for_status()
            async for block in resp.aiter_bytes():
                if t_tts_ttfb is None:
                    t_tts_ttfb = time.perf_counter()
                data = leftover + block
                if len(data) % 2:
                    leftover = data[-1:]
                    data = data[:-1]
                else:
                    leftover = b""
                if data:
                    await asyncio.to_thread(self.out.write, data)
                    bytes_written += len(data)
                if not reported and t_tts_ttfb is not None:
                    reported = True
                    self._report(t_speech, t_llm_s, t_llm_t, t_llm_d, t_tts_s, t_tts_ttfb)
                    print(f"{GREEN}alex : {text}{END}\n")
        if leftover:
            await asyncio.to_thread(self.out.write, leftover + b"\x00")
            bytes_written += 2
        return t_tts_ttfb, bytes_written

    async def _stream_sarvam(self, text, lang, t_speech, t_llm_s, t_llm_t, t_llm_d, t_tts_s):
        """TTS via Sarvam AI Bulbul — native Indian language voices.

        Sarvam's REST API is batch (generates full audio before responding).
        We use MP3 codec (smallest payload → fastest transfer) and decode
        to PCM with miniaudio for playback.
        """
        import base64
        import miniaudio

        payload = {
            "text": text,
            "target_language_code": sarvam_lang(lang),
            "model": "bulbul:v2",
            "speaker": sarvam_speaker(lang),
            "speech_sample_rate": 24000,
            "output_audio_codec": "mp3",
            "pace": 1.15,
        }
        headers = {
            "api-subscription-key": os.environ["SARVAM_API_KEY"],
            "Content-Type": "application/json",
        }

        resp = await self.http.post(SARVAM_URL, json=payload, headers=headers)
        t_tts_ttfb = time.perf_counter()

        if resp.status_code != 200:
            print(f"{YELLOW}  Sarvam TTS error: {resp.status_code} {resp.text[:200]}{END}")
            return t_tts_ttfb, 0

        self._report(t_speech, t_llm_s, t_llm_t, t_llm_d, t_tts_s, t_tts_ttfb)
        print(f"{GREEN}alex : {text}{END}\n")

        data = resp.json()
        audio_b64 = data.get("audios", [""])[0]
        bytes_written = 0
        if audio_b64:
            mp3_bytes = base64.b64decode(audio_b64)
            # Decode MP3 → PCM s16le 24kHz mono
            decoded = miniaudio.decode(
                mp3_bytes,
                output_format=miniaudio.SampleFormat.SIGNED16,
                nchannels=1,
                sample_rate=SR_OUT,
            )
            pcm = bytes(decoded.samples)
            if pcm:
                await asyncio.to_thread(self.out.write, pcm)
                bytes_written = len(pcm)
        return t_tts_ttfb, bytes_written

    def _report(self, t_speech, t_llm_s, t_llm_t, t_llm_d, t_tts_s, t_tts_b):
        def ms(a, b): return (b - a) * 1000
        total = ms(t_speech, t_tts_b)
        listen_llm_gap = ms(t_speech, t_llm_s)
        llm_ttft_ms = ms(t_llm_s, t_llm_t) if t_llm_t else 0
        llm_full_ms = ms(t_llm_s, t_llm_d)
        llm_tts_gap = ms(t_llm_d, t_tts_s)
        tts_ttfb_ms = ms(t_tts_s, t_tts_b)
        provider = tts_provider(self.language).capitalize()
        verdict = f"{GREEN}✅ under 800ms{END}" if total < 800 else f"{YELLOW}⚠  over 800ms{END}"
        print(f"{YELLOW}  ┌─ LATENCY ─────────────────────────────────")
        print(f"{YELLOW}  │  listen → llm gap           {listen_llm_gap:6.0f} ms")
        print(f"{YELLOW}  │  Groq LLM TTFT              {llm_ttft_ms:6.0f} ms")
        print(f"{YELLOW}  │  Groq full response         {llm_full_ms:6.0f} ms")
        print(f"{YELLOW}  │  llm → tts gap              {llm_tts_gap:6.0f} ms")
        print(f"{YELLOW}  │  {provider} TTS TTFB          {tts_ttfb_ms:6.0f} ms")
        print(f"{YELLOW}  │  speech-end → first audio  {BOLD}{total:6.0f}{END}{YELLOW} ms  {verdict}{YELLOW}")
        print(f"{YELLOW}  └────────────────────────────────────────────{END}")

    # ---- Deepgram streaming STT ------------------------------------------
    async def _listen(self) -> tuple[str, float | None]:
        """Read from the persistent Deepgram socket until this turn completes.

        Uses an ``armed`` guard: stale speech_final/UtteranceEnd messages left
        over from the previous turn (or from silence during TTS) are ignored
        until we've seen a fresh interim transcript for *this* turn.
        """
        final_text = ""
        t_speech_end: float | None = None
        last_final_text = ""
        last_interim_text = ""
        armed = False

        async for msg in self.dg_ws:
            data = json.loads(msg)
            msg_type = data.get("type")
            if msg_type == "Results":
                alt = (data.get("channel", {}).get("alternatives") or [{}])[0]
                text = (alt.get("transcript") or "").strip()
                if text:
                    armed = True
                    last_interim_text = text
                    sys.stdout.write(f"\r{GRAY}you  : {text}{' ' * 30}{END}")
                    sys.stdout.flush()
                    if data.get("is_final"):
                        last_final_text = text
                if armed and data.get("speech_final"):
                    final_text = last_final_text or last_interim_text
                    t_speech_end = time.perf_counter()
                    break
            elif msg_type == "UtteranceEnd":
                if armed and (last_final_text or last_interim_text):
                    final_text = last_final_text or last_interim_text
                    t_speech_end = time.perf_counter()
                    break
        return final_text, t_speech_end

    # ---- Cartesia streaming TTS ------------------------------------------
    async def _tts(self, text: str) -> tuple[bytes, float]:
        if not text.strip():
            return b"", time.perf_counter()
        audio = bytearray()
        t_ttfb: float | None = None
        async with self.http.stream(
            "POST", CARTESIA_URL, json=cartesia_payload(text, self.language), headers=cartesia_headers()
        ) as resp:
            resp.raise_for_status()
            async for block in resp.aiter_bytes():
                if t_ttfb is None:
                    t_ttfb = time.perf_counter()
                audio.extend(block)
        return bytes(audio), t_ttfb or time.perf_counter()

    async def _speak(self, text: str, lang_override: str | None = None):
        """Fire a prewritten line through TTS (used for the greeting).

        The greeting is always English text, so pass lang_override="en" to
        avoid sending English text with a non-English language code.
        """
        tts_lang = lang_override or self.language
        self.muted = True
        self._drain_mic()
        self._ensure_out()
        self.history.append({"role": "assistant", "content": text})
        print(f"{GREEN}alex : {text}{END}\n")
        bytes_written = 0
        t_first = None
        leftover = b""
        try:
            async with self.http.stream(
                "POST", CARTESIA_URL,
                json=cartesia_payload(text, tts_lang), headers=cartesia_headers(),
            ) as resp:
                resp.raise_for_status()
                async for block in resp.aiter_bytes():
                    if t_first is None:
                        t_first = time.perf_counter()
                    data = leftover + block
                    if len(data) % 2:
                        leftover = data[-1:]
                        data = data[:-1]
                    else:
                        leftover = b""
                    if data:
                        await asyncio.to_thread(self.out.write, data)
                        bytes_written += len(data)
            if leftover:
                await asyncio.to_thread(self.out.write, leftover + b"\x00")
                bytes_written += 2
        finally:
            if bytes_written and t_first:
                audio_s = (bytes_written // 2) / SR_OUT
                elapsed = time.perf_counter() - t_first
                await asyncio.sleep(max(0.0, audio_s - elapsed) + 0.15)
            self.muted = False
            self._drain_mic()

    def _print_cost_summary(self):
        s = self.cost_tracker.summary()
        print(f"\n{YELLOW}{BOLD}{'=' * 50}")
        print(f"  COST SUMMARY ({self.turn_number} turns)")
        print(f"{'=' * 50}{END}")
        bd = s["breakdown"]
        print(f"{YELLOW}  LLM (Groq)    : ${bd['llm']:.6f}")
        print(f"  TTS (Cartesia): ${bd['tts']:.6f}")
        print(f"  STT (Deepgram): ${bd['stt']:.6f}")
        print(f"  {BOLD}Total         : ${s['total_cost_usd']:.6f}{END}")
        print(f"{YELLOW}{'=' * 50}{END}")


async def main():
    ap = argparse.ArgumentParser(description="Live AI interviewer demo")
    ap.add_argument(
        "--language", "-l",
        default=DEFAULT_LANGUAGE,
        choices=list(SUPPORTED_LANGUAGES.keys()),
        help="Interview language (default: en). Supports: " + ", ".join(
            f"{k} ({v['name']})" for k, v in SUPPORTED_LANGUAGES.items()
        ),
    )
    args = ap.parse_args()

    required = ["GROQ_API_KEY", "CARTESIA_API_KEY", "DEEPGRAM_API_KEY"]
    if tts_provider(args.language) == "sarvam":
        required.append("SARVAM_API_KEY")
    for k in required:
        if not os.environ.get(k):
            raise SystemExit(f"missing env var: {k}")
    try:
        await LiveAgent(language=args.language).run()
    except (KeyboardInterrupt, asyncio.CancelledError):
        print("\nbye")


if __name__ == "__main__":
    asyncio.run(main())
