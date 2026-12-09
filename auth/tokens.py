"""The login token other services read.

The menu engine has its own database and never reads this backend's tables,
so who the caller is travels in the token (plate/deploy/service-contract.md,
section 1): organization, role, email and permission names. They are a
snapshot from sign-in; the backend still re-checks the user on every request
it serves, and sends user and organization changes to the engine as events
(events/) so it doesn't have to wait for the token to expire.
"""
from sqlalchemy.orm import Session

from auth.access import role_permissions
from auth.security import create_access_token
from models import User


def identity_claims(user: User, db: Session) -> dict:
    return {
        "org": str(user.userOrg),
        "role": user.userRole,
        "email": user.userEmail,
        "perms": sorted(role_permissions(user.userRole, db)),
    }


def login_token(user: User, db: Session, mfa: bool = False) -> str:
    return create_access_token(user.userId, mfa=mfa, claims=identity_claims(user, db))
