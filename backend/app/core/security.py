"""
Security Utilities — UPDATED with ES256 Support

Changes:
- Added ES256 (Elliptic Curve) support for newer Supabase Auth  
- Fetches JWKS for public key verification
- Backwards compatible with HS256
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import secrets
import time
import uuid
from typing import Any

import httpx

from cryptography.fernet import Fernet, InvalidToken
from jose import JWTError, jwt as jose_jwt  # Rename for HS256 backward compatibility
import jwt  # PyJWT for ES256
from jwt import PyJWK
from passlib.context import CryptContext

from app.core.config import settings
from app.core.constants import HMAC_SIGNATURE_MAX_AGE_SECONDS
from app.core.exceptions import (
    EncryptionError,
    InvalidTokenError,
    TokenExpiredError, 
)

# ======================================================================
# Password Hashing (bcrypt)
# ======================================================================

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(plain_password: str) -> str:
    """Hash a plain-text password with bcrypt."""
    return _pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain-text password against a bcrypt hash."""
    return _pwd_context.verify(plain_password, hashed_password)


# ======================================================================
# JWT Verification (Supabase Auth) - UPDATED FOR ES256
# ======================================================================

# ---------------------------------------------------------------------------
# Async JWKS cache — avoids blocking the event loop on every request
# ---------------------------------------------------------------------------
_JWKS_CACHE: dict[str, Any] = {}          # keys: "data" | "fetched_at"
_JWKS_TTL_SECONDS: int = 300              # refresh every 5 minutes
_JWKS_LOCK: asyncio.Lock | None = None    # created lazily (event-loop bound)


def _get_jwks_lock() -> asyncio.Lock:
    """Return the module-level Lock, creating it on first call inside a loop."""
    global _JWKS_LOCK
    if _JWKS_LOCK is None:
        _JWKS_LOCK = asyncio.Lock()
    return _JWKS_LOCK


async def fetch_jwks() -> dict[str, Any] | None:
    """
    Fetch Supabase JWKS asynchronously via httpx.

    Results are cached in-process for ``_JWKS_TTL_SECONDS`` (default 5 min)
    so the upstream endpoint is not hammered on every token verification.
    The cache is protected by an ``asyncio.Lock`` to prevent thundering-herd
    on the first request or after TTL expiry.
    """
    lock = _get_jwks_lock()
    async with lock:
        now = time.monotonic()
        cached_at = _JWKS_CACHE.get("fetched_at", 0.0)
        if _JWKS_CACHE.get("data") is not None and (now - cached_at) < _JWKS_TTL_SECONDS:
            return _JWKS_CACHE["data"]

        jwks_url = f"{settings.SUPABASE_URL}/auth/v1/.well-known/jwks.json"
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(jwks_url)
                response.raise_for_status()
                data = response.json()
            _JWKS_CACHE["data"] = data
            _JWKS_CACHE["fetched_at"] = now
            return data
        except Exception:
            # Return stale data if available, otherwise None
            return _JWKS_CACHE.get("data")


async def verify_supabase_jwt(token: str) -> dict[str, Any]:
    """
    Decode and verify a JWT issued by Supabase Auth.
    Supports ES256 (using PyJWT + cached JWKS) and HS256 (legacy).

    This coroutine never blocks the event loop: ES256 key material is
    retrieved via ``fetch_jwks()`` (async httpx, TTL-cached) and HS256
    uses only CPU-bound crypto which is fast enough to run inline.
    """
    try:
        header = jwt.get_unverified_header(token)
        alg = header.get("alg", "HS256")

        if alg == "ES256":
            jwks_data = await fetch_jwks()
            if jwks_data is None:
                raise InvalidTokenError(details={"reason": "JWKS unavailable"})

            token_kid = header.get("kid")
            if token_kid is None:
                raise InvalidTokenError(details={"reason": "ES256 token missing kid header"})

            key_data = next(
                (k for k in jwks_data.get("keys", []) if k.get("kid") == token_kid),
                None,
            )

            if key_data is None:
                raise InvalidTokenError(details={"reason": "No matching JWK found for kid"})

            signing_key = PyJWK(key_data).key
            payload = jwt.decode(
                token,
                signing_key,
                algorithms=["ES256"],
                options={"verify_aud": False},
            )

            expected_iss = settings.SUPABASE_URL.rstrip("/")
            token_iss = payload.get("iss", "").rstrip("/")
            if token_iss != expected_iss:
                raise InvalidTokenError(details={"reason": f"Invalid issuer: {token_iss!r}"})

        elif alg == "HS256":
            try:
                decoded_secret = base64.b64decode(settings.SUPABASE_JWT_SECRET)
            except Exception:
                decoded_secret = settings.SUPABASE_JWT_SECRET

            payload = jose_jwt.decode(
                token,
                decoded_secret,
                algorithms=["HS256"],
                options={"verify_aud": False},
            )

        else:
            raise InvalidTokenError(details={"reason": f"Unsupported algorithm: {alg}"})

        return payload

    except jwt.ExpiredSignatureError as exc:
        raise TokenExpiredError(details={"reason": "Token has expired"}) from exc
    except (InvalidTokenError, TokenExpiredError):
        raise
    except (jwt.PyJWTError, JWTError, Exception) as exc:
        error_msg = str(exc).lower()
        if "expired" in error_msg:
            raise TokenExpiredError(details={"reason": "Token has expired"}) from exc
        raise InvalidTokenError(details={"reason": str(exc)}) from exc

def decode_jwt_unverified(token: str) -> dict[str, Any]:
    """Decode JWT payload without signature verification."""
    try:
        return jwt.decode(
            token,
            options={"verify_signature": False},
            algorithms=["HS256", "ES256"],
        )
    except jwt.PyJWTError:
        return {}


def extract_user_claims(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Normalise Supabase JWT claims into flat user dict.
    """
    app_metadata = payload.get("app_metadata", {})
    user_metadata = payload.get("user_metadata", {})

    # The custom_access_token_hook writes the role as "app_role" in
    # app_metadata to avoid clashing with Supabase's built-in "role"
    # claim.  We check "app_role" first, then fall back to "role" in
    # app_metadata, then the Supabase default.
    role = app_metadata.get("app_role") or app_metadata.get("role") or payload.get("role")
    if not role:
        raise InvalidTokenError(details={"reason": "JWT missing required claim: role"})

    school_id = app_metadata.get("school_id")
    if school_id is None:
        raise InvalidTokenError(details={"reason": "JWT missing required claim: app_metadata.school_id"})

    return {
        "user_id": payload.get("sub", ""),
        "email": payload.get("email", ""),
        "school_id": school_id,
        "role": role,
        "is_active": app_metadata.get("is_active", True),
        "exp": payload.get("exp"),
    }


def validate_jwt_startup_configuration() -> None:
    """
    Fail fast if HS256 verification or required claim extraction cannot work.
    Does not call external services (no JWKS fetch).
    """
    import base64
    from urllib.parse import urlparse

    try:
        try:
            decoded_secret = base64.b64decode(settings.SUPABASE_JWT_SECRET)
        except Exception:
            decoded_secret = settings.SUPABASE_JWT_SECRET

        now = int(time.time())
        claims = {"sub": "jwt-startup-check", "exp": now + 3600}
        token = jose_jwt.encode(claims, decoded_secret, algorithm="HS256")
        jose_jwt.decode(
            token,
            decoded_secret,
            algorithms=["HS256"],
            options={"verify_aud": False},
        )

        jwks_url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/.well-known/jwks.json"
        parsed = urlparse(jwks_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError(f"Invalid JWKS URL derived from SUPABASE_URL: {jwks_url!r}")

        tenant_payload = {
            "sub": "00000000-0000-0000-0000-000000000000",
            "email": "validate@startup.local",
            "app_metadata": {
                "school_id": "00000000-0000-0000-0000-000000000001",
                "app_role": "student",
            },
            "exp": now + 3600,
        }
        tenant_user = extract_user_claims(tenant_payload)
        if not tenant_user.get("user_id"):
            raise ValueError("Required JWT claim 'sub' must map to user_id")
        if tenant_user.get("school_id") is None:
            raise ValueError(
                "Required JWT claim app_metadata.school_id missing for tenant tokens"
            )

        admin_payload = {
            "sub": "00000000-0000-0000-0000-000000000002",
            "email": "admin@startup.local",
            "app_metadata": {
                "school_id": "00000000-0000-0000-0000-000000000001",
                "app_role": "super_admin",
            },
            "exp": now + 3600,
        }
        admin_user = extract_user_claims(admin_payload)
        if not admin_user.get("user_id"):
            raise ValueError("Required JWT claim 'sub' must map to user_id for super_admin")
        if admin_user.get("role") != "super_admin":
            raise ValueError("super_admin role claim extraction failed")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"JWT startup validation failed: {exc}") from exc


# ======================================================================
# Fernet Encryption / Decryption (PII)
# ======================================================================

def _get_fernet() -> Fernet:
    """Return Fernet instance with configured key."""
    try:
        return Fernet(settings.ENCRYPTION_KEY.encode())
    except Exception as exc:
        raise EncryptionError(
            details={"reason": "Invalid ENCRYPTION_KEY format"},
        ) from exc


def encrypt_sensitive_data(plain_text: str) -> str:
    """Encrypt plain-text using Fernet."""
    try:
        f = _get_fernet()
        return f.encrypt(plain_text.encode()).decode()
    except EncryptionError:
        raise
    except Exception as exc:
        raise EncryptionError(details={"reason": "Encryption failed"}) from exc


def decrypt_sensitive_data(cipher_text: str) -> str:
    """Decrypt Fernet-encrypted string."""
    try:
        f = _get_fernet()
        return f.decrypt(cipher_text.encode()).decode()
    except InvalidToken as exc:
        raise EncryptionError(
            details={"reason": "Decryption failed — invalid token or wrong key"},
        ) from exc
    except Exception as exc:
        raise EncryptionError(details={"reason": "Decryption failed"}) from exc


def mask_aadhaar(aadhaar: str) -> str:
    """Mask Aadhaar showing only last 4 digits."""
    if len(aadhaar) < 4:
        return "****"
    return f"****{aadhaar[-4:]}"


# ======================================================================
# HMAC Signature Generation & Verification
# ======================================================================

def generate_hmac_signature(data: str, timestamp: int | None = None) -> tuple[str, int]:
    """Create HMAC-SHA256 signature."""
    if timestamp is None:
        timestamp = int(time.time())

    message = f"{data}:{timestamp}".encode()
    sig = hmac.new(
        settings.HMAC_SIGNING_SECRET.encode(),
        message,
        hashlib.sha256,
    ).hexdigest()
    return sig, timestamp


def verify_hmac_signature(
    data: str,
    timestamp: int,
    provided_signature: str,
    max_age: int = HMAC_SIGNATURE_MAX_AGE_SECONDS,
) -> bool:
    """Verify HMAC signature validity and freshness."""
    current_time = int(time.time())
    if abs(current_time - timestamp) > max_age:
        return False

    expected_signature, _ = generate_hmac_signature(data, timestamp)
    return hmac.compare_digest(expected_signature, provided_signature)


# ======================================================================
# Utility Helpers
# ======================================================================

def generate_secure_key(length: int = 32) -> str:
    """Generate cryptographically secure random hex key."""
    return secrets.token_hex(length)


def generate_request_id() -> str:
    """Generate unique request identifier as a valid UUID4 string."""
    return str(uuid.uuid4())