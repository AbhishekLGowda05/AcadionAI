# Dependencies Layer — `app/dependencies/`

## Overview

The `dependencies/` package contains the **FastAPI dependency functions** that sit between an incoming HTTP request and your business logic. Every dependency in this package is designed to be injected via FastAPI's `Depends()` mechanism, forming a chain of validation gates that a request must pass through before it reaches a service or repository.

This package answers five questions for every request:

1. **Who is this user?** → `auth.py`
2. **Does this user have the right role?** → `auth.py`
3. **Is the user's school active and does it have access to this module?** → `module_guard.py`
4. **Is this AI feature available, within quota, and not circuit-broken?** → `ai_guard.py`
5. **What page of results does the user want?** → `pagination.py`

There is also a convenience re-export file (`database.py`) and the package initializer (`__init__.py`).

---

## The Dependency Chain

The dependencies in this package are **composable** — they build on top of each other. Understanding this chain is essential before building any route.

```
                        ┌─────────────────┐
                        │  HTTP Request    │
                        │  (Bearer Token)  │
                        └────────┬────────┘
                                 │
                                 ▼
                     ┌───────────────────────┐
                     │   get_current_user()   │  ← auth.py
                     │   Verifies JWT token   │
                     │   Extracts user claims │
                     └───────────┬───────────┘
                                 │ returns user dict
                                 ▼
                  ┌──────────────────────────────┐
                  │      require_role(...)        │  ← auth.py
                  │  Checks user role against     │
                  │  allowed roles list            │
                  └──────────────┬───────────────┘
                                 │ returns user dict
                                 ▼
              ┌──────────────────────────────────────┐
              │        require_module(slug)           │  ← module_guard.py
              │  Loads school config (Redis/DB)       │
              │  Checks school active + not suspended │
              │  Checks module enabled for school     │
              └──────────────┬───────────────────────┘
                             │ returns context dict
                             ▼
         ┌───────────────────────────────────────────────┐
         │         ai_quota_guard(module, feature)       │  ← ai_guard.py
         │  Runs require_module internally               │
         │  Checks feature flag enabled                  │
         │  Checks school not suspended                  │
         │  Checks rate limit (atomic Redis counter)     │
         │  Checks circuit breaker state + spend         │
         └───────────────────┬───────────────────────────┘
                             │ returns enriched context dict
                             ▼
                  ┌──────────────────────┐
                  │    Route Handler      │
                  │  (your business code) │
                  └──────────────────────┘
```

**Key insight:** `ai_quota_guard` is the most restrictive dependency — it internally composes `require_module`, which internally composes `get_current_user`. So if a route uses `ai_quota_guard`, authentication and module access are already verified. You do not need to also add `get_current_user` or `require_module` separately.

---

## File-by-File Breakdown

---

### `auth.py` — Authentication and Role Authorization

This file handles the first two gates: verifying the user's identity and checking their role.

#### `_bearer_scheme` (Module-Level Constant)

A FastAPI `HTTPBearer` instance defined at the top of the file. This tells FastAPI to look for an `Authorization: Bearer <token>` header on incoming requests. If the header is missing or malformed, FastAPI automatically returns a 401 response before your code even runs.

**Why it is module-level:** There is no reason to create a new `HTTPBearer` instance per request — it is stateless configuration.

---

#### `get_current_user(credentials)`

**What it does:**

1. Receives the Bearer token extracted by `_bearer_scheme`.
2. Calls `verify_supabase_jwt()` from `core/security.py` to validate the token's signature, expiration, and issuer.
3. Calls `extract_user_claims()` from `core/security.py` to pull the normalized user dictionary from the JWT payload. This includes `user_id`, `email`, `role`, and `school_id` (extracted from `app_metadata`).
4. Validates that the extracted `user_id` is present and non-empty. If not, raises an `AuthenticationError`.
5. Validates that `school_id` is present. If not, raises an `AuthenticationError`. This is critical — without a school_id, the system cannot enforce multi-tenancy.
6. Returns the user dictionary.

**Why school_id validation is here (not in module_guard):**

School_id is a **fundamental identity claim**, not a module-level concern. Even routes that do not use module_guard (like "get my profile") still need school_id for data isolation. Validating it at the authentication layer ensures no downstream code ever receives a user without a school.

**What it returns:**

A dictionary with keys: `user_id`, `email`, `role`, `school_id`, and any other claims present in the JWT.

**Where it is used:**

- Directly by routes that only need to know "who is this user" without checking modules (e.g., profile endpoints, password change).
- Indirectly by `require_role`, `require_module`, and `ai_quota_guard`, all of which call `get_current_user` internally or depend on its output.

**Error behavior:**

| Condition                    | Exception Raised        | HTTP Code |
| ---------------------------- | ----------------------- | --------- |
| Missing/malformed token      | FastAPI's built-in 401  | 401       |
| Invalid JWT signature        | `AuthenticationError`   | 401       |
| Expired JWT                  | `AuthenticationError`   | 401       |
| Missing user_id in claims    | `AuthenticationError`   | 401       |
| Missing school_id in claims  | `AuthenticationError`   | 401       |

---

#### `require_role(allowed_roles)` — Role-Based Access Control Factory

**What it does:**

This is a **factory function** — it takes a list of role strings (like `["admin", "teacher"]`) and returns a **new dependency function** that can be used with `Depends()`.

The returned dependency:

1. Calls `get_current_user()` to authenticate the user and get their claims.
2. Reads the `role` field from the user dictionary.
3. Checks if the role is in the `allowed_roles` list.
4. If yes, returns the user dictionary (the request proceeds).
5. If no, raises an `InsufficientPermissionsError` (HTTP 403).

**Why it is a factory (not a simple function):**

Different routes require different roles. An admin dashboard endpoint needs `["super_admin", "admin"]`. A teacher's gradebook endpoint needs `["admin", "teacher"]`. A student portal needs `["student"]`. The factory pattern lets you create customized dependencies on the fly without duplicating logic.

**How you use it in a route:**

You call `require_role(["admin", "teacher"])` inside `Depends()`, and FastAPI receives the inner function that does the actual checking. This is a standard FastAPI pattern for parameterized dependencies.

**Where it is used:**

Any route that restricts access by role. Common patterns:
- Super admin routes: `Depends(require_role(["super_admin"]))`
- Administrative routes: `Depends(require_role(["super_admin", "admin"]))`
- Teaching routes: `Depends(require_role(["admin", "teacher"]))`
- Student-facing routes: `Depends(require_role(["student", "parent"]))`

**Error behavior:**

| Condition             | Exception Raised                 | HTTP Code |
| --------------------- | -------------------------------- | --------- |
| Role not in allow-list | `InsufficientPermissionsError`  | 403       |

---

### `module_guard.py` — Module Access and School Configuration

This file answers: "Is this school active, not suspended, and subscribed to this module?" It also handles caching school configuration in Redis for performance.

#### `_load_school_config_from_db(school_id, db)` — Database Loader (Private)

**What it does:**

Executes three raw SQL queries against the database to build a complete picture of a school's configuration:

1. **Query 1 — School record**: Fetches the school's row from the `schools` table, retrieving `is_active`, `is_suspended`, `subscription_plan`, and `subscription_status`.
2. **Query 2 — Enabled modules**: Fetches all rows from `school_modules` where `school_id` matches and `is_enabled` is true. Returns a list of module slugs (like `"academics"`, `"finance"`, `"ai_assistant"`) along with any per-module configuration.
3. **Query 3 — Feature flags**: Fetches all rows from `school_feature_flags` where `school_id` matches and `is_enabled` is true. Returns a list of feature flag keys (like `"ai_chat"`, `"ai_report_generation"`) with per-flag configuration.

Assembles the results into a single dictionary that represents the school's complete access profile.

**Why raw SQL instead of ORM queries:**

This function runs very early in the request pipeline — before any business-logic session is established. Using raw `text()` SQL avoids coupling this infrastructure-level check to specific ORM model definitions, which may not even be imported yet.

**Why three separate queries instead of a JOIN:**

The data comes from three logically distinct tables. A JOIN would create a Cartesian product (every module × every feature flag), which is harder to parse and wasteful. Three simple queries are cleaner and easier to maintain.

**Where it is called:**

Only by `_get_school_config()`, and only when the Redis cache does not have the school's configuration.

---

#### `_get_school_config(school_id, db)` — Cached Configuration Loader (Private)

**What it does:**

1. Tries to fetch the school's configuration from Redis, using the key pattern `school:{school_id}:config`.
2. If found in Redis (cache hit), deserializes the JSON and returns it immediately. This avoids three database queries.
3. If not found in Redis (cache miss), calls `_load_school_config_from_db()` to fetch from the database.
4. Stores the result in Redis with a TTL of `CACHE_TTL_SCHOOL_CONFIG` (300 seconds / 5 minutes, defined in `core/constants.py`).
5. Returns the configuration dictionary.

**Why caching is important here:**

Every request to a module-protected route needs the school's config. Without caching, that means three database queries per request just for access control — before any business logic runs. With a 5-minute Redis cache, the database is hit at most once every 5 minutes per school.

**Why the TTL is 5 minutes:**

This is a balance between freshness and performance. If a school's subscription changes (e.g., a module is disabled), the change takes effect within 5 minutes. For a school ERP, this is acceptable — module changes are rare administrative actions, not real-time toggles.

**Failure behavior:**

If Redis is unreachable, the function falls through to the database. Redis is a **performance optimization**, not a hard dependency for this function.

---

#### `require_module(module_slug)` — Module Access Guard Factory

**What it does:**

This is a **factory function** (same pattern as `require_role`). It takes a module slug string and returns a dependency function. The returned dependency:

1. Calls `get_current_user()` to authenticate the user.
2. Calls `_get_school_config()` to load the school's configuration (from Redis or DB).
3. **School active check**: If the school's `is_active` flag is `False`, raises `SchoolNotFoundError`. This handles schools that have been deactivated entirely (e.g., contract ended).
4. **School suspended check**: If the school's `is_suspended` flag is `True`, raises `InsufficientPermissionsError` with a message indicating suspension. This handles schools that are temporarily locked (e.g., payment overdue) but not permanently deactivated.
5. **Module enabled check**: Looks for the requested `module_slug` in the school's list of enabled modules. If the module is not enabled, raises `ModuleNotEnabledError` (HTTP 403).
6. If all checks pass, returns a **context dictionary** containing:
   - `user`: The authenticated user dictionary from `get_current_user()`.
   - `school_config`: The full school configuration (subscription plan, all modules, all feature flags).
   - `module_config`: The specific configuration for the requested module.

**Why it returns a context dictionary (not just the user):**

Downstream code often needs the school's configuration — for example, to check if a specific feature flag is enabled, or to know the school's subscription plan for deciding AI model tier. By returning the full context, the route handler and its services have everything they need without making additional queries.

**Where it is used:**

Every route that belongs to a specific module. For example:
- Finance routes: `Depends(require_module("finance"))`
- Academics routes: `Depends(require_module("academics"))`
- Timetable routes: `Depends(require_module("timetable"))`

**Error behavior:**

| Condition                  | Exception Raised                 | HTTP Code |
| -------------------------- | -------------------------------- | --------- |
| Authentication fails       | `AuthenticationError`            | 401       |
| School not found / inactive| `SchoolNotFoundError`            | 404       |
| School is suspended        | `InsufficientPermissionsError`   | 403       |
| Module not enabled         | `ModuleNotEnabledError`          | 403       |

---

### `ai_guard.py` — AI Feature Access, Rate Limiting, and Circuit Breaking

This is the **most restrictive dependency** in the system. It protects AI-powered endpoints from overuse, abuse, and cascading failures. Any route that calls Google Gemini (or any other AI provider) must go through this guard.

#### `_check_rate_limit(school_id, user_id)` — Atomic Rate Limiter (Private)

**What it does:**

1. Constructs a Redis key like `ratelimit:{school_id}:{user_id}:{current_minute}`.
2. Uses Redis `INCR` to atomically increment the counter for this key.
3. If this is the first increment (counter was just created), sets a TTL of 60 seconds on the key so it auto-expires after the minute window.
4. Compares the counter value against `AI_RATE_LIMIT_PER_MINUTE` (defined in `core/constants.py`, currently 10).
5. If the counter exceeds the limit, raises `RateLimitExceededError` (HTTP 429).
6. If the counter is within the limit, the function returns silently (allowing the request to proceed).

**Why INCR-based (not token bucket):**

The previous implementation used a token-bucket algorithm with separate GET/SET operations. This had a race condition — two concurrent requests could both read the same token count, both decide tokens were available, and both proceed, exceeding the limit. The INCR approach is **atomic** — Redis guarantees that two concurrent INCR operations will produce sequential counter values (e.g., 9 and 10), so the limit is enforced precisely.

**Why per-minute windows:**

Per-minute windows are simple to implement (the minute timestamp is part of the key) and the TTL ensures keys clean themselves up. There is no need for a separate cleanup job.

**Fail-open behavior:**

If Redis is unreachable, the rate limiter **allows the request through**. This is a deliberate design decision — it is better to occasionally exceed rate limits during a Redis outage than to block all AI features because the rate limiter's cache is down. The circuit breaker (described below) provides a separate safety net for cost protection.

---

#### `_check_circuit_breaker()` — Cost Protection (Private)

**What it does:**

1. Checks a Redis key `global:circuit_breaker:state`.
   - If the value is `"open"`, the circuit breaker has been **tripped** — AI requests are blocked globally. Raises `CircuitBreakerOpenError` (HTTP 503).
   - If the value is anything else or the key does not exist, the circuit breaker is closed (normal operation).
2. Checks a Redis key `global:ai_spend_5min`, which tracks the estimated AI spend over the last 5 minutes.
   - Compares the value against `CIRCUIT_BREAKER_SPEND_THRESHOLD` (defined in `core/constants.py`).
   - If the spend exceeds the threshold, raises `CircuitBreakerOpenError` (HTTP 503).
   - If the spend is within limits, the function returns silently.

**Why two checks:**

- The `circuit_breaker:state` key allows **manual** circuit breaking — an operator can set this key to `"open"` via Redis CLI to immediately halt all AI calls (useful during an incident).
- The `ai_spend_5min` key provides **automatic** cost protection. The AI usage tracking system (handled by workers) updates this key based on token consumption and Gemini pricing. If spend spikes unexpectedly (e.g., a bug causing infinite loops of AI calls), the circuit breaker trips automatically.

**Fail-open behavior:**

Same as the rate limiter — if Redis is unreachable, the circuit breaker allows requests through. The rationale is the same: a Redis outage should not disable all AI features.

---

#### `ai_quota_guard(module_slug, feature_flag)` — Full AI Access Guard Factory

**What it does:**

This is the **top-level factory** that composes all other checks. It takes two parameters:
- `module_slug`: Which module this AI feature belongs to (e.g., `"ai_assistant"`)
- `feature_flag`: Which specific feature within the module (e.g., `"ai_chat"`, `"ai_report_generation"`)

The returned dependency function performs **six checks** in sequence:

1. **Module access** (via `require_module`): Authenticates the user, loads school config, verifies school is active, verifies module is enabled.
2. **Feature flag check**: Looks for `feature_flag` in the school's enabled feature flags. If the feature is not enabled, raises `FeatureNotEnabledError` (HTTP 403).
3. **School suspension check**: Even though `require_module` already checks this, the AI guard checks again because the school config could have been cached before suspension. This is a defense-in-depth measure.
4. **Rate limit check** (via `_check_rate_limit`): Ensures the user has not exceeded their per-minute AI request quota.
5. **Circuit breaker check** (via `_check_circuit_breaker`): Ensures global AI spend is within safe limits.
6. Returns the context dictionary from `require_module`, enriched with the feature flag information.

**Why all six checks are necessary:**

Each check protects against a different failure mode:

| Check             | Protects Against                                           |
| ----------------- | ---------------------------------------------------------- |
| Authentication    | Unauthorized access                                        |
| Module access     | Schools using modules they haven't paid for                |
| Feature flag      | Schools accessing features not enabled in their plan       |
| Suspension check  | Suspended schools continuing to consume expensive AI       |
| Rate limit        | Individual users spamming AI endpoints                     |
| Circuit breaker   | Runaway costs from bugs or coordinated abuse               |

**Where it is used:**

Every route that invokes AI. For example:
- AI chat: `Depends(ai_quota_guard("ai_assistant", "ai_chat"))`
- AI report generation: `Depends(ai_quota_guard("ai_assistant", "ai_report_generation"))`
- AI timetable optimization: `Depends(ai_quota_guard("ai_assistant", "ai_timetable_optimization"))`

**Error behavior:**

| Condition                  | Exception Raised                | HTTP Code |
| -------------------------- | ------------------------------- | --------- |
| Authentication fails       | `AuthenticationError`           | 401       |
| School inactive            | `SchoolNotFoundError`           | 404       |
| School suspended           | `InsufficientPermissionsError`  | 403       |
| Module not enabled         | `ModuleNotEnabledError`         | 403       |
| Feature flag not enabled   | `FeatureNotEnabledError`        | 403       |
| Rate limit exceeded        | `RateLimitExceededError`        | 429       |
| Circuit breaker open       | `CircuitBreakerOpenError`       | 503       |

---

### `pagination.py` — Pagination Parameters

This file provides a single, reusable dependency for paginated list endpoints.

#### `get_pagination_params(page, page_size)` — Pagination Validator

**What it does:**

1. Accepts two query parameters: `page` (default 1) and `page_size` (default from `DEFAULT_PAGE_SIZE` in constants, currently 20).
2. Validates that `page` is greater than or equal to 1. If not, raises `ValidationError`.
3. Validates that `page_size` is between 1 and `MAX_PAGE_SIZE` (currently 100). If not, raises `ValidationError`.
4. Calculates `offset` as `(page - 1) * page_size`.
5. Returns a dictionary with `page`, `page_size`, `offset`, and `limit` (which equals `page_size`).

**Why offset is calculated here:**

Every paginated repository query needs `OFFSET` and `LIMIT` values. By calculating them in the dependency, every repository receives ready-to-use values instead of independently computing them (and risking off-by-one errors).

**Why MAX_PAGE_SIZE is enforced:**

Without an upper limit, a client could request `page_size=1000000`, forcing the database to load and serialize a million rows. The 100-row cap prevents this denial-of-service vector.

**Where it is used:**

Every list/search endpoint that returns paginated results. For example:
- List students: `pagination: dict = Depends(get_pagination_params)`
- Search fee records: `pagination: dict = Depends(get_pagination_params)`
- List attendance records: `pagination: dict = Depends(get_pagination_params)`

---

### `database.py` — Database Session Re-Export

**What it does:**

Re-exports `get_db` from `app.db.session`.

**Why it exists:**

This file provides a consistent import path within the `dependencies/` package. Other dependencies and route handlers can import from `app.dependencies` (or `app.dependencies.database`) without needing to know about the internal structure of `app.db`. It is a **convenience alias** — both `from app.db import get_db` and `from app.dependencies import get_db` work, but the latter feels more natural when you are already importing other dependencies.

---

### `__init__.py` — Public API Surface

This file re-exports all public dependency functions:

| Symbol                   | Source File          | Purpose                                        |
| ------------------------ | -------------------- | ---------------------------------------------- |
| `get_current_user`       | `auth.py`            | JWT authentication, returns user dict           |
| `require_role`           | `auth.py`            | Role-based access control factory               |
| `require_module`         | `module_guard.py`    | Module access + school config loader factory    |
| `ai_quota_guard`         | `ai_guard.py`        | Full AI access guard factory                    |
| `get_pagination_params`  | `pagination.py`      | Pagination validation and offset calculation    |
| `get_db`                 | `database.py`        | Database session injection                      |

**Why this exists:**

Same rationale as the `db/__init__.py` — a clean public API. Route files can write a single import line like `from app.dependencies import get_current_user, require_module, get_db` instead of importing from three different sub-files.

---

## How This Package Connects to the Rest of the System

### With `core/`

- **`core/security.py`**: `auth.py` calls `verify_supabase_jwt()` and `extract_user_claims()` for JWT processing.
- **`core/exceptions.py`**: Every dependency raises exceptions from the centralized exception hierarchy (e.g., `AuthenticationError`, `ModuleNotEnabledError`, `RateLimitExceededError`).
- **`core/constants.py`**: `ai_guard.py` reads rate limit thresholds, circuit breaker thresholds. `pagination.py` reads default and max page sizes. `module_guard.py` reads cache TTL values.
- **`core/config.py`**: `module_guard.py` accesses `settings` for any configuration-driven behavior.
- **`core/logging.py`**: All dependencies use the structured logger for error and debug logging.

### With `db/`

- **`db/session.py`**: `database.py` re-exports `get_db`. `module_guard.py` uses database sessions to load school configuration when Redis cache misses.

### With `infrastructure/`

- **`infrastructure/redis_client.py`**: `module_guard.py` uses Redis for caching school configuration. `ai_guard.py` uses Redis for rate limiting and circuit breaker state.

### With `middleware/`

- **`middleware/auth.py`**: The middleware performs initial token extraction and sets request-level context. The `auth.py` dependency performs the actual validation. These are complementary — the middleware sets context for logging, the dependency enforces access control.
- **`middleware/school_context.py`**: Sets `school_id` into the request state. The dependency's `get_current_user()` extracts `school_id` from the JWT. These produce the same value but serve different purposes — middleware for logging/context, dependency for injection into business logic.

### With `api/` (Route Handlers)

Routes declare dependencies in their function signatures:

```
# Pseudocode — not actual code
@router.get("/students")
async def list_students(
    user = Depends(require_role(["admin", "teacher"])),
    db = Depends(get_db),
    pagination = Depends(get_pagination_params)
):
    ...

@router.post("/ai/chat")
async def ai_chat(
    ctx = Depends(ai_quota_guard("ai_assistant", "ai_chat")),
    db = Depends(get_db)
):
    ...
```

---

## Choosing the Right Dependency for Your Route

| Route Type                                | Dependency to Use                                       |
| ----------------------------------------- | ------------------------------------------------------- |
| Public (no auth)                          | None                                                    |
| Authenticated but no role restriction     | `get_current_user`                                      |
| Role-restricted                           | `require_role(["role1", "role2"])`                      |
| Module-restricted (non-AI)                | `require_module("module_slug")`                         |
| AI-powered feature                        | `ai_quota_guard("module_slug", "feature_flag")`         |
| Paginated list                            | `get_pagination_params`                                 |
| Database access                           | `get_db`                                                |

**Combining dependencies:** You can (and should) combine multiple dependencies. For example, a paginated, role-restricted endpoint would use both `require_role` and `get_pagination_params`. A non-AI module endpoint that needs the database would use `require_module` and `get_db`.

**Do not stack redundant guards:** If you use `ai_quota_guard`, it already calls `require_module` internally, which already calls `get_current_user`. Adding `get_current_user` or `require_module` again would cause duplicate JWT verification and duplicate school config loading.

---

## Key Design Decisions and Rationale

| Decision                                     | Rationale                                                                                         |
| -------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| Factory pattern for parameterized guards     | Different routes need different roles, modules, and features. Factories create tailored dependencies. |
| Redis-first, DB-fallback for school config   | Avoids 3 DB queries per request. 5-minute TTL balances freshness and performance.                 |
| Atomic INCR for rate limiting                | Prevents race conditions that non-atomic read-then-write approaches suffer from.                  |
| Fail-open on Redis failure                   | AI features should degrade gracefully — a Redis outage should not disable them entirely.          |
| Dual circuit breaker (manual + automatic)    | Operators can halt AI instantly via Redis key. Automatic spend tracking catches runaway costs.     |
| Six-layer AI guard                           | Each layer protects against a distinct failure mode. Defense in depth for the most expensive feature. |
| Context dict return (not just user)          | Downstream code needs school config and module config. Returning everything avoids extra queries.  |
| Pagination in dependency (not in repo)       | Centralizes validation and offset calculation. Prevents off-by-one errors across repositories.    |
| database.py re-export                        | Consistent import path. `from app.dependencies import get_db` is more natural in route files.     |

---

## For Developers Building on Top of This Package

### When creating a new API route:

1. **Determine the access level** — public, authenticated, role-restricted, module-restricted, or AI-powered.
2. **Pick the right dependency** from the table above.
3. **Declare it in your function signature** using `Depends()`.
4. **Use the returned value** — `get_current_user` and `require_role` return a user dict. `require_module` and `ai_quota_guard` return a context dict with `user`, `school_config`, and `module_config` keys.
5. **Pass `school_id`** from the user dict (or context dict) into every repository call for multi-tenant isolation.

### When adding a new module:

1. Define the module slug (e.g., `"transportation"`) in the appropriate database seed.
2. Protect routes with `Depends(require_module("transportation"))`.
3. No changes needed in `module_guard.py` — it loads module slugs dynamically from the database.

### When adding a new AI feature:

1. Define the feature flag (e.g., `"ai_transportation_routing"`) in the database.
2. Protect the route with `Depends(ai_quota_guard("ai_assistant", "ai_transportation_routing"))`.
3. No changes needed in `ai_guard.py` — it loads feature flags dynamically from the database.

### When you need a new dependency:

1. Create a new file in `app/dependencies/` (e.g., `file_upload.py`).
2. Define your dependency as an async function or a factory function that returns an async function.
3. Add the re-export to `__init__.py`.
4. Use it in routes via `Depends()`.
