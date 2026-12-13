"""Sends pending outbox rows to the menu engine.

For each due row: publish to Pub/Sub (PUBSUB_PROJECT / PUBSUB_TOPIC); if that
fails or isn't configured, POST it directly to ENGINE_EVENTS_URL, signed with
EVENTS_SECRET; if that fails too, the row stays pending and is retried later
with backoff. Rows are claimed with FOR UPDATE SKIP LOCKED, so several
instances can dispatch at once without sending a row twice from the same
round (the engine de-duplicates on the event id anyway).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
import logging
import time
import urllib.error
import urllib.request
from functools import lru_cache

from sqlalchemy import select

from config import get_settings
from database import SessionLocal
from events.capture import clear_pending
from models import EventOutbox

logger = logging.getLogger("uvicorn.error")

BATCH = 100
MAX_BACKOFF_SECONDS = 3600
PUBLISH_TIMEOUT = 10
DIRECT_TIMEOUT = 5


def envelope(row: EventOutbox) -> bytes:
    return json.dumps({
        "id": str(row.id), "type": row.type,
        "occurred_at": row.occurredAt.isoformat(), "data": row.data,
    }, separators=(",", ":")).encode()


def sign(body: bytes, secret: str, timestamp: int | None = None) -> dict[str, str]:
    ts = str(int(time.time()) if timestamp is None else timestamp)
    digest = hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    return {"X-Plate-Timestamp": ts, "X-Plate-Signature": f"sha256={digest}"}


@lru_cache(maxsize=1)
def _publisher():
    from google.cloud import pubsub_v1   # imported lazily: not needed when Pub/Sub is off
    return pubsub_v1.PublisherClient()


def publish(row: EventOutbox, body: bytes) -> None:
    s = get_settings()
    if not (s.PUBSUB_TOPIC and s.PUBSUB_PROJECT):
        raise RuntimeError("Pub/Sub is not configured")
    client = _publisher()
    topic = client.topic_path(s.PUBSUB_PROJECT, s.PUBSUB_TOPIC)
    client.publish(topic, body, event_id=str(row.id), type=row.type).result(timeout=PUBLISH_TIMEOUT)


def post_direct(body: bytes) -> None:
    s = get_settings()
    if not (s.ENGINE_EVENTS_URL and s.EVENTS_SECRET):
        raise RuntimeError("the direct fallback is not configured")
    request = urllib.request.Request(
        s.ENGINE_EVENTS_URL, data=body, method="POST",
        headers={"Content-Type": "application/json", **sign(body, s.EVENTS_SECRET)},
    )
    with urllib.request.urlopen(request, timeout=DIRECT_TIMEOUT) as response:   # raises on 4xx/5xx
        if not 200 <= response.status < 300:
            raise RuntimeError(f"engine answered {response.status}")


def configured() -> bool:
    s = get_settings()
    return bool((s.PUBSUB_TOPIC and s.PUBSUB_PROJECT) or (s.ENGINE_EVENTS_URL and s.EVENTS_SECRET))


def backoff(attempts: int) -> dt.timedelta:
    return dt.timedelta(seconds=min(MAX_BACKOFF_SECONDS, 5 * 2 ** max(0, attempts - 1)))


def dispatch_pending(limit: int = BATCH) -> dict:
    """Sends the due rows. Returns {"sent": n, "pubsub": n, "direct": n, "failed": n}.
    Never raises: a dispatch problem must not affect the request that triggered it."""
    out = {"sent": 0, "pubsub": 0, "direct": 0, "failed": 0}
    clear_pending()
    if not configured():
        return out          # nowhere to send yet: rows wait in the outbox
    db = SessionLocal()
    try:
        now = dt.datetime.now(dt.timezone.utc)
        rows = db.scalars(
            select(EventOutbox)
            .where(EventOutbox.sentAt.is_(None), EventOutbox.nextAttemptAt <= now)
            .order_by(EventOutbox.occurredAt)
            .limit(limit)
            .with_for_update(skip_locked=True)
        ).all()
        for row in rows:
            body = envelope(row)
            errors = []
            for via, send in (("pubsub", publish), ("direct", post_direct)):
                try:
                    send(row, body) if via == "pubsub" else send(body)
                except Exception as exc:          # any failure moves on to the next path
                    errors.append(f"{via}: {type(exc).__name__}: {exc}")
                    continue
                row.sentAt, row.sentVia = dt.datetime.now(dt.timezone.utc), via
                out["sent"] += 1
                out[via] += 1
                break
            else:
                row.attempts = (row.attempts or 0) + 1
                row.nextAttemptAt = now + backoff(row.attempts)
                row.lastError = "; ".join(errors)[:2000]
                out["failed"] += 1
                logger.warning("event %s (%s) not delivered: %s", row.id, row.type, row.lastError)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("outbox dispatch failed")
    finally:
        db.close()
    return out


def pending_count() -> int:
    db = SessionLocal()
    try:
        from sqlalchemy import func
        return db.scalar(select(func.count()).select_from(EventOutbox).where(EventOutbox.sentAt.is_(None)))
    finally:
        db.close()
