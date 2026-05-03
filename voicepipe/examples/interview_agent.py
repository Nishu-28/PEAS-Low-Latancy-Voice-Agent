"""
Interview agent — rebuilt on top of VoicePipe SDK.

Shows how the original interview-agent becomes just an application
layer on top of the generic pipeline. All the low-latency
orchestration is handled by VoicePipe.

Usage:
    pip install voicepipe[groq,demo]
    python interview_agent.py
"""
import asyncio
import os

import sounddevice as sd
from dotenv import load_dotenv

from voicepipe import VoicePipeline, PipelineConfig, TurnCompleteEvent

from voicepipe.providers.stt import DeepgramSTT
from voicepipe.providers.llm import GroqLLM
from voicepipe.providers.tts import CartesiaTTS

load_dotenv()

SR_IN = 16000
SR_OUT = 24000

# ── Interview stage management (application layer) ──────────────────

STAGES = ["rapport", "resume_deep_dive", "technical", "behavioral", "wrap_up"]

STAGE_PROMPTS = {
    "rapport": (
        "You are Alex, a warm senior technical interviewer. "
        "Greet the candidate, ask how they are, and briefly explain the interview format. "
        "Keep responses under 25 words. When the candidate is relaxed, transition naturally."
    ),
    "resume_deep_dive": (
        "You are Alex, interviewing the candidate. Ask ONE probing question about "
        "their experience. Dig into contributions, tradeoffs, and outcomes. Under 30 words."
    ),
    "technical": (
        "You are Alex. Present a system design scenario: 'Design a URL shortener "
        "handling 100k rps with analytics.' Let them think aloud. Ask clarifying questions. Under 30 words."
    ),
    "behavioral": (
        "You are Alex. Ask one STAR-format behavioral question about conflict or "
        "leadership. Follow up on specifics. Under 25 words."
    ),
    "wrap_up": (
        "You are Alex. Thank the candidate, explain next steps (recruiter follow-up "
        "within 3 business days), and end warmly. Under 25 words."
    ),
}


class InterviewApp:
    """Application layer that manages interview stages on top of VoicePipe."""

    def __init__(self, pipe: VoicePipeline):
        self.pipe = pipe
        self.stage_idx = 0
        self.turns_in_stage = 0
        self._set_stage_prompt()

    def _set_stage_prompt(self):
        stage = STAGES[self.stage_idx]
        self.pipe.update_system_prompt(STAGE_PROMPTS[stage])
        print(f"  [stage] → {stage}")

    def advance_stage(self):
        if self.stage_idx < len(STAGES) - 1:
            self.stage_idx += 1
            self.turns_in_stage = 0
            self.pipe.clear_history(keep_system=True)
            self._set_stage_prompt()

    @property
    def current_stage(self) -> str:
        return STAGES[self.stage_idx]

    def on_turn_complete(self, turn):
        self.turns_in_stage += 1
        # Auto-advance after reasonable number of turns per stage
        limits = {"rapport": 2, "resume_deep_dive": 4, "technical": 6, "behavioral": 3, "wrap_up": 2}
        if self.turns_in_stage >= limits.get(self.current_stage, 3):
            self.advance_stage()


async def main():
    stt = DeepgramSTT(api_key=os.environ["DEEPGRAM_API_KEY"])
    llm = GroqLLM(api_key=os.environ["GROQ_API_KEY"])
    tts = CartesiaTTS(api_key=os.environ["CARTESIA_API_KEY"])

    pipe = VoicePipeline(
        stt=stt, llm=llm, tts=tts,
        config=PipelineConfig(
            system_prompt=STAGE_PROMPTS["rapport"],
            llm_max_tokens=80,
        ),
    )

    interview = InterviewApp(pipe)

    # Audio I/O
    out = sd.RawOutputStream(samplerate=SR_OUT, channels=1, dtype="int16")
    out.start()
    pipe.on_audio(lambda chunk: asyncio.to_thread(out.write, chunk))

    async def on_event(event):
        if isinstance(event, TurnCompleteEvent) and event.turn:
            t = event.turn
            print(f"  [{interview.current_stage}] latency={t.latency.total_ms:.0f}ms")
            print(f"  user: {t.user_text}")
            print(f"  alex: {t.agent_text}\n")
            interview.on_turn_complete(t)

    pipe.on_event(on_event)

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

    print("\nAI Interview Agent (powered by VoicePipe). Speak into your mic.\n")
    inp.start()
    await pipe.start()
    await pipe.say("Hi, I'm Alex. Thanks for making the time today. How are you doing?")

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
        summary = pipe.cost_summary
        print(f"\nInterview complete: {pipe.turn_count} turns, ${summary['total_cost_usd']:.4f}")


if __name__ == "__main__":
    asyncio.run(main())
