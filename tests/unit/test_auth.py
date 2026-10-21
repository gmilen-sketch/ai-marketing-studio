"""Unit tests for Google Authentication & Admin Access Control Engine."""

import pytest
from app.auth import (
    load_access_db,
    register_or_get_user,
    verify_google_token,
    decode_jwt_unverified,
    SUPER_ADMIN_EMAILS,
    DEFAULT_WHITELIST_DOMAINS
)

def test_load_access_db():
    db = load_access_db()
    assert "users" in db
    assert "whitelist_domains" in db
    assert any("siteground.com" in d for d in db["whitelist_domains"])


def test_super_admin_auto_approval():
    user = register_or_get_user(
        email="alex.vance@siteground.com",
        name="Alexander Vance",
        picture="",
        sub="usr_super_1"
    )
    assert user["status"] == "APPROVED"
    assert user["is_admin"] is True
    assert "all" in user["permissions"] or len(user["permissions"]) > 0


def test_whitelisted_domain_auto_approval():
    user = register_or_get_user(
        email="elena.marketer@siteground.com",
        name="Elena Marketer",
        picture="",
        sub="usr_sg_2"
    )
    assert user["status"] == "APPROVED"


def test_external_domain_pending_approval():
    user = register_or_get_user(
        email="contractor@unknownagency.xyz",
        name="Contractor User",
        picture="",
        sub="usr_ext_3"
    )
    assert user["status"] == "PENDING_APPROVAL"
    assert user["is_admin"] is False


def test_jwt_decode_unverified():
    # Simulated JWT header.payload.signature
    fake_jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTYiLCJuYW1lIjoiVGVzdCBVc2VyIiwiZW1haWwiOiJ0ZXN0QHNpdGVncm91bmQuY29tIn0.signature"
    claims = decode_jwt_unverified(fake_jwt)
    assert claims.get("email") == "test@siteground.com"
    assert claims.get("name") == "Test User"
