"""Tests for webhook delivery system."""
from __future__ import annotations

import hashlib
import hmac
import json

import pytest

from voicepipe.webhooks.delivery import (
    WebhookEvent,
    WebhookDeliverer,
    turn_complete_event,
    session_ended_event,
)


class TestWebhookEvent:
    def test_auto_id_and_timestamp(self):
        evt = WebhookEvent(
            event_type="turn.complete",
            tenant_id="t1",
            session_id="s1",
            payload={"turn": 1},
            url="https://example.com/hook",
        )
        assert evt.event_id != ""
        assert evt.timestamp > 0

    def test_signing(self):
        evt = WebhookEvent(
            event_type="turn.complete",
            tenant_id="t1",
            session_id="s1",
            payload={"turn": 1},
            url="https://example.com/hook",
            secret="whsec_test123",
        )
        sig = evt.sign()
        assert len(sig) == 64  # SHA-256 hex digest

        # Verify signature is deterministic
        assert evt.sign() == sig

    def test_no_secret_no_signature(self):
        evt = WebhookEvent(
            event_type="turn.complete",
            tenant_id="t1",
            session_id="s1",
            payload={"turn": 1},
            url="https://example.com/hook",
        )
        assert evt.sign() == ""

    def test_signature_verification(self):
        secret = "whsec_mysecret"
        evt = WebhookEvent(
            event_type="turn.complete",
            tenant_id="t1",
            session_id="s1",
            payload={"key": "value"},
            url="https://example.com/hook",
            secret=secret,
        )

        # Compute expected signature the way a customer would verify
        body = json.dumps(evt.payload, sort_keys=True)
        msg = f"{evt.event_id}.{int(evt.timestamp)}.{body}"
        expected = hmac.new(secret.encode(), msg.encode(), hashlib.sha256).hexdigest()
        assert evt.sign() == expected


class TestEventConstructors:
    def test_turn_complete_event(self):
        evt = turn_complete_event(
            tenant_id="t1",
            session_id="s1",
            url="https://example.com/hook",
            turn_data={"turn": 1, "latency": {"total_ms": 500}},
            secret="whsec_test",
        )
        assert evt.event_type == "turn.complete"
        assert evt.payload["turn"] == 1

    def test_session_ended_event(self):
        evt = session_ended_event(
            tenant_id="t1",
            session_id="s1",
            url="https://example.com/hook",
            session_data={"turn_count": 10, "total_cost_usd": 0.05},
        )
        assert evt.event_type == "session.ended"
        assert evt.payload["turn_count"] == 10


class TestWebhookDeliverer:
    @pytest.mark.asyncio
    async def test_start_stop(self):
        deliverer = WebhookDeliverer()
        deliverer.start()
        await deliverer.stop()

    @pytest.mark.asyncio
    async def test_enqueue_without_server(self):
        """Enqueue event to a non-existent URL — should fail gracefully."""
        deliverer = WebhookDeliverer()
        deliverer.start()

        evt = WebhookEvent(
            event_type="test",
            tenant_id="t1",
            session_id="s1",
            payload={"test": True},
            url="http://localhost:19999/nonexistent",  # no server listening
        )
        deliverer.enqueue(evt)

        # Give it time to attempt delivery
        import asyncio
        await asyncio.sleep(0.5)

        await deliverer.stop()
        # Should not crash — just log the failure
