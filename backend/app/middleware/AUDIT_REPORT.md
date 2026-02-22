# 🔍 Middleware Package — Comprehensive Audit Report

> **Package**: `app/middleware/`
> **Audit Date**: 2026-02-18
> **Auditor**: GitHub Copilot (AI-Assisted)
> **Purpose**: Complete technical reference for backend engineers working with the request processing pipeline

---

## Table of Contents

1. [High-Level Overview](#1-high-level-overview)
2. [Execution Order & Registration](#2-execution-order--registration)
3. [CORS Middleware](#3-cors-middleware)
4. [Request Logging Middleware](#4-request-logging-middleware)
5. [Authentication Middleware](#5-authentication-middleware)
6. [School Context Middleware](#6-school-context-middleware)
7. [Rate Limiter Middleware](#7-rate-limiter-middleware)
8. [Request State Lifecycle](#8-request-state-lifecycle)
9. [Path Exemption Matrix](#9-path-exemption-matrix)
10. [Architecture & Risk Assessment](#10-architecture--risk-assessment)
11. [Scores, Gaps & Recommendations](#11-scores-gaps--recommendations)

---

## 1. High-Level Overview

### 1.1 Package Purpose

The middleware package implements the **request processing pipeline** — a chain of interceptors that run on every HTTP request before it reaches a route handler, and on every response before it reaches the client.

### 1.2 Quantitative Summary

| Metric                    | Count   |
| ------------------------- | ------- |
| **Middleware Classes**    | 4       |
| **Configuration Functions** | 5 (1 per middleware + `setup_middleware`) |
| **Files**                 | 6 (5 middleware + `__init__.py`)         |
| **Total Lines**           | ~1,070  |
| **Public Path Exemptions**| ~12     |
| **Redis Dependencies**    | 2 (Rate Limiter + School Context)        |
| **Database Dependencies** | 1 (School Context on cache miss)         |

### 1.3 File Layout

```
middleware/
├── __init__.py            # 74 lines  — setup_middleware() orchestrator
├── auth.py                # 222 lines — JWT verification
├── cors.py                # 98 lines  — Cross-origin config
├── rate_limiter.py        # 333 lines — Token bucket rate limiting
├── request_logging.py     # 170 lines — Structured request/response logging
└── school_context.py      # 319 lines — School config loading (Redis + DB)
```

### 1.4 Technology Stack

| Component          | Technology                | Notes                                    |
| ------------------ | ------------------------- | ---------------------------------------- |
| Framework          | Starlette `BaseHTTPMiddleware` | Async dispatch pattern               |
| CORS               | `fastapi.middleware.cors.CORSMiddleware` | Built-in Starlette CORS       |
| JWT Verification   | `app.core.security`       | Supabase JWT, HS256                      |
| Rate Limiting      | Redis `INCR` + `EXPIRE`   | Sliding window counter                   |
| Caching            | Redis `GET/SET` JSON      | School config cache (1-hour TTL)         |
| DB Fallback        | SQLAlchemy `text()` raw SQL| School context on cache miss             |
| Logging            | `app.core.logging`        | JSON structured logging                  |

---

## 2. Execution Order & Registration

### 2.1 Critical Ordering Rule

Starlette middleware executes in **reverse registration order**:
- **Last registered** = **First executed** (outermost)
- **First registered** = **Last executed** (innermost)

### 2.2 Registration Order (in `__init__.py`)

```python
def setup_middleware(app: FastAPI) -> None:
    add_rate_limiter_middleware(app)      # Registered 1st → Executes LAST (innermost)
    add_school_context_middleware(app)    # Registered 2nd → Executes 4th
    add_authentication_middleware(app)    # Registered 3rd → Executes 3rd
    add_request_logging_middleware(app)   # Registered 4th → Executes 2nd
    add_cors_middleware(app)             # Registered 5th → Executes FIRST (outermost)
```

### 2.3 Actual Execution Order (per request)

```
Client Request
    │
    ▼
┌─────────────────────────────────────────────────────┐
│  ① CORS Middleware                                   │
│  • Handle preflight OPTIONS                          │
│  • Set Access-Control-* headers                      │
│  • Reject disallowed origins                         │
└─────────────────────┬───────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────┐
│  ② Request Logging Middleware                        │
│  • Generate/extract X-Request-ID correlation ID      │
│  • Attach correlation_id to request.state            │
│  • Start timer                                       │
│  • Log incoming request (method, path, IP)           │
└─────────────────────┬───────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────┐
│  ③ Authentication Middleware                         │
│  • Skip if public path                               │
│  • Extract Bearer token from Authorization header    │
│  • Verify JWT (signature + expiry)                   │
│  • Extract claims (user_id, school_id, role, email)  │
│  • Attach to request.state                           │
│  • Reject 401 if invalid                             │
└─────────────────────┬───────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────┐
│  ④ School Context Middleware                         │
│  • Skip if public path                               │
│  • Read school_id from request.state                 │
│  • Redis GET school:{id}:config (cache-first)        │
│  • On miss: raw SQL → Redis SET (1hr TTL)            │
│  • Validate school is_active, not is_suspended       │
│  • Attach school_config to request.state             │
│  • Reject 403 if suspended, 404 if not found         │
└─────────────────────┬───────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────┐
│  ⑤ Rate Limiter Middleware                           │
│  • Skip if bypass path                               │
│  • Classify: general / AI / auth endpoint            │
│  • General: school:{id}:rate_limit_count (100/min)   │
│  • AI: school:{id}:ai_rate_limit_count (10/min)      │
│  • Auth: ip:{ip}:auth_rate_limit_count (5/min)       │
│  • Redis INCR + EXPIRE (atomic window)               │
│  • Reject 429 with Retry-After if exceeded           │
└─────────────────────┬───────────────────────────────┘
                      ▼
               Route Handler
                      │
                      ▼
              Response bubbles back up
         (logging middleware logs completion)
```

### 2.4 Dependencies Between Middleware

```
CORS ─── no dependencies
  │
  ▼
Request Logging ─── no dependencies (generates correlation ID)
  │
  ▼
Auth ─── depends on: nothing (reads headers directly)
  │      provides: request.state.{user_id, school_id, role, email, is_active}
  ▼
School Context ─── depends on: Auth (needs request.state.school_id)
  │                provides: request.state.school_config
  ▼
Rate Limiter ─── depends on: Auth (needs request.state.school_id for general/AI)
                 depends on: nothing for auth endpoints (uses IP)
```

---

## 3. CORS Middleware

**File**: `cors.py` — 98 lines
**Type**: `CORSMiddleware` (Starlette built-in)
**Performance**: Negligible (~0.1ms)

### 3.1 Configuration

| Setting              | Value                                       | Notes                                |
| -------------------- | ------------------------------------------- | ------------------------------------ |
| `allow_origins`      | `settings.cors_origins` (env var)           | Comma-separated list from config     |
| `allow_credentials`  | `True`                                      | Required for Authorization header    |
| `allow_methods`      | `GET, POST, PUT, PATCH, DELETE, OPTIONS`    | RESTful verbs only                   |
| `allow_headers`      | `Authorization, Content-Type, X-Request-ID, X-School-ID, Accept, Accept-Language, Origin` | |
| `expose_headers`     | `X-Request-ID, X-RateLimit-Remaining, X-RateLimit-Reset` | Readable by frontend |
| `max_age`            | `600` (10 minutes)                          | Preflight cache duration             |

### 3.2 Security Rules

- **Production**: Wildcard `*` origin is **rejected** with `ValueError` — must be explicit whitelist
- **Development**: Localhost variants are acceptable
- **Empty origins**: Logged as warning — blocks all cross-origin requests

### 3.3 Custom Headers

| Header               | Direction | Purpose                            |
| -------------------- | --------- | ---------------------------------- |
| `X-Request-ID`       | Both      | Correlation ID for request tracing |
| `X-School-ID`        | Request   | Client-side hint (**NOT trusted**) |
| `X-RateLimit-Remaining` | Response | Remaining requests in window    |
| `X-RateLimit-Reset`  | Response  | Window reset timestamp             |

---

## 4. Request Logging Middleware

**File**: `request_logging.py` — 170 lines
**Class**: `RequestLoggingMiddleware`
**Performance**: ~0.5ms overhead

### 4.1 Request Logging

Logs on **every incoming request** (INFO level):

| Field             | Source                          | Notes                          |
| ----------------- | ------------------------------- | ------------------------------ |
| `correlation_id`  | `X-Request-ID` header or UUID4  | Generated if not provided      |
| `method`          | `request.method`                | GET, POST, etc.                |
| `path`            | `request.url.path`              | URL path                       |
| `query_params`    | `request.query_params`          | As dict                        |
| `client_ip`       | Extracted (see below)           | Proxy-aware                    |
| `user_agent`      | `User-Agent` header             | Browser/client identifier      |

### 4.2 Response Logging

Logs on **every outgoing response** with dynamic log level:

| Status Code | Log Level | Fields Added                            |
| ----------- | --------- | --------------------------------------- |
| `2xx`       | `INFO`    | `status_code, duration_ms, user_id, school_id` |
| `4xx`       | `WARNING` | Same as above                           |
| `5xx`       | `ERROR`   | Same as above                           |
| Exception   | `ERROR`   | `error, error_type` + full stack trace  |

### 4.3 Correlation ID Flow

```
Client sends X-Request-ID header?
    ├── YES → Use provided value
    └── NO  → Generate UUID4
        │
        ▼
    Attach to request.state.correlation_id
        │
        ▼
    Available to all downstream handlers
        │
        ▼
    Added to response: X-Request-ID header
```

### 4.4 Client IP Extraction

Priority order (proxy-aware):

1. `X-Forwarded-For` header → first IP (original client behind proxy)
2. `X-Real-IP` header → nginx reverse proxy
3. `request.client.host` → direct connection
4. `"unknown"` → fallback

⚠️ **Security Note**: `X-Forwarded-For` can be spoofed. In production behind a load balancer (Render), configure trusted proxy headers to prevent IP spoofing.

---

## 5. Authentication Middleware

**File**: `auth.py` — 222 lines
**Class**: `AuthenticationMiddleware`
**Performance**: ~1-2ms per request (JWT verification)

### 5.1 Authentication Flow

```
Step 1: Is path public?
    ├── YES → Skip auth, continue to next middleware
    └── NO  → Continue to Step 2
        │
Step 2: Authorization header present?
    ├── NO  → 401 AuthenticationError (MISSING_AUTH_HEADER)
    └── YES → Continue to Step 3
        │
Step 3: Starts with "Bearer "?
    ├── NO  → 401 AuthenticationError (INVALID_AUTH_SCHEME)
    └── YES → Extract token (skip 7 chars)
        │
Step 4: verify_supabase_jwt(token)
    ├── TokenExpiredError → 401 (re-raise)
    ├── InvalidTokenError → 401 (re-raise)
    ├── Other exception → 401 InvalidTokenError
    └── Success → JWT payload dict
        │
Step 5: extract_user_claims(payload)
    → {user_id, school_id, role, email}
        │
Step 6: Validate critical claims
    ├── Missing user_id → 401 (MISSING_USER_ID)
    ├── Missing school_id → 401 (MISSING_SCHOOL_ID)
    └── Both present → Continue
        │
Step 7: Attach to request.state
    request.state.user_id = user["user_id"]
    request.state.school_id = user["school_id"]
    request.state.role = user.get("role", "unknown")
    request.state.email = user.get("email")
    request.state.is_active = user.get("is_active", True)
        │
Step 8: Continue to next middleware
```

### 5.2 Public Paths (Bypass Authentication)

**Exact match paths:**

| Path              | Purpose                    |
| ----------------- | -------------------------- |
| `/health`         | Health check endpoint      |
| `/`               | Root path                  |
| `/docs`           | Swagger UI                 |
| `/redoc`          | ReDoc documentation        |
| `/openapi.json`   | OpenAPI schema             |

**Prefix match paths:**

| Prefix           | Purpose                              |
| ---------------- | ------------------------------------ |
| `/auth/`         | Login, signup, password reset        |
| `/webhooks/`     | Webhook handlers (use HMAC instead)  |
| `/static/`       | Static file serving                  |

### 5.3 JWT Claims Structure

The JWT is a Supabase-issued token. Claims extracted:

| Claim                      | Maps to                  | Source in JWT                   |
| -------------------------- | ------------------------ | ------------------------------- |
| `sub`                      | `request.state.user_id`  | Standard JWT `sub` claim        |
| `app_metadata.school_id`   | `request.state.school_id`| Supabase app_metadata           |
| `app_metadata.role`        | `request.state.role`     | Supabase app_metadata           |
| `email`                    | `request.state.email`    | Standard JWT `email` claim      |
| `app_metadata.is_active`   | `request.state.is_active`| Supabase app_metadata           |

### 5.4 Error Codes

| Error Code            | HTTP | Condition                          |
| --------------------- | ---- | ---------------------------------- |
| `MISSING_AUTH_HEADER`  | 401  | No `Authorization` header          |
| `INVALID_AUTH_SCHEME`  | 401  | Header doesn't start with `Bearer `|
| `TOKEN_EXPIRED`        | 401  | JWT `exp` claim is in the past     |
| `INVALID_TOKEN`        | 401  | JWT signature verification failed  |
| `MISSING_USER_ID`      | 401  | JWT has no `sub` claim             |
| `MISSING_SCHOOL_ID`    | 401  | JWT has no `school_id` in metadata |

### 5.5 Critical Security Rules

1. **`school_id` ALWAYS comes from JWT** — never from request body, query params, or headers
2. **`X-School-ID` header is NOT trusted** — it's a client-side hint only (CORS allows it for convenience)
3. **Webhook endpoints use HMAC verification** instead of JWT (see `/webhooks/` exemption)
4. **All errors are logged** at WARNING level for security monitoring

---

## 6. School Context Middleware

**File**: `school_context.py` — 319 lines
**Class**: `SchoolContextMiddleware`
**Performance**: ~1ms cache hit, ~50ms cache miss

### 6.1 Purpose

Loads the **school configuration blob** (modules, feature flags, settings) from Redis cache or DB, and attaches it to `request.state.school_config` for downstream route handlers.

### 6.2 Cache-First Architecture

```
request.state.school_id (from Auth middleware)
    │
    ▼
Redis GET school:{id}:config
    ├── HIT → Parse JSON → school_config dict → Step 4
    └── MISS → Step 3
        │
Step 3: Query database (3 raw SQL queries)
    ├── Query 1: schools table → base info (name, plan, status)
    ├── Query 2: school_modules JOIN modules → enabled modules
    └── Query 3: school_feature_flags JOIN feature_flags → feature flags
        │
        ▼
    Assemble config dict → Redis SET (TTL = 3600s / 1 hour) → Step 4
        │
Step 4: Validate school status
    ├── is_active = False → 403 SchoolSuspendedError ("inactive")
    ├── is_suspended = True → 403 SchoolSuspendedError ("suspended")
    └── Both OK → Step 5
        │
Step 5: request.state.school_config = config dict
```

### 6.3 Config Dict Structure

The `school_config` dict cached in Redis and attached to `request.state`:

```json
{
    "school_id": "42",
    "school_name": "Springfield Academy",
    "plan_tier": "pro",
    "is_suspended": false,
    "is_active": true,
    "modules": {
        "ai_features": {
            "name": "AI Features",
            "enabled": true,
            "config": {}
        },
        "finance": {
            "name": "Finance Module",
            "enabled": true,
            "config": {"currency": "INR"}
        }
    },
    "feature_flags": {
        "ai_reports": true,
        "ai_grading": false,
        "bulk_sms": true
    }
}
```

### 6.4 Database Queries (Raw SQL)

The middleware uses **3 raw SQL queries** on cache miss — **not through the repository layer**:

| Query | Target Tables                         | Purpose                            |
| ----- | ------------------------------------- | ---------------------------------- |
| 1     | `schools`                             | Base info: name, plan, status      |
| 2     | `school_modules` JOIN `modules`       | Enabled modules with slug/config   |
| 3     | `school_feature_flags` JOIN `feature_flags` | Feature flag toggles         |

⚠️ **Architectural Concern**: Uses `text()` raw SQL and creates its own `async_session_maker()` session instead of going through the repository layer. This bypasses ORM abstractions and is harder to test.

### 6.5 Fail-Open Policy

If an exception occurs during school config loading (DB down, Redis error), the middleware **fails open** — it logs an error and continues to the next handler without `school_config`. This prevents infrastructure issues from blocking all requests.

```python
except Exception as exc:
    logger.error("Failed to load school config...")
    logger.warning("Continuing without school config due to error...")
    return await call_next(request)  # Fail open
```

### 6.6 Bypass Paths

Same as Auth middleware: `/health`, `/docs`, `/redoc`, `/openapi.json`, `/auth/*`, `/webhooks/*`, `/static/*`

---

## 7. Rate Limiter Middleware

**File**: `rate_limiter.py` — 333 lines
**Class**: `RateLimiterMiddleware`
**Performance**: ~1-2ms per request (Redis INCR + TTL check)
**Algorithm**: Sliding window counter (Redis atomic operations)

### 7.1 Rate Limit Tiers

| Tier     | Key Pattern                            | Limit   | Window | Applies To                       |
| -------- | -------------------------------------- | ------- | ------ | -------------------------------- |
| General  | `school:{id}:rate_limit_count`         | 100/min | 60s    | All non-AI, non-auth endpoints   |
| AI       | `school:{id}:ai_rate_limit_count`      | 10/min  | 60s    | `/api/v1/ai/*`, `/ai/*`          |
| Auth     | `ip:{ip}:auth_rate_limit_count`        | 5/min   | 60s    | `/auth/login`, `/auth/signup`, `/auth/reset-password` |

### 7.2 Endpoint Classification

```
Request path
    │
    ├── Starts with /auth/login, /auth/signup, /auth/reset-password
    │       → AUTH rate limit (IP-based, 5/min)
    │
    ├── Starts with /api/v1/ai/ or /ai/
    │       → AI rate limit (school-based, 10/min)
    │
    └── Everything else
            → GENERAL rate limit (school-based, 100/min)
```

### 7.3 Redis Algorithm (Sliding Window Counter)

```python
# Step 1: Atomically increment counter
current_count = await redis.incr(rate_limit_key)

# Step 2: Set TTL on first request in window (creates the window)
if current_count == 1:
    await redis.expire(rate_limit_key, window_seconds)

# Step 3: Check against limit
if current_count > limit:
    remaining_ttl = await redis.ttl(rate_limit_key)
    raise RateLimitExceededError(retry_after=remaining_ttl)
```

### 7.4 Fail-Open Policy

If Redis is unavailable, the rate limiter **fails open** — it logs a warning and allows the request through:

```python
if current_count is None:
    logger.warning("Rate limit check skipped — Redis unavailable")
    return  # Allow request
```

### 7.5 429 Response

When rate limit is exceeded, raises `RateLimitExceededError` (HTTP 429):
- Response includes `Retry-After` header with seconds until window resets
- `Retry-After` is at least 1 second (safety minimum)

### 7.6 Rate Limit Headers (Informational)

| Header                  | Direction | Value                                    |
| ----------------------- | --------- | ---------------------------------------- |
| `X-RateLimit-Remaining` | Response  | ⚠️ **Not currently populated** (race condition note in code) |
| `X-RateLimit-Reset`     | Response  | ⚠️ **Not currently populated**           |
| `Retry-After`           | Response  | Only on 429 — seconds until reset        |

⚠️ **Gap**: The code has a comment noting that `X-RateLimit-Remaining` is not set due to race conditions with concurrent requests. Clients should rely on the 429 response instead.

### 7.7 Bypass Paths

| Path/Prefix     | Reason                                       |
| --------------- | -------------------------------------------- |
| `/health`       | Health checks must always succeed            |
| `/docs`         | API documentation                            |
| `/redoc`        | API documentation                            |
| `/openapi.json` | OpenAPI schema                               |
| `/static/*`     | Static files                                 |
| `/webhooks/*`   | Webhooks have separate HMAC signature checks |

### 7.8 Edge Cases

| Scenario                    | Behavior                                         |
| --------------------------- | ------------------------------------------------ |
| No `school_id` in state     | Skipped (logged as debug) — edge case for pre-auth |
| Redis down                  | Fail-open (allow request, log warning)           |
| Auth endpoint + no school   | Uses IP-based limiting (no school_id needed)     |
| Concurrent requests         | Atomic INCR ensures accurate counting            |
| Window boundary             | TTL set on first request; resets naturally        |

---

## 8. Request State Lifecycle

### 8.1 State Properties Set by Middleware

The `request.state` object is populated progressively by each middleware layer:

| Property               | Set by                | Type                | Always Present? | Notes                         |
| ---------------------- | --------------------- | ------------------- | --------------- | ----------------------------- |
| `correlation_id`       | Request Logging       | `str` (UUID)        | ✅ Always        | Generated or from header      |
| `user_id`              | Auth                  | `UUID`              | Protected only  | From JWT `sub` claim          |
| `school_id`            | Auth                  | `int`               | Protected only  | From JWT `app_metadata`       |
| `role`                 | Auth                  | `str`               | Protected only  | Default `"unknown"`           |
| `email`                | Auth                  | `str \| None`       | Protected only  | From JWT `email` claim        |
| `is_active`            | Auth                  | `bool`              | Protected only  | Default `True`                |
| `school_config`        | School Context        | `dict`              | Protected only  | May be absent on error        |

### 8.2 Usage in Route Handlers

```python
@router.get("/api/v1/example")
async def example_endpoint(request: Request):
    # Always available (set by logging middleware)
    correlation_id = request.state.correlation_id

    # Available on protected routes (set by auth middleware)
    user_id = request.state.user_id
    school_id = request.state.school_id
    role = request.state.role

    # Available on protected routes (set by school context middleware)
    school_config = request.state.school_config
    is_ai_enabled = school_config["modules"].get("ai_features", {}).get("enabled", False)
```

### 8.3 State Availability per Path Type

| Path Type        | `correlation_id` | `user_id` | `school_id` | `school_config` | Rate Limited |
| ---------------- | ----------------- | --------- | ----------- | --------------- | ------------ |
| `/health`        | ✅                | ❌        | ❌          | ❌              | ❌           |
| `/docs`          | ✅                | ❌        | ❌          | ❌              | ❌           |
| `/auth/login`    | ✅                | ❌        | ❌          | ❌              | ✅ (IP)      |
| `/webhooks/...`  | ✅                | ❌        | ❌          | ❌              | ❌           |
| `/api/v1/...`    | ✅                | ✅        | ✅          | ✅              | ✅ (school)  |
| `/api/v1/ai/...` | ✅                | ✅        | ✅          | ✅              | ✅ (AI)      |

---

## 9. Path Exemption Matrix

### 9.1 Complete Exemption Map

| Path / Prefix         | CORS | Logging | Auth | School Context | Rate Limiter |
| --------------------- | ---- | ------- | ---- | -------------- | ------------ |
| `/health`             | ✅    | ✅       | ❌    | ❌              | ❌            |
| `/`                   | ✅    | ✅       | ❌    | ❌              | ✅            |
| `/docs`               | ✅    | ✅       | ❌    | ❌              | ❌            |
| `/redoc`              | ✅    | ✅       | ❌    | ❌              | ❌            |
| `/openapi.json`       | ✅    | ✅       | ❌    | ❌              | ❌            |
| `/auth/*`             | ✅    | ✅       | ❌    | ❌              | ✅ (IP)       |
| `/webhooks/*`         | ✅    | ✅       | ❌    | ❌              | ❌            |
| `/static/*`           | ✅    | ✅       | ❌    | ❌              | ❌            |
| `/api/v1/*`           | ✅    | ✅       | ✅    | ✅              | ✅ (school)   |
| `/api/v1/ai/*`        | ✅    | ✅       | ✅    | ✅              | ✅ (AI)       |

**Legend**: ✅ = Middleware runs | ❌ = Middleware bypassed

### 9.2 Inconsistency Notes

- The root path `/` is in Auth's `PUBLIC_PATHS` but **NOT** in Rate Limiter's `BYPASS_PATHS` — root requests are rate-limited but not authenticated
- Auth middleware exempts `/auth/*` but Rate Limiter has stricter matching: only `/auth/login`, `/auth/signup`, `/auth/reset-password` are IP-rate-limited. Other `/auth/*` paths (e.g., `/auth/verify-email`) are **not rate-limited at all**

---

## 10. Architecture & Risk Assessment

### 10.1 Strengths

| Strength                            | Evidence                                              |
| ----------------------------------- | ----------------------------------------------------- |
| Clear execution order               | Documented in `__init__.py`, reverse registration     |
| Fail-open resilience                | Redis/DB failures don't block requests                |
| Structured logging                  | JSON format with correlation IDs                      |
| Proxy-aware IP detection            | X-Forwarded-For → X-Real-IP → client.host            |
| Atomic rate limiting                | Redis INCR prevents race conditions                   |
| Cache-first performance             | School config cached in Redis (1hr TTL)               |
| Production CORS hardening           | Wildcard origin rejected in production                |

### 10.2 Identified Risks

#### RISK 1: Raw SQL in School Context Middleware (Severity: 🟡 MEDIUM)
- **Description**: `_load_school_config_from_db()` uses 3 `text()` raw SQL queries instead of the repository layer
- **Impact**: Bypasses ORM, harder to test, may drift from actual model definitions
- **Code Location**: `school_context.py` lines 220-290
- **Column Name Discrepancy**: SQL references `sm.is_enabled` and `sm.config` while the ORM model uses `sm.enabled` and `sm.settings` — **potential runtime bug if column names don't match**
- **Mitigation**: Inject `SchoolRepository` or `SettingsRepository.get_config_cache()`

#### RISK 2: X-Forwarded-For Spoofing (Severity: 🟡 MEDIUM)
- **Description**: Both `request_logging.py` and `rate_limiter.py` trust `X-Forwarded-For` header without validating it comes from a trusted proxy
- **Impact**: IP-based rate limits (`/auth/*`) can be bypassed by spoofing this header
- **Mitigation**: Configure trusted proxies in production (Render provides this)

#### RISK 3: Rate Limit Headers Not Populated (Severity: 🟢 LOW)
- **Description**: `X-RateLimit-Remaining` and `X-RateLimit-Reset` response headers are exposed in CORS but never actually set
- **Impact**: Frontend clients can't show rate limit status proactively
- **Mitigation**: Add remaining count and reset timestamp from Redis TTL

#### RISK 4: School Context Fail-Open May Hide Issues (Severity: 🟡 MEDIUM)
- **Description**: If DB query fails, request proceeds **without school_config**. Downstream handlers that expect `school_config` may crash with `AttributeError`
- **Impact**: Errors may manifest as confusing 500s deep in route handlers instead of clear 503s at the middleware level
- **Mitigation**: Consider failing-closed (503) for production, fail-open only in development

#### RISK 5: No Request Body Size Limit Middleware (Severity: 🟢 LOW)
- **Description**: There is no middleware to reject oversized request bodies
- **Impact**: Large payloads can consume memory (though FastAPI/Starlette have some defaults)
- **Mitigation**: Add `TrustedHostMiddleware` or custom body-size limiter

#### RISK 6: Duplicate IP Extraction Code (Severity: 🟢 LOW)
- **Description**: `_get_client_ip()` is implemented identically in both `request_logging.py` and `rate_limiter.py`
- **Impact**: Code duplication — changes to one won't propagate to the other
- **Mitigation**: Extract to a shared utility function (e.g., `app.core.utils.get_client_ip()`)

#### RISK 7: School Context SQL Column Name Mismatch (Severity: 🟠 HIGH)
- **Description**: The raw SQL in `school_context.py` references column names that don't match the ORM models:
  - SQL: `schools.slug`, `schools.plan_tier` — **These columns don't exist in the `School` model**
  - SQL: `sm.is_enabled` — ORM has `sm.enabled`
  - SQL: `sm.config` — ORM has `sm.settings`
  - SQL: `ff.key` — ORM has `ff.flag`
  - SQL: `sff.is_enabled` — ORM has `sff.enabled`
- **Impact**: If SQL column names don't match actual DB columns, cache-miss queries will fail
- **Mitigation**: Align SQL with actual ORM model column names, or better yet, use the repository layer

---

## 11. Scores, Gaps & Recommendations

### 11.1 Maturity Scores

| Dimension              | Score | Max | Pct  | Grade |
| ---------------------- | ----- | --- | ---- | ----- |
| Architecture Design    | 9     | 10  | 90%  | A     |
| Security               | 7     | 10  | 70%  | B-    |
| Resilience (Fail-Open) | 8     | 10  | 80%  | B+    |
| Performance            | 9     | 10  | 90%  | A     |
| Code Quality           | 7     | 10  | 70%  | B-    |
| Observability          | 9     | 10  | 90%  | A     |
| Test Coverage          | 0     | 10  | 0%   | F     |
| **OVERALL**            | **49** | **70** | **70%** | **B-** |

### 11.2 Recommendations

#### Immediate (Week 1)

1. **Fix SQL Column Name Mismatches** in `school_context.py`
   - Align `slug`, `plan_tier`, `is_enabled`, `config`, `key` with actual DB column names
   - Or replace raw SQL with repository calls

2. **Extract `_get_client_ip()` to shared utility**
   - Currently duplicated in `request_logging.py` and `rate_limiter.py`
   - Move to `app/core/utils.py`

3. **Write middleware tests**
   - No test files exist for middleware
   - Priority: Auth middleware (most critical security component)
   - Test: public path bypass, valid JWT, expired JWT, missing claims, missing header

#### Short-Term (Week 2-3)

4. **Replace raw SQL in School Context with repository calls**
   - Use `SchoolRepository` + `ModuleRepository` + `FeatureFlagRepository`
   - Or use `SettingsRepository.get_config_cache()` for the materialized snapshot

5. **Populate Rate Limit Headers**
   - Add `X-RateLimit-Remaining` and `X-RateLimit-Reset` to responses
   - Read remaining from Redis TTL after INCR

6. **Add Trusted Proxy Configuration**
   - Validate `X-Forwarded-For` comes from known proxy IPs
   - Render-specific: configure `ProxyHeadersMiddleware`

#### Medium-Term (Week 3-4)

7. **Consider Fail-Closed for School Context in Production**
   - Current fail-open policy may mask infrastructure issues
   - Option: fail-closed (503) in production, fail-open in development

8. **Add Request Body Size Middleware**
   - Reject payloads > `MAX_FILE_SIZE_BYTES` (10MB from constants)
   - Protect against memory exhaustion

### 11.3 Constants Used by Middleware (from `app/core/constants.py`)

| Constant                         | Value        | Used By                  |
| -------------------------------- | ------------ | ------------------------ |
| `CACHE_TTL_SCHOOL_CONFIG`        | `3600` (1hr) | School Context (Redis TTL) |
| `CACHE_TTL_RATE_LIMIT_BUCKET`    | `60` (1min)  | Rate Limiter (window)    |
| `RATE_LIMIT_MAX_REQUESTS`        | `100`        | General rate limit       |
| `RATE_LIMIT_MAX_AI_REQUESTS`     | `10`         | AI endpoint rate limit   |
| `RATE_LIMIT_AUTH_MAX_REQUESTS`   | `5`          | Auth endpoint rate limit |

---

*This audit report was generated by analyzing every file in the middleware package (~1,070 total lines across 6 files). All findings are based on the actual codebase as of the audit date.*
