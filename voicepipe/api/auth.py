"""API key authentication and tenant management."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass, field


@dataclass
class Tenant:
    """A VoicePipe customer/organization."""
    tenant_id: str
    name: str
    api_key_hash: str
    plan: str = "free"  # free, starter, pro, enterprise
    max_concurrent_sessions: int = 2
    max_minutes_per_month: int = 100
    used_minutes: float = 0.0
    created_at: float = field(default_factory=time.time)
    active: bool = True

    @property
    def minutes_remaining(self) -> float:
        return max(0.0, self.max_minutes_per_month - self.used_minutes)

    @property
    def can_start_session(self) -> bool:
        return self.active and self.minutes_remaining > 0


PLAN_LIMITS = {
    "free": {"concurrent": 2, "minutes": 100},
    "starter": {"concurrent": 5, "minutes": 1000},
    "pro": {"concurrent": 10, "minutes": 5000},
    "enterprise": {"concurrent": 100, "minutes": 999999},
}


class TenantStore:
    """In-memory tenant store. Replace with DB in production."""

    def __init__(self):
        self._tenants: dict[str, Tenant] = {}
        self._key_to_tenant: dict[str, str] = {}

    def create_tenant(self, name: str, plan: str = "free") -> tuple[Tenant, str]:
        """Create a tenant and return (tenant, raw_api_key)."""
        tenant_id = secrets.token_urlsafe(12)
        raw_key = f"vp_{secrets.token_urlsafe(32)}"
        key_hash = self._hash_key(raw_key)

        limits = PLAN_LIMITS.get(plan, PLAN_LIMITS["free"])
        tenant = Tenant(
            tenant_id=tenant_id,
            name=name,
            api_key_hash=key_hash,
            plan=plan,
            max_concurrent_sessions=limits["concurrent"],
            max_minutes_per_month=limits["minutes"],
        )
        self._tenants[tenant_id] = tenant
        self._key_to_tenant[key_hash] = tenant_id
        return tenant, raw_key

    def authenticate(self, api_key: str) -> Tenant | None:
        """Validate an API key and return the tenant, or None."""
        key_hash = self._hash_key(api_key)
        tenant_id = self._key_to_tenant.get(key_hash)
        if not tenant_id:
            return None
        tenant = self._tenants.get(tenant_id)
        if tenant and tenant.active:
            return tenant
        return None

    def get(self, tenant_id: str) -> Tenant | None:
        return self._tenants.get(tenant_id)

    def record_usage(self, tenant_id: str, minutes: float) -> None:
        tenant = self._tenants.get(tenant_id)
        if tenant:
            tenant.used_minutes += minutes

    @staticmethod
    def _hash_key(raw_key: str) -> str:
        return hashlib.sha256(raw_key.encode()).hexdigest()
