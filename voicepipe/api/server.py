"""VoicePipe managed API server.

Provides REST endpoints for session management and a WebSocket
endpoint for real-time voice streaming.
"""
from __future__ import annotations

import asyncio
import logging
import os
import time

from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from voicepipe.api.auth import Tenant, TenantStore
from voicepipe.api.models import (
    CreateSessionRequest,
    CreateSessionResponse,
    CreateTenantRequest,
    CreateTenantResponse,
    LanguagesResponse,
    SessionStatus,
    UsageResponse,
)
from voicepipe.core.pipeline import PipelineConfig, VoicePipeline
from voicepipe.language.router import LanguageRouter
from voicepipe.transport.websocket import WebSocketSession

log = logging.getLogger("voicepipe.api")

# ── Globals ─────────────────────────────────────────────────────────────────

tenant_store = TenantStore()
language_router = LanguageRouter()
active_sessions: dict[str, WebSocketSession] = {}

app = FastAPI(
    title="VoicePipe API",
    description="Ultra-low-latency voice agent pipeline as a service",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("ALLOWED_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Auth dependency ─────────────────────────────────────────────────────────

def require_auth(x_api_key: str = Header(default="")) -> Tenant:
    tenant = tenant_store.authenticate(x_api_key)
    if not tenant:
        raise HTTPException(401, "invalid or missing API key")
    return tenant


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
    raise HTTPException(400, f"unsupported LLM provider: {req.llm_provider}")


def _build_tts(req: CreateSessionRequest):
    lang_cfg = language_router.get(req.language)

    # Auto-select provider based on language if not specified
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
    raise HTTPException(400, f"unsupported TTS provider: {provider}")


# ── REST endpoints ──────────────────────────────────────────────────────────

@app.post("/v1/sessions", response_model=CreateSessionResponse)
async def create_session(req: CreateSessionRequest, tenant: Tenant = Depends(require_auth)):
    if not tenant.can_start_session:
        raise HTTPException(402, "usage limit reached — upgrade your plan")

    if req.language not in language_router.supported:
        raise HTTPException(400, f"unsupported language: {req.language}")

    active_count = sum(1 for s in active_sessions.values())
    if active_count >= tenant.max_concurrent_sessions:
        raise HTTPException(429, "concurrent session limit reached")

    config = PipelineConfig(
        system_prompt=req.system_prompt,
        language=req.language,
        allow_interruptions=req.allow_interruptions,
        llm_temperature=req.temperature,
        llm_max_tokens=req.max_tokens,
    )

    host = os.environ.get("API_HOST", "localhost:8080")
    scheme = "wss" if os.environ.get("USE_TLS") else "ws"

    return CreateSessionResponse(
        session_id=config.session_id,
        websocket_url=f"{scheme}://{host}/v1/ws/{config.session_id}",
        expires_at=time.time() + 3600,
        language=req.language,
        providers={
            "stt": f"{req.stt_provider}/{req.stt_model}",
            "llm": f"{req.llm_provider}/{req.llm_model}",
            "tts": req.tts_provider,
        },
    )


@app.get("/v1/sessions/{session_id}", response_model=SessionStatus)
async def get_session(session_id: str, tenant: Tenant = Depends(require_auth)):
    session = active_sessions.get(session_id)
    if not session:
        raise HTTPException(404, "session not found")
    pipe = session._pipeline
    return SessionStatus(
        session_id=session_id,
        status="active",
        turn_count=pipe.turn_count,
        total_cost_usd=pipe._session_cost.total_usd,
        latency_summary=pipe.latency_summary,
        duration_seconds=0.0,
    )


@app.get("/v1/languages", response_model=LanguagesResponse)
async def list_languages():
    return LanguagesResponse(languages=language_router.supported)


@app.get("/v1/usage", response_model=UsageResponse)
async def get_usage(tenant: Tenant = Depends(require_auth)):
    active_count = sum(1 for s in active_sessions.values())
    return UsageResponse(
        tenant_id=tenant.tenant_id,
        plan=tenant.plan,
        used_minutes=round(tenant.used_minutes, 2),
        remaining_minutes=round(tenant.minutes_remaining, 2),
        active_sessions=active_count,
    )


# ── Admin endpoints (protected separately in production) ────────────────────

@app.post("/v1/admin/tenants", response_model=CreateTenantResponse)
async def create_tenant(req: CreateTenantRequest):
    admin_key = os.environ.get("VOICEPIPE_ADMIN_KEY", "")
    if not admin_key:
        raise HTTPException(500, "admin key not configured")
    tenant, raw_key = tenant_store.create_tenant(req.name, req.plan)
    return CreateTenantResponse(
        tenant_id=tenant.tenant_id,
        api_key=raw_key,
        plan=tenant.plan,
    )


# ── WebSocket endpoint ─────────────────────────────────────────────────────

@app.websocket("/v1/ws/{session_id}")
async def websocket_endpoint(ws: WebSocket, session_id: str):
    await ws.accept()

    # Expect first message to be auth
    try:
        init_msg = await asyncio.wait_for(ws.receive_json(), timeout=10)
    except Exception:
        await ws.close(1008, "auth timeout")
        return

    api_key = init_msg.get("api_key", "")
    tenant = tenant_store.authenticate(api_key)
    if not tenant:
        await ws.close(1008, "invalid API key")
        return

    # Build the pipeline from session config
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
    active_sessions[session_id] = session

    try:
        await session.run()
    except WebSocketDisconnect:
        log.info("client disconnected: %s", session_id)
    finally:
        active_sessions.pop(session_id, None)


# ── Health check ────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "active_sessions": len(active_sessions),
        "supported_languages": len(language_router.supported),
    }
