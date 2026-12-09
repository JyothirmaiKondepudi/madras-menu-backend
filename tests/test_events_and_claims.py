"""Identity claims in the login token, and user/organization events to the menu
engine: written to the outbox with the change, sent through Pub/Sub, falling
back to a direct signed POST, and retried with backoff when both fail
(plate/deploy/service-contract.md)."""
import datetime as dt
import hashlib
import hmac
import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

import jwt
import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from auth.access import role_permissions
from config import get_settings
from events import dispatch
from models import EventOutbox, Organization, User

SECRET = "e" * 40
ROOT = "http://testserver"


def outbox(engine, type_=None):
    with sessionmaker(bind=engine)() as db:
        q = select(EventOutbox).order_by(EventOutbox.occurredAt)
        if type_:
            q = q.where(EventOutbox.type == type_)
        return db.scalars(q).all()


@pytest.fixture()
def settings(monkeypatch):
    """Set event settings for one test; cleared afterwards."""
    def use(**values):
        for k, v in values.items():
            if v is None:
                monkeypatch.delenv(k, raising=False)
            else:
                monkeypatch.setenv(k, v)
        get_settings.cache_clear()
    yield use
    get_settings.cache_clear()


@pytest.fixture()
def engine_server():
    """A stand-in for the menu engine's /internal/events: records what it gets
    and answers with `status`."""
    received, state = [], {"status": 204}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            received.append({"body": body, "headers": dict(self.headers)})
            self.send_response(state["status"])
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield {"url": f"http://127.0.0.1:{server.server_port}/internal/events", "received": received, "state": state}
    server.shutdown()


class FakePublisher:
    def __init__(self, fail=False):
        self.fail, self.sent = fail, []

    def topic_path(self, project, topic):
        return f"projects/{project}/topics/{topic}"

    def publish(self, topic, data, **attributes):
        if self.fail:
            raise RuntimeError("Pub/Sub unavailable")
        self.sent.append({"topic": topic, "data": data, "attributes": attributes})

        class Done:
            def result(self, timeout=None):
                return "message-id"
        return Done()


@pytest.fixture()
def publisher(monkeypatch):
    def use(fail=False):
        fake = FakePublisher(fail)
        monkeypatch.setattr(dispatch, "_publisher", lambda: fake)
        return fake
    return use


# ------------------------------------------------------------------ claims


def test_login_token_carries_identity_for_other_services(client, test_vendor_login, engine):
    token = client.post("/auth/login", json={"email": test_vendor_login["userEmail"],
                                             "password": "correct-horse-battery-staple"}).json()["access_token"]
    s = get_settings()
    claims = jwt.decode(token, s.SECRET_KEY, algorithms=[s.JWT_ALGORITHM])
    assert claims["sub"] == test_vendor_login["userId"]
    assert claims["org"] == test_vendor_login["userOrg"] and claims["role"] == "vendor"
    assert claims["email"] == test_vendor_login["userEmail"]
    with sessionmaker(bind=engine)() as db:
        assert claims["perms"] == sorted(role_permissions("vendor", db))
    assert {"menu_item:create", "hierarchy:manage"} <= set(claims["perms"])
    assert "mfa" not in claims


def test_claims_cannot_override_subject_expiry_or_second_factor():
    from auth.security import create_access_token
    uid = uuid.uuid4()
    token = create_access_token(uid, claims={"sub": "someone-else", "mfa": True, "exp": 9999999999, "role": "vendor"})
    s = get_settings()
    claims = jwt.decode(token, s.SECRET_KEY, algorithms=[s.JWT_ALGORITHM])
    assert claims["sub"] == str(uid) and "mfa" not in claims and claims["exp"] < 9999999999


# ----------------------------------------------------------------- capture


def test_creating_changing_and_deleting_a_user_writes_events(client, vendor_auth_headers, engine):
    created = client.post("/users", json={"fullName": "Event Test", "email": "event.test@example.com",
                                           "role": "client"}, headers=vendor_auth_headers).json()
    uid = created["userId"]
    first = [e for e in outbox(engine, "user.updated") if e.data["user_id"] == uid]
    assert len(first) == 1
    assert first[0].data == {"user_id": uid, "org_id": created["userOrg"], "role": "client",
                             "disabled": False, "email": "event.test@example.com"}
    client.patch(f"/users/{uid}", json={"phoneNumber": "5550101010"}, headers=vendor_auth_headers)
    assert len([e for e in outbox(engine, "user.updated") if e.data["user_id"] == uid]) == 1   # no identity change
    client.post(f"/users/{uid}/disable", headers=vendor_auth_headers)
    disabled = [e for e in outbox(engine, "user.updated") if e.data["user_id"] == uid][-1]
    assert disabled.data["disabled"] is True
    client.post(f"/users/{uid}/enable", headers=vendor_auth_headers)
    assert [e for e in outbox(engine, "user.updated") if e.data["user_id"] == uid][-1].data["disabled"] is False
    assert client.delete(f"/users/{uid}", headers=vendor_auth_headers).status_code in (200, 204)
    gone = [e for e in outbox(engine, "user.deleted") if e.data["user_id"] == uid]
    assert len(gone) == 1 and gone[0].data["org_id"] == created["userOrg"]


def test_organization_changes_write_events(engine):
    with sessionmaker(bind=engine)() as db:
        org = Organization(orgName="Event Org", orgEmail="event.org@example.com", orgDisabled=False)
        db.add(org)
        db.commit()
        org.orgDisabled = True
        db.commit()
        org_id = str(org.orgId)
        db.delete(org)
        db.commit()
    events = [e for e in outbox(engine) if e.data.get("org_id") == org_id and e.type.startswith("org.")]
    assert [(e.type, e.data.get("disabled")) for e in events] == [
        ("org.updated", False), ("org.updated", True), ("org.deleted", None)]


def test_a_rolled_back_change_writes_no_event(engine, test_vendor_login):
    with sessionmaker(bind=engine)() as db:
        before = len(outbox(engine))
        user = db.get(User, uuid.UUID(test_vendor_login["userId"]))
        user.userDisabled = True
        db.flush()
        db.rollback()
    assert len(outbox(engine)) == before


# ---------------------------------------------------------------- dispatch


def _one_pending_event(engine):
    with sessionmaker(bind=engine)() as db:
        row = EventOutbox(id=uuid.uuid4(), type="org.updated", data={"org_id": str(uuid.uuid4()), "disabled": True},
                          occurredAt=dt.datetime.now(dt.timezone.utc))
        db.add(row)
        db.commit()
        return row.id


def _row(engine, event_id):
    with sessionmaker(bind=engine)() as db:
        return db.get(EventOutbox, event_id)


def test_nothing_is_sent_when_no_path_is_configured(engine, settings):
    settings(PUBSUB_TOPIC=None, PUBSUB_PROJECT=None, ENGINE_EVENTS_URL=None, EVENTS_SECRET=None)
    event_id = _one_pending_event(engine)
    assert dispatch.dispatch_pending()["sent"] == 0
    row = _row(engine, event_id)
    assert row.sentAt is None and row.attempts == 0           # waits, untouched


def test_pubsub_is_used_first(engine, settings, publisher, engine_server):
    settings(PUBSUB_PROJECT="plate-test", PUBSUB_TOPIC="plate-events",
             ENGINE_EVENTS_URL=engine_server["url"], EVENTS_SECRET=SECRET)
    fake = publisher()
    event_id = _one_pending_event(engine)
    result = dispatch.dispatch_pending()
    assert result["pubsub"] >= 1 and result["direct"] == 0
    row = _row(engine, event_id)
    assert row.sentVia == "pubsub" and row.sentAt is not None
    msg = next(m for m in fake.sent if m["attributes"]["event_id"] == str(event_id))
    assert msg["topic"] == "projects/plate-test/topics/plate-events"
    body = json.loads(msg["data"])
    assert body["id"] == str(event_id) and body["type"] == "org.updated" and body["data"]["disabled"] is True
    assert msg["attributes"]["type"] == "org.updated"
    assert engine_server["received"] == []                     # no fallback needed


def test_direct_post_is_the_fallback_and_is_signed(engine, settings, publisher, engine_server):
    settings(PUBSUB_PROJECT="plate-test", PUBSUB_TOPIC="plate-events",
             ENGINE_EVENTS_URL=engine_server["url"], EVENTS_SECRET=SECRET)
    publisher(fail=True)
    event_id = _one_pending_event(engine)
    result = dispatch.dispatch_pending()
    assert result["direct"] >= 1 and result["pubsub"] == 0
    assert _row(engine, event_id).sentVia == "direct"
    got = next(r for r in engine_server["received"] if json.loads(r["body"])["id"] == str(event_id))
    ts, sig = got["headers"]["X-Plate-Timestamp"], got["headers"]["X-Plate-Signature"]
    expected = hmac.new(SECRET.encode(), ts.encode() + b"." + got["body"], hashlib.sha256).hexdigest()
    assert sig == f"sha256={expected}"
    assert got["headers"]["Content-Type"] == "application/json"


def test_direct_only_when_pubsub_is_not_configured(engine, settings, engine_server):
    settings(PUBSUB_PROJECT=None, PUBSUB_TOPIC=None, ENGINE_EVENTS_URL=engine_server["url"], EVENTS_SECRET=SECRET)
    event_id = _one_pending_event(engine)
    dispatch.dispatch_pending()
    assert _row(engine, event_id).sentVia == "direct"


def test_when_both_fail_the_event_waits_and_is_retried_with_backoff(engine, settings, publisher, engine_server):
    settings(PUBSUB_PROJECT="plate-test", PUBSUB_TOPIC="plate-events",
             ENGINE_EVENTS_URL=engine_server["url"], EVENTS_SECRET=SECRET)
    publisher(fail=True)
    engine_server["state"]["status"] = 503
    event_id = _one_pending_event(engine)
    assert dispatch.dispatch_pending()["failed"] >= 1
    row = _row(engine, event_id)
    assert row.sentAt is None and row.attempts == 1
    assert "pubsub" in row.lastError and "direct" in row.lastError
    assert row.nextAttemptAt > dt.datetime.now(dt.timezone.utc)
    # not due yet: a second round leaves it alone
    dispatch.dispatch_pending()
    assert _row(engine, event_id).attempts == 1
    # once due and the engine is back, it goes out
    with sessionmaker(bind=engine)() as db:
        db.get(EventOutbox, event_id).nextAttemptAt = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=1)
        db.commit()
    engine_server["state"]["status"] = 204
    dispatch.dispatch_pending()
    assert _row(engine, event_id).sentVia == "direct"


def test_backoff_grows_and_is_capped():
    assert dispatch.backoff(1) == dt.timedelta(seconds=5)
    assert dispatch.backoff(3) == dt.timedelta(seconds=20)
    assert dispatch.backoff(30) == dt.timedelta(seconds=dispatch.MAX_BACKOFF_SECONDS)


def test_a_request_that_changes_a_user_sends_the_event_after_responding(client, vendor_auth_headers, settings,
                                                                        engine_server, engine):
    settings(PUBSUB_PROJECT=None, PUBSUB_TOPIC=None, ENGINE_EVENTS_URL=engine_server["url"], EVENTS_SECRET=SECRET)
    created = client.post("/users", json={"fullName": "Sent After", "email": "sent.after@example.com",
                                           "role": "client"}, headers=vendor_auth_headers).json()
    bodies = [json.loads(r["body"]) for r in engine_server["received"]]
    assert any(b["type"] == "user.updated" and b["data"]["user_id"] == created["userId"] for b in bodies)
    assert all(e.sentAt is not None for e in outbox(engine) if e.data.get("user_id") == created["userId"])


# ------------------------------------------------------------------- flush


def test_flush_needs_the_secret_and_reports(client, settings, engine_server, engine):
    settings(PUBSUB_PROJECT=None, PUBSUB_TOPIC=None, ENGINE_EVENTS_URL=engine_server["url"], EVENTS_SECRET=SECRET)
    assert client.post(f"{ROOT}/internal/outbox/flush").status_code == 401
    assert client.post(f"{ROOT}/internal/outbox/flush", headers={"X-Plate-Flush-Token": "x" * 40}).status_code == 401
    assert client.post(f"{ROOT}/internal/outbox/flush", headers={"Authorization": "Bearer not-a-google-token"}).status_code == 401
    _one_pending_event(engine)
    r = client.post(f"{ROOT}/internal/outbox/flush", headers={"X-Plate-Flush-Token": SECRET})
    assert r.status_code == 200 and r.json()["sent"] >= 1 and r.json()["pending"] == 0


def test_events_secret_must_be_long_enough(settings):
    from config import ConfigError
    settings(EVENTS_SECRET="short")
    with pytest.raises(ConfigError, match="EVENTS_SECRET"):
        get_settings()
