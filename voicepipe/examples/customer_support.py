"""
Customer support agent — shows how to build a domain-specific voice agent.

Demonstrates:
  - Custom system prompt
  - Hindi language support
  - Event-driven architecture (webhook simulation)
  - Dynamic prompt updates

Usage:
    pip install voicepipe[groq,demo]
    export DEEPGRAM_API_KEY=...
    export GROQ_API_KEY=...
    export CARTESIA_API_KEY=...
    python customer_support.py --language hi
"""
import argparse
import asyncio
import os

import sounddevice as sd
from dotenv import load_dotenv

from voicepipe import (
    VoicePipeline,
    PipelineConfig,
    TurnCompleteEvent,
    TranscriptEvent,
)
from voicepipe.providers.stt import DeepgramSTT
from voicepipe.providers.llm import GroqLLM
from voicepipe.providers.tts import CartesiaTTS, SarvamTTS
from voicepipe.language import LanguageRouter

load_dotenv()

SR_IN = 16000
SR_OUT = 24000

SYSTEM_PROMPT_EN = """You are Maya, a friendly customer support agent for TechMart Electronics.
You help customers with order tracking, returns, and product questions.
Respond in one short natural sentence, under 30 words. Be warm and helpful.
If the customer asks about an order, ask for their order number.
Never make up order information — say you'll look it up."""

SYSTEM_PROMPT_HI = """You are Maya, TechMart Electronics ki friendly customer support agent.
Aap customers ki order tracking, returns, aur product questions mein help karti hain.
Ek short natural sentence mein jawab do, 30 words se kam. Warm aur helpful raho.
Agar customer order ke baare mein puchhe, toh order number maango.
Kabhi bhi order information mat banao — bolo ki aap check karenge.

IMPORTANT: You MUST respond in Hindi. Technical terms may stay in English."""


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--language", "-l", default="en", choices=["en", "hi"])
    args = ap.parse_args()

    lang = args.language
    router = LanguageRouter()
    lang_cfg = router.get(lang)

    # ── Build providers ─────────────────────────────────────────────
    stt = DeepgramSTT(
        api_key=os.environ["DEEPGRAM_API_KEY"],
        language=lang_cfg.deepgram_code,
    )
    llm = GroqLLM(api_key=os.environ["GROQ_API_KEY"])

    if lang_cfg.tts_provider == "cartesia":
        tts = CartesiaTTS(
            api_key=os.environ["CARTESIA_API_KEY"],
            voice_id=lang_cfg.cartesia_voice,
            model=lang_cfg.cartesia_model,
            language=lang,
        )
    else:
        tts = SarvamTTS(
            api_key=os.environ["SARVAM_API_KEY"],
            language_code=lang_cfg.sarvam_code,
            speaker=lang_cfg.sarvam_speaker,
        )

    system_prompt = SYSTEM_PROMPT_HI if lang == "hi" else SYSTEM_PROMPT_EN

    pipe = VoicePipeline(
        stt=stt, llm=llm, tts=tts,
        config=PipelineConfig(
            system_prompt=system_prompt,
            language=lang,
            llm_max_tokens=100,
        ),
    )

    # ── Audio I/O ───────────────────────────────────────────────────
    out = sd.RawOutputStream(samplerate=SR_OUT, channels=1, dtype="int16")
    out.start()
    pipe.on_audio(lambda chunk: asyncio.to_thread(out.write, chunk))

    loop = asyncio.get_event_loop()
    mic_q: asyncio.Queue[bytes] = asyncio.Queue()

    def mic_cb(indata, *_):
        try:
            loop.call_soon_threadsafe(mic_q.put_nowait, bytes(indata))
        except RuntimeError:
            pass

    inp = sd.RawInputStream(
        samplerate=SR_IN, channels=1, dtype="int16",
        blocksize=int(SR_IN * 0.05), callback=mic_cb,
    )

    # ── Event handler (simulates webhook) ───────────────────────────
    async def on_event(event):
        if isinstance(event, TurnCompleteEvent) and event.turn:
            t = event.turn
            # In production, you'd POST this to the customer's webhook_url
            print(f"\n  [webhook] turn={t.number} latency={t.latency.total_ms:.0f}ms "
                  f"cost=${t.cost.total:.4f}")
            print(f"  [webhook] user: {t.user_text}")
            print(f"  [webhook] agent: {t.agent_text}\n")

    pipe.on_event(on_event)

    # ── Run ─────────────────────────────────────────────────────────
    lang_name = lang_cfg.name
    print(f"\nTechMart Support Agent ({lang_name}). Speak into your mic.\n")

    inp.start()
    await pipe.start()

    greeting = {
        "en": "Hi! Welcome to TechMart support. I'm Maya. How can I help you today?",
        "hi": "Namaste! TechMart support mein aapka swagat hai. Main Maya hoon. Kaise madad kar sakti hoon?",
    }
    await pipe.say(greeting.get(lang, greeting["en"]))

    try:
        while True:
            chunk = await mic_q.get()
            await pipe.feed_audio(chunk)
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        inp.stop(); inp.close()
        out.stop(); out.close()
        await pipe.stop()
        print(f"\nSession: {pipe.turn_count} turns, ${pipe._session_cost.total_usd:.4f}")


if __name__ == "__main__":
    asyncio.run(main())
