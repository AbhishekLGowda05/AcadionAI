# Auth Module — Complete Technical Documentation

> **Module path:** `app/modules/auth/`  
> **Router prefix:** `/api/v1/auth`  
> **Total endpoints:** 13  
> **Status:** Production-ready  

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Directory Structure](#directory-structure)
3. [Design Principles & Invariants](#design-principles--invariants)
4. [Schemas (API Contracts)](#schemas-api-contracts)
5. [Service Layer](#service-layer)
6. [API Router (Endpoints)](#api-router-endpoints)
7. [Authentication Flow](#authentication-flow)
8. [Password Reset Flow (OTP)](#password-reset-flow-otp)
9. [User Provisioning](#user-provisioning)
10. [Bulk Import System](#bulk-import-system)
11. [Security Architecture](#security-architecture)
12. [Error Handling Strategy](#error-handling-strategy)
13. [Transaction & Commit Strategy](#transaction--commit-strategy)
14. [Compensating Actions](#compensating-actions)
15. [Rate Limiting](#rate-limiting)
16. [Caching Strategy](#caching-strategy)
17. [Dependencies & Infrastructure](#dependencies--infrastructure)
18. [Configuration Requirements](#configuration-requirements)
19. [Router Registration](#router-registration)
20. [Monitoring & Audit Trail](#monitoring--audit-trail)
21. [Known Lint Warnings](#known-lint-warnings)
22. [Testing Strategy](#testing-strategy)

---

## Architecture Overview

The Auth module implements **all authentication, session management, and user provisioning** for the AcadionAI ERP platform. It follows the established **Repository → Service → API** layered architecture:

```
┌─────────────────────────────────────────────────────┐
│                  FastAPI Router                       │
│         (auth_router.py — 13 endpoints)              │
├─────────────────────────────────────────────────────┤
│                  AuthService                          │
│       (auth_service.py — business logic)             │
├─────────────┬──────────────┬────────────────────────┤
│ ProfileRepo │  RoleRepo    │  AuditRepo  │ SchoolRepo│
├─────────────┴──────────────┴────────────────────────┤
│            PostgreSQL (via SQLAlchemy 2.0)            │
├─────────────────────────────────────────────────────┤
│       Supabase GoTrue (Auth) — raw httpx calls       │
├──────────────┬──────────────┬───────────────────────┤
│   OTPStore   │  SMSClient   │  RedisClient           │
│  (per-req)   │ (singleton)  │  (per-req)             │
└──────────────┴──────────────┴───────────────────────┘
```

**Key architectural decisions:**

| Decision | Rationale |
|----------|-----------|
| Raw `httpx` calls to Supabase | No Python SDK dependency; full control over error handling and retry logic |
| Dummy email pattern | Supabase GoTrue requires email; we synthesize `{username}.{school_id}@acadion.internal` |
| OTPStore per-request | NOT a singleton; instantiated with the request-scoped `RedisClient` |
| SMSClient singleton | Stateless HTTP client; shared across requests via `app.infrastructure` |
| Repositories share session | All four repos receive the same `AsyncSession` for transactional consistency |

---

## Directory Structure

```
app/modules/auth/
├── __init__.py                  # Package marker
├── README.md                    # This file
├── schemas/
│   ├── __init__.py              # Re-exports all 14 schema classes
│   └── auth_schemas.py          # 8 request + 6 response Pydantic models (231 lines)
├── services/
│   ├── __init__.py              # Exports AuthService
│   └── auth_service.py          # Core business logic (1200 lines)
└── api/
    ├── __init__.py              # Package marker
    └── auth_router.py           # 13 FastAPI endpoints (302 lines)
```

---

## Design Principles & Invariants

### 1. NEVER Expose the Dummy Email

The internal email `{username}.{school_id}@acadion.internal` is a **Supabase implementation detail**. It must **never** appear in:

- API response bodies
- Error messages returned to clients
- Application log lines (use `identifier[:8]` or `user_id[:8]` for truncated logging)
- OpenAPI documentation / schema definitions

**Enforcement:** No schema in `auth_schemas.py` contains a field named `email`. The `AuthUserInfo` and `MeResponse` models expose `username` (derived from the dummy email) instead.

### 2. No User Enumeration

All operations that could reveal whether a user exists (forgot-password, OTP verification) return **identical responses** regardless of whether the user was found. The `ForgotPasswordResponse` returns `{"message": "If an account ..."}` in all cases.

### 3. Multi-Tenant Isolation

Every database query includes a `school_id` filter. Users can only:
- Log in to their own school (`school_id` mismatch → "Invalid credentials")
- Reset passwords for users in their own school
- View bulk import jobs for their own school

### 4. Profile Has No Username Column

The `profiles` table has no `username` field. Username is **derived** from the Supabase user's email (dummy email pattern) at runtime via `_extract_username_from_dummy()`.

### 5. Transaction Ownership

| Layer | Responsibility |
|-------|---------------|
| Repositories | `flush()` only — make data visible within transaction |
| AuthService | `commit()` / `rollback()` — owns transaction boundaries |
| ProfileService | `commit()` internally (when called for `create_user_with_auth`) |

---

## Schemas (API Contracts)

**File:** `schemas/auth_schemas.py` (231 lines)

All request schemas enforce `extra="forbid"` to reject unknown fields.

### Request Schemas

| Schema | Fields | Validation |
|--------|--------|------------|
| `LoginRequest` | `username`, `school_id`, `password` | username: `^[a-z0-9_]+$`, 3-50 chars; password: min 8 |
| `RefreshRequest` | `refresh_token` | Required string |
| `ForgotPasswordRequest` | `username`, `school_id` | Same username pattern as login |
| `VerifyOTPRequest` | `username`, `school_id`, `otp_code` | otp_code: exactly 6 digits `^\d{6}$` |
| `ResetPasswordRequest` | `reset_token`, `new_password` | password: min 8 |
| `ChangePasswordRequest` | `current_password`, `new_password` | min 8 each; model_validator ensures `current ≠ new` |
| `PrincipalSignupRequest` | `username`, `password`, `first_name`, `last_name`, `phone_number`, `school_name`, `board`, `address` | phone: `^\+\d{10,15}$`; same username/password rules |
| `AdminResetPasswordRequest` | `target_user_id`, `new_password` | target_user_id: UUID string; password: min 8 |

### Response Schemas

| Schema | Fields | Notes |
|--------|--------|-------|
| `TokenPair` | `access_token`, `refresh_token`, `expires_in` | Standard JWT pair |
| `AuthUserInfo` | `user_id`, `username`, `first_name`, `last_name`, `role`, `school_id`, `is_active` | NO email field |
| `LoginResponse` | `token: TokenPair`, `user: AuthUserInfo` | Composite response |
| `MeResponse` | `user_id`, `username`, `first_name`, `last_name`, `role`, `school_id`, `is_active`, `phone_number`, `profile_picture_url` | Cached 300s |
| `ForgotPasswordResponse` | `message` | Always same text (anti-enumeration) |
| `VerifyOTPResponse` | `reset_token`, `expires_in_seconds` | Token: `token_urlsafe(32)`; TTL: 900s |

---

## Service Layer

**File:** `services/auth_service.py` (1200 lines)

### AuthService Class

**Constructor:**

```python
AuthService(
    db: AsyncSession,       # Request-scoped DB session
    redis: RedisClient,     # Request-scoped Redis wrapper
    sms_client: SMSClient,  # Singleton SMS gateway
    otp_store: OTPStore,    # Per-request, wraps redis
)
```

Internally creates repositories sharing the same session:
- `ProfileRepository(db)`
- `RoleRepository(db)`
- `AuditRepository(db)`
- `SchoolRepository(db)`

### Helper Methods

| Method | Purpose |
|--------|---------|
| `_build_identifier(username, school_id)` | Build rate-limit key: `"{username}.{school_id}"` |
| `_build_dummy_email(username, school_id)` | Build Supabase email: `"{username}.{school_id}@acadion.internal"` |
| `_extract_username_from_dummy(dummy_email)` | Reverse: extract `username` from dummy email |
| `_utcnow()` | UTC-aware datetime factory |

### Supabase Admin Helpers

All helpers use **inline `import httpx`** (lazy import to avoid top-level dependency):

| Method | Supabase Endpoint | Returns |
|--------|-------------------|---------|
| `_supabase_sign_in(email, password)` | `POST /auth/v1/token?grant_type=password` | `dict` (tokens + user) |
| `_supabase_refresh(refresh_token)` | `POST /auth/v1/token?grant_type=refresh_token` | `dict` (new tokens) |
| `_supabase_create_user(email, password)` | `POST /auth/v1/admin/users` | `str` (user UUID) |
| `_supabase_delete_user(user_id)` | `DELETE /auth/v1/admin/users/{id}` | `None` (compensating action) |
| `_supabase_update_password(user_id, password)` | `PUT /auth/v1/admin/users/{id}` | `None` |
| `_supabase_sign_out(user_id)` | `POST /auth/v1/logout` + fallback `PUT admin/users/{id}` | `None` |
| `_supabase_lookup_user_by_email(email)` | `POST /auth/v1/admin/generate_link` | `str \| None` (user UUID) |

### Business Methods

| Method | Returns | Auth Required | Description |
|--------|---------|---------------|-------------|
| `login(request, ip, request_id)` | `LoginResponse` | No | Authenticate + brute-force protection |
| `logout(current_user, ip, request_id)` | `None` | JWT | Invalidate sessions + clear cache |
| `get_me(current_user)` | `MeResponse` | JWT | Profile with Redis cache (300s TTL) |
| `refresh_token(request)` | `TokenPair` | No | Exchange refresh → new pair |
| `forgot_password(request, ip)` | `ForgotPasswordResponse` | No | Send OTP via SMS |
| `verify_otp(request)` | `VerifyOTPResponse` | No | Verify OTP → issue reset token |
| `reset_password(request, ip, request_id)` | `None` | No (reset token) | Consume token + set password |
| `change_password(request, user, ip, request_id)` | `None` | JWT | Re-auth + change password |
| `admin_reset_user_password(request, user, ip, request_id)` | `None` | Admin | Reset another user's password |
| `principal_signup(request, ip, request_id)` | `LoginResponse` | No | Atomic school + user + auto-login |
| `create_single_user(request, user, ip, request_id)` | `ProfileResponse` | Admin | Delegate to ProfileService |
| `start_bulk_import(request, user, ip, request_id)` | `BulkImportJobResponse` | Admin | Queue background job |
| `get_bulk_import_status(job_id, user)` | `BulkImportStatusResponse` | Admin | Poll Redis for progress |

### Module-Level Function

```python
async def _process_bulk_import_job(job_id, request_data, school_id) -> None
```

Background worker for bulk imports. Creates its **own** `AsyncSession` via `async_session_maker()` (never reuses the request-scoped session). Processes records in configurable batches with rate limiting between batches.

---

## API Router (Endpoints)

**File:** `api/auth_router.py` (302 lines)

### Endpoint Table

| # | Method | Path | Auth | Status | Response Model |
|---|--------|------|------|--------|----------------|
| 1 | POST | `/auth/login` | None | 200 | `LoginResponse` |
| 2 | POST | `/auth/refresh` | None | 200 | `TokenPair` |
| 3 | POST | `/auth/signup/principal` | None | 201 | `LoginResponse` |
| 4 | POST | `/auth/forgot-password` | None | 200 | `ForgotPasswordResponse` |
| 5 | POST | `/auth/verify-otp` | None | 200 | `VerifyOTPResponse` |
| 6 | POST | `/auth/reset-password` | None | 204 | None |
| 7 | POST | `/auth/logout` | JWT | 204 | None |
| 8 | GET | `/auth/me` | JWT | 200 | `MeResponse` |
| 9 | POST | `/auth/change-password` | JWT | 204 | None |
| 10 | POST | `/auth/admin/reset-password` | Admin | 204 | None |
| 11 | POST | `/auth/admin/users` | Admin | 201 | `ProfileResponse` |
| 12 | POST | `/auth/admin/users/bulk-import` | Admin | 202 | `BulkImportJobResponse` |
| 13 | GET | `/auth/admin/users/bulk-import/{job_id}` | Admin | 200 | `BulkImportStatusResponse` |

### Router Dependencies

```python
# Per-request AuthService factory
async def _get_auth_service(redis, db) -> AuthService:
    otp_store = OTPStore(redis)  # Fresh OTPStore per request
    return AuthService(db, redis, sms_client_singleton, otp_store)

# Reusable admin guard
_admin = Depends(require_role(["admin"]))
```

### Request Context Extraction

```python
def _extract_request_context(request: Request) -> tuple[str, str]:
    ip_address = request.client.host if request.client else "unknown"
    request_id = request.headers.get("X-Request-ID") or generate_request_id()
    return ip_address, request_id
```

---

## Authentication Flow

### Login Flow

```
Client                    Router            AuthService           Supabase       DB
  │── POST /auth/login ──→│                      │                   │            │
  │                        │── login() ──────────→│                   │            │
  │                        │                      │── count_failed ──→│            │
  │                        │                      │←── count ─────────│            │
  │                        │                      │   [if ≥5: 401]    │            │
  │                        │                      │── sign_in ───────→│            │
  │                        │                      │←── tokens+user ───│            │
  │                        │                      │── get_profile ───→│            │←
  │                        │                      │←── profile ───────│            │
  │                        │                      │   [inactive: 401] │            │
  │                        │                      │   [wrong school:  │            │
  │                        │                      │    401]            │            │
  │                        │                      │── get_user_roles →│            │←
  │                        │                      │←── roles ─────────│            │
  │                        │                      │── log_attempt ───→│            │←
  │                        │                      │── audit log ─────→│            │←
  │                        │                      │── commit ─────────│───────────→│
  │←── LoginResponse ─────│←── LoginResponse ────│                   │            │
```

### Brute-Force Protection

- Window: **15 minutes**
- Threshold: **5 failed attempts** per email+IP combination
- Enforcement: Pre-authentication check via `AuditRepository.count_failed_attempts()`
- On breach: `AuthenticationError("Too many failed login attempts. Try again in 15 minutes.")`

---

## Password Reset Flow (OTP)

### Three-Step Process

```
Step 1: POST /auth/forgot-password
  → Rate-limit checks (per-user, per-school, global)
  → Supabase user lookup via generate_link endpoint
  → Profile phone_number retrieval
  → OTP generation (6-digit, cryptographic)
  → Redis storage (OTPStore.store_otp)
  → SMS delivery (SMSClient.send_otp)
  → Counter increments (regardless of SMS success)
  → ALWAYS returns {"message": "If an account ..."}

Step 2: POST /auth/verify-otp
  → OTPStore.verify_otp (automatic deletion on success)
  → Supabase user lookup for user_id
  → Generate reset_token (token_urlsafe(32))
  → Store in Redis (OTPStore.store_reset_token, 900s TTL)
  → Return {reset_token, expires_in_seconds: 900}

Step 3: POST /auth/reset-password
  → Consume reset token (OTPStore.consume_reset_token — single use)
  → Supabase admin password update
  → Audit log
  → Commit
```

### Rate Limiting Tiers

| Tier | Limit | Scope |
|------|-------|-------|
| Per-user | `SMS_MAX_ATTEMPTS_PER_HOUR` | Per `{username}.{school_id}` identifier |
| Per-school | `SMS_MAX_PER_SCHOOL_PER_DAY` | Per `school_id` |
| Global | `SMS_DAILY_BUDGET_CAP` | Entire platform |

All rate limits are **silently enforced** — the response never indicates which limit was hit.

---

## User Provisioning

### Principal Signup (Atomic)

Creates a complete school + admin user in a single transaction with compensating actions:

```
1. Create school record (SchoolRepository.create_school)
2. flush() — get school_id
3. Create Supabase auth user (_supabase_create_user)
4. Create profile (ProfileRepository.create_profile)
5. Get admin role (RoleRepository.get_role_by_name("admin"))
6. Assign role (RoleRepository.assign_role)
7. commit()
8. Auto-login (self.login())
```

**On failure at any step:**
```python
except Exception:
    await self.db.rollback()  # Undo DB changes
    if supabase_user_created and created_user_id:
        await self._supabase_delete_user(created_user_id)  # Compensating action
    raise
```

### Single User Creation (Admin)

Delegates to `ProfileService.create_user_with_auth()` which internally:
1. Creates Supabase auth user
2. Creates profile + assigns role
3. Commits the transaction
4. Has its own compensating action for Supabase user cleanup

After delegation, AuthService writes an additional audit log entry and commits.

### Bulk Import

1. **Validation:** Check for duplicate usernames within the batch
2. **Job creation:** Generate UUID job_id, store metadata in Redis (86400s TTL)
3. **Scheduling:** Attempt APScheduler first, fallback to `asyncio.get_running_loop().create_task()`
4. **Background processing:** Each record gets its own `AsyncSession` via `async_session_maker()`
5. **Progress tracking:** Redis updated after each batch
6. **Rate limiting:** Configurable sleep between batches (`BULK_IMPORT_RATE_LIMIT_SECONDS`)

---

## Security Architecture

### Authentication Layers

| Endpoint Category | Guard | Implementation |
|-------------------|-------|----------------|
| Public | None | No JWT required |
| Authenticated | `get_current_user` | JWT validation + user extraction |
| Admin | `require_role(["admin"])` | JWT + role check from `user_roles` table |

### Dummy Email Security

```python
# Construction (INTERNAL ONLY)
dummy_email = f"{username}.{school_id}@acadion.internal"

# Extraction (from JWT claims)
username = _extract_username_from_dummy(jwt_email)
# "john_doe.42@acadion.internal" → "john_doe"
```

### Password Security

- Minimum 8 characters enforced at schema level
- Passwords never logged or returned
- Change-password requires re-authentication with current password
- Admin reset does NOT require knowing the target's current password (privilege-based)

### School Isolation

- Admin can only reset passwords for users in **their own school**
- Bulk import jobs are scoped to the admin's school
- `get_bulk_import_status` verifies `school_id` matches

---

## Error Handling Strategy

All errors use the centralized exception classes from `app.core.exceptions`:

| Exception | HTTP | When |
|-----------|------|------|
| `AuthenticationError` | 401 | Invalid credentials, expired OTP, invalid reset token, inactive account |
| `InsufficientPermissionsError` | 403 | Wrong role, cross-school access attempt |
| `ResourceNotFoundError` | 404 | Profile not found, bulk import job not found |
| `InvalidDataError` | 422 | Duplicate usernames in batch, admin role not configured |
| `ExternalServiceError` | 502 | Supabase API failure, network errors |

### Error Message Safety

Error messages are **intentionally vague** to prevent information disclosure:

```python
# ✅ CORRECT — does not reveal whether the user exists
raise AuthenticationError("Invalid credentials.")

# ❌ WRONG — would leak user existence
raise AuthenticationError("Password is wrong for user john_doe.")
```

---

## Transaction & Commit Strategy

```
                                    Commit Points
                                    ─────────────
login()              ───────────── → self.db.commit()  (audit + login attempt)
logout()             ───────────── → self.db.commit()  (audit log)
principal_signup()   ───────────── → self.db.commit()  (school + profile + role)
                     → login()     → self.db.commit()  (login audit — new txn)
create_single_user() → ProfileService.create_user_with_auth()
                     ───────────── → session.commit()  (internal to ProfileService)
                     ───────────── → self.db.commit()  (AuthService audit log)
reset_password()     ───────────── → self.db.commit()  (audit log)
change_password()    ───────────── → self.db.commit()  (audit log)
admin_reset_password() ─────────── → self.db.commit()  (audit log)
```

The `get_db()` dependency manages session lifecycle:
- **On success:** Auto-commits (after endpoint returns)
- **On exception:** Auto-rollbacks
- **Always:** Closes session

AuthService commits explicitly because audit logs must be persisted even if the `get_db` auto-commit isn't reached.

---

## Compensating Actions

When a Supabase user is created but the subsequent DB operation fails:

```python
# Pattern used in principal_signup and ProfileService.create_staff_profile
try:
    supabase_id = await self._supabase_create_user(email, password)
    supabase_user_created = True
    
    # DB operations...
    await self.db.commit()
except Exception:
    await self.db.rollback()
    if supabase_user_created:
        await self._supabase_delete_user(supabase_id)  # Compensating action
    raise
```

**CRITICAL:** If the compensating delete itself fails, a `CRITICAL` log entry is written. This indicates an orphaned Supabase user that must be cleaned up manually.

---

## Rate Limiting

### Brute-Force (Login)

| Dimension | Limit | Window | Storage |
|-----------|-------|--------|---------|
| Per email + IP | 5 attempts | 15 minutes | PostgreSQL (`login_attempts` table) |

### OTP / SMS

| Dimension | Limit | Window | Storage |
|-----------|-------|--------|---------|
| Per identifier | `SMS_MAX_ATTEMPTS_PER_HOUR` | 1 hour | Redis (OTPStore) |
| Per school | `SMS_MAX_PER_SCHOOL_PER_DAY` | 24 hours | Redis (OTPStore) |
| Global | `SMS_DAILY_BUDGET_CAP` | 24 hours | Redis (OTPStore) |

### Bulk Import

| Dimension | Setting | Purpose |
|-----------|---------|---------|
| Batch size | `BULK_IMPORT_BATCH_SIZE` | Records per batch |
| Inter-batch delay | `BULK_IMPORT_RATE_LIMIT_SECONDS` | Pause between batches |

---

## Caching Strategy

| Key Pattern | TTL | Purpose | Invalidation |
|-------------|-----|---------|--------------|
| `user:{user_id}:me` | 300s | `/auth/me` response cache | On logout, password change |
| `bulk_import:{job_id}` | 86400s | Bulk import job metadata | Natural expiry |
| OTP keys | Configured in OTPStore | OTP codes, attempt counters | On verify (consumed) |
| Reset tokens | 900s | Password reset tokens | On consume (single-use) |

---

## Dependencies & Infrastructure

### Per-Request (created by router dependency)

| Dependency | Source | Lifecycle |
|------------|--------|-----------|
| `AsyncSession` | `get_db()` | Request-scoped, auto-close |
| `RedisClient` | `get_redis()` | Request-scoped |
| `OTPStore` | `OTPStore(redis)` | Request-scoped |
| `AuthService` | `_get_auth_service()` | Request-scoped |

### Singleton (shared across requests)

| Dependency | Source | Notes |
|------------|--------|-------|
| `SMSClient` | `app.infrastructure.sms_client` | Module-level singleton |
| `EncryptionService` | `app.infrastructure.encryption_service` | Used by ProfileService |
| `StorageClient` | `app.infrastructure.storage_client` | Used by ProfileService |

### Background Job Dependencies

The `_process_bulk_import_job` function creates its own:
- `AsyncSession` via `async_session_maker()`
- `RedisClient` via `get_raw_redis()`
- Reuses `encryption_service` and `storage_client` singletons

---

## Configuration Requirements

The following `settings` attributes must be configured:

| Setting | Used By | Description |
|---------|---------|-------------|
| `SUPABASE_URL` | All Supabase helpers | Base URL of the Supabase instance |
| `SUPABASE_ANON_KEY` | `_supabase_sign_in`, `_supabase_refresh` | Public anon key |
| `SUPABASE_SERVICE_ROLE_KEY` | Admin helpers | Service role key (privileged) |
| `SMS_MAX_ATTEMPTS_PER_HOUR` | `forgot_password` | Per-user OTP rate limit |
| `SMS_MAX_PER_SCHOOL_PER_DAY` | `forgot_password` | Per-school daily SMS cap |
| `SMS_DAILY_BUDGET_CAP` | `forgot_password` | Platform-wide daily SMS cap |
| `BULK_IMPORT_BATCH_SIZE` | `_process_bulk_import_job` | Records per batch |
| `BULK_IMPORT_RATE_LIMIT_SECONDS` | `_process_bulk_import_job` | Seconds between batches |

---

## Router Registration

The auth router is registered in `app/api/router.py`:

```python
from app.modules.auth.api.auth_router import router as auth_router

api_router = APIRouter()

# Slot 0 — Auth (first to be evaluated)
api_router.include_router(
    auth_router,
    prefix="/v1",
    tags=["Auth"],
)
```

**Full path resolution:**

```
main.py:   app.include_router(api_router, prefix="/api")
router.py: api_router.include_router(auth_router, prefix="/v1")
auth_router.py: router = APIRouter(prefix="/auth", tags=["Auth"])

Result:  /api + /v1 + /auth + /{endpoint} = /api/v1/auth/{endpoint}
```

---

## Monitoring & Audit Trail

### Audit Log Events

| Action | Trigger | Record Table |
|--------|---------|-------------|
| `LOGIN` | Successful login | `login_attempts` |
| `LOGOUT` | User logout | `profiles` |
| `PASSWORD_RESET` | OTP-based reset | `profiles` |
| `PASSWORD_CHANGED` | Authenticated change | `profiles` |
| `ADMIN_PASSWORD_RESET` | Admin resets another user | `profiles` |
| `ADMIN_CREATE_USER` | Single user creation | `profiles` |

### Login Attempts

All login attempts (success + failure) are logged to the `login_attempts` table with:
- `email` (dummy email — for internal correlation only)
- `ip_address`
- `success` (boolean)
- `attempt_time` (UTC)

### Log Safety

Logger calls use **truncated identifiers** to avoid leaking sensitive data:

```python
logger.warning("... user %s ...", user_id[:8])          # ✅ Truncated UUID
logger.warning("... identifier=%s…", identifier[:6])    # ✅ Truncated identifier
logger.error("... phone=****%s", phone[-4:])            # ✅ Masked phone
```

---

## Known Lint Warnings

The following lint warnings are **intentional** and should NOT be "fixed":

| Warning | Location | Reason |
|---------|----------|--------|
| `Unused method argument: request_id` | Multiple methods | API contract stability — reserved for future correlation/tracing |
| `Unused method argument: ip_address` | `forgot_password`, `start_bulk_import` | API contract stability — reserved for future per-IP rate limiting |
| `Import "httpx" could not be resolved` | Supabase helpers | Venv issue — `httpx` is installed but not visible to static analyzer |
| `Import "sqlalchemy.ext.asyncio" could not be resolved` | TYPE_CHECKING block | Same venv issue |

---

## Testing Strategy

> **Note:** Test files are planned but not yet created.

### Recommended Test Structure

```
tests/unit/test_auth/
├── __init__.py
├── conftest.py            # Fixtures: mock DB, Redis, SMSClient, OTPStore
├── test_auth_schemas.py   # Schema validation tests
├── test_auth_service.py   # Service method tests (mocked dependencies)
└── test_auth_router.py    # Endpoint integration tests (TestClient)
```

### Critical Test Scenarios

1. **Login:** Valid credentials, invalid password, wrong school, inactive user, brute-force lockout
2. **Forgot Password:** Valid user, non-existent user (same response), rate limit enforcement
3. **OTP Verification:** Valid OTP, expired OTP, wrong OTP, replay attack
4. **Reset Password:** Valid token, expired token, already-consumed token
5. **Principal Signup:** Successful atomic creation, compensating action on DB failure
6. **Bulk Import:** Duplicate detection, batch processing, progress tracking
7. **Security:** Cross-school access prevention, dummy email non-exposure

---

## Changelog

| Date | Change | Author |
|------|--------|--------|
| 2025-06-12 | Initial auth module creation (Phase 3) | AI-assisted |
| 2025-06-12 | Production audit: fixed sign_out, user lookup, asyncio deprecation | AI-assisted |
