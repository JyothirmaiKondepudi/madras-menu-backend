from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str
    password: str = Field(max_length=72)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    # true when the token was issued after a second factor (Firebase multi-factor)
    mfa: bool = False


class FirebaseLoginRequest(BaseModel):
    idToken: str = Field(min_length=20, max_length=8192)


class ChangePasswordRequest(BaseModel):
    currentPassword: str = Field(max_length=72)
    newPassword: str = Field(min_length=8, max_length=72)
