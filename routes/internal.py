"""The internal API: for the admin service (madras-menu-admin-backend) only,
never for a browser.

Authenticated with the X-Internal-Api-Key header, which must equal
INTERNAL_API_KEY; user login tokens don't work here. It lives under
/internal/v1, outside /api/v1, so a load balancer can keep it off the
public internet.
"""
import hmac
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from config import get_settings
from database import get_db
from models import Organization


def require_internal_key(x_internal_api_key: str | None = Header(default=None)) -> None:
    expected = get_settings().INTERNAL_API_KEY
    if expected is None:
        raise HTTPException(status_code=503, detail="The internal API is not configured (INTERNAL_API_KEY).")
    # compare_digest: the time taken doesn't reveal how much of a guess was right
    if x_internal_api_key is None or not hmac.compare_digest(
        x_internal_api_key.encode(), expected.encode()
    ):
        raise HTTPException(status_code=401, detail="Invalid internal API key")


router = APIRouter(
    prefix="/internal/v1",
    tags=["internal"],
    dependencies=[Depends(require_internal_key)],
)


class InternalOrganization(BaseModel):
    orgId: UUID
    orgName: str
    orgEmail: str
    orgDisabled: bool

    model_config = ConfigDict(from_attributes=True)


def _org_or_404(db: Session, org_id: UUID) -> Organization:
    org = db.get(Organization, org_id)
    if org is None:
        raise HTTPException(status_code=404, detail="organization not found")
    return org


@router.get("/organizations/{org_id}", response_model=InternalOrganization)
def get_organization(org_id: UUID, db: Session = Depends(get_db)):
    return _org_or_404(db, org_id)


def _set_disabled(db: Session, org_id: UUID, disabled: bool) -> Organization:
    """Disabling locks every user in the org out at once, on their next
    request (see auth/dependencies.py). Calling it twice is harmless."""
    org = _org_or_404(db, org_id)
    if org.orgDisabled != disabled:
        org.orgDisabled = disabled
        db.commit()
        db.refresh(org)
    return org


@router.post("/organizations/{org_id}/disable", response_model=InternalOrganization)
def disable_organization(org_id: UUID, db: Session = Depends(get_db)):
    return _set_disabled(db, org_id, True)


@router.post("/organizations/{org_id}/enable", response_model=InternalOrganization)
def enable_organization(org_id: UUID, db: Session = Depends(get_db)):
    return _set_disabled(db, org_id, False)
