"""
Infrastructure Layer — External Service Wrappers

Provides thin, async-safe clients for all external services:

    - **RedisClient** — Upstash Redis (caching, rate limiting, counters)
    - **StorageClient** — Cloudflare R2 (S3-compatible file storage)
    - **EncryptionService** — Fernet symmetric encryption (PII protection)
    - **HttpClient** — Shared async HTTP client (Razorpay, SMS, Email)
    - **SMSClient** — MSG91 Flow API (OTPs, transactional SMS)
    - **OTPStore** — Redis-backed OTP & reset-token storage with rate limits

Design principles:
    1. **Thin wrappers** — Business logic never knows Redis/R2/Fernet details.
    2. **Graceful degradation** — Redis failure ≠ app failure.
    3. **Multi-tenancy enforced** — School isolation at the infrastructure level.
    4. **Swappable** — Change providers by editing only this layer.

Quick imports::

    from app.infrastructure import (
        RedisClient, get_redis,
        StorageClient, storage_client,
        EncryptionService, encryption_service,
        HttpClient, http_client,
        SMSClient, sms_client,
        OTPStore,
    )
"""

from app.infrastructure.encryption import EncryptionService
from app.infrastructure.http_client import HttpClient
from app.infrastructure.otp_store import OTPStore
from app.infrastructure.redis_client import RedisClient, get_redis
from app.infrastructure.sms_client import SMSClient
from app.infrastructure.storage_client import StorageClient

# ------------------------------------------------------------------
# Singleton instances (created once, reused across the application)
# ------------------------------------------------------------------

# Storage: lazy-init boto3 client internally; no startup/shutdown needed.
storage_client = StorageClient()

# Encryption: stateless after construction; safe to share.
encryption_service = EncryptionService()

# HTTP Client: requires explicit connect()/disconnect() in events.py lifespan.
http_client = HttpClient()

# SMS Client: stateless after construction; reads config at init time.
sms_client = SMSClient()

# NOTE: OTPStore requires a RedisClient instance, which is only available
# after the events.py lifespan creates the Redis connection.  Therefore
# OTPStore is NOT instantiated here as a module-level singleton.
# Instead, create it inside request handlers / services:
#
#     redis = await get_redis()
#     otp_store = OTPStore(redis)
#
# Or use a FastAPI dependency (to be added in the Auth module).

__all__ = [
    # Redis (managed by events.py — no singleton here)
    "RedisClient",
    "get_redis",
    # Storage
    "StorageClient",
    "storage_client",
    # Encryption
    "EncryptionService",
    "encryption_service",
    # HTTP
    "HttpClient",
    "http_client",
    # SMS
    "SMSClient",
    "sms_client",
    # OTP / Reset tokens (instantiate with RedisClient per request)
    "OTPStore",
]
