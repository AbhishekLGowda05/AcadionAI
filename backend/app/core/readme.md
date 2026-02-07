# `app/core/` — Foundation Layer

> **Every file in this folder is a dependency of virtually every other module in the application.**
> Nothing in `core/` imports from `db/`, `dependencies/`, `services/`, `repositories/`, or `api/`.
> The dependency arrow is strictly **one-way**: everything else imports from `core/`.

This package provides the six foundational pillars the entire AcadionAI backend is built on:

| File | One-line purpose |
|---|---|
| `config.py` | Load and validate all environment variables into a typed singleton |
| `constants.py` | Define every magic number, TTL, threshold, and schedule in one place |
| `events.py` | Orchestrate application startup and shutdown (DB, Redis, Sentry) |
| `exceptions.py` | Define the full hierarchy of business-specific exception classes |
| `logging.py` | Configure structured JSON logging with per-request context injection |
| `security.py` | JWT verification, encryption, HMAC signing, and password hashing |

---

## `config.py` — Application Configuration

### What it does

This is the **single source of truth** for every configurable value in the application. It uses Pydantic Settings v2 to load values from environment variables (production on Render) or a `.env` file (local development). The module exposes a singleton called `settings` that you import everywhere.

### Why it exists

Without centralised configuration, secrets and connection strings would be scattered across dozens of files. A single typo in a Redis URL would be nearly impossible to trace. This file ensures that:
- Every required secret is declared with a type and description.
- Missing secrets crash the app immediately at import time (fail-fast).
- Computed properties (like `async_database_url`) handle driver-prefix conversions so no other module has to think about it.

### The `Settings` class

All fields are grouped by purpose. Fields with `...` (no default) are **mandatory** — the app will not start without them. Fields with defaults are safe to omit.

#### Setting groups

| Group | Examples | Notes |
|---|---|---|
| Application | `APP_NAME`, `APP_ENV`, `APP_DEBUG`, `LOG_LEVEL`, `ALLOWED_ORIGINS` | Controls runtime behaviour |
| Supabase | `SUPABASE_URL`, `SUPABASE_JWT_SECRET`, `DATABASE_URL` | PostgreSQL + Auth credentials |
| Database Pool | `DB_POOL_SIZE` (5), `DB_MAX_OVERFLOW` (10), `DB_POOL_TIMEOUT` (30s), `DB_POOL_RECYCLE` (300s) | Tuned for Render 0.5 CPU / 512 MB |
| Upstash Redis | `REDIS_URL`, `REDIS_MAX_CONNECTIONS` (10), `REDIS_SOCKET_TIMEOUT` (5s) | Cache and rate-limit storage |
| Gemini AI | `GEMINI_API_KEY`, `GEMINI_PRIMARY_MODEL`, `GEMINI_FALLBACK_MODEL`, retry/timeout | AI service configuration |
| Cloudflare R2 | `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_BUCKET_NAME` | S3-compatible file storage |
| Security | `ENCRYPTION_KEY` (Fernet), `HMAC_SIGNING_SECRET` (≥32 chars) | Cryptographic keys |
| Rate Limiting | `RATE_LIMIT_REQUESTS_PER_MINUTE`, `RATE_LIMIT_AI_REQUESTS_PER_MINUTE` | Per-school throttling |
| Circuit Breaker | `CIRCUIT_BREAKER_THRESHOLD_USD` ($50), window/recovery seconds | Emergency AI shutdown |
| Sentry | `SENTRY_DSN`, `SENTRY_TRACES_SAMPLE_RATE` | Optional error tracking |
| Render | `RENDER_EXTERNAL_URL`, `PORT` (8000) | Platform-specific values |

### Validators

| Validator | What it checks |
|---|---|
| `validate_app_env` | `APP_ENV` must be one of `development`, `staging`, `production` |
| `validate_log_level` | `LOG_LEVEL` must be `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL`. Normalises to uppercase. |
| `validate_sample_rate` | `SENTRY_TRACES_SAMPLE_RATE` must be between 0.0 and 1.0 |
| `validate_production_settings` | In production: `APP_DEBUG` must be `False`, warns if `SENTRY_DSN` is missing |

### Computed properties

| Property | What it returns | Where it is used |
|---|---|---|
| `is_production` | `True` when `APP_ENV == "production"` | Conditional logic throughout the app |
| `is_development` | `True` when `APP_ENV == "development"` | Enables Swagger docs in `main.py` |
| `async_database_url` | DATABASE_URL with `postgresql+asyncpg://` prefix guaranteed | `db/session.py` → `init_db()` |
| `sync_database_url` | DATABASE_URL or migration URL with synchronous driver prefix | Alembic migration runner |
| `r2_endpoint` | Explicit R2 endpoint URL, or one computed from account ID | `infrastructure/storage_client.py` |
| `cors_origins` | `ALLOWED_ORIGINS` string split into a list | `main.py` CORS middleware |

### `validate_critical_secrets()`

Called during application startup by `events.py`. Checks that:
- `SUPABASE_URL` starts with `https://`
- `SUPABASE_JWT_SECRET` is ≥ 32 characters
- `HMAC_SIGNING_SECRET` is ≥ 32 characters
- `DATABASE_URL`, `REDIS_URL`, `GEMINI_API_KEY`, `ENCRYPTION_KEY` are all non-empty

If any check fails, it raises a `ValueError` with a bullet-pointed list of every problem — so the developer can fix them all in one pass instead of playing whack-a-mole.

### The `settings` singleton

At the bottom of the file: `settings = Settings()`. This single instance is imported by every other module. Pydantic reads the environment once, validates everything, and the result is immutable for the lifetime of the process.

---

## `constants.py` — The Rule Book

### What it does

Defines **every magic number, threshold, TTL, cost value, cron schedule, file-size limit, and pricing constant** used anywhere in the application. Nothing is hard-coded in business logic — every value traces back to this file.

### Why it exists

When you need to change the AI rate limit from 10 to 15 requests per minute, you change it in **one place** and every module that references `RATE_LIMIT_MAX_AI_REQUESTS` picks it up. This also makes code review easier — reviewers can audit all thresholds by reading one file.

### Constant groups

#### Cache TTL values (seconds)

| Constant | Value | Rationale |
|---|---|---|
| `CACHE_TTL_SCHOOL_CONFIG` | 3600 (1 hr) | School settings change rarely — admin-level changes only |
| `CACHE_TTL_USER_PROFILE` | 1800 (30 min) | User info changes occasionally |
| `CACHE_TTL_MODULE_SETTINGS` | 3600 (1 hr) | Module config tied to subscription, changes rarely |
| `CACHE_TTL_RATE_LIMIT_BUCKET` | 60 (1 min) | Rate limit windows need real-time accuracy |
| `CACHE_TTL_AI_QUOTA` | 300 (5 min) | Periodic check sufficient for monthly quotas |
| `CACHE_TTL_STUDENT_LIST` | 900 (15 min) | Semi-static between enrolment periods |
| `CACHE_TTL_FEATURE_FLAGS` | 1800 (30 min) | Feature flags don't flip often |

#### AI quota defaults

| Constant | Value | Purpose |
|---|---|---|
| `DEFAULT_AI_CREDITS_MONTHLY` | 1000 | Free-tier credit allocation per school |
| `DEFAULT_AI_REQUESTS_PER_MINUTE` | 5 | Per-school AI request throttle |
| `DEFAULT_MONTHLY_LIMIT_USD` | $100.00 | Max AI spend per school per month |
| `AI_COST_SAFETY_MARGIN` | 0.20 (20%) | Buffer on cost estimates — AI providers vary in token counting |

#### Alert thresholds (percent of quota)

Progressive warning system so schools get advance notice before being cut off:
- `USAGE_ALERT_THRESHOLD_PCT` = 80% → Send email alert to admin
- `USAGE_WARNING_THRESHOLD_PCT` = 90% → Escalate warning
- `USAGE_CRITICAL_THRESHOLD_PCT` = 95% → Block new AI requests

#### Rate limiting

| Constant | Value | Scope |
|---|---|---|
| `RATE_LIMIT_WINDOW_SECONDS` | 60 | All rate-limit windows are 1 minute |
| `RATE_LIMIT_MAX_REQUESTS` | 100 | General API requests per school per minute |
| `RATE_LIMIT_MAX_AI_REQUESTS` | 10 | AI-specific requests per school per minute |
| `RATE_LIMIT_MAX_FILE_UPLOADS` | 20 | File uploads per minute |
| `RATE_LIMIT_AUTH_MAX_REQUESTS` | 5 | Auth endpoints per minute per IP |

#### Circuit breaker

| Constant | Value | Purpose |
|---|---|---|
| `CIRCUIT_BREAKER_PANIC_THRESHOLD_USD` | $50.00 | Trip if this amount is spent in the rolling window |
| `CIRCUIT_BREAKER_WINDOW_SECONDS` | 300 (5 min) | Rolling spend monitoring window |
| `CIRCUIT_BREAKER_RECOVERY_SECONDS` | 600 (10 min) | Auto-recovery delay after trip |
| `CIRCUIT_BREAKER_FAILURE_THRESHOLD` | 5 | Consecutive API failures before opening |
| `CIRCUIT_BREAKER_SUCCESS_THRESHOLD` | 3 | Consecutive successes to fully reset |

#### Pagination, file uploads, Gemini pricing, partitions, audit, HMAC, cron schedules, misc

All follow the same pattern — a named constant with a comment explaining the value. The Gemini pricing section includes per-1K-token costs for both flash and pro models, last verified date, and a note to update when Google publishes new pricing.

#### Background job schedules (cron expressions)

| Constant | Schedule | What it does |
|---|---|---|
| `CRON_SYNC_REDIS_TO_DB` | Every hour | Flush Redis counters to PostgreSQL |
| `CRON_RESET_MONTHLY_QUOTAS` | 1st of month, midnight | Reset all schools' AI credit counters |
| `CRON_CREATE_PARTITIONS` | 25th of month, 02:00 | Pre-create next month's table partitions |
| `CRON_CLEANUP_SESSIONS` | Daily at 03:00 | Purge expired sessions |
| `CRON_ROTATE_KEYS` | Quarterly | Rotate encryption keys |

---

## `events.py` — Application Lifecycle Manager

### What it does

Defines a single `lifespan` async context manager that FastAPI calls at startup and shutdown. It is the **orchestrator** — it calls into `db/session.py` and `infrastructure/redis_client.py` to initialise resources, but does not own any resource state itself.

### Why it exists

FastAPI needs one place to wire up all infrastructure connections. Without this file, the database engine, Redis connection, and Sentry SDK would either be initialised lazily (risky — first request pays the cost and may timeout) or scattered across unrelated modules.

### Functions

#### `check_redis_health(redis_client)`

- **Purpose**: Sends a `PING` command to the given Redis client and expects `PONG`.
- **Returns**: `True` if Redis is reachable, `False` otherwise.
- **Used by**: The `lifespan` function during startup to verify Redis is alive before accepting traffic.
- **Why it is here and not in `redis_client.py`**: This operates on the raw `redis.asyncio.Redis` object before it has been wrapped in the `RedisClient` class. It is a startup-only concern.

#### `lifespan(app)`

This is the core of the file. It is an `@asynccontextmanager` that runs in two phases:

**Startup (before `yield`)**:

| Step | What happens | Failure behaviour |
|---|---|---|
| 1. Logging | Calls `setup_logging()` from `core/logging.py` | Cannot fail |
| 2. Config validation | Calls `settings.validate_critical_secrets()` | Crashes with a `ValueError` listing all missing secrets |
| 3. Database | Calls `init_db()` from `db/session.py`, then `check_db_health()` | Crashes with `RuntimeError` or `SystemExit` |
| 4. Redis | Creates a `redis.asyncio.from_url()` client, pings it, then calls `set_redis_client()` to register with the infrastructure layer | Crashes with `RuntimeError` |
| 5. Sentry | If `SENTRY_DSN` is configured, initialises the Sentry SDK with FastAPI + SQLAlchemy integrations | **Non-fatal** — logs a warning and continues |

After all five steps, it logs startup elapsed time and `yield`s control to FastAPI.

**Shutdown (after `yield`)**:

| Step | What happens |
|---|---|
| 1. Redis | Calls `raw_redis.aclose()` then `clear_redis_client()` to clean up the global reference |
| 2. Database | Calls `close_db()` from `db/session.py` — disposes the connection pool and resets module-level state |
| 3. Sentry | Flushes the Sentry event queue (best-effort, 5-second timeout) |

### Integration map

```
events.py
  ├── calls → db/session.init_db()          (creates engine + session factory)
  ├── calls → db/session.check_db_health()   (SELECT 1 after init)
  ├── calls → db/session.close_db()          (shutdown)
  ├── calls → redis_client.set_redis_client() (registers raw client)
  ├── calls → redis_client.clear_redis_client() (shutdown cleanup)
  ├── calls → config.settings                (reads all connection params)
  └── calls → logging.setup_logging()        (first thing at startup)
```

---

## `exceptions.py` — Business Exception Hierarchy

### What it does

Defines a complete tree of exception classes, each carrying an HTTP status code, a machine-readable error code, a user-safe message, and an internal `details` dict for logging. Every exception in the application descends from `AcadionAIException`.

### Why it exists

Without typed exceptions, error handling devolves into string matching and inconsistent HTTP codes. This hierarchy lets you:
- `raise ModuleNotEnabledError(module_name="finance", school_plan="basic")` in any layer and know the client gets a `403` with error code `MODULE_NOT_ENABLED`.
- Catch broad categories (e.g., `except AuthenticationError`) in middleware while allowing specific catches (e.g., `except TokenExpiredError`) in dependency code.
- Keep internal details (like raw SQL error messages) out of the API response while still logging them.

### `AcadionAIException` (base class)

Every custom exception inherits from this. It carries four attributes:

| Attribute | Type | Purpose |
|---|---|---|
| `message` | `str` | Human-readable, **safe to return to the client** |
| `status_code` | `int` | HTTP status code (401, 403, 404, 429, etc.) |
| `error_code` | `str` | Machine-readable identifier (e.g., `"QUOTA_EXCEEDED"`) |
| `details` | `dict` | Internal context for logging — **never** sent to the client |

#### Serialisation methods

| Method | Returns | Used by |
|---|---|---|
| `to_dict()` | JSON-serialisable dict with `error`, `message`, `status_code`, `timestamp` | Exception handlers in `main.py` |
| `to_http_exception()` | A FastAPI `HTTPException` | Can be raised inside route handlers |
| `to_json_response()` | A FastAPI `JSONResponse` | Used by the global exception handler middleware |

### Exception tree

#### Authentication errors (HTTP 401)

| Class | Error code | When it is raised |
|---|---|---|
| `AuthenticationError` | `AUTHENTICATION_FAILED` | Base for all auth failures. Raised when JWT is missing critical claims. |
| `InvalidTokenError` | `INVALID_TOKEN` | JWT signature invalid or token malformed. Raised by `security.verify_supabase_jwt()`. |
| `TokenExpiredError` | `TOKEN_EXPIRED` | JWT `exp` claim is in the past. Raised by `security.verify_supabase_jwt()`. |

#### Authorisation errors (HTTP 403)

| Class | Error code | Constructor params | When it is raised |
|---|---|---|---|
| `AuthorizationError` | `AUTHORIZATION_FAILED` | — | Base for all permission failures |
| `UnauthorizedSchoolAccessError` | `UNAUTHORIZED_SCHOOL_ACCESS` | — | Cross-school data access attempt. Message is intentionally vague to not reveal that the resource exists elsewhere. |
| `InsufficientPermissionsError` | `INSUFFICIENT_PERMISSIONS` | `required_role`, `user_role` | Role check failed. Raised by `dependencies/auth.require_role()`. |
| `ModuleNotEnabledError` | `MODULE_NOT_ENABLED` | `module_name`, `school_plan` | School hasn't subscribed to the module. Raised by `dependencies/module_guard.require_module()`. |
| `FeatureNotEnabledError` | `FEATURE_NOT_ENABLED` | `feature_name`, `required_plan` | Feature flag is disabled. Raised by `dependencies/ai_guard.ai_quota_guard()`. |

#### Quota and rate errors

| Class | HTTP | Error code | Constructor params | When it is raised |
|---|---|---|---|---|
| `QuotaExceededError` | 402 | `QUOTA_EXCEEDED` | `current_usage`, `monthly_limit`, `reset_date` | School's monthly AI budget is exhausted. Raised by AI service layer. |
| `RateLimitExceededError` | 429 | `RATE_LIMIT_EXCEEDED` | `retry_after` (seconds) | Too many requests in the sliding window. Raised by `dependencies/ai_guard._check_rate_limit()`. Also exposes `retry_after` attribute for the `Retry-After` HTTP header. |
| `CircuitBreakerOpenError` | 503 | `CIRCUIT_BREAKER_OPEN` | `recovery_seconds` | Global emergency AI shutdown is active. Raised by `dependencies/ai_guard._check_circuit_breaker()`. |

#### Resource errors (HTTP 404, 409, 422)

| Class | HTTP | Error code | When it is raised |
|---|---|---|---|
| `ResourceNotFoundError` | 404 | `RESOURCE_NOT_FOUND` | Generic not-found base |
| `SchoolNotFoundError` | 404 | `RESOURCE_NOT_FOUND` | School ID from JWT doesn't match any row. Raised by `module_guard._load_school_config_from_db()`. |
| `StudentNotFoundError` | 404 | `RESOURCE_NOT_FOUND` | Student lookup failed. Raised by service/repository layer. |
| `TeacherNotFoundError` | 404 | `RESOURCE_NOT_FOUND` | Teacher lookup failed. Raised by service/repository layer. |
| `InvalidDataError` | 422 | `INVALID_DATA` | Request body/query failed validation beyond Pydantic. Accepts optional `field_errors` dict. |
| `DuplicateResourceError` | 409 | `DUPLICATE_RESOURCE` | Attempting to create a resource that already exists (e.g., duplicate student admission number). |

#### Infrastructure errors (HTTP 500, 502)

| Class | HTTP | Error code | When it is raised |
|---|---|---|---|
| `ExternalServiceError` | 502 | `EXTERNAL_SERVICE_ERROR` | Third-party API (Gemini, R2, etc.) failed. Accepts `service_name`. |
| `DatabaseError` | 500 | `DATABASE_ERROR` | Database operation failed. Never exposes raw SQL — the message is always generic. |
| `CacheError` | 500 | `CACHE_ERROR` | Redis failure. The app should degrade gracefully rather than crash. |
| `EncryptionError` | 500 | `ENCRYPTION_ERROR` | Fernet encryption/decryption failed (wrong key, corrupted data). |
| `PaymentWebhookVerificationError` | 400 | `PAYMENT_WEBHOOK_VERIFICATION_FAILED` | Razorpay webhook signature check failed. |
| `AuditLogError` | 500 | `AUDIT_LOG_ERROR` | Failed to write an audit log entry. Non-fatal but logged. |

---

## `logging.py` — Structured Logging

### What it does

Configures the Python `logging` system with two modes: JSON-formatted output for production (consumed by Render log aggregation and Sentry) and human-readable console output for local development. It also provides per-request context injection using `contextvars`, so every log line automatically includes `school_id`, `user_id`, and `request_id` without the developer having to pass them manually.

### Why it exists

In a multi-tenant system serving 15 schools, a raw log line like `"Invoice created"` is useless. You need to know **which school**, **which user**, and **which request** produced it. This module solves that by injecting context automatically.

### Context variables

Three async-safe context variables are defined at module level:

| Variable | Purpose | Set by | Cleared by |
|---|---|---|---|
| `_school_id_ctx` | Currently authenticated school | Middleware in `main.py` | Middleware in `main.py` |
| `_user_id_ctx` | Currently authenticated user | Middleware in `main.py` | Middleware in `main.py` |
| `_request_id_ctx` | Unique request trace ID | Middleware in `main.py` | Middleware in `main.py` |

### Functions

#### `set_request_context(*, school_id, user_id, request_id)`

- **Purpose**: Populates the context variables at the start of every HTTP request.
- **Called by**: The logging middleware in `main.py`, after extracting the JWT (lightweight unverified decode).
- **Why it matters**: Once set, every `logger.info(...)` call in any downstream function — service, repository, dependency — automatically includes these values in the JSON output.

#### `clear_request_context()`

- **Purpose**: Resets all three context variables to empty strings.
- **Called by**: The logging middleware in `main.py`, in the `finally` block after the response is sent.
- **Why it matters**: Prevents context from one request leaking into the next in async environments.

#### `get_school_id_ctx()`, `get_user_id_ctx()`, `get_request_id_ctx()`

- **Purpose**: Read the current value of each context variable.
- **Used by**: The `JSONFormatter` class, and any module that needs the current school/user/request context outside of a log call.

#### `JSONFormatter` (class)

- **Purpose**: A custom `logging.Formatter` that emits every log record as a single-line JSON object.
- **Fields emitted**: `timestamp`, `level`, `message`, `module`, `function`, `line`, `school_id`, `user_id`, `request_id`, `exception` (if present), plus any extra keys passed to the logger.
- **Used in**: Production environments. Render and Sentry consume structured JSON logs.

#### `setup_logging(*, log_level, json_output)`

- **Purpose**: Configures the root Python logger. Called **once** at application startup by `events.py`.
- **Behaviour**: Clears existing handlers (prevents duplicates on reload), adds a `StreamHandler` to stdout, applies either `JSONFormatter` (production) or a simple human-readable format (development). Silences noisy third-party loggers (boto3, urllib3, httpcore, asyncio). Keeps SQLAlchemy engine logs at WARNING unless debug mode is active.
- **Idempotent**: Uses a `_logging_configured` flag so calling it twice is harmless.

#### `get_logger(name)`

- **Purpose**: Returns a named `logging.Logger` instance.
- **Used by**: Every module in the application. The convention is `logger = get_logger(__name__)` at module level.
- **Why not just `logging.getLogger`**: This is a thin wrapper today, but provides a hook point if we ever need to add custom behaviour (e.g., Sentry breadcrumbs) without changing every module.

#### Masking functions

| Function | Input → Output | When to use |
|---|---|---|
| `mask_email(email)` | `user@example.com` → `u***@example.com` | Before logging any email address |
| `mask_phone(phone)` | `9876543210` → `***3210` | Before logging any phone number |
| `mask_aadhaar(aadhaar)` | `123456789012` → `****9012` | Before logging any Aadhaar number |
| `mask_credit_card(card)` | `4111111111111111` → `****1111` | Before logging any card number |
| `mask_sensitive_data(value, data_type)` | Dispatches to the correct masker based on `data_type` | Generic entry point when the data type is dynamic |

These exist because Indian data protection regulations require that PII never appears in log files. Use them whenever logging user data.

#### `log_request(logger, method, path, status_code, duration_ms, **extra)`

- **Purpose**: Emits a structured log entry specifically for HTTP requests.
- **Called by**: The logging middleware in `main.py` after every request completes.
- **Output format**: `GET /api/students - 200 - 45ms` in human-readable mode, or a JSON object with `http_method`, `http_path`, `http_status`, `duration_ms` fields.

---

## `security.py` — The Fortress Guards

### What it does

Provides all cryptographic and authentication utilities used throughout the application: JWT verification, Fernet encryption for PII, HMAC signing for tamper-proof requests, password hashing, and secure random generation.

### Why it exists

Security logic must be centralised so it can be audited in one place. If JWT verification were scattered across three files, a bug in one copy could go unnoticed. This file is the single point of truth for all cryptographic operations.

### Password hashing

#### `hash_password(plain_password)`

- **Purpose**: Hash a plain-text password using bcrypt.
- **Used by**: User registration flows (if Supabase Auth is insufficient for a specific use case).
- **Why bcrypt**: Intentionally slow, making brute-force attacks computationally expensive.

#### `verify_password(plain_password, hashed_password)`

- **Purpose**: Check a plain-text password against a stored bcrypt hash.
- **Used by**: Login flows that bypass Supabase Auth.
- **Returns**: `True` if the password matches.

### JWT verification

#### `verify_supabase_jwt(token)`

- **Purpose**: Decode and verify a JWT issued by Supabase Auth using the HS256 algorithm and the project's JWT secret.
- **Called by**: `dependencies/auth.get_current_user()` on every authenticated request.
- **Returns**: The full decoded payload dict (containing `sub`, `email`, `app_metadata`, `exp`, etc.).
- **Raises**: `TokenExpiredError` if the `exp` claim is in the past; `InvalidTokenError` if the signature is wrong or the token is malformed.
- **Security note**: Audience verification is disabled (`verify_aud: False`) because Supabase does not always set the `aud` claim consistently.

#### `decode_jwt_unverified(token)`

- **Purpose**: Decode a JWT **without verifying the signature**.
- **Called by**: The logging middleware in `main.py` to extract `school_id` and `user_id` for log context on every request — including public endpoints.
- **Why unverified**: Full verification happens later in the dependency chain. The middleware only needs the claims for logging, and doing full verification on every request (including health checks) would be wasteful.
- **Returns**: Decoded claims dict, or an empty dict if the token is invalid.

#### `extract_user_claims(payload)`

- **Purpose**: Normalise the nested Supabase JWT payload into a flat dict used by the rest of the application.
- **Called by**: `dependencies/auth.get_current_user()` after `verify_supabase_jwt()`.
- **Input**: Raw JWT payload with nested `app_metadata` and `user_metadata`.
- **Output**: Flat dict with `user_id`, `email`, `school_id`, `role`, `is_active`, `exp`.
- **Critical detail**: `school_id` is extracted from `app_metadata.school_id` — this is set by Supabase server-side and **cannot be manipulated by the user**. This is the foundation of multi-tenant isolation.

### Fernet encryption (PII protection)

#### `_get_fernet()` (internal)

- **Purpose**: Instantiate a `Fernet` object from the configured `ENCRYPTION_KEY`.
- **Why internal**: Only called by the encrypt/decrypt functions below. Raises `EncryptionError` if the key format is invalid.

#### `encrypt_sensitive_data(plain_text)`

- **Purpose**: Encrypt a plain-text string (e.g., an Aadhaar number) using Fernet symmetric encryption.
- **Used by**: Any service that persists PII to the database.
- **Returns**: URL-safe base64 encoded cipher text.
- **Why Fernet**: Provides authenticated encryption (AES-128-CBC + HMAC-SHA256). Tampering with the cipher text is detected.

#### `decrypt_sensitive_data(cipher_text)`

- **Purpose**: Reverse the encryption and recover the original plain text.
- **Used by**: Any service that needs to display or process stored PII.
- **Raises**: `EncryptionError` if the key is wrong, data is tampered, or the cipher text is malformed.

#### `mask_aadhaar(aadhaar)`

- **Purpose**: Mask an Aadhaar number showing only the last 4 digits.
- **Used by**: Any place where Aadhaar needs to be displayed in a UI or logged.
- **Note**: There is also a `mask_aadhaar` in `logging.py` — the one here is a convenience function for non-logging contexts.

### HMAC signing (request integrity)

#### `generate_hmac_signature(data, timestamp)`

- **Purpose**: Create a tamper-proof HMAC-SHA256 signature for a string payload, incorporating a timestamp for freshness.
- **Used by**: Before making expensive AI operations, the caller signs the request to prove it hasn't been tampered with during internal processing.
- **Returns**: A tuple of `(hex_signature, timestamp)`.
- **Why timestamp**: Prevents replay attacks. A signature is only valid for `HMAC_SIGNATURE_MAX_AGE_SECONDS` (60s by default).

#### `verify_hmac_signature(data, timestamp, provided_signature, max_age)`

- **Purpose**: Verify that an HMAC signature is valid and fresh.
- **Checks performed**:
  1. The timestamp is not older than `max_age` seconds (replay protection).
  2. The signature matches the expected value.
  3. Uses `hmac.compare_digest()` for constant-time comparison (prevents timing attacks).
- **Returns**: `True` if valid and fresh, `False` otherwise.

### Utility helpers

#### `generate_secure_key(length)`

- **Purpose**: Generate a cryptographically secure random hex key.
- **Used by**: Key rotation workers, one-time token generation.

#### `generate_request_id()`

- **Purpose**: Generate a short, unique URL-safe base64 request identifier (16 bytes).
- **Used by**: The logging middleware in `main.py` when no `X-Request-ID` header is provided.

---

## `__init__.py`

A docstring-only file that documents the core package's purpose and provides example imports. No code or logic — purely for developer orientation.

---

## How these files work together

```
                    ┌─────────────────────────────────────────────┐
                    │              main.py (FastAPI app)           │
                    │  Uses: lifespan, settings, exceptions,      │
                    │        logging middleware, security          │
                    └───────────────────┬─────────────────────────┘
                                        │
                         calls lifespan(app)
                                        │
                    ┌───────────────────▼─────────────────────────┐
                    │              events.py                       │
                    │  Startup: config → logging → DB → Redis     │
                    │  Shutdown: Redis → DB → Sentry flush        │
                    └───────────────────┬─────────────────────────┘
                                        │
            ┌───────────────────────────┼──────────────────────────┐
            │                           │                          │
   ┌────────▼────────┐    ┌────────────▼───────────┐   ┌─────────▼─────────┐
   │   config.py     │    │   db/session.py        │   │ redis_client.py   │
   │   (settings)    │    │   (init_db, close_db)  │   │ (set_redis_client)│
   └────────┬────────┘    └────────────────────────┘   └───────────────────┘
            │
   Used by EVERYTHING:
   security.py, logging.py, events.py,
   db/session.py, dependencies/*,
   services/*, repositories/*
```

Every request then flows through:
1. **Middleware** (in `main.py`): Uses `security.decode_jwt_unverified()` + `logging.set_request_context()` for tracing
2. **Dependencies** (in `dependencies/`): Use `security.verify_supabase_jwt()` + `security.extract_user_claims()` for authentication
3. **Services/Repositories**: Use `config.settings` for thresholds, `constants.*` for limits, `exceptions.*` for error handling, `logging.get_logger()` for tracing
