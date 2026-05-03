"""Tests for API authentication and tenant management."""
from __future__ import annotations

from voicepipe.api.auth import TenantStore, Tenant, PLAN_LIMITS


class TestTenantStore:
    def test_create_tenant(self):
        store = TenantStore()
        tenant, key = store.create_tenant("TestCorp", "pro")

        assert tenant.name == "TestCorp"
        assert tenant.plan == "pro"
        assert tenant.active is True
        assert key.startswith("vp_")
        assert len(key) > 20

    def test_authenticate_valid_key(self):
        store = TenantStore()
        tenant, key = store.create_tenant("TestCorp")
        result = store.authenticate(key)
        assert result is not None
        assert result.tenant_id == tenant.tenant_id

    def test_authenticate_invalid_key(self):
        store = TenantStore()
        store.create_tenant("TestCorp")
        result = store.authenticate("vp_invalid_key_xxxxx")
        assert result is None

    def test_plan_limits(self):
        store = TenantStore()
        tenant, _ = store.create_tenant("TestCorp", "starter")
        assert tenant.max_concurrent_sessions == 5
        assert tenant.max_minutes_per_month == 1000

    def test_usage_tracking(self):
        store = TenantStore()
        tenant, _ = store.create_tenant("TestCorp", "free")
        assert tenant.minutes_remaining == 100

        store.record_usage(tenant.tenant_id, 30.0)
        assert tenant.minutes_remaining == 70.0
        assert tenant.can_start_session is True

        store.record_usage(tenant.tenant_id, 70.0)
        assert tenant.minutes_remaining == 0.0
        assert tenant.can_start_session is False

    def test_multiple_tenants(self):
        store = TenantStore()
        t1, k1 = store.create_tenant("Corp A")
        t2, k2 = store.create_tenant("Corp B")

        assert store.authenticate(k1).tenant_id == t1.tenant_id
        assert store.authenticate(k2).tenant_id == t2.tenant_id
        assert t1.tenant_id != t2.tenant_id

    def test_inactive_tenant(self):
        store = TenantStore()
        tenant, key = store.create_tenant("TestCorp")
        tenant.active = False
        result = store.authenticate(key)
        assert result is None
