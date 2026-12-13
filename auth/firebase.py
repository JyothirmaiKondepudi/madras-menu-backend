"""Checking a Firebase ID token, so a Google sign-in can become a backend login.

The token is a JWT signed by Google (RS256). Its public keys are published as
X.509 certificates; they rotate, so they are fetched and cached for as long
as Google says (Cache-Control max-age). Checked, as Google documents: the
signature, the algorithm (pinned), expiry, audience (our project id), issuer,
a non-empty subject, and an authentication time that is not in the future.

`second_factor` is set when the user signed in with Firebase multi-factor
(the token's firebase.sign_in_second_factor claim): "totp" or "phone".
"""
import re
import time
import urllib.request
from dataclasses import dataclass

import jwt
from cryptography.x509 import load_pem_x509_certificate

CERTS_URL = "https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com"
_DEFAULT_TTL = 3600
_cache: dict = {"certs": {}, "expires": 0.0}


class FirebaseTokenError(Exception):
    """The token is missing, malformed, expired, or not ours."""


@dataclass(frozen=True)
class FirebaseIdentity:
    uid: str
    email: str | None
    email_verified: bool
    second_factor: str | None


def _fetch_certs() -> tuple[dict[str, str], int]:
    """(kid -> PEM certificate, seconds to keep them). A function of its own so
    tests can replace it."""
    with urllib.request.urlopen(CERTS_URL, timeout=5) as response:  # fixed https URL
        import json

        certs = json.loads(response.read())
        match = re.search(r"max-age=(\d+)", response.headers.get("Cache-Control", ""))
        return certs, int(match.group(1)) if match else _DEFAULT_TTL


def _certs(force: bool = False) -> dict[str, str]:
    now = time.time()
    if force or now >= _cache["expires"] or not _cache["certs"]:
        try:
            certs, ttl = _fetch_certs()
        except Exception as exc:
            if _cache["certs"]:
                return _cache["certs"]        # keep using the last good keys if Google is unreachable
            raise FirebaseTokenError("could not fetch Google's signing keys") from exc
        _cache.update(certs=certs, expires=now + ttl)
    return _cache["certs"]


def _public_key(kid: str):
    certs = _certs()
    if kid not in certs:
        certs = _certs(force=True)          # keys rotate: one retry with fresh ones
    if kid not in certs:
        raise FirebaseTokenError("unknown signing key")
    return load_pem_x509_certificate(certs[kid].encode()).public_key()


def verify_firebase_token(id_token: str, project_id: str) -> FirebaseIdentity:
    try:
        header = jwt.get_unverified_header(id_token)
        if header.get("alg") != "RS256" or not header.get("kid"):
            raise FirebaseTokenError("unexpected token header")
        claims = jwt.decode(
            id_token,
            _public_key(header["kid"]),
            algorithms=["RS256"],                       # pinned, never taken from the token
            audience=project_id,
            issuer=f"https://securetoken.google.com/{project_id}",
            options={"require": ["exp", "iat", "aud", "iss", "sub"]},
            leeway=10,
        )
    except FirebaseTokenError:
        raise
    except jwt.PyJWTError as exc:
        raise FirebaseTokenError(str(exc)) from exc
    if not isinstance(claims.get("sub"), str) or not claims["sub"]:
        raise FirebaseTokenError("empty subject")
    if claims.get("auth_time", 0) > time.time() + 10:
        raise FirebaseTokenError("authentication time is in the future")
    block = claims.get("firebase") or {}
    return FirebaseIdentity(
        uid=claims["sub"],
        email=(claims.get("email") or "").lower() or None,
        email_verified=claims.get("email_verified") is True,
        second_factor=block.get("sign_in_second_factor"),
    )
