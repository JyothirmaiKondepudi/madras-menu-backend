"""POST /internal/outbox/flush: sends the event outbox now.

(Not the admin service's internal API, which is routes/internal.py under /internal/v1.)

Called by Cloud Scheduler every minute, so events still go out when nobody is
making requests. Not under /api/v1 and not behind the shared domain: callers
reach the service directly. Accepts either a Google-signed OIDC token for the
service account OUTBOX_FLUSH_SA (audience OUTBOX_FLUSH_AUDIENCE), or the header
X-Plate-Flush-Token equal to EVENTS_SECRET (for local use and scripts).
"""
import hmac

from fastapi import APIRouter, Header, HTTPException

from config import get_settings
from events.dispatch import dispatch_pending, pending_count

router = APIRouter()


def _oidc_ok(authorization: str | None) -> bool:
    s = get_settings()
    if not (authorization and authorization.startswith("Bearer ") and s.OUTBOX_FLUSH_SA and s.OUTBOX_FLUSH_AUDIENCE):
        return False
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token
        claims = id_token.verify_oauth2_token(
            authorization.removeprefix("Bearer "), google_requests.Request(), audience=s.OUTBOX_FLUSH_AUDIENCE)
    except Exception:
        return False
    return claims.get("email") == s.OUTBOX_FLUSH_SA and claims.get("email_verified") is True


def _token_ok(token: str | None) -> bool:
    secret = get_settings().EVENTS_SECRET
    return bool(token and secret and hmac.compare_digest(token, secret))


@router.post("/internal/outbox/flush")
def flush_outbox(
    authorization: str | None = Header(default=None),
    x_plate_flush_token: str | None = Header(default=None),
) -> dict:
    if not (_token_ok(x_plate_flush_token) or _oidc_ok(authorization)):
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    result = dispatch_pending()
    return {**result, "pending": pending_count()}
