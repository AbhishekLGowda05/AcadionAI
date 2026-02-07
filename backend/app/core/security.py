"""
Security Utilities — The Fortress Guards

Centralised security functions:
  • JWT verification using Supabase JWT secret (HS256)
  • Fernet symmetric encryption / decryption for PII (Aadhaar numbers)
  • HMAC signature generation & verification (expensive AI operations)
  • Password hashing helpers (bcrypt, in case Supabase Auth is insufficient)
  • Secure random key generation

Security best practices:
  - Never log decrypted values or secrets
  - Use constant-time comparison for signatures (prevents timing attacks)
  - Validate timestamps to block replay attacks
  - Only use cryptographically secure random sources
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from jose import JWTError, jwt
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
    """
    Hash a plain-text password with bcrypt.

    Args:
        plain_password: The raw password string.

    Returns:
        Bcrypt hash string.
    """
    return _pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a plain-text password against a bcrypt hash.

    Args:
        plain_password: The raw password to check.
        hashed_password: The stored bcrypt hash.

    Returns:
        True if the password matches.
    """
    return _pwd_context.verify(plain_password, hashed_password)


# ======================================================================
# JWT Verification (Supabase Auth)
# ======================================================================

def verify_supabase_jwt(token: str) -> dict[str, Any]:
    """
    Decode and verify a JWT issued by Supabase Auth.

    Supabase uses HS256 with the project's JWT secret.

    Args:
        token: Raw JWT string (without "Bearer " prefix).

    Returns:
        Dictionary of decoded claims::

            {
                "sub": "<user-uuid>",
                "email": "user@example.com",
                "role": "authenticated",
                "app_metadata": { "school_id": "...", "role": "teacher" },
                "exp": 1738392847,
                ...
            }

    Raises:
        TokenExpiredError: If the token's ``exp`` claim is in the past.
        InvalidTokenError: If the signature is invalid or the token is malformed.
    """
    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            settings.SUPABASE_JWT_SECRET,
            algorithms=["HS256"],
            options={"verify_aud": False},  # Supabase may not set audience
        )
        return payload
    except JWTError as exc:
        error_msg = str(exc).lower()
        if "expired" in error_msg:
            raise TokenExpiredError(details={"reason": "Token has expired"}) from exc
        raise InvalidTokenError(details={"reason": str(exc)}) from exc


def decode_jwt_unverified(token: str) -> dict[str, Any]:
    """
    Decode JWT **without** signature verification.

    Used by middleware to extract school_id / user_id for logging context
    on ALL requests (including public endpoints where full verification
    happens later in the dependency layer).

    Args:
        token: Raw JWT string.

    Returns:
        Decoded claims dictionary (unverified).
    """
    try:
        return jwt.get_unverified_claims(token)
    except JWTError:
        return {}


def extract_user_claims(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Normalise Supabase JWT claims into a flat user dict used by the app.

    Args:
        payload: Decoded JWT payload from :func:`verify_supabase_jwt`.

    Returns:
        Normalised user dictionary::

            {
                "user_id": "uuid",
                "email": "user@school.com",
                "school_id": "school-uuid",
                "role": "teacher",
                "is_active": True,
            }
    """
    app_metadata = payload.get("app_metadata", {})
    user_metadata = payload.get("user_metadata", {})

    return {
        "user_id": payload.get("sub", ""),
        "email": payload.get("email", ""),
        "school_id": app_metadata.get("school_id", ""),
        "role": app_metadata.get("role", user_metadata.get("role", "authenticated")),
        "is_active": True,
        "exp": payload.get("exp"),
    }


# ======================================================================
# Fernet Encryption / Decryption (PII — Aadhaar, etc.)
# ======================================================================

def _get_fernet() -> Fernet:
    """Return a Fernet instance initialised with the configured encryption key."""
    try:
        return Fernet(settings.ENCRYPTION_KEY.encode())
    except Exception as exc:
        raise EncryptionError(
            details={"reason": "Invalid ENCRYPTION_KEY format"},
        ) from exc


def encrypt_sensitive_data(plain_text: str) -> str:
    """
    Encrypt a plain-text string (e.g. Aadhaar number) using Fernet.

    Args:
        plain_text: The raw string to encrypt.

    Returns:
        URL-safe base64 encoded cipher text string.

    Raises:
        EncryptionError: If the encryption key is misconfigured.
    """
    try:
        f = _get_fernet()
        return f.encrypt(plain_text.encode()).decode()
    except EncryptionError:
        raise
    except Exception as exc:
        raise EncryptionError(details={"reason": "Encryption failed"}) from exc


def decrypt_sensitive_data(cipher_text: str) -> str:
    """
    Decrypt a Fernet-encrypted string back to plain text.

    Args:
        cipher_text: The encrypted string from :func:`encrypt_sensitive_data`.

    Returns:
        Original plain-text string.

    Raises:
        EncryptionError: If the key is wrong, data is tampered, or token is invalid.
    """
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
    """
    Mask an Aadhaar number showing only the last 4 digits.

    Example:
        >>> mask_aadhaar("123456789012")
        '****9012'
    """
    if len(aadhaar) < 4:
        return "****"
    return f"****{aadhaar[-4:]}"


# ======================================================================
# HMAC Signature Generation & Verification
# ======================================================================

def generate_hmac_signature(data: str, timestamp: int | None = None) -> tuple[str, int]:
    """
    Create a tamper-proof HMAC-SHA256 signature for a payload.

    Args:
        data: The string payload to sign (e.g. serialised request body).
        timestamp: Unix epoch seconds. If ``None``, uses ``int(time.time())``.

    Returns:
        Tuple of ``(hex_signature, timestamp)`` — send both to the verifier.
    """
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
    """
    Verify that an HMAC signature is valid and fresh.

    Checks:
        1. Timestamp is not older than ``max_age`` seconds (replay protection).
        2. Signature matches expected value.
        3. Uses constant-time comparison (prevents timing attacks).

    Args:
        data: The original payload that was signed.
        timestamp: The timestamp that accompanied the signature.
        provided_signature: The hex signature to verify.
        max_age: Maximum acceptable age in seconds (default 60).

    Returns:
        True if the signature is valid and the timestamp is fresh.
    """
    # Replay protection
    current_time = int(time.time())
    if abs(current_time - timestamp) > max_age:
        return False

    expected_signature, _ = generate_hmac_signature(data, timestamp)
    return hmac.compare_digest(expected_signature, provided_signature)


# ======================================================================
# Utility Helpers
# ======================================================================

def generate_secure_key(length: int = 32) -> str:
    """
    Generate a cryptographically secure random hex key.

    Args:
        length: Number of random bytes (output hex string is 2× this).

    Returns:
        Random hex string.
    """
    return secrets.token_hex(length)


def generate_request_id() -> str:
    """Generate a short, unique request identifier (URL-safe base64, 16 bytes)."""
    return secrets.token_urlsafe(16)
