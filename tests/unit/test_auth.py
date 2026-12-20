# Copyright 2026 Enterprise Architect
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Unit tests for Google Authentication & Admin Access Control Engine."""

import base64
import json
import pytest
from app.auth import (
    load_access_db,
    register_or_get_user,
    verify_google_token,
    decode_jwt_unverified,
    _sign_session_cookie,
    _verify_session_cookie,
    SUPER_ADMIN_EMAILS,
    DEFAULT_ALLOWED_DOMAINS,
    PRIMARY_ADMIN_EMAIL,
)


def test_load_access_db():
    db = load_access_db()
    assert "users" in db
    assert "allowed_domains" in db
    assert any("example.com" in d for d in db["allowed_domains"])


def test_super_admin_auto_approval():
    user = register_or_get_user(
        email="alex.vance@example.com",
        name="Alexander Vance",
        picture="",
        sub="usr_super_1",
    )
    assert user["status"] == "APPROVED"
    assert user["is_admin"] is True
    assert "all" in user["permissions"] or len(user["permissions"]) > 0


def test_allowed_domain_auto_approval():
    user = register_or_get_user(
        email="elena.marketer@example.com",
        name="Elena Marketer",
        picture="",
        sub="usr_demo_2",
    )
    assert user["status"] == "APPROVED"


def test_external_domain_pending_approval():
    user = register_or_get_user(
        email="contractor@unknownagency.example.net",
        name="Contractor User",
        picture="",
        sub="usr_ext_3",
    )
    assert user["status"] == "PENDING_APPROVAL"
    assert user["is_admin"] is False


def test_jwt_decode_unverified():
    # Inspection-only decoder extracts claims without verifying signature
    payload = base64.urlsafe_b64encode(
        json.dumps({"sub": "123456", "name": "Test User", "email": "test@example.com"}).encode("utf-8")
    ).decode("ascii").rstrip("=")
    fake_jwt = f"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.{payload}.signature"
    claims = decode_jwt_unverified(fake_jwt)
    assert claims.get("email") == "test@example.com"
    assert claims.get("name") == "Test User"


def test_verify_google_token_rejects_unverified_jwt():
    payload = base64.urlsafe_b64encode(
        json.dumps({"sub": "123456", "name": "Test User", "email": "test@example.com"}).encode("utf-8")
    ).decode("ascii").rstrip("=")
    fake_jwt = f"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.{payload}.signature"
    with pytest.raises(ValueError, match="Invalid or unverified Google ID token"):
        verify_google_token(fake_jwt)


def test_verify_google_token_accepts_verified_jwt(monkeypatch):
    monkeypatch.setattr(
        "google.oauth2.id_token.verify_oauth2_token",
        lambda token, req, audience=None: {
            "email": "verified.user@example.com",
            "email_verified": True,
            "name": "Verified Marketer",
            "sub": "sub_verified_123",
        },
    )
    user = verify_google_token("header.payload.signature")
    assert user["email"] == "verified.user@example.com"
    assert user["status"] == "APPROVED"


def test_signed_session_cookie_roundtrip_and_tamper_rejection():
    cookie = _sign_session_cookie({"email": "elena.rostova@example.com", "name": "Elena"})
    parsed = _verify_session_cookie(cookie)
    assert parsed is not None
    assert parsed["email"] == "elena.rostova@example.com"

    assert _verify_session_cookie('{"email": "admin@example.com"}') is None
    assert _verify_session_cookie(cookie[:-4] + "AAAA") is None
    assert PRIMARY_ADMIN_EMAIL in SUPER_ADMIN_EMAILS
    assert len(DEFAULT_ALLOWED_DOMAINS) >= 1
