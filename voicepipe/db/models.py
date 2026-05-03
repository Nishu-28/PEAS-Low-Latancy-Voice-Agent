"""SQLAlchemy models for multi-tenant VoicePipe SaaS."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import JSON as JSONB, TypeDecorator, String
import uuid as _uuid


class UUIDType(TypeDecorator):
    """Platform-agnostic UUID type. Uses CHAR(36) on SQLite, native UUID on PostgreSQL."""
    impl = String(36)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None:
            return str(value)
        return value

    def process_result_value(self, value, dialect):
        if value is not None:
            return _uuid.UUID(value) if not isinstance(value, _uuid.UUID) else value
        return value


# Use our portable UUID type everywhere
UUID = lambda **kw: UUIDType()
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


def utcnow():
    return datetime.now(timezone.utc)


def new_uuid():
    return uuid.uuid4()


# ── Tenants ─────────────────────────────────────────────────────────────────

class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(UUID(), primary_key=True, default=new_uuid)
    name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, nullable=False)
    api_key_hash = Column(String(64), nullable=False, unique=True)
    plan = Column(String(50), nullable=False, default="free")
    max_concurrent_sessions = Column(Integer, nullable=False, default=2)
    max_minutes_per_month = Column(Integer, nullable=False, default=100)
    active = Column(Boolean, nullable=False, default=True)

    # Provider keys (encrypted in production via vault)
    provider_keys = Column(JSONB, default=dict)

    # Webhook config
    webhook_url = Column(Text, nullable=True)
    webhook_secret = Column(String(128), nullable=True)

    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    # Relationships
    api_keys = relationship("APIKey", back_populates="tenant", cascade="all, delete-orphan")
    sessions = relationship("Session", back_populates="tenant", cascade="all, delete-orphan")
    usage_records = relationship("UsageRecord", back_populates="tenant", cascade="all, delete-orphan")


class APIKey(Base):
    __tablename__ = "api_keys"

    id = Column(UUID(), primary_key=True, default=new_uuid)
    tenant_id = Column(UUID(), ForeignKey("tenants.id"), nullable=False)
    key_hash = Column(String(64), nullable=False, unique=True)
    label = Column(String(255), default="default")
    active = Column(Boolean, nullable=False, default=True)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    tenant = relationship("Tenant", back_populates="api_keys")

    __table_args__ = (
        Index("idx_api_keys_hash", "key_hash"),
    )


# ── Sessions ────────────────────────────────────────────────────────────────

class Session(Base):
    __tablename__ = "sessions"

    id = Column(UUID(), primary_key=True, default=new_uuid)
    tenant_id = Column(UUID(), ForeignKey("tenants.id"), nullable=False)
    status = Column(String(20), nullable=False, default="active")  # active, ended, error
    language = Column(String(10), nullable=False, default="en")

    # Config snapshot
    system_prompt = Column(Text, nullable=True)
    llm_provider = Column(String(50), nullable=True)
    llm_model = Column(String(100), nullable=True)
    tts_provider = Column(String(50), nullable=True)
    stt_provider = Column(String(50), nullable=True)
    config_json = Column(JSONB, default=dict)

    # Metrics
    turn_count = Column(Integer, nullable=False, default=0)
    total_cost_usd = Column(Float, nullable=False, default=0.0)
    total_duration_seconds = Column(Float, nullable=False, default=0.0)

    # Latency stats
    latency_p50_ms = Column(Float, nullable=True)
    latency_p95_ms = Column(Float, nullable=True)
    under_800ms_pct = Column(Float, nullable=True)

    # Metadata (customer-provided)
    extra_metadata = Column("metadata", JSONB, default=dict)

    started_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    ended_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    tenant = relationship("Tenant", back_populates="sessions")
    turns = relationship("TurnRecord", back_populates="session", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_sessions_tenant", "tenant_id"),
        Index("idx_sessions_status", "status"),
        Index("idx_sessions_started", "started_at"),
    )


# ── Turns ───────────────────────────────────────────────────────────────────

class TurnRecord(Base):
    __tablename__ = "turns"

    id = Column(UUID(), primary_key=True, default=new_uuid)
    session_id = Column(UUID(), ForeignKey("sessions.id"), nullable=False)
    turn_number = Column(Integer, nullable=False)

    user_text = Column(Text, nullable=True)
    agent_text = Column(Text, nullable=True)
    language = Column(String(10), nullable=True)

    # Latency breakdown (ms)
    latency_total_ms = Column(Float, nullable=True)
    latency_llm_ttft_ms = Column(Float, nullable=True)
    latency_tts_ttfb_ms = Column(Float, nullable=True)
    latency_json = Column(JSONB, default=dict)

    # Cost breakdown (USD)
    cost_stt_usd = Column(Float, nullable=False, default=0.0)
    cost_llm_usd = Column(Float, nullable=False, default=0.0)
    cost_tts_usd = Column(Float, nullable=False, default=0.0)
    cost_total_usd = Column(Float, nullable=False, default=0.0)

    # LLM usage
    llm_input_tokens = Column(Integer, default=0)
    llm_output_tokens = Column(Integer, default=0)

    interrupted = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    session = relationship("Session", back_populates="turns")

    __table_args__ = (
        Index("idx_turns_session", "session_id"),
        UniqueConstraint("session_id", "turn_number", name="uq_session_turn"),
    )


# ── Usage tracking ──────────────────────────────────────────────────────────

class UsageRecord(Base):
    __tablename__ = "usage_records"

    id = Column(UUID(), primary_key=True, default=new_uuid)
    tenant_id = Column(UUID(), ForeignKey("tenants.id"), nullable=False)
    period = Column(String(7), nullable=False)  # "2026-04"
    minutes_used = Column(Float, nullable=False, default=0.0)
    total_cost_usd = Column(Float, nullable=False, default=0.0)
    session_count = Column(Integer, nullable=False, default=0)
    turn_count = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    tenant = relationship("Tenant", back_populates="usage_records")

    __table_args__ = (
        UniqueConstraint("tenant_id", "period", name="uq_tenant_period"),
        Index("idx_usage_tenant_period", "tenant_id", "period"),
    )


# ── Webhook delivery log ───────────────────────────────────────────────────

class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"

    id = Column(UUID(), primary_key=True, default=new_uuid)
    tenant_id = Column(UUID(), ForeignKey("tenants.id"), nullable=False)
    session_id = Column(UUID(), nullable=True)
    event_type = Column(String(50), nullable=False)  # turn.complete, session.ended
    payload = Column(JSONB, nullable=False)
    url = Column(Text, nullable=False)

    status_code = Column(Integer, nullable=True)
    response_body = Column(Text, nullable=True)
    success = Column(Boolean, nullable=False, default=False)
    attempt = Column(Integer, nullable=False, default=1)
    next_retry_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        Index("idx_webhook_tenant", "tenant_id"),
        Index("idx_webhook_retry", "next_retry_at"),
    )
