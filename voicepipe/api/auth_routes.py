"""Self-serve auth routes — signup, login, plan management, API key generation.

Industry-standard onboarding flow:
  1. User signs up with email/password
  2. Gets a session token (JWT-like)
  3. Chooses a plan (free tier auto-assigned)
  4. Generates API keys from the console
  5. Uses API keys for pipeline calls
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import time
import uuid
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr

from voicepipe.db.engine import get_db
from voicepipe.db import repository as repo
from voicepipe.db.models import Tenant, APIKey

log = logging.getLogger("voicepipe.auth")
router = APIRouter(prefix="/v1/auth", tags=["auth"])

# Session tokens — in production use JWT with proper signing
_sessions: dict[str, dict] = {}  # token -> {tenant_id, email, created_at}

SESSION_TTL = 86400 * 7  # 7 days


# ── Request/Response models ─────────────────────────────────────────────────

class SignupRequest(BaseModel):
    name: str
    email: str
    password: str

class LoginRequest(BaseModel):
    email: str
    password: str

class AuthResponse(BaseModel):
    token: str
    tenant_id: str
    name: str
    email: str
    plan: str

class GenerateKeyRequest(BaseModel):
    label: str = "default"

class GenerateKeyResponse(BaseModel):
    api_key: str
    label: str
    created_at: str
    message: str = "Store this API key securely. It will only be shown once."

class APIKeyItem(BaseModel):
    id: str
    label: str
    key_prefix: str
    active: bool
    last_used_at: str | None
    created_at: str

class PlanInfo(BaseModel):
    plan: str
    max_concurrent_sessions: int
    max_minutes_per_month: int
    price_usd: float

class ChangePlanRequest(BaseModel):
    plan: str

class OnboardingStatus(BaseModel):
    has_api_key: bool
    has_made_request: bool
    plan: str
    steps_completed: int
    total_steps: int


# ── Helpers ─────────────────────────────────────────────────────────────────

def _hash_password(password: str, salt: str = "") -> str:
    if not salt:
        salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100000)
    return f"{salt}${h.hex()}"

def _verify_password(password: str, stored: str) -> bool:
    salt, _ = stored.split("$", 1)
    return hmac.compare_digest(_hash_password(password, salt), stored)

def _create_session(tenant_id: str, email: str) -> str:
    token = f"vps_{secrets.token_urlsafe(32)}"
    _sessions[token] = {
        "tenant_id": tenant_id,
        "email": email,
        "created_at": time.time(),
    }
    return token

def _clean_expired():
    now = time.time()
    expired = [t for t, s in _sessions.items() if now - s["created_at"] > SESSION_TTL]
    for t in expired:
        del _sessions[t]


async def get_current_tenant(authorization: str = Header(default="")) -> Tenant:
    """Extract tenant from session token (Bearer vps_xxx)."""
    token = authorization.replace("Bearer ", "").strip()
    if not token:
        raise HTTPException(401, "missing authorization header")

    _clean_expired()
    session = _sessions.get(token)
    if not session:
        raise HTTPException(401, "invalid or expired session")

    async with get_db() as db:
        tenant = await repo.get_tenant(db, uuid.UUID(session["tenant_id"]))
    if not tenant:
        raise HTTPException(401, "tenant not found")
    return tenant


# ── Plans ───────────────────────────────────────────────────────────────────

PLANS = {
    "free": PlanInfo(plan="free", max_concurrent_sessions=2, max_minutes_per_month=100, price_usd=0),
    "starter": PlanInfo(plan="starter", max_concurrent_sessions=5, max_minutes_per_month=1000, price_usd=49),
    "pro": PlanInfo(plan="pro", max_concurrent_sessions=10, max_minutes_per_month=5000, price_usd=199),
    "enterprise": PlanInfo(plan="enterprise", max_concurrent_sessions=100, max_minutes_per_month=999999, price_usd=0),
}


# ── Auth endpoints ──────────────────────────────────────────────────────────

@router.post("/signup", response_model=AuthResponse)
async def signup(req: SignupRequest):
    if len(req.password) < 8:
        raise HTTPException(400, "password must be at least 8 characters")
    if not req.name.strip():
        raise HTTPException(400, "name is required")

    password_hash = _hash_password(req.password)

    async with get_db() as db:
        # Check if email already exists
        from sqlalchemy import select
        result = await db.execute(select(Tenant).where(Tenant.email == req.email))
        if result.scalar_one_or_none():
            raise HTTPException(409, "email already registered")

        tenant, api_key = await repo.create_tenant(db, req.name.strip(), req.email, "free")
        # Store password hash in provider_keys field (repurposed for auth)
        tenant.provider_keys = {"password_hash": password_hash, "initial_api_key": api_key}
        await db.flush()

    token = _create_session(str(tenant.id), req.email)
    return AuthResponse(
        token=token,
        tenant_id=str(tenant.id),
        name=tenant.name,
        email=req.email,
        plan="free",
    )


@router.post("/login", response_model=AuthResponse)
async def login(req: LoginRequest):
    async with get_db() as db:
        from sqlalchemy import select
        result = await db.execute(select(Tenant).where(Tenant.email == req.email))
        tenant = result.scalar_one_or_none()

    if not tenant:
        raise HTTPException(401, "invalid email or password")

    stored = (tenant.provider_keys or {}).get("password_hash", "")
    if not stored or not _verify_password(req.password, stored):
        raise HTTPException(401, "invalid email or password")

    if not tenant.active:
        raise HTTPException(403, "account is deactivated")

    token = _create_session(str(tenant.id), req.email)
    return AuthResponse(
        token=token,
        tenant_id=str(tenant.id),
        name=tenant.name,
        email=tenant.email,
        plan=tenant.plan,
    )


@router.post("/logout")
async def logout(authorization: str = Header(default="")):
    token = authorization.replace("Bearer ", "").strip()
    _sessions.pop(token, None)
    return {"status": "logged out"}


@router.get("/me", response_model=AuthResponse)
async def get_me(authorization: str = Header(default=""), tenant: Tenant = Depends(get_current_tenant)):
    token = authorization.replace("Bearer ", "").strip()
    return AuthResponse(
        token=token,
        tenant_id=str(tenant.id),
        name=tenant.name,
        email=tenant.email,
        plan=tenant.plan,
    )


# ── API key management ──────────────────────────────────────────────────────

@router.post("/keys", response_model=GenerateKeyResponse)
async def generate_api_key(req: GenerateKeyRequest, tenant: Tenant = Depends(get_current_tenant)):
    async with get_db() as db:
        # Count existing active keys
        from sqlalchemy import select, func
        result = await db.execute(
            select(func.count(APIKey.id)).where(APIKey.tenant_id == tenant.id, APIKey.active == True)
        )
        count = result.scalar() or 0
        if count >= 5:
            raise HTTPException(400, "maximum 5 API keys per account")

        raw_key = await repo.rotate_api_key(db, tenant.id, req.label)

    return GenerateKeyResponse(
        api_key=raw_key,
        label=req.label,
        created_at=datetime.now(timezone.utc).isoformat(),
    )


@router.get("/keys", response_model=list[APIKeyItem])
async def list_api_keys(tenant: Tenant = Depends(get_current_tenant)):
    async with get_db() as db:
        from sqlalchemy import select
        result = await db.execute(
            select(APIKey).where(APIKey.tenant_id == tenant.id).order_by(APIKey.created_at.desc())
        )
        keys = result.scalars().all()

    return [
        APIKeyItem(
            id=str(k.id),
            label=k.label,
            key_prefix=k.key_hash[:8] + "...",
            active=k.active,
            last_used_at=k.last_used_at.isoformat() if k.last_used_at else None,
            created_at=k.created_at.isoformat(),
        )
        for k in keys
    ]


@router.delete("/keys/{key_id}")
async def revoke_api_key(key_id: str, tenant: Tenant = Depends(get_current_tenant)):
    async with get_db() as db:
        from sqlalchemy import select, update
        result = await db.execute(
            select(APIKey).where(APIKey.id == uuid.UUID(key_id), APIKey.tenant_id == tenant.id)
        )
        key = result.scalar_one_or_none()
        if not key:
            raise HTTPException(404, "key not found")
        key.active = False
        await db.flush()
    return {"status": "revoked"}


# ── Plan management ─────────────────────────────────────────────────────────

@router.get("/plans", response_model=list[PlanInfo])
async def list_plans():
    return list(PLANS.values())


@router.post("/plan")
async def change_plan(req: ChangePlanRequest, tenant: Tenant = Depends(get_current_tenant)):
    if req.plan not in PLANS:
        raise HTTPException(400, f"invalid plan: {req.plan}")
    if req.plan == "enterprise":
        raise HTTPException(400, "contact sales for enterprise plan")

    plan = PLANS[req.plan]
    async with get_db() as db:
        t = await repo.get_tenant(db, tenant.id)
        t.plan = req.plan
        t.max_concurrent_sessions = plan.max_concurrent_sessions
        t.max_minutes_per_month = plan.max_minutes_per_month
        await db.flush()

    return {"status": "plan updated", "plan": req.plan}


# ── Onboarding ──────────────────────────────────────────────────────────────

@router.get("/onboarding", response_model=OnboardingStatus)
async def get_onboarding(tenant: Tenant = Depends(get_current_tenant)):
    async with get_db() as db:
        from sqlalchemy import select, func
        key_count = (await db.execute(
            select(func.count(APIKey.id)).where(APIKey.tenant_id == tenant.id, APIKey.active == True)
        )).scalar() or 0

        usage = await repo.get_usage(db, tenant.id)
        has_usage = usage is not None and usage.turn_count > 0

    steps = 0
    if True: steps += 1          # signed up
    if key_count > 0: steps += 1 # generated API key
    if has_usage: steps += 1     # made first request

    return OnboardingStatus(
        has_api_key=key_count > 0,
        has_made_request=has_usage,
        plan=tenant.plan,
        steps_completed=steps,
        total_steps=3,
    )


# ── Google OAuth ────────────────────────────────────────────────────────────

GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI = os.environ.get("GOOGLE_REDIRECT_URI", "http://localhost:8080/v1/auth/google/callback")
DASHBOARD_URL = os.environ.get("DASHBOARD_URL", "http://localhost:3001")

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"

# State tokens for CSRF protection
_oauth_states: dict[str, float] = {}  # state -> created_at


class GoogleAuthRequest(BaseModel):
    """For the frontend-initiated flow (exchange code for token)."""
    code: str
    redirect_uri: str = ""


@router.get("/google")
async def google_auth_redirect():
    """Redirect to Google OAuth consent screen."""
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(500, "Google OAuth not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET.")

    state = secrets.token_urlsafe(24)
    _oauth_states[state] = time.time()

    # Clean old states
    now = time.time()
    for k in [s for s, t in _oauth_states.items() if now - t > 600]:
        del _oauth_states[k]

    params = {
        "client_id": GOOGLE_CLIENT_ID,
        "redirect_uri": GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "offline",
        "prompt": "select_account",
    }
    from urllib.parse import urlencode
    return RedirectResponse(f"{GOOGLE_AUTH_URL}?{urlencode(params)}")


@router.get("/google/callback")
async def google_callback(code: str = Query(...), state: str = Query("")):
    """Handle Google OAuth callback — exchange code for user info, create/login tenant."""
    _oauth_states.pop(state, None)

    try:
        if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET:
            raise ValueError("Google OAuth not configured")

        async with httpx.AsyncClient(timeout=15) as http:
            token_resp = await http.post(GOOGLE_TOKEN_URL, data={
                "client_id": GOOGLE_CLIENT_ID,
                "client_secret": GOOGLE_CLIENT_SECRET,
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": GOOGLE_REDIRECT_URI,
            })
            if token_resp.status_code != 200:
                raise ValueError(f"Token exchange failed (code may be expired). Try signing in again.")

            access_token = token_resp.json().get("access_token")
            if not access_token:
                raise ValueError("No access token from Google")

            user_resp = await http.get(GOOGLE_USERINFO_URL, headers={
                "Authorization": f"Bearer {access_token}",
            })
            if user_resp.status_code != 200:
                raise ValueError("Failed to get Google user info")

            user_info = user_resp.json()

        google_email = user_info.get("email", "")
        google_name = user_info.get("name", google_email.split("@")[0])
        google_id = user_info.get("id", "")

        if not google_email:
            raise ValueError("No email from Google")

        async with get_db() as db:
            from sqlalchemy import select
            result = await db.execute(select(Tenant).where(Tenant.email == google_email))
            tenant = result.scalar_one_or_none()

            if tenant:
                if not (tenant.provider_keys or {}).get("google_id"):
                    tenant.provider_keys = {**(tenant.provider_keys or {}), "google_id": google_id}
                    await db.flush()
            else:
                tenant, api_key = await repo.create_tenant(db, google_name, google_email, "free")
                tenant.provider_keys = {
                    "google_id": google_id,
                    "auth_method": "google",
                    "initial_api_key": api_key,
                }
                await db.flush()

        session_token = _create_session(str(tenant.id), google_email)

        from urllib.parse import quote
        return RedirectResponse(
            f"{DASHBOARD_URL}/auth/callback?token={session_token}&name={quote(google_name)}&plan={tenant.plan}"
        )

    except Exception as e:
        from urllib.parse import quote
        log.exception("Google OAuth failed")
        return RedirectResponse(f"{DASHBOARD_URL}/login?error={quote(str(e))}")


@router.post("/google/token", response_model=AuthResponse)
async def google_exchange_token(req: GoogleAuthRequest):
    """Frontend-initiated flow: exchange Google auth code for VoicePipe session token.

    Use this when the frontend handles the Google OAuth popup/redirect itself
    and sends the authorization code to the backend.
    """
    if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET:
        raise HTTPException(500, "Google OAuth not configured")

    redirect_uri = req.redirect_uri or GOOGLE_REDIRECT_URI

    async with httpx.AsyncClient() as http:
        token_resp = await http.post(GOOGLE_TOKEN_URL, data={
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "code": req.code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
        })
        if token_resp.status_code != 200:
            raise HTTPException(400, f"Google token exchange failed: {token_resp.text[:200]}")

        access_token = token_resp.json().get("access_token")
        if not access_token:
            raise HTTPException(400, "no access token from Google")

        user_resp = await http.get(GOOGLE_USERINFO_URL, headers={
            "Authorization": f"Bearer {access_token}",
        })
        if user_resp.status_code != 200:
            raise HTTPException(400, "failed to get Google user info")

        user_info = user_resp.json()

    google_email = user_info.get("email", "")
    google_name = user_info.get("name", google_email.split("@")[0])
    google_id = user_info.get("id", "")

    if not google_email:
        raise HTTPException(400, "no email from Google")

    async with get_db() as db:
        from sqlalchemy import select
        result = await db.execute(select(Tenant).where(Tenant.email == google_email))
        tenant = result.scalar_one_or_none()

        if tenant:
            if not (tenant.provider_keys or {}).get("google_id"):
                tenant.provider_keys = {**(tenant.provider_keys or {}), "google_id": google_id}
                await db.flush()
        else:
            tenant, api_key = await repo.create_tenant(db, google_name, google_email, "free")
            tenant.provider_keys = {"google_id": google_id, "auth_method": "google", "initial_api_key": api_key}
            await db.flush()

    session_token = _create_session(str(tenant.id), google_email)
    return AuthResponse(
        token=session_token,
        tenant_id=str(tenant.id),
        name=tenant.name,
        email=google_email,
        plan=tenant.plan,
    )


@router.get("/google/config")
async def google_config():
    """Return Google OAuth client ID for the frontend (public info)."""
    return {
        "client_id": GOOGLE_CLIENT_ID,
        "configured": bool(GOOGLE_CLIENT_ID),
    }
