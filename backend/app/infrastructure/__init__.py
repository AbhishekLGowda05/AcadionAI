"""
Infrastructure Layer — External Service Wrappers

Provides thin, async-safe clients for all external services:

    - **RedisClient** — Upstash Redis (caching, rate limiting, counters)
    - **StorageClient** — Cloudflare R2 (S3-compatible file storage)
    - **EncryptionService** — Fernet symmetric encryption (PII protection)
    - **HttpClient** — Shared async HTTP client (Razorpay, SMS, Email)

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
    )
"""

from app.infrastructure.encryption import EncryptionService
from app.infrastructure.http_client import HttpClient
from app.infrastructure.redis_client import RedisClient, get_redis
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
]
