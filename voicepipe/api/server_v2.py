"""VoicePipe API Server v2 — full SaaS with DB, webhooks, dashboard.

This is the production-ready server that replaces the Phase 1 in-memory
server with PostgreSQL persistence, webhook delivery, and dashboard APIs.

Usage:
    export DATABASE_URL=postgresql://user:pass@localhost:5432/voicepipe
    export DEEPGRAM_API_KEY=...
    export GROQ_API_KEY=...
    export CARTESIA_API_KEY=...
    export VOICEPIPE_ADMIN_KEY=my-admin-key
    uvicorn voicepipe.api.server_v2:app --host 0.0.0.0 --port 8080
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
import uuid

from dotenv import load_dotenv
load_dotenv()

from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from voicepipe.api.models import (
    CreateSessionRequest,
    CreateSessionResponse,
    CreateTenantRequest,
    CreateTenantResponse,
    LanguagesResponse,
)
from voicepipe.core.pipeline import PipelineConfig, TurnCompleteEvent, VoicePipeline
from voicepipe.db import repository as repo
from voicepipe.db.engine import create_tables, get_db, init_engine
from voicepipe.db.models import Tenant
from voicepipe.language.router import LanguageRouter
from voicepipe.transport.websocket import WebSocketSession
from voicepipe.webhooks.delivery import WebhookDeliverer, turn_complete_event, session_ended_event

log = logging.getLogger("voicepipe.api.v2")

language_router = LanguageRouter()
active_sessions: dict[str, dict] = {}  # session_id -> {session, tenant_id, started_at}
webhook_deliverer = WebhookDeliverer(db_persist=True)


# ── Lifespan ────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_engine()
    # Try creating tables with retry (Neon free tier wakes from sleep slowly)
    for attempt in range(3):
        try:
            await asyncio.wait_for(create_tables(), timeout=15)
            log.info("database connected")
            break
        except Exception as e:
            log.warning("db connect attempt %d failed: %s", attempt + 1, e)
            if attempt == 2:
                log.error("could not connect to database, starting anyway")
            else:
                await asyncio.sleep(2)
    webhook_deliverer.start()
    log.info("voicepipe v2 server started")
    yield
    await webhook_deliverer.stop()
    log.info("voicepipe v2 server stopped")


app = FastAPI(
    title="VoicePipe API",
    description="Ultra-low-latency voice agent pipeline as a service",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("ALLOWED_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount dashboard router
from voicepipe.dashboard.router import router as dashboard_router
app.include_router(dashboard_router)

# Mount self-serve auth routes
from voicepipe.api.auth_routes import router as auth_router
app.include_router(auth_router)


# ── Auth ────────────────────────────────────────────────────────────────────

async def require_auth(x_api_key: str = Header(default="")) -> Tenant:
    async with get_db() as db:
        tenant = await repo.get_tenant_by_api_key(db, x_api_key)
    if not tenant:
        raise HTTPException(401, "invalid or missing API key")
    return tenant


def require_admin(x_admin_key: str = Header(default="")) -> None:
    admin_key = os.environ.get("VOICEPIPE_ADMIN_KEY", "")
    if not admin_key or x_admin_key != admin_key:
        raise HTTPException(403, "admin access required")


# ── Provider factory ────────────────────────────────────────────────────────

def _build_stt(req: CreateSessionRequest):
    from voicepipe.providers.stt.deepgram import DeepgramSTT
    lang_cfg = language_router.get(req.language)
    return DeepgramSTT(
        api_key=os.environ["DEEPGRAM_API_KEY"],
        model=req.stt_model,
        language=lang_cfg.deepgram_code,
    )


def _build_llm(req: CreateSessionRequest):
    if req.llm_provider == "groq":
        from voicepipe.providers.llm.groq import GroqLLM
        return GroqLLM(api_key=os.environ["GROQ_API_KEY"], model=req.llm_model)
    elif req.llm_provider == "openai":
        from voicepipe.providers.llm.openai_compat import OpenAILLM
        return OpenAILLM(api_key=os.environ["OPENAI_API_KEY"], model=req.llm_model)
    elif req.llm_provider == "anthropic":
        from voicepipe.providers.llm.anthropic import AnthropicLLM
        return AnthropicLLM(api_key=os.environ["ANTHROPIC_API_KEY"], model=req.llm_model)
    elif req.llm_provider == "cerebras":
        from voicepipe.providers.llm.cerebras import CerebrasLLM
        return CerebrasLLM(api_key=os.environ["CEREBRAS_API_KEY"], model=req.llm_model)
    elif req.llm_provider == "together":
        from voicepipe.providers.llm.together import TogetherLLM
        return TogetherLLM(api_key=os.environ["TOGETHER_API_KEY"], model=req.llm_model)
    raise HTTPException(400, f"unsupported LLM provider: {req.llm_provider}")


def _build_tts(req: CreateSessionRequest):
    lang_cfg = language_router.get(req.language)
    provider = req.tts_provider
    if provider == "auto":
        provider = lang_cfg.tts_provider

    if provider == "cartesia":
        from voicepipe.providers.tts.cartesia import CartesiaTTS
        return CartesiaTTS(
            api_key=os.environ["CARTESIA_API_KEY"],
            voice_id=req.tts_voice or lang_cfg.cartesia_voice or "a0e99841-438c-4a64-b679-ae501e7d6091",
            model=lang_cfg.cartesia_model or "sonic-2",
            language=lang_cfg.code,
        )
    elif provider == "sarvam":
        from voicepipe.providers.tts.sarvam import SarvamTTS
        return SarvamTTS(
            api_key=os.environ["SARVAM_API_KEY"],
            language_code=lang_cfg.sarvam_code or "hi-IN",
            speaker=lang_cfg.sarvam_speaker or "shubh",
        )
    elif provider == "elevenlabs":
        from voicepipe.providers.tts.elevenlabs import ElevenLabsTTS
        return ElevenLabsTTS(
            api_key=os.environ["ELEVENLABS_API_KEY"],
            voice_id=req.tts_voice or "21m00Tcm4TlvDq8ikWAM",
        )
    elif provider == "deepgram-tts":
        from voicepipe.providers.tts.deepgram_tts import DeepgramTTS
        return DeepgramTTS(api_key=os.environ["DEEPGRAM_API_KEY"])
    raise HTTPException(400, f"unsupported TTS provider: {provider}")


# ── REST endpoints ──────────────────────────────────────────────────────────

@app.post("/v1/sessions", response_model=CreateSessionResponse)
async def create_session(req: CreateSessionRequest, tenant: Tenant = Depends(require_auth)):
    if req.language not in language_router.supported:
        raise HTTPException(400, f"unsupported language: {req.language}")

    async with get_db() as db:
        # Check usage limits
        usage = await repo.get_usage(db, tenant.id)
        used = usage.minutes_used if usage else 0.0
        if used >= tenant.max_minutes_per_month:
            raise HTTPException(402, "monthly usage limit reached — upgrade your plan")

        active_count = await repo.count_active_sessions(db, tenant.id)
        if active_count >= tenant.max_concurrent_sessions:
            raise HTTPException(429, "concurrent session limit reached")

        # Create session in DB
        session = await repo.create_session(
            db, tenant.id,
            language=req.language,
            system_prompt=req.system_prompt,
            llm_provider=req.llm_provider,
            llm_model=req.llm_model,
            tts_provider=req.tts_provider,
            stt_provider=req.stt_provider,
            config={
                "temperature": req.temperature,
                "max_tokens": req.max_tokens,
                "allow_interruptions": req.allow_interruptions,
            },
            metadata=req.metadata,
        )
        session_id = str(session.id)

        # Track usage
        await repo.increment_usage(db, tenant.id, sessions=1)

    host = os.environ.get("API_HOST", "localhost:8080")
    scheme = "wss" if os.environ.get("USE_TLS") else "ws"

    return CreateSessionResponse(
        session_id=session_id,
        websocket_url=f"{scheme}://{host}/v1/ws/{session_id}",
        expires_at=time.time() + 3600,
        language=req.language,
        providers={
            "stt": f"{req.stt_provider}/{req.stt_model}",
            "llm": f"{req.llm_provider}/{req.llm_model}",
            "tts": req.tts_provider,
        },
    )


@app.get("/v1/languages", response_model=LanguagesResponse)
async def list_languages():
    return LanguagesResponse(languages=language_router.supported)


# ── Admin endpoints ─────────────────────────────────────────────────────────

@app.post("/v1/admin/tenants", response_model=CreateTenantResponse)
async def create_tenant(
    req: CreateTenantRequest,
    _: None = Depends(require_admin),
):
    async with get_db() as db:
        tenant, raw_key = await repo.create_tenant(db, req.name, email=f"{req.name.lower().replace(' ', '.')}@voicepipe.io", plan=req.plan)
    return CreateTenantResponse(
        tenant_id=str(tenant.id),
        api_key=raw_key,
        plan=tenant.plan,
    )


# ── WebSocket endpoint ─────────────────────────────────────────────────────

@app.websocket("/v1/ws/{session_id}")
async def websocket_endpoint(ws: WebSocket, session_id: str):
    await ws.accept()

    # Auth handshake
    try:
        init_msg = await asyncio.wait_for(ws.receive_json(), timeout=10)
    except Exception:
        await ws.close(1008, "auth timeout")
        return

    api_key = init_msg.get("api_key", "")
    async with get_db() as db:
        tenant = await repo.get_tenant_by_api_key(db, api_key)
    if not tenant:
        await ws.close(1008, "invalid API key")
        return

    # Build pipeline
    session_config = init_msg.get("config", {})
    req = CreateSessionRequest(**session_config)

    try:
        stt = _build_stt(req)
        llm = _build_llm(req)
        tts = _build_tts(req)
    except Exception as e:
        await ws.close(1011, str(e))
        return

    config = PipelineConfig(
        session_id=session_id,
        system_prompt=req.system_prompt,
        language=req.language,
        allow_interruptions=req.allow_interruptions,
        llm_temperature=req.temperature,
        llm_max_tokens=req.max_tokens,
    )

    session = WebSocketSession(ws, stt, llm, tts, config)
    started_at = time.time()
    active_sessions[session_id] = {
        "session": session,
        "tenant_id": str(tenant.id),
        "started_at": started_at,
    }

    # Wire up DB persistence and webhooks for turn events
    async def on_turn_complete(event):
        if not isinstance(event, TurnCompleteEvent) or not event.turn:
            return
        turn = event.turn
        async with get_db() as db:
            await repo.record_turn(
                db, uuid.UUID(session_id), turn.number,
                user_text=turn.user_text,
                agent_text=turn.agent_text,
                language=turn.language,
                latency=turn.latency.to_dict(),
                cost_stt=turn.cost.stt,
                cost_llm=turn.cost.llm,
                cost_tts=turn.cost.tts,
                llm_input_tokens=turn.llm_usage.get("prompt_tokens", 0),
                llm_output_tokens=turn.llm_usage.get("completion_tokens", 0),
                interrupted=turn.interrupted,
            )
            await repo.increment_usage(
                db, tenant.id, turns=1, cost_usd=turn.cost.total,
            )

        # Webhook
        if tenant.webhook_url:
            webhook_deliverer.enqueue(turn_complete_event(
                tenant_id=str(tenant.id),
                session_id=session_id,
                url=tenant.webhook_url,
                turn_data=turn.to_dict(),
                secret=tenant.webhook_secret,
            ))

    session._pipeline.on_event(on_turn_complete)

    try:
        await session.run()
    except WebSocketDisconnect:
        log.info("client disconnected: %s", session_id)
    finally:
        # Mark session ended
        pipe = session._pipeline
        lat_summary = pipe.latency_summary

        async with get_db() as db:
            duration = time.time() - started_at
            await repo.end_session(
                db, uuid.UUID(session_id),
                latency_p50=lat_summary.get("total_p50_ms"),
                latency_p95=lat_summary.get("total_p95_ms"),
                under_800_pct=lat_summary.get("under_800ms_pct"),
            )
            await repo.increment_usage(
                db, tenant.id, minutes=duration / 60,
            )

        # Webhook for session end
        if tenant.webhook_url:
            webhook_deliverer.enqueue(session_ended_event(
                tenant_id=str(tenant.id),
                session_id=session_id,
                url=tenant.webhook_url,
                session_data={
                    "turn_count": pipe.turn_count,
                    "total_cost_usd": pipe._session_cost.total_usd,
                    "duration_seconds": time.time() - started_at,
                    "latency": lat_summary,
                },
                secret=tenant.webhook_secret,
            ))

        active_sessions.pop(session_id, None)


# ── Health ──────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "version": "0.2.0",
        "active_sessions": len(active_sessions),
        "languages": len(language_router.supported),
    }
