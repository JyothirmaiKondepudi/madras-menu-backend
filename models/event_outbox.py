"""Events waiting to be sent to other services (the outbox).

A row is written in the same transaction as the change it describes, so an
event can't be lost or sent for a change that was rolled back. The dispatcher
(events/dispatch.py) sends it and marks it sent.
"""
import uuid

from sqlalchemy import Column, DateTime, Index, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID

from database import Base


class EventOutbox(Base):
    __tablename__ = "event_outbox"
    __table_args__ = (
        # the dispatcher's query: pending rows that are due, oldest first
        Index("event_outbox_pending", "next_attempt_at", postgresql_where=text("sent_at IS NULL")),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)   # the event id
    type = Column(String, nullable=False)
    data = Column(JSONB, nullable=False)
    occurredAt = Column("occurred_at", DateTime(timezone=True), nullable=False, server_default=func.now())
    attempts = Column(Integer, nullable=False, server_default="0", default=0)
    nextAttemptAt = Column("next_attempt_at", DateTime(timezone=True), nullable=False, server_default=func.now())
    lastError = Column("last_error", Text)
    sentAt = Column("sent_at", DateTime(timezone=True))
    sentVia = Column("sent_via", String)   # "pubsub" or "direct"
