from sqlalchemy.orm import Session

from models import Organization, User
from services.users import get_user_by_email
from auth.security import verify_password, hash_password


def authenticate_user(email: str, password: str, db: Session):
    """Returns the User on success, None on any failure (unknown email or
    wrong password alike) — the route layer turns None into a single
    generic 401 so a failed login never reveals which of the two it was."""
    user = get_user_by_email(email.strip(), db)
    if user is None or user.passwordHash is None:
        return None
    if not verify_password(password, user.passwordHash):
        return None
    if user.userDisabled or org_is_disabled(user, db):
        return None
    return user


def org_is_disabled(user: User, db: Session) -> bool:
    """True when the user's organization has been disabled (org_disabled):
    everyone in it is locked out, whatever their role."""
    org = db.get(Organization, user.userOrg)
    return org is None or org.orgDisabled


def change_password(
    user: User, current_password: str, new_password: str, db: Session
) -> bool:
    """Returns False (and changes nothing) if current_password is wrong or
    the account has no password set at all — same "fail closed, don't
    distinguish why" spirit as authenticate_user. True on success, once
    the new hash is flushed (the route commits it)."""
    if user.passwordHash is None or not verify_password(
        current_password, user.passwordHash
    ):
        return False
    user.passwordHash = hash_password(new_password)
    db.flush()
    return True
