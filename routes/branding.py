"""An organization's branding for the web app: colours, glow and logo.

Anyone signed in to the organization can read it (a client sees their
caterer's look); changing it needs org:update. The `me` routes always act on
the caller's own organization. The logo itself is served publicly by
organization id, so a plain <img> can load it, with the version in the URL
so it can be cached for good.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session, undefer

from auth.dependencies import get_current_user, require_permission
from database import get_db
from models import OrgBranding, User
from schemas.branding import BrandingOut, BrandingUpdate

router = APIRouter()

LOGO_MAX_BYTES = 500 * 1024


def _logo_type(data: bytes) -> str | None:
    """The image type from the file's first bytes, never from its name or the
    declared content type. SVG is left out on purpose: it can carry scripts."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _out(org_id: UUID, branding: OrgBranding | None) -> BrandingOut:
    if branding is None:
        return BrandingOut(accentHex=None, backgroundHex=None, glow=None, logoUrl=None, version=0)
    logo_url = (
        f"/api/v1/organizations/{org_id}/logo?v={branding.version}"
        if branding.logoType is not None
        else None
    )
    return BrandingOut(
        accentHex=branding.accentHex,
        backgroundHex=branding.backgroundHex,
        glow=branding.glow,
        logoUrl=logo_url,
        version=branding.version,
    )


def _row_for_update(user: User, db: Session) -> OrgBranding:
    """The caller's organization's row, locked until commit so two saves
    can't hand out the same version; created on the first save."""
    branding = db.get(OrgBranding, user.userOrg, with_for_update=True)
    if branding is None:
        branding = OrgBranding(orgId=user.userOrg, version=0)
        db.add(branding)
    return branding


def _save(branding: OrgBranding, user: User, db: Session) -> BrandingOut:
    branding.version += 1
    branding.updatedBy = user.userId
    db.commit()
    db.refresh(branding)
    return _out(branding.orgId, branding)


@router.get("/organizations/me/branding", response_model=BrandingOut)
def get_my_branding(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return _out(current_user.userOrg, db.get(OrgBranding, current_user.userOrg))


@router.put("/organizations/me/branding", response_model=BrandingOut)
def update_my_branding(
    update: BrandingUpdate,
    current_user: User = Depends(require_permission("org:update")),
    db: Session = Depends(get_db),
):
    branding = _row_for_update(current_user, db)
    # only the fields sent: one left out is kept, an explicit null clears it
    for field in update.model_fields_set:
        setattr(branding, field, getattr(update, field))
    return _save(branding, current_user, db)


@router.put("/organizations/me/branding/logo", response_model=BrandingOut)
def upload_my_logo(
    file: UploadFile = File(...),
    current_user: User = Depends(require_permission("org:update")),
    db: Session = Depends(get_db),
):
    data = file.file.read(LOGO_MAX_BYTES + 1)
    if len(data) > LOGO_MAX_BYTES:
        raise HTTPException(status_code=422, detail="The logo must be 500 KB or smaller.")
    logo_type = _logo_type(data)
    if logo_type is None:
        raise HTTPException(status_code=422, detail="The logo must be a PNG, JPEG or WebP image.")
    branding = _row_for_update(current_user, db)
    branding.logo = data
    branding.logoType = logo_type
    return _save(branding, current_user, db)


@router.delete("/organizations/me/branding/logo", response_model=BrandingOut)
def delete_my_logo(
    current_user: User = Depends(require_permission("org:update")),
    db: Session = Depends(get_db),
):
    branding = _row_for_update(current_user, db)
    branding.logo = None
    branding.logoType = None
    return _save(branding, current_user, db)


@router.get("/organizations/{org_id}/logo", response_class=Response)
def get_logo(org_id: UUID, db: Session = Depends(get_db)):
    """Public: no sign-in, so a plain <img> can load it."""
    branding = db.get(OrgBranding, org_id, options=[undefer(OrgBranding.logo)])
    if branding is None or branding.logo is None:
        raise HTTPException(status_code=404, detail="no logo")
    return Response(
        content=branding.logo,
        media_type=branding.logoType,
        headers={
            "X-Content-Type-Options": "nosniff",
            # the URL carries ?v=version, so a new logo is a new URL
            "Cache-Control": "public, max-age=31536000, immutable",
        },
    )
