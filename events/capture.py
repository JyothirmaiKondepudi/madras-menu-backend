"""Turns user and organization changes into outbox rows, whatever code made them.

A session hook (before_flush) looks at every User and Organization being
inserted, changed or deleted, and adds an EventOutbox row to the same flush,
so the event commits or rolls back with the change. It only sees ORM changes:
a bulk UPDATE or raw SQL on these tables would bypass it.
"""
from __future__ import annotations

import datetime as dt
import threading
import uuid

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from models import EventOutbox, Organization, User

# a user change matters to other services only through these attributes
USER_FIELDS = ("userRole", "userOrg", "userDisabled", "userEmail")
ORG_FIELDS = ("orgDisabled",)

# set after a commit that wrote events; the request middleware then dispatches
_pending = threading.Event()


def has_pending() -> bool:
    return _pending.is_set()


def clear_pending() -> None:
    _pending.clear()


def _changed(obj, fields) -> bool:
    state = inspect(obj)
    return any(state.attrs[f].history.has_changes() for f in fields)


def user_data(user: User) -> dict:
    return {"user_id": str(user.userId), "org_id": str(user.userOrg), "role": user.userRole,
            "disabled": bool(user.userDisabled), "email": user.userEmail}


def _row(type_: str, data: dict) -> EventOutbox:
    return EventOutbox(id=uuid.uuid4(), type=type_, data=data, occurredAt=dt.datetime.now(dt.timezone.utc))


@event.listens_for(Session, "before_flush")
def _capture(session: Session, flush_context, instances) -> None:
    rows: list[EventOutbox] = []
    for obj in list(session.new):
        if isinstance(obj, User):
            if obj.userId is None:
                obj.userId = uuid.uuid4()       # the event needs the id before the insert assigns it
            rows.append(_row("user.updated", user_data(obj)))
        elif isinstance(obj, Organization):
            if obj.orgId is None:
                obj.orgId = uuid.uuid4()
            rows.append(_row("org.updated", {"org_id": str(obj.orgId), "disabled": bool(obj.orgDisabled)}))
    for obj in list(session.dirty):
        if isinstance(obj, User) and _changed(obj, USER_FIELDS):
            rows.append(_row("user.updated", user_data(obj)))
        elif isinstance(obj, Organization) and _changed(obj, ORG_FIELDS):
            rows.append(_row("org.updated", {"org_id": str(obj.orgId), "disabled": bool(obj.orgDisabled)}))
    for obj in list(session.deleted):
        if isinstance(obj, User):
            rows.append(_row("user.deleted", {"user_id": str(obj.userId), "org_id": str(obj.userOrg)}))
        elif isinstance(obj, Organization):
            rows.append(_row("org.deleted", {"org_id": str(obj.orgId)}))
    if rows:
        session.add_all(rows)
        session.info["events_written"] = True


@event.listens_for(Session, "after_commit")
def _committed(session: Session) -> None:
    if session.info.pop("events_written", False):
        _pending.set()


@event.listens_for(Session, "after_rollback")
def _rolled_back(session: Session) -> None:
    session.info.pop("events_written", None)
