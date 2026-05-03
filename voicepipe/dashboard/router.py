"""Dashboard API router — analytics, session history, usage, and settings.

Mount this router in the main FastAPI app to serve the dashboard backend.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel


def _to_dt(val) -> datetime:
    """Convert a value to datetime (handles SQLite string storage)."""
    if val is None:
        return datetime.now(timezone.utc)
    if isinstance(val, datetime):
        return val
    if isinstance(val, str):
        try:
            return datetime.fromisoformat(val.replace("+00", "+00:00"))
        except Exception:
            return datetime.now(timezone.utc)
    return datetime.now(timezone.utc)


def _dt_iso(val) -> str:
    return _to_dt(val).isoformat()


def _duration_sec(start, end) -> float:
    try:
        s = _to_dt(start)
        e = _to_dt(end) if end else datetime.now(timezone.utc)
        return max(0.0, (e - s).total_seconds())
    except Exception:
        return 0.0

from voicepipe.db.engine import get_db
from voicepipe.db import repository as repo
from voicepipe.db.models import Tenant

router = APIRouter(prefix="/v1/dashboard", tags=["dashboard"])


# ── Dependency: auth (shared with main API) ─────────────────────────────────

async def _get_tenant_from_key(
    x_api_key: str = Header(default=""),
    authorization: str = Header(default=""),
) -> Tenant:
    """Accept either X-API-Key (for pipeline calls) or Authorization: Bearer (for dashboard sessions)."""
    # Try session token first (dashboard frontend uses this)
    bearer = authorization.replace("Bearer ", "").strip()
    if bearer:
        from voicepipe.api.auth_routes import _sessions, _clean_expired
        import uuid as _uuid
        _clean_expired()
        session = _sessions.get(bearer)
        if session:
            async with get_db() as db:
                tenant = await repo.get_tenant(db, _uuid.UUID(session["tenant_id"]))
            if tenant:
                return tenant

    # Fall back to API key
    if x_api_key:
        async with get_db() as db:
            tenant = await repo.get_tenant_by_api_key(db, x_api_key)
            if tenant:
                return tenant

    raise HTTPException(401, "invalid API key or session")


# ── Response models ─────────────────────────────────────────────────────────

class OverviewResponse(BaseModel):
    total_sessions: int
    active_sessions: int
    total_turns: int
    total_cost_usd: float
    avg_latency_ms: float
    under_800ms_pct: float
    minutes_used: float
    minutes_remaining: float
    plan: str


class SessionListItem(BaseModel):
    session_id: str
    status: str
    language: str
    turn_count: int
    total_cost_usd: float
    latency_p50_ms: float | None
    started_at: str
    ended_at: str | None
    duration_seconds: float


class SessionDetail(BaseModel):
    session_id: str
    status: str
    language: str
    system_prompt: str | None
    llm_provider: str | None
    llm_model: str | None
    tts_provider: str | None
    turn_count: int
    total_cost_usd: float
    latency_p50_ms: float | None
    latency_p95_ms: float | None
    under_800ms_pct: float | None
    metadata: dict
    started_at: str
    ended_at: str | None
    turns: list[dict]


class UsagePeriod(BaseModel):
    period: str
    minutes_used: float
    total_cost_usd: float
    session_count: int
    turn_count: int


class LatencyHistogramBucket(BaseModel):
    range_ms: str
    count: int
    percentage: float


class CostBreakdownResponse(BaseModel):
    period: str
    total_usd: float
    stt_usd: float
    llm_usd: float
    tts_usd: float
    per_minute_avg: float


class WebhookLogEntry(BaseModel):
    event_id: str
    event_type: str
    session_id: str | None
    status_code: int | None
    success: bool
    attempt: int
    created_at: str


class SettingsResponse(BaseModel):
    tenant_id: str
    name: str
    email: str
    plan: str
    webhook_url: str | None
    max_concurrent_sessions: int
    max_minutes_per_month: int


class UpdateSettingsRequest(BaseModel):
    webhook_url: str | None = None
    webhook_secret: str | None = None


# ── Endpoints ───────────────────────────────────────────────────────────────

@router.get("/overview", response_model=OverviewResponse)
async def get_overview(tenant: Tenant = Depends(_get_tenant_from_key)):
    async with get_db() as db:
        sessions = await repo.list_sessions(db, tenant.id, limit=1000)
        active = await repo.count_active_sessions(db, tenant.id)
        usage = await repo.get_usage(db, tenant.id)

        total_turns = sum(s.turn_count for s in sessions)
        total_cost = sum(s.total_cost_usd for s in sessions)

        latencies = [s.latency_p50_ms for s in sessions if s.latency_p50_ms]
        avg_lat = sum(latencies) / len(latencies) if latencies else 0.0

        under_800 = [s.under_800ms_pct for s in sessions if s.under_800ms_pct is not None]
        avg_under_800 = sum(under_800) / len(under_800) if under_800 else 0.0

        return OverviewResponse(
            total_sessions=len(sessions),
            active_sessions=active,
            total_turns=total_turns,
            total_cost_usd=round(total_cost, 4),
            avg_latency_ms=round(avg_lat, 1),
            under_800ms_pct=round(avg_under_800, 1),
            minutes_used=round(usage.minutes_used if usage else 0.0, 2),
            minutes_remaining=round(
                tenant.max_minutes_per_month - (usage.minutes_used if usage else 0.0), 2
            ),
            plan=tenant.plan,
        )


@router.get("/sessions", response_model=list[SessionListItem])
async def list_sessions(
    tenant: Tenant = Depends(_get_tenant_from_key),
    limit: int = Query(50, le=200),
    offset: int = Query(0, ge=0),
    status: str | None = None,
):
    async with get_db() as db:
        sessions = await repo.list_sessions(
            db, tenant.id, limit=limit, offset=offset, status=status
        )
        return [
            SessionListItem(
                session_id=str(s.id),
                status=s.status,
                language=s.language,
                turn_count=s.turn_count,
                total_cost_usd=round(s.total_cost_usd, 4),
                latency_p50_ms=s.latency_p50_ms,
                started_at=_dt_iso(s.started_at),
                ended_at=_dt_iso(s.ended_at) if s.ended_at else None,
                duration_seconds=round(_duration_sec(s.started_at, s.ended_at), 1),
            )
            for s in sessions
        ]


@router.get("/sessions/{session_id}", response_model=SessionDetail)
async def get_session_detail(
    session_id: str,
    tenant: Tenant = Depends(_get_tenant_from_key),
):
    async with get_db() as db:
        session = await repo.get_session(db, uuid.UUID(session_id))
        if not session or session.tenant_id != tenant.id:
            raise HTTPException(404, "session not found")

        turns = await repo.get_turns(db, session.id)

        return SessionDetail(
            session_id=str(session.id),
            status=session.status,
            language=session.language,
            system_prompt=session.system_prompt,
            llm_provider=session.llm_provider,
            llm_model=session.llm_model,
            tts_provider=session.tts_provider,
            turn_count=session.turn_count,
            total_cost_usd=round(session.total_cost_usd, 4),
            latency_p50_ms=session.latency_p50_ms,
            latency_p95_ms=session.latency_p95_ms,
            under_800ms_pct=session.under_800ms_pct,
            metadata=session.extra_metadata or {},
            started_at=_dt_iso(session.started_at),
            ended_at=_dt_iso(session.ended_at) if session.ended_at else None,
            turns=[
                {
                    "turn_number": t.turn_number,
                    "user_text": t.user_text,
                    "agent_text": t.agent_text,
                    "latency": t.latency_json,
                    "cost": {
                        "stt": round(t.cost_stt_usd, 6),
                        "llm": round(t.cost_llm_usd, 6),
                        "tts": round(t.cost_tts_usd, 6),
                        "total": round(t.cost_total_usd, 6),
                    },
                    "llm_tokens": {
                        "input": t.llm_input_tokens,
                        "output": t.llm_output_tokens,
                    },
                    "interrupted": t.interrupted,
                    "created_at": _dt_iso(t.created_at),
                }
                for t in turns
            ],
        )


@router.post("/sessions/{session_id}/end")
async def end_session(
    session_id: str,
    tenant: Tenant = Depends(_get_tenant_from_key),
):
    async with get_db() as db:
        session = await repo.get_session(db, uuid.UUID(session_id))
        if not session or session.tenant_id != tenant.id:
            raise HTTPException(404, "session not found")
        if session.status != "active":
            raise HTTPException(400, "session is already ended")
        await repo.end_session(db, uuid.UUID(session_id))
    return {"status": "ended", "session_id": session_id}


@router.get("/usage", response_model=list[UsagePeriod])
async def get_usage_history(
    tenant: Tenant = Depends(_get_tenant_from_key),
    months: int = Query(6, le=24),
):
    async with get_db() as db:
        records = await repo.get_usage_history(db, tenant.id, months)
        return [
            UsagePeriod(
                period=r.period,
                minutes_used=round(r.minutes_used, 2),
                total_cost_usd=round(r.total_cost_usd, 4),
                session_count=r.session_count,
                turn_count=r.turn_count,
            )
            for r in records
        ]


@router.get("/settings", response_model=SettingsResponse)
async def get_settings(tenant: Tenant = Depends(_get_tenant_from_key)):
    return SettingsResponse(
        tenant_id=str(tenant.id),
        name=tenant.name,
        email=tenant.email,
        plan=tenant.plan,
        webhook_url=tenant.webhook_url,
        max_concurrent_sessions=tenant.max_concurrent_sessions,
        max_minutes_per_month=tenant.max_minutes_per_month,
    )


@router.patch("/settings")
async def update_settings(
    req: UpdateSettingsRequest,
    tenant: Tenant = Depends(_get_tenant_from_key),
):
    async with get_db() as db:
        t = await repo.get_tenant(db, tenant.id)
        if not t:
            raise HTTPException(404, "tenant not found")
        if req.webhook_url is not None:
            t.webhook_url = req.webhook_url
        if req.webhook_secret is not None:
            t.webhook_secret = req.webhook_secret
        await db.flush()
    return {"status": "updated"}


@router.post("/api-keys/rotate")
async def rotate_api_key(
    tenant: Tenant = Depends(_get_tenant_from_key),
    label: str = Query("default"),
):
    async with get_db() as db:
        new_key = await repo.rotate_api_key(db, tenant.id, label)
    return {
        "api_key": new_key,
        "label": label,
        "message": "Store this key securely — the old key is now inactive.",
    }
