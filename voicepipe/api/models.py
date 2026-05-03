"""Pydantic models for the VoicePipe API."""
from __future__ import annotations

from pydantic import BaseModel, Field


class CreateSessionRequest(BaseModel):
    system_prompt: str = "You are a helpful voice assistant. Respond concisely."
    language: str = "en"
    llm_provider: str = "groq"
    llm_model: str = "llama-3.3-70b-versatile"
    tts_provider: str = "auto"
    tts_voice: str | None = None
    stt_provider: str = "deepgram"
    stt_model: str = "nova-3"
    temperature: float = Field(0.6, ge=0.0, le=2.0)
    max_tokens: int = Field(80, ge=10, le=500)
    allow_interruptions: bool = True
    webhook_url: str | None = None
    metadata: dict | None = None


class CreateSessionResponse(BaseModel):
    session_id: str
    websocket_url: str
    expires_at: float
    language: str
    providers: dict


class SessionStatus(BaseModel):
    session_id: str
    status: str  # active, ended
    turn_count: int
    total_cost_usd: float
    latency_summary: dict
    duration_seconds: float


class CreateTenantRequest(BaseModel):
    name: str
    plan: str = "free"


class CreateTenantResponse(BaseModel):
    tenant_id: str
    api_key: str
    plan: str
    message: str = "Store this API key securely — it cannot be retrieved later."


class UsageResponse(BaseModel):
    tenant_id: str
    plan: str
    used_minutes: float
    remaining_minutes: float
    active_sessions: int


class LanguagesResponse(BaseModel):
    languages: dict[str, str]
