"""POST /auth/firebase-login: a Google sign-in (Firebase ID token) becomes a backend login.

Google's signing keys are replaced by a key pair made here, so the whole
check (signature, audience, issuer, expiry, algorithm) runs for real.
"""
import datetime as dt
import time

import jwt
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from auth import firebase
from config import get_settings

PROJECT = "plate-test-project"
KID = "test-kid-1"


def _keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test")])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1))
            .not_valid_after(dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=30))
            .sign(key, hashes.SHA256()))
    pem = cert.public_bytes(serialization.Encoding.PEM).decode()
    return key, pem


KEY, CERT_PEM = _keypair()
OTHER_KEY, _ = _keypair()


@pytest.fixture(autouse=True)
def firebase_configured(monkeypatch):
    monkeypatch.setenv("FIREBASE_PROJECT_ID", PROJECT)
    get_settings.cache_clear()
    firebase._cache.update(certs={}, expires=0.0)
    calls = {"n": 0}

    def fake_fetch():
        calls["n"] += 1
        return {KID: CERT_PEM}, 3600

    monkeypatch.setattr(firebase, "_fetch_certs", fake_fetch)
    yield calls
    get_settings.cache_clear()
    firebase._cache.update(certs={}, expires=0.0)


def token(email, *, verified=True, second_factor=None, key=KEY, aud=PROJECT, iss=None, kid=KID,
          exp_in=3600, sub="firebase-uid-1", alg="RS256"):
    now = int(time.time())
    claims = {"iss": iss or f"https://securetoken.google.com/{PROJECT}", "aud": aud, "sub": sub,
              "iat": now - 5, "auth_time": now - 5, "exp": now + exp_in, "email": email,
              "email_verified": verified,
              "firebase": {"sign_in_provider": "google.com",
                           **({"sign_in_second_factor": second_factor} if second_factor else {})}}
    return jwt.encode(claims, key, algorithm=alg, headers={"kid": kid})


def login(client, tok):
    return client.post("/auth/firebase-login", json={"idToken": tok})


def test_a_verified_google_sign_in_becomes_a_backend_login(client, test_vendor_login):
    r = login(client, token(test_vendor_login["userEmail"]))
    assert r.status_code == 200, r.text
    assert r.json()["mfa"] is False
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.status_code == 200 and me.json()["userId"] == test_vendor_login["userId"]
    s = get_settings()
    claims = jwt.decode(r.json()["access_token"], s.SECRET_KEY, algorithms=[s.JWT_ALGORITHM])
    assert "mfa" not in claims


def test_a_second_factor_sign_in_marks_the_token(client, test_vendor_login):
    r = login(client, token(test_vendor_login["userEmail"], second_factor="totp"))
    assert r.status_code == 200 and r.json()["mfa"] is True
    s = get_settings()
    assert jwt.decode(r.json()["access_token"], s.SECRET_KEY, algorithms=[s.JWT_ALGORITHM])["mfa"] is True


def test_email_matches_ignoring_case(client, test_vendor_login):
    assert login(client, token(test_vendor_login["userEmail"].upper())).status_code == 200


def test_unverified_email_is_refused(client, test_vendor_login):
    assert login(client, token(test_vendor_login["userEmail"], verified=False)).status_code == 401


def test_unknown_email_and_disabled_user_get_the_same_answer(client, test_vendor_login, engine):
    unknown = login(client, token("nobody@example.com"))
    assert unknown.status_code == 403
    from sqlalchemy.orm import sessionmaker
    from models import User
    with sessionmaker(bind=engine)() as db:
        db.get(User, test_vendor_login["userId"]).userDisabled = True
        db.commit()
    disabled = login(client, token(test_vendor_login["userEmail"]))
    assert disabled.status_code == 403 and disabled.json() == unknown.json()


@pytest.mark.parametrize("bad", [
    lambda e: token(e, aud="another-project"),
    lambda e: token(e, iss="https://securetoken.google.com/another-project"),
    lambda e: token(e, exp_in=-120),
    lambda e: token(e, key=OTHER_KEY),                       # signed by someone else
    lambda e: token(e, sub=""),
    lambda e: "not.a.token" + "x" * 20,
    lambda e: jwt.encode({"sub": "x", "email": e, "email_verified": True, "aud": PROJECT,
                          "iss": f"https://securetoken.google.com/{PROJECT}",
                          "iat": int(time.time()), "exp": int(time.time()) + 600}, "secret", algorithm="HS256",
                         headers={"kid": KID}),            # algorithm-confusion attempt
])
def test_bad_tokens_are_refused(client, test_vendor_login, bad):
    r = login(client, bad(test_vendor_login["userEmail"]))
    assert r.status_code == 401, r.text


def test_unconfigured_project_is_503(client, test_vendor_login, monkeypatch):
    monkeypatch.delenv("FIREBASE_PROJECT_ID")
    get_settings.cache_clear()
    assert login(client, token(test_vendor_login["userEmail"])).status_code == 503


def test_rotated_keys_are_fetched_again_once(client, test_vendor_login, firebase_configured):
    login(client, token(test_vendor_login["userEmail"]))
    assert firebase_configured["n"] == 1
    login(client, token(test_vendor_login["userEmail"]))
    assert firebase_configured["n"] == 1                       # cached
    r = login(client, token(test_vendor_login["userEmail"], kid="rotated-away"))
    assert r.status_code == 401 and firebase_configured["n"] == 2   # one refresh for an unknown key, then refused
