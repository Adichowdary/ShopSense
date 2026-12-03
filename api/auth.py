"""
Authentication and Role-Based Access Control (RBAC) dependencies for ShopSense FastAPI.
Integrates with Django Sessions, HMAC-SHA256 signed Bearer tokens, and dedicated API keys.
"""

import base64
import hashlib
import hmac
import json
import time
from typing import Any, Dict, Optional

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.backends.db import SessionStore
from fastapi import Cookie, Depends, Header, HTTPException, Request, status

User = get_user_model()

TOKEN_ISSUER = "shopsense"
TOKEN_AUDIENCE = "shopsense-api"


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + padding).encode("ascii"))


def _get_signing_key() -> bytes:
    secret = getattr(settings, "SECRET_KEY", "") or ""
    if not secret:
        raise RuntimeError("SECRET_KEY must be configured for token signing.")
    return secret.encode("utf-8")


def create_api_token(user: User, expires_in: Optional[int] = None) -> str:
    """Create a signed, expiring HMAC-SHA256 Bearer token for an active user."""
    ttl = expires_in if expires_in is not None else int(getattr(settings, "API_TOKEN_TTL_SECONDS", 3600))
    now = int(time.time())
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    payload_dict: Dict[str, Any] = {
        "sub": user.pk,
        "email": user.email,
        "role": user.role,
        "iss": TOKEN_ISSUER,
        "aud": TOKEN_AUDIENCE,
        "iat": now,
        "exp": now + int(ttl),
    }
    payload = _b64url_encode(json.dumps(payload_dict, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(_get_signing_key(), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def verify_api_token(token: str) -> Dict[str, Any]:
    """Verify signature, issuer, audience, and expiration of a signed Bearer token."""
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Invalid token format")

    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(_get_signing_key(), signing_input, hashlib.sha256).digest()
    try:
        provided_sig = _b64url_decode(sig_b64)
    except Exception as exc:
        raise ValueError("Invalid token signature encoding") from exc

    if not hmac.compare_digest(expected_sig, provided_sig):
        raise ValueError("Invalid token signature")

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise ValueError("Invalid token payload") from exc

    if payload.get("iss") != TOKEN_ISSUER or payload.get("aud") != TOKEN_AUDIENCE:
        raise ValueError("Invalid token issuer or audience")

    exp = payload.get("exp")
    if not isinstance(exp, (int, float)) or int(time.time()) >= int(exp):
        raise ValueError("Token has expired")

    if not payload.get("sub"):
        raise ValueError("Token missing subject")

    return payload


def get_current_user(
    request: Request,
    authorization: Optional[str] = Header(None),
    x_user_email: Optional[str] = Header(None),
    x_api_key: Optional[str] = Header(None),
    sessionid: Optional[str] = Cookie(None),
) -> User:
    """
    Authenticate the request against Django's authentication system.
    Supports Django session cookies, signed Bearer tokens, and dedicated FASTAPI_API_KEY.
    X-User-Email is strictly restricted to explicit development/test mode.
    """
    # 1. Check Session Cookie (Browser requests)
    if sessionid:
        try:
            session = SessionStore(session_key=sessionid)
            user_id = session.get("_auth_user_id")
            if user_id:
                user = User.objects.filter(pk=user_id, is_active=True).first()
                if user:
                    return user
        except Exception:
            pass

    # 2. Check Authorization Signed Bearer Token
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1].strip()
        try:
            payload = verify_api_token(token)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid or expired authentication token: {exc}",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

        user = User.objects.filter(pk=payload["sub"], is_active=True).first()
        if user:
            return user
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or no longer exists.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 3. Check dedicated API Key header (never SECRET_KEY, no insecure default)
    configured_api_key = getattr(settings, "FASTAPI_API_KEY", "") or ""
    if x_api_key:
        if configured_api_key and hmac.compare_digest(x_api_key, configured_api_key):
            admin_user = User.objects.filter(role=User.Role.ADMIN, is_active=True, is_staff=True).first()
            if admin_user:
                return admin_user
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 4. Development/test-only email header (disabled by default in production)
    if x_user_email and getattr(settings, "ALLOW_DEV_USER_EMAIL_AUTH", False) is True:
        user = User.objects.filter(email__iexact=x_user_email.strip(), is_active=True).first()
        if user:
            return user

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required. Please provide a valid session or signed Bearer token.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_admin(user: User = Depends(get_current_user)) -> User:
    """Enforce Administrator privileges."""
    if not (user.is_authenticated and hasattr(user, "can_access_admin_dashboard") and user.can_access_admin_dashboard()):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Administrative privileges required to access this analytics resource.",
        )
    return user


def require_vendor(user: User = Depends(get_current_user)) -> User:
    """Enforce Active Vendor role and valid profile."""
    if not (user.is_authenticated and hasattr(user, "can_access_vendor_dashboard") and user.can_access_vendor_dashboard()):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Active vendor account required.",
        )
    if not (hasattr(user, "vendor_profile") and user.vendor_profile and user.vendor_profile.is_active):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Verified vendor profile is required.",
        )
    return user


def require_admin_or_vendor(user: User = Depends(get_current_user)) -> User:
    """Allow access to either Admins or Vendors."""
    is_admin = hasattr(user, "can_access_admin_dashboard") and user.can_access_admin_dashboard()
    is_vendor = (
        hasattr(user, "can_access_vendor_dashboard")
        and user.can_access_vendor_dashboard()
        and hasattr(user, "vendor_profile")
        and user.vendor_profile
        and user.vendor_profile.is_active
    )
    if not (is_admin or is_vendor):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Elevated privileges required.",
        )
    return user
