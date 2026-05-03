"""Webhook delivery engine with retry and signing."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import time
import uuid
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass

import httpx

log = logging.getLogger("voicepipe.webhooks")

# Retry schedule: 10s, 30s, 90s, 300s (then give up)
RETRY_DELAYS = [10, 30, 90, 300]
MAX_ATTEMPTS = len(RETRY_DELAYS) + 1


@dataclass
class WebhookEvent:
    """An event to be delivered to a tenant's webhook URL."""
    event_type: str
    tenant_id: str
    session_id: str
    payload: dict
    url: str
    secret: str | None = None
    event_id: str = ""
    timestamp: float = 0.0

    def __post_init__(self):
        if not self.event_id:
            self.event_id = str(uuid.uuid4())
        if not self.timestamp:
            self.timestamp = time.time()

    def sign(self) -> str:
        """Compute HMAC-SHA256 signature for the payload."""
        if not self.secret:
            return ""
        body = json.dumps(self.payload, sort_keys=True)
        msg = f"{self.event_id}.{int(self.timestamp)}.{body}"
        return hmac.new(
            self.secret.encode(), msg.encode(), hashlib.sha256
        ).hexdigest()


class WebhookDeliverer:
    """Delivers webhook events with retry logic.

    Events are queued and delivered asynchronously. Failed deliveries
    are retried with exponential backoff. Delivery results can optionally
    be persisted to the database.

    Usage::

        deliverer = WebhookDeliverer()
        deliverer.start()

        deliverer.enqueue(WebhookEvent(
            event_type="turn.complete",
            tenant_id="abc",
            session_id="xyz",
            payload={"turn": {...}},
            url="https://customer.com/webhooks",
            secret="whsec_xxx",
        ))

        # On shutdown
        await deliverer.stop()
    """

    def __init__(self, db_persist: bool = False):
        self._queue: asyncio.Queue[tuple[WebhookEvent, int]] = asyncio.Queue()
        self._http = httpx.AsyncClient(timeout=10)
        self._task: asyncio.Task | None = None
        self._running = False
        self._db_persist = db_persist

    def start(self) -> None:
        self._running = True
        self._task = asyncio.create_task(self._worker())
        log.info("webhook deliverer started")

    async def stop(self) -> None:
        self._running = False
        # Drain remaining items
        await self._queue.put((None, 0))  # type: ignore
        if self._task:
            await self._task
        await self._http.aclose()
        log.info("webhook deliverer stopped")

    def enqueue(self, event: WebhookEvent) -> None:
        """Queue a webhook event for delivery."""
        self._queue.put_nowait((event, 1))

    async def _worker(self) -> None:
        while True:
            item = await self._queue.get()
            event, attempt = item
            if event is None:
                break

            success, status_code, body = await self._deliver(event, attempt)

            if self._db_persist:
                await self._persist(event, attempt, success, status_code, body)

            if not success and attempt < MAX_ATTEMPTS:
                delay = RETRY_DELAYS[attempt - 1]
                log.warning(
                    "webhook failed (attempt %d/%d, retry in %ds): %s %s",
                    attempt, MAX_ATTEMPTS, delay, event.event_type, event.url,
                )
                asyncio.create_task(self._schedule_retry(event, attempt + 1, delay))
            elif not success:
                log.error(
                    "webhook permanently failed after %d attempts: %s %s",
                    attempt, event.event_type, event.url,
                )

    async def _deliver(
        self, event: WebhookEvent, attempt: int
    ) -> tuple[bool, int, str]:
        """Attempt to deliver a webhook event. Returns (success, status_code, body)."""
        headers = {
            "Content-Type": "application/json",
            "X-VoicePipe-Event": event.event_type,
            "X-VoicePipe-Event-ID": event.event_id,
            "X-VoicePipe-Timestamp": str(int(event.timestamp)),
            "X-VoicePipe-Attempt": str(attempt),
        }

        signature = event.sign()
        if signature:
            headers["X-VoicePipe-Signature"] = f"sha256={signature}"

        body = json.dumps({
            "event": event.event_type,
            "event_id": event.event_id,
            "timestamp": event.timestamp,
            "session_id": event.session_id,
            "data": event.payload,
        })

        try:
            resp = await self._http.post(event.url, content=body, headers=headers)
            success = 200 <= resp.status_code < 300
            return success, resp.status_code, resp.text[:500]
        except Exception as e:
            log.warning("webhook delivery error: %s", e)
            return False, 0, str(e)

    async def _schedule_retry(
        self, event: WebhookEvent, attempt: int, delay: int
    ) -> None:
        await asyncio.sleep(delay)
        if self._running:
            self._queue.put_nowait((event, attempt))

    async def _persist(
        self,
        event: WebhookEvent,
        attempt: int,
        success: bool,
        status_code: int,
        body: str,
    ) -> None:
        """Persist delivery result to database."""
        try:
            from voicepipe.db.engine import get_db
            from voicepipe.db import repository as repo

            next_retry = None
            if not success and attempt < MAX_ATTEMPTS:
                delay = RETRY_DELAYS[attempt - 1]
                next_retry = datetime.now(timezone.utc) + timedelta(seconds=delay)

            async with get_db() as db:
                await repo.log_webhook(
                    db,
                    tenant_id=uuid.UUID(event.tenant_id),
                    event_type=event.event_type,
                    payload=event.payload,
                    url=event.url,
                    session_id=uuid.UUID(event.session_id) if event.session_id else None,
                    status_code=status_code,
                    response_body=body,
                    success=success,
                    attempt=attempt,
                    next_retry_at=next_retry,
                )
        except Exception:
            log.exception("failed to persist webhook delivery")


# Convenience event constructors

def turn_complete_event(
    tenant_id: str,
    session_id: str,
    url: str,
    turn_data: dict,
    secret: str | None = None,
) -> WebhookEvent:
    return WebhookEvent(
        event_type="turn.complete",
        tenant_id=tenant_id,
        session_id=session_id,
        payload=turn_data,
        url=url,
        secret=secret,
    )


def session_ended_event(
    tenant_id: str,
    session_id: str,
    url: str,
    session_data: dict,
    secret: str | None = None,
) -> WebhookEvent:
    return WebhookEvent(
        event_type="session.ended",
        tenant_id=tenant_id,
        session_id=session_id,
        payload=session_data,
        url=url,
        secret=secret,
    )
