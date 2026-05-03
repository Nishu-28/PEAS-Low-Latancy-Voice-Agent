"""Database repository — async CRUD for all VoicePipe entities."""
from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update, func
from sqlalchemy.ext.asyncio import AsyncSession

from voicepipe.db.models import (
    APIKey,
    Session,
    Tenant,
    TurnRecord,
    UsageRecord,
    WebhookDelivery,
)


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _period() -> str:
    """Current billing period as YYYY-MM."""
    return datetime.now(timezone.utc).strftime("%Y-%m")


PLAN_LIMITS = {
    "free": {"concurrent": 2, "minutes": 100},
    "starter": {"concurrent": 5, "minutes": 1_000},
    "pro": {"concurrent": 10, "minutes": 5_000},
    "enterprise": {"concurrent": 100, "minutes": 999_999},
}


# ── Tenants ─────────────────────────────────────────────────────────────────

async def create_tenant(
    db: AsyncSession, name: str, email: str, plan: str = "free"
) -> tuple[Tenant, str]:
    """Create a tenant and generate an API key. Returns (tenant, raw_api_key)."""
    raw_key = f"vp_{secrets.token_urlsafe(32)}"
    limits = PLAN_LIMITS.get(plan, PLAN_LIMITS["free"])

    tenant = Tenant(
        name=name,
        email=email,
        api_key_hash=_hash(raw_key),
        plan=plan,
        max_concurrent_sessions=limits["concurrent"],
        max_minutes_per_month=limits["minutes"],
    )
    db.add(tenant)
    await db.flush()  # flush to assign tenant.id

    api_key = APIKey(
        tenant_id=tenant.id,
        key_hash=_hash(raw_key),
        label="default",
    )
    db.add(api_key)
    await db.flush()

    return tenant, raw_key


async def get_tenant_by_api_key(db: AsyncSession, raw_key: str) -> Tenant | None:
    """Authenticate an API key and return the tenant."""
    key_hash = _hash(raw_key)
    result = await db.execute(
        select(APIKey)
        .where(APIKey.key_hash == key_hash, APIKey.active == True)
    )
    api_key = result.scalar_one_or_none()
    if not api_key:
        return None

    # Update last_used_at
    api_key.last_used_at = datetime.now(timezone.utc)

    result = await db.execute(
        select(Tenant).where(Tenant.id == api_key.tenant_id, Tenant.active == True)
    )
    return result.scalar_one_or_none()


async def get_tenant(db: AsyncSession, tenant_id: uuid.UUID) -> Tenant | None:
    result = await db.execute(select(Tenant).where(Tenant.id == tenant_id))
    return result.scalar_one_or_none()


async def rotate_api_key(db: AsyncSession, tenant_id: uuid.UUID, label: str = "default") -> str:
    """Generate a new API key, deactivate old ones with the same label."""
    await db.execute(
        update(APIKey)
        .where(APIKey.tenant_id == tenant_id, APIKey.label == label)
        .values(active=False)
    )
    raw_key = f"vp_{secrets.token_urlsafe(32)}"
    db.add(APIKey(
        tenant_id=tenant_id,
        key_hash=_hash(raw_key),
        label=label,
    ))
    await db.flush()
    return raw_key


# ── Sessions ────────────────────────────────────────────────────────────────

async def create_session(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    *,
    language: str = "en",
    system_prompt: str | None = None,
    llm_provider: str | None = None,
    llm_model: str | None = None,
    tts_provider: str | None = None,
    stt_provider: str | None = None,
    config: dict | None = None,
    metadata: dict | None = None,
) -> Session:
    session = Session(
        tenant_id=tenant_id,
        language=language,
        system_prompt=system_prompt,
        llm_provider=llm_provider,
        llm_model=llm_model,
        tts_provider=tts_provider,
        stt_provider=stt_provider,
        config_json=config or {},
        extra_metadata=metadata or {},
    )
    db.add(session)
    await db.flush()
    return session


async def end_session(
    db: AsyncSession,
    session_id: uuid.UUID,
    *,
    latency_p50: float | None = None,
    latency_p95: float | None = None,
    under_800_pct: float | None = None,
) -> None:
    await db.execute(
        update(Session)
        .where(Session.id == session_id)
        .values(
            status="ended",
            ended_at=datetime.now(timezone.utc),
            latency_p50_ms=latency_p50,
            latency_p95_ms=latency_p95,
            under_800ms_pct=under_800_pct,
        )
    )


async def get_session(db: AsyncSession, session_id: uuid.UUID) -> Session | None:
    result = await db.execute(select(Session).where(Session.id == session_id))
    return result.scalar_one_or_none()


async def list_sessions(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    *,
    limit: int = 50,
    offset: int = 0,
    status: str | None = None,
) -> list[Session]:
    q = select(Session).where(Session.tenant_id == tenant_id)
    if status:
        q = q.where(Session.status == status)
    q = q.order_by(Session.started_at.desc()).limit(limit).offset(offset)
    result = await db.execute(q)
    return list(result.scalars().all())


async def count_active_sessions(db: AsyncSession, tenant_id: uuid.UUID) -> int:
    result = await db.execute(
        select(func.count(Session.id))
        .where(Session.tenant_id == tenant_id, Session.status == "active")
    )
    return result.scalar() or 0


# ── Turns ───────────────────────────────────────────────────────────────────

async def record_turn(
    db: AsyncSession,
    session_id: uuid.UUID,
    turn_number: int,
    *,
    user_text: str = "",
    agent_text: str = "",
    language: str = "en",
    latency: dict | None = None,
    cost_stt: float = 0.0,
    cost_llm: float = 0.0,
    cost_tts: float = 0.0,
    llm_input_tokens: int = 0,
    llm_output_tokens: int = 0,
    interrupted: bool = False,
) -> TurnRecord:
    lat = latency or {}
    cost_total = cost_stt + cost_llm + cost_tts

    turn = TurnRecord(
        session_id=session_id,
        turn_number=turn_number,
        user_text=user_text,
        agent_text=agent_text,
        language=language,
        latency_total_ms=lat.get("total_ms"),
        latency_llm_ttft_ms=lat.get("llm_ttft_ms"),
        latency_tts_ttfb_ms=lat.get("tts_ttfb_ms"),
        latency_json=lat,
        cost_stt_usd=cost_stt,
        cost_llm_usd=cost_llm,
        cost_tts_usd=cost_tts,
        cost_total_usd=cost_total,
        llm_input_tokens=llm_input_tokens,
        llm_output_tokens=llm_output_tokens,
        interrupted=interrupted,
    )
    db.add(turn)

    # Update session aggregates
    await db.execute(
        update(Session)
        .where(Session.id == session_id)
        .values(
            turn_count=Session.turn_count + 1,
            total_cost_usd=Session.total_cost_usd + cost_total,
        )
    )

    await db.flush()
    return turn


async def get_turns(
    db: AsyncSession, session_id: uuid.UUID
) -> list[TurnRecord]:
    result = await db.execute(
        select(TurnRecord)
        .where(TurnRecord.session_id == session_id)
        .order_by(TurnRecord.turn_number)
    )
    return list(result.scalars().all())


# ── Usage ───────────────────────────────────────────────────────────────────

async def increment_usage(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    *,
    minutes: float = 0.0,
    cost_usd: float = 0.0,
    sessions: int = 0,
    turns: int = 0,
) -> None:
    period = _period()
    result = await db.execute(
        select(UsageRecord)
        .where(UsageRecord.tenant_id == tenant_id, UsageRecord.period == period)
    )
    record = result.scalar_one_or_none()

    if record:
        record.minutes_used += minutes
        record.total_cost_usd += cost_usd
        record.session_count += sessions
        record.turn_count += turns
    else:
        db.add(UsageRecord(
            tenant_id=tenant_id,
            period=period,
            minutes_used=minutes,
            total_cost_usd=cost_usd,
            session_count=sessions,
            turn_count=turns,
        ))
    await db.flush()


async def get_usage(db: AsyncSession, tenant_id: uuid.UUID, period: str | None = None) -> UsageRecord | None:
    p = period or _period()
    result = await db.execute(
        select(UsageRecord)
        .where(UsageRecord.tenant_id == tenant_id, UsageRecord.period == p)
    )
    return result.scalar_one_or_none()


async def get_usage_history(
    db: AsyncSession, tenant_id: uuid.UUID, months: int = 6
) -> list[UsageRecord]:
    result = await db.execute(
        select(UsageRecord)
        .where(UsageRecord.tenant_id == tenant_id)
        .order_by(UsageRecord.period.desc())
        .limit(months)
    )
    return list(result.scalars().all())


# ── Webhooks ────────────────────────────────────────────────────────────────

async def log_webhook(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    event_type: str,
    payload: dict,
    url: str,
    *,
    session_id: uuid.UUID | None = None,
    status_code: int | None = None,
    response_body: str | None = None,
    success: bool = False,
    attempt: int = 1,
    next_retry_at: datetime | None = None,
) -> WebhookDelivery:
    delivery = WebhookDelivery(
        tenant_id=tenant_id,
        session_id=session_id,
        event_type=event_type,
        payload=payload,
        url=url,
        status_code=status_code,
        response_body=response_body,
        success=success,
        attempt=attempt,
        next_retry_at=next_retry_at,
    )
    db.add(delivery)
    await db.flush()
    return delivery


async def get_pending_webhooks(db: AsyncSession, limit: int = 50) -> list[WebhookDelivery]:
    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(WebhookDelivery)
        .where(
            WebhookDelivery.success == False,
            WebhookDelivery.attempt < 5,
            WebhookDelivery.next_retry_at <= now,
        )
        .order_by(WebhookDelivery.next_retry_at)
        .limit(limit)
    )
    return list(result.scalars().all())
