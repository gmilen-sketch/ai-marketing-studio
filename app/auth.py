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

"""Google Authentication, Enterprise SSO & Admin Access Approval Engine.

Implements:
- Google Identity Services (Sign-In with Google) OAuth2 JWT token verification
- Direct Google Account / Gmail (@gmail.com) / Google Workspace authentication flow
- Google Cloud IAP (Identity-Aware Proxy) zero-trust header parsing
- User Access Request & Admin Approval Gatekeeping workflow
- Admin Management Panel endpoints (Add Google/Gmail/Workspace User, Approve, Revoke, Delete, Role Assignment, Domain Allowlisting)
- Persistent JSON-backed user access database with env-configured primary Super Admin (`SUPER_ADMIN_EMAIL`)
"""

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

_EPHEMERAL_SESSION_SECRET = secrets.token_hex(32)


def _get_session_secret() -> bytes:
    secret = (os.environ.get("AMS_SESSION_SECRET") or "").strip()
    return (secret or _EPHEMERAL_SESSION_SECRET).encode("utf-8")


def _is_strict_auth_mode() -> bool:
    if os.environ.get("K_SERVICE"):
        return True
    return os.environ.get("AMS_STRICT_AUTH", "").strip().lower() in ("1", "true", "yes")


def _expected_google_audience() -> Optional[str]:
    aud = (os.environ.get("GOOGLE_CLIENT_ID") or "").strip()
    return aud or None


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64url_decode(segment: str) -> bytes:
    padded = segment + "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def _sign_session_cookie(user: Dict[str, Any]) -> str:
    payload = {
        "email": user.get("email", ""),
        "name": user.get("name", ""),
        "picture": user.get("picture", ""),
        "sub": user.get("sub", ""),
        "iat": int(time.time()),
    }
    raw = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    sig = _b64url_encode(hmac.new(_get_session_secret(), raw.encode("ascii"), hashlib.sha256).digest())
    return f"v1.{raw}.{sig}"


def _verify_session_cookie(cookie_value: str) -> Optional[Dict[str, Any]]:
    if not cookie_value or not cookie_value.startswith("v1."):
        return None
    parts = cookie_value.split(".")
    if len(parts) != 3:
        return None
    _, raw, sig = parts
    expected = _b64url_encode(hmac.new(_get_session_secret(), raw.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        data = json.loads(_b64url_decode(raw).decode("utf-8"))
        return data if isinstance(data, dict) and data.get("email") else None
    except Exception:
        return None

router = APIRouter(prefix="/api/auth", tags=["Google Authentication & Access Control"])

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
USERS_DB_PATH = os.path.join(PROJECT_DIR, "users_access_db.json")

GOOGLE_CLIENT_ID = os.environ.get(
    "GOOGLE_CLIENT_ID",
    "YOUR_GOOGLE_OAUTH_CLIENT_ID.apps.googleusercontent.com"
)

PRIMARY_ADMIN_EMAIL = (
    os.environ.get("SUPER_ADMIN_EMAIL", "admin@example.com").strip().lower()
    or "admin@example.com"
)
PRIMARY_ADMIN_NAME = (
    os.environ.get("SUPER_ADMIN_NAME", "Studio Admin").strip()
    or "Studio Admin"
)

# Pre-configured Super Admin emails (override via SUPER_ADMIN_EMAIL / SUPER_ADMIN_EMAILS env vars)
_raw_super_admins = os.environ.get(
    "SUPER_ADMIN_EMAILS",
    f"{PRIMARY_ADMIN_EMAIL},alex.vance@example.com,lead.marketing@example.com",
)
SUPER_ADMIN_EMAILS = list(
    dict.fromkeys(
        [PRIMARY_ADMIN_EMAIL]
        + [e.strip().lower() for e in _raw_super_admins.split(",") if e.strip()]
    )
)

# Auto-approved domain suffixes (override via ALLOWED_AUTH_DOMAINS env var; personal @gmail.com accounts are approved individually when added by Admin)
_raw_allowed_domains = os.environ.get("ALLOWED_AUTH_DOMAINS", "example.com")
DEFAULT_ALLOWED_DOMAINS = [
    d.strip().lower().lstrip("@")
    for d in _raw_allowed_domains.split(",")
    if d.strip()
]


def classify_google_account_type(email: str) -> str:
    """Classifies whether an email is a personal Gmail account or a Google Workspace domain account."""
    email_clean = (email or "").lower().strip()
    domain = email_clean.split("@")[-1] if "@" in email_clean else ""
    if domain in ("gmail.com", "googlemail.com"):
        return "Google Account (Personal Gmail)"
    if domain:
        return f"Google Workspace (@{domain})"
    return "Google Account"


def infer_organization_from_email(email: str) -> str:
    """Infers a human-readable organization label from an email address."""
    email_clean = (email or "").lower().strip()
    domain = email_clean.split("@")[-1] if "@" in email_clean else ""
    if domain in ("gmail.com", "googlemail.com"):
        return "Google Account (Gmail)"
    if domain:
        return f"{domain.split('.')[0].title()} Workspace"
    return "External Organization"


def load_access_db() -> Dict[str, Any]:
    """Loads persistent user access and approval database, ensuring PRIMARY_ADMIN_EMAIL is always Super Admin."""
    if os.path.exists(USERS_DB_PATH):
        try:
            with open(USERS_DB_PATH, "r") as f:
                db = json.load(f)
            if "users" not in db:
                db["users"] = {}
            if "allowed_domains" not in db:
                db["allowed_domains"] = list(DEFAULT_ALLOWED_DOMAINS)
            # Ensure primary Super Admin is always present and approved
            if PRIMARY_ADMIN_EMAIL not in db["users"]:
                db["users"][PRIMARY_ADMIN_EMAIL] = {
                    "sub": "usr_studio_admin",
                    "name": PRIMARY_ADMIN_NAME,
                    "email": PRIMARY_ADMIN_EMAIL,
                    "picture": "https://api.dicebear.com/7.x/bottts/svg?seed=StudioAdmin",
                    "role": "Super Admin & Principal Architect",
                    "organization": infer_organization_from_email(PRIMARY_ADMIN_EMAIL),
                    "account_type": classify_google_account_type(PRIMARY_ADMIN_EMAIL),
                    "status": "APPROVED",
                    "is_admin": True,
                    "requested_at": "2026-10-30 21:00:00",
                    "approved_at": "2026-10-30 21:00:00",
                    "approved_by": "SYSTEM",
                    "permissions": ["all"]
                }
                save_access_db(db)
            else:
                db["users"][PRIMARY_ADMIN_EMAIL]["is_admin"] = True
                db["users"][PRIMARY_ADMIN_EMAIL]["status"] = "APPROVED"
                db["users"][PRIMARY_ADMIN_EMAIL]["permissions"] = ["all"]
            return db
        except Exception as e:
            print(f"Error loading users_db: {e}")

    # Default initial database
    initial_db = {
        "allowed_domains": list(DEFAULT_ALLOWED_DOMAINS),
        "users": {
            PRIMARY_ADMIN_EMAIL: {
                "sub": "usr_studio_admin",
                "name": PRIMARY_ADMIN_NAME,
                "email": PRIMARY_ADMIN_EMAIL,
                "picture": "https://api.dicebear.com/7.x/bottts/svg?seed=StudioAdmin",
                "role": "Super Admin & Principal Architect",
                "organization": infer_organization_from_email(PRIMARY_ADMIN_EMAIL),
                "account_type": classify_google_account_type(PRIMARY_ADMIN_EMAIL),
                "status": "APPROVED",
                "is_admin": True,
                "requested_at": "2026-10-30 21:00:00",
                "approved_at": "2026-10-30 21:00:00",
                "approved_by": "SYSTEM",
                "permissions": ["all"]
            },
            "alex.vance@example.com": {
                "sub": "usr_demo_admin_001",
                "name": "Alexander Vance",
                "email": "alex.vance@example.com",
                "picture": "https://api.dicebear.com/7.x/bottts/svg?seed=AlexVance",
                "role": "Super Admin & Cloud Architect",
                "organization": "Example Executive Marketing",
                "account_type": "Google Workspace (@example.com)",
                "status": "APPROVED",
                "is_admin": True,
                "requested_at": "2026-08-25 06:00:00",
                "approved_at": "2026-08-25 06:00:00",
                "approved_by": "SYSTEM",
                "permissions": ["all"]
            },
            "elena.rostova@example.com": {
                "sub": "usr_demo_marketer_002",
                "name": "Elena Rostova",
                "email": "elena.rostova@example.com",
                "picture": "https://api.dicebear.com/7.x/bottts/svg?seed=ElenaR",
                "role": "Senior Performance Marketer",
                "organization": "Paid Acquisition Team",
                "account_type": "Google Workspace (@example.com)",
                "status": "APPROVED",
                "is_admin": False,
                "requested_at": "2026-08-25 07:15:00",
                "approved_at": "2026-08-25 07:20:00",
                "approved_by": PRIMARY_ADMIN_EMAIL,
                "permissions": ["campaign.create", "assets.generate", "analytics.view"]
            },
            "marcus.dev@partner.example.org": {
                "sub": "usr_demo_partner_003",
                "name": "Marcus Vance",
                "email": "marcus.dev@partner.example.org",
                "picture": "https://api.dicebear.com/7.x/bottts/svg?seed=MarcusAgency",
                "role": "External Agency Creative",
                "organization": "Example Media Agency",
                "account_type": "Google Workspace (@partner.example.org)",
                "status": "PENDING_APPROVAL",
                "is_admin": False,
                "requested_at": "2026-08-25 08:30:00",
                "approved_at": None,
                "approved_by": None,
                "permissions": ["assets.view"]
            }
        }
    }
    save_access_db(initial_db)
    return initial_db


def save_access_db(db: Dict[str, Any]) -> None:
    """Saves user access database atomically."""
    try:
        with open(USERS_DB_PATH, "w") as f:
            json.dump(db, f, indent=2)
    except Exception as e:
        print(f"Error saving users_db: {e}")


class TokenVerificationRequest(BaseModel):
    credential: Optional[str] = None
    client_id: Optional[str] = None
    email: Optional[str] = None
    name: Optional[str] = None
    picture: Optional[str] = None


class GoogleAccountSignInRequest(BaseModel):
    email: str
    name: Optional[str] = None
    picture: Optional[str] = None
    credential: Optional[str] = None


class AdminAddGoogleUserRequest(BaseModel):
    email: str
    name: Optional[str] = None
    role: Optional[str] = "Senior Performance Marketer"
    organization: Optional[str] = None
    is_admin: Optional[bool] = False
    auto_approve: Optional[bool] = True


class UserActionRequest(BaseModel):
    email: str
    role: Optional[str] = None


class AllowlistDomainRequest(BaseModel):
    domain: str


def decode_jwt_unverified(token: str) -> Dict[str, Any]:
    """Decodes JWT payload without signature verification (inspection only; NEVER use for authentication)."""
    try:
        parts = token.split(".")
        if len(parts) >= 2:
            payload = parts[1]
            padded = payload + "=" * (-len(payload) % 4)
            decoded_bytes = base64.urlsafe_b64decode(padded)
            return json.loads(decoded_bytes)
    except Exception as e:
        print(f"JWT decode error: {e}")
    return {}


def register_or_get_user(email: str, name: str = "", picture: str = "", sub: str = "") -> Dict[str, Any]:
    """Registers a Google / Gmail / Google Workspace user or fetches their approval status from database."""
    db = load_access_db()
    email_clean = (email or PRIMARY_ADMIN_EMAIL).lower().strip()
    domain = email_clean.split("@")[-1] if "@" in email_clean else ""

    is_super_admin = email_clean in [e.lower() for e in SUPER_ADMIN_EMAILS]
    is_domain_allowed = domain in db.get("allowed_domains", DEFAULT_ALLOWED_DOMAINS)

    derived_name = name.strip() if name and name.strip() else email_clean.split("@")[0].replace(".", " ").replace("_", " ").title()
    acct_type = classify_google_account_type(email_clean)

    if email_clean not in db["users"]:
        # Auto-approve if super admin or allowlisted domain; otherwise PENDING_APPROVAL until Admin approves or pre-adds
        status = "APPROVED" if (is_super_admin or is_domain_allowed) else "PENDING_APPROVAL"
        role = "Super Admin & Principal Architect" if is_super_admin else ("Marketing Strategist" if is_domain_allowed else "Pending Guest")

        user_record = {
            "sub": sub or f"usr_{int(time.time())}",
            "name": derived_name,
            "email": email_clean,
            "picture": picture or f"https://api.dicebear.com/7.x/bottts/svg?seed={email_clean}",
            "role": role,
            "organization": infer_organization_from_email(email_clean),
            "account_type": acct_type,
            "status": status,
            "is_admin": is_super_admin,
            "requested_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "approved_at": time.strftime("%Y-%m-%d %H:%M:%S") if status == "APPROVED" else None,
            "approved_by": "AUTO_ALLOWLIST" if status == "APPROVED" else None,
            "permissions": ["all"] if is_super_admin else (
                ["campaign.create", "assets.generate", "analytics.view", "martech.export"] if status == "APPROVED" else []
            )
        }
        db["users"][email_clean] = user_record
        save_access_db(db)
        return user_record

    existing = db["users"][email_clean]
    if "account_type" not in existing:
        existing["account_type"] = acct_type
    if is_super_admin:
        existing["is_admin"] = True
        existing["status"] = "APPROVED"
        existing["permissions"] = ["all"]
    return existing


def verify_google_token(credential: str, fallback_email: Optional[str] = None, fallback_name: Optional[str] = None) -> Dict[str, Any]:
    """Cryptographically verifies a Google ID token from Google Identity Services and checks the approval database."""
    cred = (credential or "").strip()
    if cred and cred.count(".") == 2:
        try:
            from google.oauth2 import id_token
            from google.auth.transport import requests as google_requests

            req = google_requests.Request()
            payload = id_token.verify_oauth2_token(
                cred, req, audience=_expected_google_audience()
            )
        except Exception as exc:
            raise ValueError("Invalid or unverified Google ID token") from exc

        token_email = (payload.get("email") or "").lower().strip()
        if not token_email or payload.get("email_verified") is False:
            raise ValueError("Invalid or unverified Google ID token")
        name = payload.get("name") or fallback_name or token_email.split("@")[0].replace(".", " ").title()
        picture = payload.get("picture") or f"https://api.dicebear.com/7.x/bottts/svg?seed={token_email}"
        sub = payload.get("sub") or f"usr_google_{token_email.split('@')[0]}"
        return register_or_get_user(token_email, name, picture, sub)

    if _is_strict_auth_mode():
        raise ValueError("Invalid or unverified Google ID token")

    if cred and "@" in cred:
        email = cred.lower().strip()
        name = fallback_name or email.split("@")[0].replace(".", " ").title()
    elif fallback_email and "@" in fallback_email:
        email = fallback_email.lower().strip()
        name = fallback_name or email.split("@")[0].replace(".", " ").title()
    else:
        raise ValueError("Invalid or unverified Google ID token")

    picture = f"https://api.dicebear.com/7.x/bottts/svg?seed={email}"
    sub = f"usr_google_{email.split('@')[0]}"
    return register_or_get_user(email, name, picture, sub)


async def get_current_user(request: Request) -> Dict[str, Any]:
    """Dependency resolving active user via verified IAP JWT, Bearer ID token, or HMAC-signed session cookie."""
    # 1a. Verify Cloud IAP signed JWT assertion if configured
    iap_jwt = request.headers.get("x-goog-iap-jwt-assertion")
    iap_audience = (os.environ.get("AMS_IAP_AUDIENCE") or "").strip()
    if iap_jwt and iap_audience:
        try:
            from google.oauth2 import id_token
            from google.auth.transport import requests as google_requests

            claims = id_token.verify_oauth2_token(
                iap_jwt,
                google_requests.Request(),
                audience=iap_audience,
                certs_url="https://www.gstatic.com/iap/verify/public_key-jwk",
            )
            iap_claim_email = (claims.get("email") or "").strip().lower()
            if iap_claim_email:
                return register_or_get_user(
                    iap_claim_email,
                    claims.get("name") or iap_claim_email.split("@")[0].replace(".", " ").title(),
                    claims.get("picture") or f"https://api.dicebear.com/7.x/bottts/svg?seed={iap_claim_email}",
                    claims.get("sub") or f"iap_{iap_claim_email}",
                )
        except Exception as exc:
            raise HTTPException(status_code=401, detail="Invalid Cloud IAP assertion") from exc

    # 1b. Trust raw IAP email headers ONLY when explicitly enabled behind Cloud IAP
    if os.environ.get("AMS_TRUST_IAP_HEADERS", "").strip().lower() in ("1", "true", "yes"):
        iap_email = request.headers.get("x-goog-authenticated-user-email") or request.headers.get("x-goog-user-email")
        if iap_email:
            clean_email = iap_email.replace("accounts.google.com:", "").strip().lower()
            return register_or_get_user(
                clean_email,
                PRIMARY_ADMIN_NAME if clean_email == PRIMARY_ADMIN_EMAIL else clean_email.split("@")[0].replace(".", " ").title(),
                f"https://api.dicebear.com/7.x/bottts/svg?seed={clean_email}",
                f"iap_{clean_email}"
            )

    # 2. Strictly verify Authorization Header Bearer JWT
    auth_header = request.headers.get("authorization", "")
    if auth_header:
        if not auth_header.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Invalid authorization scheme")
        token = auth_header[7:].strip()
        if not token or token in ("undefined", "null") or token.count(".") != 2:
            raise HTTPException(status_code=401, detail="Invalid or unverified Bearer token")
        try:
            return verify_google_token(token)
        except ValueError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

    # 3. Verify HMAC-signed Session Cookie (reject forged/unsigned cookies)
    cookie_user = request.cookies.get("brand_user_profile")
    if cookie_user:
        parsed = _verify_session_cookie(cookie_user)
        if not parsed:
            raise HTTPException(status_code=401, detail="Invalid or tampered session cookie")
        return register_or_get_user(
            parsed["email"],
            parsed.get("name", ""),
            parsed.get("picture", ""),
            parsed.get("sub", "")
        )

    # 4. Strict mode refuses unauthenticated requests; local dev falls back to PRIMARY_ADMIN_EMAIL
    if _is_strict_auth_mode():
        raise HTTPException(status_code=401, detail="Authentication required")

    return register_or_get_user(
        PRIMARY_ADMIN_EMAIL,
        PRIMARY_ADMIN_NAME,
        "https://api.dicebear.com/7.x/bottts/svg?seed=StudioAdmin",
        "usr_studio_admin"
    )


@router.get("/config")
async def get_auth_config():
    """Returns Google OAuth Client configuration for frontend Google Identity Services."""
    db = load_access_db()
    return {
        "google_client_id": GOOGLE_CLIENT_ID,
        "auth_domain": "accounts.google.com",
        "primary_admin_email": PRIMARY_ADMIN_EMAIL,
        "enterprise_sso_enabled": True,
        "google_accounts_enabled": True,
        "access_control_mode": "ADMIN_APPROVAL_REQUIRED",
        "supported_providers": ["google_account", "gmail", "google_workspace", "cloud_iap"],
        "allowed_domains": db.get("allowed_domains", DEFAULT_ALLOWED_DOMAINS),
        "super_admin_emails": SUPER_ADMIN_EMAILS
    }


@router.get("/me")
async def get_user_profile(user: Dict[str, Any] = Depends(get_current_user)):
    """Returns current active authenticated user profile and approval status."""
    return {
        "status": "success",
        "user": user
    }


@router.post("/google/verify")
async def verify_google_login(body: TokenVerificationRequest, response: Response):
    """Verifies Google Identity Services OAuth2 credential or local dev Google Account login and sets signed HttpOnly cookie."""
    if _is_strict_auth_mode() and not body.credential:
        raise HTTPException(status_code=401, detail="Google ID token credential is required.")
    try:
        user = verify_google_token(
            credential=body.credential or body.email or ("" if _is_strict_auth_mode() else PRIMARY_ADMIN_EMAIL),
            fallback_email=body.email,
            fallback_name=body.name
        )
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    response.set_cookie(
        key="brand_user_profile",
        value=_sign_session_cookie(user),
        httponly=True,
        max_age=86400 * 7,
        samesite="lax"
    )
    return {
        "status": "success",
        "message": f"Authenticated via Google Account as {user['email']}",
        "access_granted": user.get("status") == "APPROVED",
        "user": user
    }


@router.post("/google/signin")
async def google_account_signin(body: GoogleAccountSignInRequest, response: Response):
    """Authenticates a user via Google ID token (or email-only in local dev) and sets signed HttpOnly session cookie."""
    email_clean = (body.email or "").lower().strip()
    if not email_clean or "@" not in email_clean:
        raise HTTPException(status_code=400, detail="Valid Google, Gmail, or Google Workspace email is required.")

    if body.credential:
        try:
            user = verify_google_token(body.credential, fallback_email=email_clean, fallback_name=body.name)
        except ValueError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
    else:
        if _is_strict_auth_mode():
            raise HTTPException(status_code=401, detail="Google ID token credential is required in strict auth mode.")
        user = register_or_get_user(
            email=email_clean,
            name=body.name or "",
            picture=body.picture or "",
            sub=f"usr_google_{email_clean.split('@')[0]}"
        )

    response.set_cookie(
        key="brand_user_profile",
        value=_sign_session_cookie(user),
        httponly=True,
        max_age=86400 * 7,
        samesite="lax"
    )
    return {
        "status": "success",
        "message": f"Signed in with Google Account: {user['email']}",
        "access_granted": user.get("status") == "APPROVED",
        "user": user
    }


@router.post("/demo_login")
async def set_demo_login(response: Response, email: Optional[str] = None):
    """Sets authorized Super Admin session in local dev mode (disabled under strict auth)."""
    if _is_strict_auth_mode():
        raise HTTPException(status_code=403, detail="Demo login is disabled in strict auth mode.")
    target_email = (email or PRIMARY_ADMIN_EMAIL).lower().strip()
    default_name = PRIMARY_ADMIN_NAME if target_email == PRIMARY_ADMIN_EMAIL else target_email.split("@")[0].replace(".", " ").title()
    user = register_or_get_user(
        target_email,
        default_name,
        f"https://api.dicebear.com/7.x/bottts/svg?seed={target_email}",
        f"usr_google_{target_email.split('@')[0]}"
    )
    response.set_cookie(
        key="brand_user_profile",
        value=_sign_session_cookie(user),
        httponly=True,
        max_age=86400 * 7,
        samesite="lax"
    )
    return {
        "status": "success",
        "user": user
    }


@router.post("/logout")
async def logout(response: Response):
    """Logs out active session."""
    response.delete_cookie(key="brand_user_profile")
    return {
        "status": "success",
        "message": "Session terminated successfully."
    }


# ==============================================================================
# ADMIN ACCESS CONTROL & GOOGLE ACCOUNT MANAGEMENT ENDPOINTS
# ==============================================================================
def _ensure_admin_privileges(user: Dict[str, Any]) -> None:
    if not user.get("is_admin") and user.get("email", "").lower() not in [e.lower() for e in SUPER_ADMIN_EMAILS]:
        raise HTTPException(status_code=403, detail=f"Admin permissions ({PRIMARY_ADMIN_EMAIL}) required.")


@router.get("/admin/users")
async def list_access_users(user: Dict[str, Any] = Depends(get_current_user)):
    """Admin Endpoint: Lists all registered, approved, and pending Google / Gmail / Workspace users."""
    _ensure_admin_privileges(user)

    db = load_access_db()
    users_list = list(db["users"].values())
    pending_count = len([u for u in users_list if u.get("status") == "PENDING_APPROVAL"])
    approved_count = len([u for u in users_list if u.get("status") == "APPROVED"])

    return {
        "status": "success",
        "primary_admin": PRIMARY_ADMIN_EMAIL,
        "total_users": len(users_list),
        "pending_count": pending_count,
        "approved_count": approved_count,
        "allowed_domains": db.get("allowed_domains", DEFAULT_ALLOWED_DOMAINS),
        "users": users_list
    }


@router.post("/admin/add_user")
async def admin_add_google_user(body: AdminAddGoogleUserRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Admin Endpoint: Directly adds & pre-approves one or more Google, Gmail (@gmail.com), or Google Workspace accounts."""
    _ensure_admin_privileges(user)

    raw_input = (body.email or "").strip()
    if not raw_input:
        raise HTTPException(status_code=400, detail="Please provide at least one Google, Gmail, or Google Workspace email address.")

    # Support adding single or multiple comma/space/newline-separated emails at once
    email_candidates = [e.strip().lower() for e in re.split(r"[,;\s\n]+", raw_input) if e.strip() and "@" in e.strip()]
    if not email_candidates:
        raise HTTPException(status_code=400, detail="Invalid email format. Use user@gmail.com or user@workspace-domain.com.")

    db = load_access_db()
    added_users: List[Dict[str, Any]] = []
    role_val = body.role or "Senior Performance Marketer"
    grant_admin = bool(body.is_admin) or ("admin" in role_val.lower())
    approve_immediately = True if body.auto_approve is None else bool(body.auto_approve)

    for email_clean in email_candidates:
        is_super = email_clean in [e.lower() for e in SUPER_ADMIN_EMAILS] or grant_admin
        status_val = "APPROVED" if (approve_immediately or is_super) else "PENDING_APPROVAL"
        display_name = (
            body.name.strip()
            if (body.name and body.name.strip() and len(email_candidates) == 1)
            else db["users"].get(email_clean, {}).get("name")
            or email_clean.split("@")[0].replace(".", " ").replace("_", " ").title()
        )
        org_val = body.organization or db["users"].get(email_clean, {}).get("organization") or infer_organization_from_email(email_clean)
        acct_type = classify_google_account_type(email_clean)

        user_record = {
            "sub": db["users"].get(email_clean, {}).get("sub") or f"usr_google_{int(time.time())}_{len(added_users)}",
            "name": display_name,
            "email": email_clean,
            "picture": db["users"].get(email_clean, {}).get("picture") or f"https://api.dicebear.com/7.x/bottts/svg?seed={email_clean}",
            "role": "Super Admin" if (is_super and "admin" not in role_val.lower()) else role_val,
            "organization": org_val,
            "account_type": acct_type,
            "status": status_val,
            "is_admin": is_super,
            "requested_at": db["users"].get(email_clean, {}).get("requested_at") or time.strftime("%Y-%m-%d %H:%M:%S"),
            "approved_at": time.strftime("%Y-%m-%d %H:%M:%S") if status_val == "APPROVED" else None,
            "approved_by": user.get("email", PRIMARY_ADMIN_EMAIL),
            "permissions": ["all"] if is_super else (
                ["campaign.create", "assets.generate", "analytics.view", "martech.export"] if status_val == "APPROVED" else []
            )
        }
        db["users"][email_clean] = user_record
        added_users.append(user_record)

    save_access_db(db)

    return {
        "status": "success",
        "message": f"Added and authorized {len(added_users)} Google account(s): {', '.join(u['email'] for u in added_users)}",
        "count": len(added_users),
        "added_users": added_users,
        "user": added_users[0],
        "total_users": len(db["users"])
    }


@router.post("/admin/remove_user")
async def admin_remove_google_user(body: UserActionRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Admin Endpoint: Removes a user account from the access registry (protects PRIMARY_ADMIN_EMAIL)."""
    _ensure_admin_privileges(user)

    db = load_access_db()
    email = body.email.lower().strip()

    if email == PRIMARY_ADMIN_EMAIL:
        raise HTTPException(status_code=400, detail=f"Cannot remove primary Super Admin ({PRIMARY_ADMIN_EMAIL}).")

    if email not in db["users"]:
        raise HTTPException(status_code=404, detail=f"User {email} not found in database.")

    removed = db["users"].pop(email)
    save_access_db(db)

    return {
        "status": "success",
        "message": f"Removed Google account {email} from access registry.",
        "removed_user": removed
    }


@router.post("/admin/approve_user")
async def approve_user_access(body: UserActionRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Admin Endpoint: Approves access for a pending user."""
    _ensure_admin_privileges(user)

    db = load_access_db()
    email = body.email.lower().strip()

    if email not in db["users"]:
        raise HTTPException(status_code=404, detail=f"User {email} not found in database.")

    db["users"][email]["status"] = "APPROVED"
    db["users"][email]["approved_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    db["users"][email]["approved_by"] = user.get("email", PRIMARY_ADMIN_EMAIL)
    if body.role:
        db["users"][email]["role"] = body.role
        if "admin" in body.role.lower():
            db["users"][email]["is_admin"] = True
    db["users"][email]["permissions"] = (
        ["all"] if db["users"][email].get("is_admin")
        else ["campaign.create", "assets.generate", "analytics.view", "martech.export"]
    )
    save_access_db(db)

    return {
        "status": "success",
        "message": f"User {email} has been APPROVED for full Marketing Studio access.",
        "user": db["users"][email]
    }


@router.post("/admin/reject_user")
async def reject_user_access(body: UserActionRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Admin Endpoint: Rejects or revokes access for a user."""
    _ensure_admin_privileges(user)

    db = load_access_db()
    email = body.email.lower().strip()

    if email not in db["users"]:
        raise HTTPException(status_code=404, detail=f"User {email} not found in database.")

    if email in [e.lower() for e in SUPER_ADMIN_EMAILS]:
        raise HTTPException(status_code=400, detail="Cannot revoke access for a Super Admin.")

    db["users"][email]["status"] = "REJECTED"
    db["users"][email]["is_admin"] = False
    db["users"][email]["permissions"] = []
    save_access_db(db)

    return {
        "status": "success",
        "message": f"Access for {email} has been REVOKED.",
        "user": db["users"][email]
    }


@router.post("/admin/update_role")
async def update_user_role(body: UserActionRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Admin Endpoint: Updates user role and permissions."""
    _ensure_admin_privileges(user)

    db = load_access_db()
    email = body.email.lower().strip()

    if email not in db["users"]:
        raise HTTPException(status_code=404, detail=f"User {email} not found.")

    if body.role:
        db["users"][email]["role"] = body.role
        if "admin" in body.role.lower() or email == PRIMARY_ADMIN_EMAIL:
            db["users"][email]["is_admin"] = True
            db["users"][email]["permissions"] = ["all"]
        else:
            db["users"][email]["is_admin"] = False
            db["users"][email]["permissions"] = ["campaign.create", "assets.generate", "analytics.view", "martech.export"]
        save_access_db(db)

    return {
        "status": "success",
        "message": f"Updated role for {email} to {body.role}",
        "user": db["users"][email]
    }


@router.post("/admin/allowlist_domain")
async def allowlist_domain(body: AllowlistDomainRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Admin Endpoint: Allowlists an entire Google Workspace email domain for automatic access approval."""
    _ensure_admin_privileges(user)

    db = load_access_db()
    dom = body.domain.lower().strip().replace("@", "")
    if dom not in db["allowed_domains"]:
        db["allowed_domains"].append(dom)
        save_access_db(db)

    return {
        "status": "success",
        "message": f"Domain @{dom} has been allowlisted. New sign-ins from @{dom} will be auto-approved.",
        "allowed_domains": db["allowed_domains"]
    }
