import json
import logging
import os
import uuid
from pathlib import Path

from dotenv import load_dotenv
from livekit.agents import (
    AutoSubscribe,
    JobContext,
    WorkerOptions,
    cli,
    llm,
)
from livekit.agents.pipeline import VoicePipelineAgent
from livekit.plugins import cartesia, deepgram, openai, silero
from livekit.plugins.turn_detector import EOUModel

import db
from costs import DEFAULT_LANGUAGE, SessionCostTracker, TurnCost, deepgram_lang, cartesia_lang, cartesia_model, cartesia_voice, language_name
from evaluator import AsyncEvaluator
from recording import start_room_recording, stop_recording
from state_machine import InterviewContext, InterviewStage

load_dotenv()
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("interview-agent")


def load_candidate(job: JobContext) -> tuple[InterviewContext, str | None]:
    """Pull candidate payload from room metadata. Returns (context, session_id)."""
    meta = {}
    try:
        if job.room.metadata:
            meta = json.loads(job.room.metadata)
    except Exception:
        pass

    demo = Path(__file__).parent / "demo_candidate.json"
    if not meta and demo.exists():
        meta = json.loads(demo.read_text())

    ctx = InterviewContext(
        candidate_name=meta.get("name", "there"),
        resume_json=meta.get("resume", {}),
        role_context=meta.get("role_context", "Senior Backend Engineer"),
        technical_prompt=meta.get(
            "technical_prompt",
            "Design a URL shortener that handles 10k writes/sec and 100k reads/sec globally.",
        ),
        language=meta.get("language", DEFAULT_LANGUAGE),
    )
    return ctx, meta.get("session_id")


class InterviewFunctions(llm.FunctionContext):
    def __init__(self, ctx: InterviewContext, agent_ref: dict, evaluator: AsyncEvaluator):
        super().__init__()
        self.ctx = ctx
        self.agent_ref = agent_ref
        self.evaluator = evaluator

    @llm.ai_callable(description="Move the interview to the next stage when current stage goals are met.")
    async def advance_stage(self) -> str:
        prev = self.ctx.stage
        new = self.ctx.advance()
        log.info("stage %s -> %s", prev, new)
        agent: VoicePipelineAgent = self.agent_ref.get("agent")
        if agent is not None:
            agent.chat_ctx.messages.clear()
            agent.chat_ctx.append(role="system", text=self.ctx.system_prompt())
        if new == InterviewStage.DONE:
            return "Interview complete."
        return f"Advanced to {new.value}."

    @llm.ai_callable(description="Flag a serious concern about the candidate for the evaluator.")
    async def flag_concern(self, reason: str) -> str:
        self.evaluator.submit(self.ctx.stage.value, "[FLAG]", reason)
        return "Flagged."


async def entrypoint(job: JobContext):
    await job.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
    participant = await job.wait_for_participant()
    log.info("candidate joined: %s", participant.identity)

    db.init()
    ctx, session_id = load_candidate(job)
    session_id = session_id or str(uuid.uuid4())
    lang = ctx.language
    log.info("interview language: %s (%s)", lang, language_name(lang))

    if not db.get_session(session_id):
        db.create_session(
            session_id, job.room.name, ctx.candidate_name,
            ctx.role_context, ctx.technical_prompt, ctx.resume_json,
            language=lang,
        )

    cost_tracker = SessionCostTracker(session_id=session_id)

    egress_id = await start_room_recording(job.room.name)
    if egress_id:
        log.info("recording started: %s", egress_id)

    evaluator = AsyncEvaluator(session_id=session_id)
    evaluator.start()

    initial_chat = llm.ChatContext().append(role="system", text=ctx.system_prompt())

    agent_ref: dict = {}
    fnc_ctx = InterviewFunctions(ctx, agent_ref, evaluator)

    agent = VoicePipelineAgent(
        vad=silero.VAD.load(min_silence_duration=0.2),
        stt=deepgram.STT(
            model="nova-3",
            language=deepgram_lang(lang),
            smart_format=True,
        ),
        llm=openai.LLM.with_groq(model="llama-3.3-70b-versatile", temperature=0.7),
        tts=cartesia.TTS(
            model=cartesia_model(lang),
            voice=cartesia_voice(lang),
            language=cartesia_lang(lang),
        ),
        turn_detector=EOUModel(),
        chat_ctx=initial_chat,
        fnc_ctx=fnc_ctx,
        allow_interruptions=True,
        interrupt_speech_duration=0.4,
        interrupt_min_words=2,
        min_endpointing_delay=0.3,
    )
    agent_ref["agent"] = agent

    last_question = {"text": ""}
    turn_counter = {"n": 0}

    @agent.on("agent_speech_committed")
    def _on_agent_speech(msg: llm.ChatMessage):
        last_question["text"] = msg.content or ""

    @agent.on("user_speech_committed")
    def _on_user_speech(msg: llm.ChatMessage):
        answer = msg.content or ""
        ctx.transcript.append({"role": "user", "text": answer, "stage": ctx.stage.value})
        ctx.turn_count_in_stage += 1
        turn_counter["n"] += 1
        evaluator.submit(ctx.stage.value, last_question["text"], answer)

    # Greeting — adapt to language
    if lang == "en":
        greeting = f"Hi {ctx.candidate_name}, I'm Alex. Thanks for making the time today. How are you doing?"
    else:
        lang_label = language_name(lang)
        greeting = (
            f"Hi {ctx.candidate_name}, I'm Alex. Thanks for joining today. "
            f"Feel free to respond in {lang_label} — I'll follow your lead. How are you doing?"
        )

    agent.start(job.room, participant)
    await agent.say(greeting, allow_interruptions=True)

    try:
        await job._shutdown_event.wait()
    finally:
        await evaluator.stop()
        if egress_id:
            try:
                await stop_recording(egress_id)
            except Exception as e:
                log.warning("egress stop failed: %s", e)
        db.mark_session_ended(session_id, recording_url=f"s3://{job.room.name}.ogg" if egress_id else None)

        report = evaluator.final_report()
        report["language"] = lang
        report["cost_summary"] = cost_tracker.summary()
        report_path = Path(__file__).parent / "reports" / f"{session_id}.json"
        report_path.parent.mkdir(exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2))
        log.info("session %s ended, report saved: %s", session_id, report_path)


if __name__ == "__main__":
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))
