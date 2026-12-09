from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import User
from schemas.user import UserOut
from auth.schema import LoginRequest, TokenResponse, ChangePasswordRequest, FirebaseLoginRequest
from auth.service import authenticate_user, change_password
from auth.tokens import login_token
from auth.firebase import FirebaseTokenError, verify_firebase_token
from config import get_settings
from services.users import get_user_by_email
from auth.dependencies import get_current_user

router = APIRouter()


@router.post("/auth/login", response_model=TokenResponse)
def login(credentials: LoginRequest, db: Session = Depends(get_db)):
    user = authenticate_user(credentials.email, credentials.password, db)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    # identity for the menu engine (org, role, email, perms); see auth/tokens.py
    token = login_token(user, db)
    return TokenResponse(access_token=token)


@router.post("/auth/firebase-login", response_model=TokenResponse)
def firebase_login(body: FirebaseLoginRequest, db: Session = Depends(get_db)):
    """Turns a Google sign-in (a Firebase ID token) into a backend login, so a
    user signs in once. The user is the existing account with the same
    verified email; nothing is created. The token carries `mfa` only when the
    Firebase sign-in used a second factor."""
    project_id = get_settings().FIREBASE_PROJECT_ID
    if not project_id:
        raise HTTPException(status_code=503, detail="Google sign-in is not configured on this server")
    try:
        identity = verify_firebase_token(body.idToken, project_id)
    except FirebaseTokenError:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    if not identity.email or not identity.email_verified:
        raise HTTPException(status_code=401, detail="Verify your email address with Google first")
    user = get_user_by_email(identity.email, db)
    # one answer for "no such user" and "disabled", like the password login
    if user is None or user.userDisabled:
        raise HTTPException(status_code=403, detail="No active account for this email")
    return TokenResponse(
        access_token=login_token(user, db, mfa=identity.second_factor is not None),
        mfa=identity.second_factor is not None,
    )


@router.get("/auth/me", response_model=UserOut)
def read_current_user(current_user: User = Depends(get_current_user)):
    return current_user


@router.post("/auth/change-password", status_code=204)
def change_password_route(
    body: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # self-service only, by design — this changes the authenticated
    # caller's own password and nobody else's, and requires proving the
    # current one. A vendor-reset-someone-else's-password path is a
    # separate, deliberately not-yet-built capability.
    if not change_password(current_user, body.currentPassword, body.newPassword, db):
        raise HTTPException(status_code=401, detail="Current password is incorrect")
    db.commit()
