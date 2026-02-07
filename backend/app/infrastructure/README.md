# `app/infrastructure/` — External Service Wrappers

> **This package is the boundary between AcadionAI and the outside world.**
> Every external service — Redis, Cloudflare R2, payment gateways, SMS providers — is accessed exclusively through the clients defined here.
> Nothing in this package contains business logic. It provides thin, async-safe wrappers that the services and dependencies layers call.

The dependency arrow is strictly **one-way**: `infrastructure/` imports only from `core/`. Everything else (`services/`, `dependencies/`, `workers/`) imports from `infrastructure/`.

---

## Architecture at a Glance

```
┌────────────────────────────────────────────────────────────────────┐
│                  Services / Dependencies / Workers                 │
│         (import from app.infrastructure)                           │
└──────────────────┬────────────────────────────────────────────────┘
                   │
                   ▼
┌────────────────────────────────────────────────────────────────────┐
│                      app/infrastructure/                           │
│                                                                    │
│   redis_client.py ──→ Upstash Redis (rediss://)                   │
│   storage_client.py ─→ Cloudflare R2 (S3-compatible)              │
│   encryption.py ────→ Fernet (AES-128-CBC + HMAC-SHA256)          │
│   http_client.py ───→ External APIs (Razorpay, SMS, Email)        │
│   __init__.py ──────→ Singleton exports + convenience imports      │
└──────────────────┬────────────────────────────────────────────────┘
                   │
                   ▼
┌────────────────────────────────────────────────────────────────────┐
│                         app/core/                                  │
│         config.py · constants.py · exceptions.py · logging.py      │
└────────────────────────────────────────────────────────────────────┘
```

---

## File Overview

| File | Purpose | External Service | Lifecycle |
|---|---|---|---|
| `redis_client.py` | Caching, rate limiting, atomic counters | Upstash Redis | Managed by `events.py` (startup/shutdown) |
| `storage_client.py` | File uploads, downloads, presigned URLs | Cloudflare R2 | Lazy-initialised on first use |
| `encryption.py` | Encrypt/decrypt PII (Aadhaar, payment keys) | None (local crypto) | Stateless after construction |
| `http_client.py` | Call external APIs with retry and pooling | Razorpay, SMS, Email, etc. | Managed by `events.py` (startup/shutdown) |
| `__init__.py` | Singleton instances and re-exports | — | Package initialiser |

---

## Design Principles

1. **Thin wrappers** — Business logic never knows whether caching uses Redis, Memcached, or an in-memory dict. It calls `redis.get_json()` and gets a dict back. The implementation detail is hidden here.
2. **Graceful degradation** — Redis being unreachable does not crash the application. Every Redis method catches exceptions and returns a safe default (`None`, `False`, `0.0`). The caller falls back to the database.
3. **Multi-tenancy enforced** — School isolation is enforced at the infrastructure level. Redis keys are prefixed with `school:{id}:*`. R2 file paths are prefixed with `school-{id}/`. Cross-school access is structurally impossible.
4. **Swappable** — Want to replace Cloudflare R2 with AWS S3? Edit `storage_client.py` only. The rest of the application never imports `boto3` directly.
5. **Fail-fast on misconfiguration** — If a critical credential is missing, the application crashes at startup with a clear error message, not 30 minutes later when the first request triggers a confusing `NoneType` error.

---

## `redis_client.py` — Upstash Redis Client

### What it does

Provides a typed, async-safe wrapper around the raw `redis.asyncio` client for Upstash Redis. Every Redis operation in the entire application goes through this file — caching school configurations, rate limiting AI requests, tracking spend counters, and storing circuit breaker state.

### Why it exists

The raw `redis.asyncio.Redis` client returns untyped values and raises exceptions on connection failure. This wrapper adds three things:

1. **Type safety** — Methods like `get_json()` return `dict | None`, `get_float()` returns `float`, `get_int()` returns `int | None`. Callers never need to manually deserialise or cast.
2. **Error resilience** — Every method wraps operations in a try/except and returns a safe default on failure. A Redis outage degrades performance but does not break the application.
3. **Structured logging** — Every failure is logged with the key name and error type, making Redis issues easy to diagnose without exposing values.

### Connection management

The Redis connection is **not** created inside this file. Instead, `events.py` creates the raw `redis.asyncio.Redis` client during application startup and registers it here via `set_redis_client()`. During shutdown, `events.py` closes the connection and calls `clear_redis_client()`. This separation ensures that the lifecycle is controlled in one place.

### Module-Level Functions

#### `set_redis_client(client)`

Stores the raw Redis client instance in a module-level global variable. Called by `events.py` during application startup after the Redis connection has been established and health-checked.

| Parameter | Type | Description |
|---|---|---|
| `client` | `redis.asyncio.Redis` | The connected Redis client instance |

**When it is used:** Exactly once, during application startup in `events.py`.

---

#### `clear_redis_client()`

Sets the global Redis client reference to `None`. Called by `events.py` during application shutdown after the Redis connection has been closed. This prevents any code from accidentally using a closed connection.

**When it is used:** Exactly once, during application shutdown in `events.py`.

---

#### `get_raw_redis()`

Returns the raw `redis.asyncio.Redis` instance that was registered during startup. If called before startup has completed (or after shutdown), it raises a `RuntimeError`.

| Returns | Description |
|---|---|
| `redis.asyncio.Redis` | The raw, unwrapped Redis client |

**When it is used:** Internally by `get_redis()` to construct a `RedisClient` wrapper. Not typically called by application code directly.

---

#### `get_redis()`

A FastAPI dependency function. When injected into a route via `Depends(get_redis)`, it returns a `RedisClient` wrapper around the global Redis connection. This is how routes and services access Redis.

| Returns | Description |
|---|---|
| `RedisClient` | Typed wrapper with all helper methods |

**When it is used:** In any FastAPI route or dependency that needs Redis access.

---

### `RedisClient` Class

The main class in this file. It wraps a raw Redis client and provides typed, error-safe methods for every Redis operation the application needs.

#### Constructor

| Parameter | Type | Description |
|---|---|---|
| `client` | `redis.asyncio.Redis` | The raw Redis client to wrap |

---

#### JSON Methods

| Method | Parameters | Returns | Description |
|---|---|---|---|
| `get_json(key)` | `key: str` | `dict \| None` | Fetches a key, deserialises its JSON value, and returns a dict. Returns `None` if the key does not exist or Redis is unreachable. |
| `set_json(key, value, ttl)` | `key: str`, `value: dict`, `ttl: int \| None` | `bool` | Serialises the dict to JSON and stores it under the key. Optional TTL in seconds. Returns `True` on success, `False` on failure. |

**Where they are used:** `module_guard.py` uses these to cache and retrieve school configuration objects. `ai_guard.py` uses them for caching AI quota data.

---

#### Scalar Methods

| Method | Parameters | Returns | Description |
|---|---|---|---|
| `get(key)` | `key: str` | `str \| None` | Fetches a raw string value. Returns `None` on miss or error. |
| `set(key, value, ttl)` | `key: str`, `value: str \| int \| float`, `ttl: int \| None` | `bool` | Stores a raw value with optional TTL. Returns `True` on success. |
| `delete(key)` | `key: str` | `bool` | Deletes a key. Returns `True` on success. |
| `exists(key)` | `key: str` | `bool` | Checks whether a key exists. Returns `False` on error. |

**Where they are used:** `ai_guard.py` uses `get()` and `set()` for circuit breaker state. General cache operations throughout the application.

---

#### Atomic Counter Methods

| Method | Parameters | Returns | Description |
|---|---|---|---|
| `incr(key)` | `key: str` | `int \| None` | Atomically increments an integer key by 1. Returns the new value. |
| `decr(key)` | `key: str` | `int \| None` | Atomically decrements an integer key by 1. Returns the new value. |
| `incrbyfloat(key, amount)` | `key: str`, `amount: float` | `float \| None` | Atomically increments a float key by the given amount. Returns the new value. |
| `get_float(key)` | `key: str` | `float` | Fetches a key and parses it as a float. Returns `0.0` on miss or error. Never returns `None`. |
| `get_int(key)` | `key: str` | `int \| None` | Fetches a key and parses it as an integer. Returns `None` on miss or error. |

**Where they are used:** `ai_guard.py` uses `incr()` for rate-limit counters (atomic increment ensures no race conditions). `incrbyfloat()` is used to track AI spend in rolling windows. `get_float()` reads the current spend amount.

---

#### TTL Management Methods

| Method | Parameters | Returns | Description |
|---|---|---|---|
| `setex(key, seconds, value)` | `key: str`, `seconds: int`, `value: str \| int \| float` | `bool` | Sets a value with a mandatory TTL. Atomic — the value and expiry are set in a single Redis command, preventing the key from existing without an expiry. |
| `expire(key, seconds)` | `key: str`, `seconds: int` | `bool` | Sets or updates the TTL on an existing key. Returns `True` if the key exists and the expiry was set. |
| `ttl(key)` | `key: str` | `int` | Returns the remaining TTL in seconds. `-1` means the key exists but has no expiry. `-2` means the key does not exist. |

**Where they are used:** `ai_guard.py` uses `expire()` to set TTLs on rate-limit counter keys after the first increment. `ttl()` is used to check remaining time on circuit breaker state keys.

---

#### Health Method

| Method | Parameters | Returns | Description |
|---|---|---|---|
| `ping()` | — | `bool` | Sends a `PING` command and expects `PONG`. Returns `True` if Redis is reachable, `False` otherwise. |

**Where it is used:** Health check endpoints and monitoring.

---

## `storage_client.py` — Cloudflare R2 Storage

### What it does

Provides an async-compatible wrapper around boto3 for Cloudflare R2, which is an S3-compatible object storage service. Handles file uploads, downloads, deletions, listings, presigned URL generation, and metadata retrieval — all with mandatory multi-tenant isolation.

### Why it exists

Without this wrapper, every part of the application that deals with files would need to:
- Manually construct the school-prefixed key for every operation.
- Validate file sizes and MIME types.
- Handle boto3 exceptions and translate them into application-specific errors.
- Remember to check school ownership before returning data.

This client centralises all of that, making cross-school file access structurally impossible.

### Bucket Organisation

All files are stored in a single R2 bucket. Multi-tenancy is enforced by prefixing every key with the school identifier:

```
school-{school_id}/
    student-photos/{student_id}.jpg
    documents/{document_type}/{filename}
    exports/{export_type}/{timestamp}.csv
    invoices/{year}/{month}/{invoice_id}.pdf
    certificates/{student_id}/{cert_type}.pdf
```

No operation in this client can read, write, or delete a key outside of the school's prefix.

### Constructor

Reads the R2 bucket name and public URL from `settings`. The boto3 S3 client is **not** created in the constructor — it is lazily initialised on the first operation to avoid unnecessary connections if storage is never used during a request.

### Private Helper Methods

#### `_get_client()`

Creates and caches the boto3 S3 client on first call. Reads the R2 endpoint, access key, and secret key from `settings`. Configures adaptive retries (up to 3 attempts), a 10-second connect timeout, and a 30-second read timeout. Subsequent calls return the cached client.

**When it is used:** Internally, before every storage operation.

---

#### `_school_prefix(school_id)`

Returns the tenant-scoped key prefix string: `school-{school_id}/`.

| Parameter | Type | Description |
|---|---|---|
| `school_id` | `int` | The school's ID from the authenticated user's JWT |

**When it is used:** By `list_files()` to scope directory listings.

---

#### `_full_key(school_id, file_path)`

Combines the school prefix with the relative file path to produce the full R2 object key. Strips leading slashes from the file path to prevent double-prefixing.

| Parameter | Type | Description |
|---|---|---|
| `school_id` | `int` | The school's ID |
| `file_path` | `str` | Relative path within the school folder (e.g. `"student-photos/42.jpg"`) |

| Returns | Description |
|---|---|
| `str` | Full key (e.g. `"school-5/student-photos/42.jpg"`) |

**When it is used:** By every CRUD operation to construct the object key.

---

#### `_validate_school_ownership(full_key, school_id)`

Verifies that a full object key belongs to the specified school by checking the prefix. If the key does not start with `school-{school_id}/`, it raises an `AuthorizationError`. This is the core multi-tenancy enforcement at the storage level.

| Parameter | Type | Description |
|---|---|---|
| `full_key` | `str` | The complete R2 object key |
| `school_id` | `int` | The school's ID to validate against |

**When it is used:** By `download_file()`, `delete_file()`, `generate_presigned_url()`, and `get_file_metadata()` — any operation that reads or modifies an existing file.

---

#### `_validate_file(file_data, content_type, max_size_mb)`

Checks that a file does not exceed the maximum allowed size and that its MIME type is in the approved list (`ALLOWED_MIME_TYPES` from `constants.py`). Raises `InvalidDataError` if either check fails.

| Parameter | Type | Description |
|---|---|---|
| `file_data` | `bytes` | The raw file bytes |
| `content_type` | `str` | MIME type (e.g. `"image/jpeg"`) |
| `max_size_mb` | `int` | Maximum allowed size in megabytes (default from `MAX_FILE_SIZE_MB` constant) |

**When it is used:** By `upload_file()` before sending data to R2.

---

### Public CRUD Methods

#### `upload_file(file_data, file_path, content_type, school_id, max_size_mb)`

Validates the file (size and type), constructs the school-prefixed key, and uploads the file to R2. Returns the full object key, or the full public URL if `R2_PUBLIC_URL` is configured.

| Parameter | Type | Description |
|---|---|---|
| `file_data` | `bytes` | Raw file bytes |
| `file_path` | `str` | Relative path within the school folder |
| `content_type` | `str` | MIME type of the file |
| `school_id` | `int` | Owning school's ID (from JWT) |
| `max_size_mb` | `int` | Optional override for maximum file size |

| Returns | Description |
|---|---|
| `str` | Full object key or public URL |

| Error | When |
|---|---|
| `InvalidDataError` | File too large or unsupported MIME type |
| `ExternalServiceError` | R2 upload operation failed |

**When it is used:** Service layer file upload endpoints — student photos, document uploads, certificate generation.

---

#### `download_file(file_path, school_id)`

Constructs the key, validates school ownership, and downloads the file body from R2 as raw bytes.

| Parameter | Type | Description |
|---|---|---|
| `file_path` | `str` | Relative path within the school folder |
| `school_id` | `int` | Owning school's ID |

| Returns | Description |
|---|---|
| `bytes` | Raw file content |

| Error | When |
|---|---|
| `AuthorizationError` | Cross-school access attempt |
| `ExternalServiceError` | File not found in R2 or download failed |

**When it is used:** When a user or service requests a file download.

---

#### `delete_file(file_path, school_id, user_role)`

Deletes a file from R2. Restricted to users with the `"admin"` role. Non-admins attempting deletion receive an `AuthorizationError`.

| Parameter | Type | Description |
|---|---|---|
| `file_path` | `str` | Relative path within the school folder |
| `school_id` | `int` | Owning school's ID |
| `user_role` | `str` | Role of the requesting user (must be `"admin"`) |

| Returns | Description |
|---|---|
| `bool` | `True` on successful deletion |

| Error | When |
|---|---|
| `AuthorizationError` | User is not an admin, or cross-school access attempt |
| `ExternalServiceError` | R2 delete operation failed |

**When it is used:** Admin-only file management endpoints.

---

#### `list_files(prefix, school_id, max_results)`

Lists all object keys under a given sub-prefix within the school's folder. For example, listing all student photos for school 5 would use prefix `"student-photos/"`.

| Parameter | Type | Description |
|---|---|---|
| `prefix` | `str` | Sub-prefix within the school folder (e.g. `"invoices/2025/"`) |
| `school_id` | `int` | Owning school's ID |
| `max_results` | `int` | Maximum number of keys to return (default 100) |

| Returns | Description |
|---|---|
| `list[str]` | List of full object keys |

**When it is used:** File browser features, export listings, batch operations.

---

#### `generate_presigned_url(file_path, school_id, expiration)`

Generates a temporary signed URL that allows the frontend to download a file directly from R2 without needing R2 credentials. The URL expires after the specified duration.

| Parameter | Type | Description |
|---|---|---|
| `file_path` | `str` | Relative path within the school folder |
| `school_id` | `int` | Owning school's ID |
| `expiration` | `int` | URL validity in seconds (default 3600 = 1 hour) |

| Returns | Description |
|---|---|
| `str` | Presigned URL string |

| Error | When |
|---|---|
| `AuthorizationError` | Cross-school access attempt |
| `ExternalServiceError` | URL generation failed |

**When it is used:** Whenever the frontend needs to display or download a file — profile photos, invoice PDFs, exported reports.

---

#### `get_file_metadata(file_path, school_id)`

Retrieves metadata about a file (size, content type, last modified date, ETag) without downloading the file body. Uses the S3 HEAD operation.

| Parameter | Type | Description |
|---|---|---|
| `file_path` | `str` | Relative path within the school folder |
| `school_id` | `int` | Owning school's ID |

| Returns | Description |
|---|---|
| `dict` | Contains `size` (bytes), `content_type`, `last_modified` (ISO string), `etag` |

| Error | When |
|---|---|
| `AuthorizationError` | Cross-school access attempt |
| `ExternalServiceError` | File not found or HEAD operation failed |

**When it is used:** Displaying file information in the UI without downloading the full file, checking file existence, validating uploads.

---

## `encryption.py` — Fernet Encryption Service

### What it does

Provides symmetric encryption and decryption for personally identifiable information (PII) stored in the database. Uses the Fernet algorithm (AES-128-CBC with HMAC-SHA256) from the `cryptography` library.

### Why it exists

Indian regulatory requirements (UIDAI mandate) require Aadhaar numbers to be encrypted at rest. PCI-DSS requires payment gateway secrets (Razorpay key_id and key_secret) to be encrypted. Beyond compliance, encrypting sensitive data limits the blast radius of a database breach — an attacker who obtains a database dump gets ciphertext, not usable data.

### What gets encrypted

| Database Field | Table | Why |
|---|---|---|
| `aadhaar_number` | `profiles` | UIDAI legal mandate |
| `razorpay_key_id` | `schools` | PCI-DSS requirement |
| `razorpay_key_secret` | `schools` | PCI-DSS requirement |
| `encrypted_key` | `service_api_keys` | Security best practice |
| Bank account details | Various | Financial data protection |

### Key management

- The encryption key is loaded from the `ENCRYPTION_KEY` environment variable.
- It must be a valid Fernet key (32 bytes, URL-safe base64 encoded).
- Key rotation is performed every 90 days by `workers/key_rotation.py`, which uses the `rotate_key()` method to re-encrypt all affected records.
- The key is validated during application startup by `config.py`'s `validate_critical_secrets()`.

### Constructor

| Parameter | Type | Description |
|---|---|---|
| `key` | `str \| None` | Optional override for the encryption key. Defaults to `settings.ENCRYPTION_KEY`. Used during key rotation when you need an instance with a different key. |

Raises `EncryptionError` if the key is missing or not a valid Fernet key.

---

### Core Methods

#### `encrypt(plaintext)`

Encrypts a plain-text string using Fernet. The result is a URL-safe base64-encoded string that can be stored directly in a database text column.

| Parameter | Type | Description |
|---|---|---|
| `plaintext` | `str` | The raw string to encrypt |

| Returns | Description |
|---|---|
| `str` | Base64-encoded ciphertext |

| Error | When |
|---|---|
| `EncryptionError` | Empty input or encryption failure |

**When it is used:** Internally by all other encrypt methods. Can also be used directly for arbitrary string encryption.

---

#### `decrypt(ciphertext)`

Decrypts a Fernet-encrypted string back to the original plain text.

| Parameter | Type | Description |
|---|---|---|
| `ciphertext` | `str` | Encrypted string from `encrypt()` |

| Returns | Description |
|---|---|
| `str` | Original plain-text string |

| Error | When |
|---|---|
| `EncryptionError` | Wrong key, tampered data, expired token, or empty input |

**When it is used:** Internally by all other decrypt methods. Can also be used directly.

---

### Dict Methods

#### `encrypt_dict(data)`

Serialises a dictionary to JSON, then encrypts the JSON string. Useful for encrypting complex objects like bank account details (which have multiple fields).

| Parameter | Type | Description |
|---|---|---|
| `data` | `dict` | Dictionary to encrypt (must be JSON-serialisable) |

| Returns | Description |
|---|---|
| `str` | Encrypted string |

**When it is used:** By `encrypt_bank_details()` and anywhere a multi-field object needs encryption.

---

#### `decrypt_dict(ciphertext)`

Decrypts and deserialises back to a dictionary.

| Parameter | Type | Description |
|---|---|---|
| `ciphertext` | `str` | Encrypted string from `encrypt_dict()` |

| Returns | Description |
|---|---|
| `dict` | Original dictionary |

**When it is used:** By `decrypt_bank_details()` and anywhere an encrypted dict needs to be read.

---

### Key Rotation

#### `rotate_key(old_key, new_key, ciphertext)` — Static Method

Re-encrypts data from an old key to a new key. Creates a temporary `EncryptionService` with the old key to decrypt, then a second instance with the new key to re-encrypt. This is the core operation used during quarterly key rotation.

| Parameter | Type | Description |
|---|---|---|
| `old_key` | `str` | The current (outgoing) Fernet key |
| `new_key` | `str` | The replacement Fernet key |
| `ciphertext` | `str` | Data encrypted under the old key |

| Returns | Description |
|---|---|
| `str` | Data re-encrypted under the new key |

**When it is used:** By `workers/key_rotation.py` during the quarterly key rotation job. It iterates over all encrypted fields in the database and calls this method for each one.

---

### Domain-Specific Convenience Methods

These methods wrap the core `encrypt()` / `decrypt()` with domain-specific validation and audit logging.

#### `encrypt_aadhaar(aadhaar)`

Validates that the input is exactly 12 digits (after stripping spaces and hyphens), then encrypts it. Logs a message with only the last 4 digits masked.

| Parameter | Type | Description |
|---|---|---|
| `aadhaar` | `str` | 12-digit Aadhaar number (spaces and hyphens are stripped) |

| Returns | Description |
|---|---|
| `str` | Encrypted Aadhaar string |

| Error | When |
|---|---|
| `InvalidDataError` | Input is not exactly 12 digits |
| `EncryptionError` | Encryption failure |

**When it is used:** During student or staff profile creation/update when an Aadhaar number is provided.

---

#### `decrypt_aadhaar(ciphertext)`

Decrypts an Aadhaar number and emits an audit log. The audit log records that a decryption occurred (with only the last 4 digits) but never logs the full number.

| Parameter | Type | Description |
|---|---|---|
| `ciphertext` | `str` | Encrypted Aadhaar from `encrypt_aadhaar()` |

| Returns | Description |
|---|---|
| `str` | Plain 12-digit Aadhaar number |

**When it is used:** When a profile endpoint needs to display the Aadhaar number, or during verification workflows.

---

#### `encrypt_payment_key(key)` / `decrypt_payment_key(ciphertext)`

Encrypt and decrypt payment gateway secrets (Razorpay key_id, key_secret). The decrypt method emits an audit log recording that a payment key was accessed.

| Method | Parameter | Returns | Audit Logged |
|---|---|---|---|
| `encrypt_payment_key(key)` | `key: str` — raw payment key | Encrypted string | No (encryption is not sensitive) |
| `decrypt_payment_key(ciphertext)` | `ciphertext: str` | Plain payment key | Yes — logs length only, never the value |

**When they are used:** When a school configures its Razorpay integration (encrypt) and when the payment service needs to call the Razorpay API (decrypt).

---

#### `encrypt_bank_details(details)` / `decrypt_bank_details(ciphertext)`

Encrypt and decrypt bank account detail dictionaries (account number, IFSC code, account holder name). The decrypt method emits an audit log.

| Method | Parameter | Returns | Audit Logged |
|---|---|---|---|
| `encrypt_bank_details(details)` | `details: dict` — bank fields | Encrypted string | No |
| `decrypt_bank_details(ciphertext)` | `ciphertext: str` | Dict with bank fields | Yes — logs field count only |

**When they are used:** When a school configures bank details for fee collection (encrypt) and when generating payment disbursement reports (decrypt).

---

## `http_client.py` — Async HTTP Client

### What it does

Provides a shared, connection-pooled, async HTTP client for calling external APIs. Wraps `httpx.AsyncClient` with sensible defaults, retry logic, and structured error handling.

### Why it exists

Without a shared HTTP client, every service that calls an external API would create its own `httpx.AsyncClient` per request — wasting connections and bypassing connection pooling. This client provides:

1. **Connection pooling** — One pool of persistent connections shared across all requests, reducing TCP handshake overhead.
2. **Retry with exponential backoff** — Transient failures (5xx errors, network timeouts) are retried automatically. Permanent failures (4xx errors) fail immediately.
3. **Rate limit handling** — If an external API returns HTTP 429, the client respects the `Retry-After` header and waits.
4. **Consistent error translation** — All HTTP failures are translated into `ExternalServiceError` with the service name extracted from the URL.

### Future use cases

| External Service | Operations |
|---|---|
| Razorpay API | Create orders, verify payments, process refunds |
| SMS Gateway (MSG91/Twilio) | Send OTPs, attendance alerts, fee reminders |
| Email Service (SendGrid/Resend) | Transactional emails, report delivery |
| WhatsApp Business API | Parent notifications |
| Google Gemini (fallback) | AI API calls when the SDK is unavailable |

### Lifecycle

The HTTP client has an explicit lifecycle managed by `events.py`:
- **Startup**: `events.py` calls `http_client.connect()` to create the underlying connection pool.
- **Runtime**: All services share the same client instance.
- **Shutdown**: `events.py` calls `http_client.disconnect()` to close all connections gracefully.

### Constructor

| Parameter | Type | Description |
|---|---|---|
| `timeout` | `int \| None` | Request timeout in seconds. Defaults to `settings.HTTP_TIMEOUT_SECONDS` (30s). |
| `max_connections` | `int \| None` | Maximum concurrent connections. Defaults to `settings.HTTP_MAX_CONNECTIONS` (100). |
| `max_retries` | `int \| None` | Maximum retry attempts. Defaults to `settings.HTTP_MAX_RETRIES` (3). |

---

### Lifecycle Methods

#### `connect()`

Creates the underlying `httpx.AsyncClient` with the configured timeout, connection pool limits, and redirect-following enabled. If already connected, does nothing (idempotent).

**When it is used:** Called once during application startup by `events.py`.

---

#### `disconnect()`

Closes the HTTP client and releases all pooled connections. Sets the internal client reference to `None`. If not connected, does nothing (idempotent).

**When it is used:** Called once during application shutdown by `events.py`.

---

### Request Methods

#### `get(url, headers, params, **kwargs)`

Sends a GET request and parses the JSON response.

| Parameter | Type | Description |
|---|---|---|
| `url` | `str` | Target URL |
| `headers` | `dict \| None` | Optional HTTP headers |
| `params` | `dict \| None` | Optional query parameters |

| Returns | Description |
|---|---|
| `dict` | Parsed JSON response |

| Error | When |
|---|---|
| `ExternalServiceError` | Non-2xx status code or network failure |

---

#### `post(url, data, headers, **kwargs)`

Sends a POST request with a JSON body and parses the response.

| Parameter | Type | Description |
|---|---|---|
| `url` | `str` | Target URL |
| `data` | `dict \| None` | JSON-serialisable request body |
| `headers` | `dict \| None` | Optional HTTP headers |

| Returns | Description |
|---|---|
| `dict` | Parsed JSON response |

| Error | When |
|---|---|
| `ExternalServiceError` | Non-2xx status code or network failure |

---

#### `post_with_retry(url, data, headers, max_retries, **kwargs)`

The most sophisticated method in this client. Sends a POST request with automatic retry logic using exponential backoff.

**Retry behaviour:**

| Status Code | Action |
|---|---|
| 2xx / 3xx | Return the parsed JSON response (success) |
| 429 (Too Many Requests) | Wait for the duration specified by the `Retry-After` header, then retry |
| 400–499 (except 429) | Fail immediately — these are client errors and retrying won't help |
| 500+ (Server Error) | Retry with exponential backoff (1s → 2s → 4s → 8s) |
| Network error | Retry with exponential backoff |

| Parameter | Type | Description |
|---|---|---|
| `url` | `str` | Target URL |
| `data` | `dict \| None` | JSON-serialisable request body |
| `headers` | `dict \| None` | Optional HTTP headers |
| `max_retries` | `int \| None` | Override the default max retry count |

| Returns | Description |
|---|---|
| `dict` | Parsed JSON response |

| Error | When |
|---|---|
| `ExternalServiceError` | All retries exhausted, or a non-retryable error occurred |

**When it is used:** For critical external API calls where transient failures are expected — payment processing via Razorpay, SMS delivery, email sending.

---

#### `put(url, data, headers, **kwargs)`

Sends a PUT request with a JSON body and parses the response. Same error handling pattern as `post()`.

| Parameter | Type | Description |
|---|---|---|
| `url` | `str` | Target URL |
| `data` | `dict \| None` | JSON-serialisable request body |
| `headers` | `dict \| None` | Optional HTTP headers |

| Returns | Description |
|---|---|
| `dict` | Parsed JSON response |

---

#### `delete(url, headers, **kwargs)`

Sends a DELETE request. Returns the parsed JSON response if the response body is non-empty, otherwise returns `None`.

| Parameter | Type | Description |
|---|---|---|
| `url` | `str` | Target URL |
| `headers` | `dict \| None` | Optional HTTP headers |

| Returns | Description |
|---|---|
| `dict \| None` | Parsed JSON response, or `None` for empty body |

---

#### `download_file(url, headers)`

Downloads a file as raw bytes. Does not parse JSON — returns the raw response content. Suitable for downloading invoices, reports, or binary files from external services.

| Parameter | Type | Description |
|---|---|---|
| `url` | `str` | File URL |
| `headers` | `dict \| None` | Optional HTTP headers (e.g. authorization) |

| Returns | Description |
|---|---|
| `bytes` | Raw file bytes |

---

### Private Helper

#### `_service_name_from_url(url)` — Static Method

Extracts a human-readable service name from a URL for use in error messages. Strips the `api.` prefix for cleaner display.

| Input | Output |
|---|---|
| `https://api.razorpay.com/v1/orders` | `razorpay.com` |
| `https://api.sendgrid.com/v3/mail/send` | `sendgrid.com` |
| `https://sms.msg91.com/api/v5/flow` | `sms.msg91.com` |

**When it is used:** By every request method when constructing `ExternalServiceError` exceptions.

---

## `__init__.py` — Package Initialiser

### What it does

Creates singleton instances of the infrastructure clients and re-exports them so the rest of the application can import everything from a single location.

### Singleton Instances

| Variable | Class | Lifecycle | Notes |
|---|---|---|---|
| `storage_client` | `StorageClient` | Created at import time | Lazy-initialises its boto3 client on first use. No explicit startup/shutdown needed. |
| `encryption_service` | `EncryptionService` | Created at import time | Stateless after construction. Thread-safe. |
| `http_client` | `HttpClient` | Created at import time, connected/disconnected by `events.py` | Requires `connect()` before use and `disconnect()` at shutdown. |

**Note:** There is no `redis_client` singleton here. Redis uses a different pattern — the raw connection is created by `events.py` and registered via `set_redis_client()`. Application code accesses Redis through the `get_redis()` FastAPI dependency.

### Exports

The `__all__` list defines the public API of the infrastructure package:

| Export | Type | Description |
|---|---|---|
| `RedisClient` | Class | The typed Redis wrapper class |
| `get_redis` | Function | FastAPI dependency for Redis access |
| `StorageClient` | Class | The R2 storage wrapper class |
| `storage_client` | Instance | Pre-built singleton |
| `EncryptionService` | Class | The Fernet encryption class |
| `encryption_service` | Instance | Pre-built singleton |
| `HttpClient` | Class | The async HTTP client class |
| `http_client` | Instance | Pre-built singleton |

### How to import

```
from app.infrastructure import storage_client, encryption_service, http_client
from app.infrastructure import get_redis
```

---

## Integration Map

```
events.py (startup)
  │
  ├── Creates raw redis.asyncio.Redis client
  │     └── Calls set_redis_client() ──→ redis_client.py stores it globally
  │
  ├── Calls http_client.connect() ──→ http_client.py creates httpx pool
  │
  └── (storage_client and encryption_service need no startup step)

events.py (shutdown)
  │
  ├── Calls http_client.disconnect() ──→ http_client.py closes httpx pool
  │
  ├── Closes raw Redis connection
  │     └── Calls clear_redis_client() ──→ redis_client.py clears global ref
  │
  └── (storage_client and encryption_service need no shutdown step)

dependencies/module_guard.py
  └── Uses RedisClient.get_json / set_json for school config caching

dependencies/ai_guard.py
  └── Uses RedisClient.incr / expire / ttl / get_float / get / set
      for rate limiting and circuit breaker state

services/ (future)
  ├── Uses storage_client for file operations
  ├── Uses encryption_service for PII encryption
  └── Uses http_client for Razorpay / SMS / Email API calls
```

---

## Error Handling Philosophy

Every infrastructure client follows the same error strategy:

| Client | On Failure | Why |
|---|---|---|
| `RedisClient` | Returns safe default (`None`, `False`, `0.0`) | Redis is a cache — the app can always fall back to the database |
| `StorageClient` | Raises `ExternalServiceError` or `AuthorizationError` | File operations are critical — the caller must know about failures |
| `EncryptionService` | Raises `EncryptionError` | Encryption failures are data-integrity issues — must never be silenced |
| `HttpClient` | Raises `ExternalServiceError` | External API failures must be communicated to the caller for proper handling |

No client ever logs decrypted values, full file contents, or authentication credentials. Logs contain only metadata (key names, file sizes, status codes, error types).
