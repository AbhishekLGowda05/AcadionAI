"""
Security Utilities — UPDATED with ES256 Support

Changes:
- Added ES256 (Elliptic Curve) support for newer Supabase Auth  
- Fetches JWKS for public key verification
- Backwards compatible with HS256
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
import uuid
import base64
import requests
from typing import Any
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from jose import JWTError, jwt as jose_jwt  # Rename for HS256 backward compatibility
import jwt # PyJWT for ES256
from jwt import PyJWKClient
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

@lru_cache(maxsize=1)
def get_supabase_jwks():
    """
    Fetch Supabase JWKS (JSON Web Key Set) for ES256 verification.
    Cached so we don't fetch on every request.
    """
    try:
        jwks_url = f"{settings.SUPABASE_URL}/auth/v1/.well-known/jwks.json"
        response = requests.get(jwks_url, timeout=5)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"Warning: Could not fetch JWKS: {e}")
        return None


def verify_supabase_jwt(token: str) -> dict[str, Any]:
    """
    Decode and verify a JWT issued by Supabase Auth.
    Supports ES256 (using PyJWT) and HS256 (legacy).
    """
    try:
        print(f"DEBUG: Using Supabase URL: {settings.SUPABASE_URL}")
        print(f"DEBUG: JWKS URL will be: {settings.SUPABASE_URL}/auth/v1/.well-known/jwks.json")
        
        # Get algorithm from token header
        header = jwt.get_unverified_header(token)  # ✅ jwt is what you imported
        alg = header.get('alg', 'HS256')
        
        if alg == 'ES256':
            # Use PyJWT's JWKClient for proper ES256 verification
            jwks_url = f"{settings.SUPABASE_URL}/auth/v1/.well-known/jwks.json"
            jwks_client = PyJWKClient(jwks_url)
            
            # Get the signing key from JWKS (automatically matches kid)
            signing_key = jwks_client.get_signing_key_from_jwt(token)
            
            # Decode and verify
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["ES256"],
                options={"verify_aud": False}
            )
        
        elif alg == 'HS256':
            # Legacy HS256 verification
            try:
                decoded_secret = base64.b64decode(settings.SUPABASE_JWT_SECRET)
            except Exception:
                decoded_secret = settings.SUPABASE_JWT_SECRET
            
            payload = jose_jwt.decode(
                token,
                decoded_secret,
                algorithms=["HS256"],
                options={"verify_aud": False}
            )
        
        else:
            raise Exception(f"Unsupported algorithm: {alg}")
        
        return payload
        
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpiredError(details={"reason": "Token has expired"}) from exc
    except (jwt.PyJWTError, JWTError, Exception) as exc:
        error_msg = str(exc).lower()
        if "expired" in error_msg:
            raise TokenExpiredError(details={"reason": "Token has expired"}) from exc
        raise InvalidTokenError(details={"reason": str(exc)}) from exc

def decode_jwt_unverified(token: str) -> dict[str, Any]:
    """Decode JWT without signature verification."""
    try:
        return jwt.get_unverified_header(token)
    except JWTError:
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
    # app_metadata, then user_metadata, then the Supabase default.
    role = (
        app_metadata.get("app_role")
        or app_metadata.get("role")
        or user_metadata.get("role")
        or "authenticated"
    )

    return {
        "user_id": payload.get("sub", ""),
        "email": payload.get("email", ""),
        "school_id": app_metadata.get("school_id"),
        "role": role,
        "is_active": app_metadata.get("is_active", True),
        "exp": payload.get("exp"),
    }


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