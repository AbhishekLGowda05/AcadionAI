# AcadionAI Backend — Architecture & Developer Guide

> **Multi-Tenant School ERP SaaS Platform**
> FastAPI · Supabase (PostgreSQL) · Upstash Redis · Cloudflare R2 · OpenRouter AI

---

## Table of Contents

1. [Architecture Philosophy](#1-architecture-philosophy)
2. [Project Tree](#2-project-tree)
3. [Folder Structure Deep Dive](#3-folder-structure-deep-dive)
4. [Data Flow Diagrams](#4-data-flow-diagrams)
5. [Security Implementation Guide](#5-security-implementation-guide)
6. [Redis Caching Strategy](#6-redis-caching-strategy)
7. [AI Quota Protection Mapping (12-Layer)](#7-ai-quota-protection-mapping-12-layer)
8. [Scaling & Extension Guide](#8-scaling--extension-guide)
9. [Developer Onboarding](#9-developer-onboarding)

---

## 1. Architecture Philosophy

### 1.1 Three-Layer Data Model

AcadionAI enforces a strict separation between **source of truth**, **speed layer**, and **enforcement layer**:

```
┌─────────────────────────────────────────────────────────────────────┐
│                        ENFORCEMENT LAYER                            │
│                     FastAPI Backend (Render)                         │
│                                                                     │
│  • Never trusts frontend-provided school_id                         │
│  • Extracts school_id from verified JWT claims                      │
│  • Loads permissions from Redis (cache) or Postgres (fallback)      │
│  • Enforces module access, feature flags, quotas BEFORE execution   │
│  • Proxies ALL AI calls with pre-checks and post-logging            │
├─────────────────────────────────────────────────────────────────────┤
│                          SPEED LAYER                                │
│                      Upstash Redis (Cache)                          │
│                                                                     │
│  • Cached school config      → school:{id}:config      (TTL: 1hr)  │
│  • AI usage counter          → school:{id}:ai_used_month (atomic)   │
│  • Rate limit buckets        → school:{id}:rate_limit_bucket        │
│  • Circuit breaker state     → global:circuit_breaker:state         │
│  • Rolling spend tracker     → global:ai_spend_5min                 │
├─────────────────────────────────────────────────────────────────────┤
│                       SOURCE OF TRUTH                               │
│                    Supabase PostgreSQL (RLS)                         │
│                                                                     │
│  • Module enablement         → school_modules table                 │
│  • Feature flags             → feature_flags + school_feature_flags │
│  • AI quotas & limits        → school_ai_quotas table               │
│  • Usage history             → ai_usage_records (partitioned)       │
│  • Audit trail               → audit_logs (partitioned)             │
│  • All domain data           → students, teachers, payments, etc.   │
└─────────────────────────────────────────────────────────────────────┘
```

**Why this matters:**
- **Redis** handles high-frequency reads (config checks on every request) and atomic counters (AI quota tracking that must be race-condition-safe).
- **Postgres** is the canonical record — if Redis loses data (restart, eviction), the system rebuilds from Postgres within one cache miss.
- **Backend** is the enforcer — the frontend displays module state for UX, but the backend is the **authoritative gatekeeper** that blocks unauthorized access.

### 1.2 Why Module Enforcement Happens at Backend Level

The frontend may show or hide UI elements based on cached school config, but this is **cosmetic only**. A malicious user can craft API requests directly. Therefore:

- Every protected endpoint declares its module requirement via `Depends(require_module("finance"))`.
- The dependency loads the school's canonical config (Redis → Postgres fallback).
- If the module is disabled, the request is rejected with `403 Forbidden` **before** any business logic executes.
- Business logic code never checks module state — it's guaranteed by the dependency chain.

### 1.3 Multi-Tenancy Enforcement

School isolation is enforced at **three levels**:

| Level | Mechanism | Location |
|-------|-----------|----------|
| **Database** | Row Level Security (RLS) on every table | Supabase Postgres policies |
| **Application** | `school_id` extracted from JWT, never from request body | `middleware/auth.py` |
| **Repository** | Base repository auto-filters all queries by `school_id` | `repositories/base.py` |

A request can never access another school's data because:
1. The JWT contains the `school_id` claim set by Supabase Auth.
2. The auth middleware extracts it and attaches to `request.state`.
3. Every repository query includes `WHERE school_id = :school_id`.
4. RLS on Postgres provides a final safety net even if application logic has a bug.

### 1.4 Caching vs Source of Truth

| Data | Source of Truth | Cached In | TTL | Invalidation Trigger |
|------|----------------|-----------|-----|---------------------|
| School config (modules, features) | `school_modules` + `feature_flags` tables | Redis `school:{id}:config` | 1 hour | Admin toggles module/feature |
| AI monthly usage | `ai_usage_records` table (aggregated) | Redis `school:{id}:ai_used_month` | Until month reset | Every AI call (atomic increment) |
| AI monthly limit | `school_ai_quotas` table | Redis `school:{id}:monthly_limit` | 1 hour | Admin updates quota |
| Rate limit bucket | Computed (algorithm) | Redis `school:{id}:rate_limit_bucket` | Auto-refill | Token bucket algorithm |
| Circuit breaker | Computed (algorithm) | Redis `global:circuit_breaker:state` | Auto-recovery timer | Spend threshold breach |

---

## 2. Project Tree

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py                          # FastAPI app entry — registers routers, middleware, events, error handlers
│   │
│   ├── core/                            # ── Core utilities shared across the entire application ──
│   │   ├── __init__.py
│   │   ├── config.py                    # Pydantic BaseSettings — all env vars loaded here
│   │   ├── security.py                  # JWT verification, HMAC signing, Fernet encrypt/decrypt helpers
│   │   ├── constants.py                 # Magic numbers, TTLs, thresholds, default values
│   │   ├── exceptions.py               # Custom exception hierarchy (ModuleNotEnabledError, QuotaExceededError, etc.)
│   │   ├── logging.py                  # Structured JSON logging setup, correlation IDs, school context injection
│   │   └── events.py                   # App startup/shutdown — init DB pool, Redis, Sentry
│   │
│   ├── db/                              # ── Database session and base model ──
│   │   ├── __init__.py
│   │   ├── session.py                   # Async SQLAlchemy engine, connection pool, get_db() dependency
│   │   └── base.py                      # Declarative base, common mixins (school_id, timestamps, soft-delete)
│   │
│   ├── models/                          # ── SQLAlchemy ORM models (mirrors Supabase schema) ──
│   │   ├── __init__.py
│   │   ├── school.py                    # School, Module, SchoolModule, FeatureFlag, SchoolFeatureFlag
│   │   ├── user.py                      # Profile (encrypted Aadhaar), UserRole
│   │   ├── ai_quota.py                  # SchoolAIQuota, AIUsageRecord (partitioned)
│   │   ├── audit.py                     # AuditLog (partitioned), ServiceAPIKey (encrypted, rotation)
│   │   ├── academic.py                  # Student, Teacher, Class, Subject, Exam, Mark, Attendance
│   │   ├── finance.py                   # Invoice, Payment, FeeComponent, Discount, RazorpayWebhookLog
│   │   └── timetable.py                # Timetable, ClassPeriod, TimetableConstraint
│   │
│   ├── schemas/                         # ── Pydantic models for request/response validation ──
│   │   ├── __init__.py
│   │   ├── common.py                    # PaginationParams, PaginatedResponse, ErrorResponse, HealthCheck
│   │   ├── school.py                    # SchoolConfigResponse, ModuleStatusResponse, FeatureFlagResponse
│   │   ├── user.py                      # UserProfile, TokenClaims, RoleAssignment
│   │   ├── ai.py                        # AIGenerateRequest/Response, AIUsageSummary, CostEstimate
│   │   ├── academic.py                  # Student/Teacher/Class/Exam CRUD schemas
│   │   ├── finance.py                   # Invoice, Payment, RazorpayWebhookPayload schemas
│   │   └── timetable.py                # TimetableGenerateRequest, PeriodSlot, TimetableResponse
│   │
│   ├── repositories/                    # ── Data access layer (DB queries only — no business logic) ──
│   │   ├── __init__.py
│   │   ├── base.py                      # Abstract base: CRUD ops, auto school_id filtering, pagination
│   │   ├── school_repo.py              # School config loading, module/feature queries
│   │   ├── user_repo.py                # Profile CRUD with encryption, role lookups
│   │   ├── ai_quota_repo.py            # Quota lookups, usage record insertion, aggregation
│   │   ├── audit_repo.py               # Audit log insert/search (partitioned table)
│   │   ├── academic_repo.py            # Student, teacher, class, exam, attendance queries
│   │   ├── finance_repo.py             # Invoice, payment, fee structure, webhook log queries
│   │   └── timetable_repo.py           # Timetable, period, constraint queries
│   │
│   ├── services/                        # ── Business logic layer ──
│   │   ├── __init__.py
│   │   ├── school_config_service.py     # Config loading, caching (Redis), invalidation, module/feature checks
│   │   ├── audit_service.py             # Structured audit log writing, async non-blocking
│   │   ├── academic_service.py          # Enrollment, attendance, exam, report card logic
│   │   ├── finance_service.py           # Fee structures, invoicing, payment reconciliation
│   │   ├── timetable_service.py         # Manual timetable CRUD, AI generation orchestration
│   │   │
│   │   ├── ai/                          # ── AI subsystem (ALL AI logic lives here) ──
│   │   │   ├── __init__.py
│   │   │   ├── llm_proxy.py             # OpenRouter API client — the ONLY module that talks to LLM
│   │   │   ├── quota_manager.py         # Atomic quota check/increment/refund/logging/alerts
│   │   │   ├── cost_estimator.py        # tiktoken token counting, model pricing, safety margin
│   │   │   ├── circuit_breaker.py       # Global panic switch — OPEN/CLOSED/HALF_OPEN state machine
│   │   │   └── prompt_builder.py        # Per-feature prompt templates, PII stripping, context injection
│   │   │
│   │   └── payment/                     # ── Payment gateway integration ──
│   │       ├── __init__.py
│   │       ├── razorpay_gateway.py      # Order creation, signature verification, key decryption
│   │       └── webhook_handler.py       # Webhook event routing, idempotency, audit logging
│   │
│   ├── dependencies/                    # ── FastAPI Depends() injection points ──
│   │   ├── __init__.py
│   │   ├── auth.py                      # get_current_user(), require_role(), get_school_id()
│   │   ├── module_guard.py              # require_module(), require_feature() — enforcement gates
│   │   ├── ai_guard.py                  # require_ai_feature(), check_rate_limit(), check_circuit_breaker(),
│   │   │                                #   check_and_reserve_quota() — full 12-layer AI protection
│   │   └── database.py                  # get_db(), get_repository() — session/repo injection
│   │
│   ├── middleware/                       # ── Request processing pipeline ──
│   │   ├── __init__.py
│   │   ├── auth.py                      # JWT verification on every request (Supabase RS256)
│   │   ├── school_context.py            # Load school config, attach to request.state
│   │   ├── rate_limiter.py              # Token bucket algorithm (Redis) — per-school + IP-based
│   │   ├── request_logging.py           # Correlation ID, structured request/response logging
│   │   └── cors.py                      # CORS configuration (strict origins in production)
│   │
│   ├── infrastructure/                  # ── External service client wrappers ──
│   │   ├── __init__.py
│   │   ├── redis_client.py              # Upstash Redis: cache ops, atomic counters, rate limit helpers
│   │   ├── storage_client.py            # Cloudflare R2: upload, download, presigned URLs
│   │   ├── encryption.py                # Fernet encrypt/decrypt for Aadhaar, Razorpay keys, API keys
│   │   └── http_client.py              # Shared httpx.AsyncClient with pooling, retries, timeouts
│   │
│   ├── api/                             # ── API route definitions ──
│   │   ├── __init__.py
│   │   ├── router.py                    # Master router — aggregates all v1 routers under /api/v1
│   │   └── v1/                          # ── Version 1 endpoints ──
│   │       ├── __init__.py
│   │       ├── health.py                # GET /health, GET /health/detailed (no auth)
│   │       ├── auth.py                  # Profile management, token verification
│   │       ├── schools.py               # School CRUD (super_admin only)
│   │       ├── students.py              # Student CRUD [requires: academics module]
│   │       ├── teachers.py              # Teacher CRUD [requires: academics module]
│   │       ├── classes.py               # Class/section management [requires: academics module]
│   │       ├── attendance.py            # Attendance submission [requires: academics module]
│   │       ├── finance.py               # Invoices, payments, fee structure [requires: finance module]
│   │       ├── timetable.py             # Timetable CRUD + AI generation [requires: timetable module]
│   │       ├── ai.py                    # AI features — timetable gen, reports, insights [full AI guard]
│   │       ├── admin.py                 # Module toggles, quota mgmt, cache, circuit breaker [admin+]
│   │       ├── reports.py               # Academic, attendance, finance, AI usage reports
│   │       ├── files.py                 # File upload/download via R2 presigned URLs
│   │       └── webhooks.py              # Razorpay webhooks (no JWT — signature verified)
│   │
│   └── workers/                         # ── Background jobs (separate process or Render cron) ──
│       ├── __init__.py
│       ├── scheduler.py                 # APScheduler entry point — registers all cron jobs
│       ├── quota_reset.py               # Monthly: reset Redis AI counters, archive usage
│       ├── key_rotation.py              # Weekly: rotate internal service keys (24hr overlap)
│       ├── usage_sync.py                # Every 15min: sync Redis counters ↔ Postgres
│       ├── report_generation.py         # Nightly: AI report generation (per-school, quota-checked)
│       └── partition_maintenance.py     # Monthly: create next month's table partitions
│
├── alembic/                             # ── Database migrations ──
│   ├── env.py                           # Alembic config for async SQLAlchemy + Supabase
│   └── versions/                        # Auto-generated migration files
│       └── .gitkeep
│
├── tests/                               # ── Test suite (structure only) ──
│   ├── __init__.py
│   ├── conftest.py                      # Shared fixtures: test_app, mock_redis, auth_headers()
│   ├── unit/
│   │   ├── __init__.py
│   │   ├── test_api/                    # Route handler tests
│   │   ├── test_services/               # Business logic tests
│   │   ├── test_dependencies/           # Module guard, AI guard tests
│   │   ├── test_middleware/             # Auth, rate limiter tests
│   │   ├── test_infrastructure/         # Redis, R2, encryption client tests
│   │   └── test_workers/               # Background job tests
│   ├── integration/                     # Full request flow tests
│   │   └── __init__.py
│   └── fixtures/                        # Test data factories
│       └── __init__.py
│
├── alembic.ini                          # Alembic configuration
├── requirements.txt                     # Python dependencies (pinned versions)
├── pyproject.toml                       # Project metadata, pytest/ruff/mypy config
├── Dockerfile                           # Multi-stage build, non-root user, health check
├── docker-compose.yml                   # Local dev: API + Redis + Worker
├── render.yaml                          # Render Blueprint: web service + worker + env groups
├── logging.yaml                         # Structured JSON logging config (per-logger)
├── .env.example                         # Environment variable template (NEVER commit .env)
└── .gitignore                           # Python, env, IDE, OS exclusions
```

---

## 3. Folder Structure Deep Dive

### 3.1 `app/core/` — Foundation Layer

**What it contains:** Configuration, security primitives, constants, exceptions, logging, and lifecycle events.

**What it owns:** Everything that the rest of the application depends on, but that depends on nothing within the app.

| File | Responsibility | Example Use |
|------|---------------|-------------|
| `config.py` | Load ALL environment variables via Pydantic `BaseSettings` | `settings.DATABASE_URL`, `settings.REDIS_URL` |
| `security.py` | JWT decode/verify, HMAC sign/verify, Fernet encrypt/decrypt | Called by auth middleware, encryption infrastructure |
| `constants.py` | All magic numbers and defaults in one place | `CACHE_TTL_SCHOOL_CONFIG = 3600` |
| `exceptions.py` | Custom exception classes → HTTP status code mapping | `raise ModuleNotEnabledError("finance")` → 403 |
| `logging.py` | JSON logger setup with school_id/request_id context | Every module imports `get_logger(__name__)` |
| `events.py` | Startup: init pools, Sentry; Shutdown: close connections | Registered in `main.py` lifespan |

**Interactions:** Every other package imports from `core/`. Nothing in `core/` imports from other app packages.

---

### 3.2 `app/db/` — Database Connection

**What it contains:** SQLAlchemy async engine, session factory, base model class.

| File | Responsibility |
|------|---------------|
| `session.py` | Engine creation with connection pooling, `get_db()` dependency |
| `base.py` | Declarative base + mixins (school_id, created_at, updated_at, soft_delete) |

**Connection pooling config** (tuned for Supabase free tier):
- `pool_size=5` — concurrent connections in the pool
- `max_overflow=10` — burst connections beyond pool_size
- `pool_recycle=300` — recycle stale connections every 5 minutes

**Critical:** Uses Supabase Transaction Pooler (port `6543`) for API requests, Session Pooler (port `5432`) for Alembic migrations.

---

### 3.3 `app/models/` — ORM Layer

**What it contains:** SQLAlchemy model definitions that mirror the existing Supabase schema.

**What it does NOT do:** These models do not create tables — the schema already exists in Supabase. Models exist for ORM query building and Alembic migration tracking.

| File | Tables Mapped |
|------|--------------|
| `school.py` | `schools`, `modules`, `school_modules`, `feature_flags`, `school_feature_flags` |
| `user.py` | `profiles`, `user_roles` |
| `ai_quota.py` | `school_ai_quotas`, `ai_usage_records` (partitioned) |
| `audit.py` | `audit_logs` (partitioned), `service_api_keys` |
| `academic.py` | `students`, `teachers`, `classes`, `subjects`, `exams`, `marks`, `student_attendance` |
| `finance.py` | `invoices`, `payments`, `fee_components`, `discounts` |
| `timetable.py` | `timetable`, `class_periods`, `timetable_constraints` |

**All models** inherit the `school_id` column from `base.py` mixins. This ensures every model is multi-tenant by default.

---

### 3.4 `app/schemas/` — Request/Response Contracts

**What it contains:** Pydantic V2 models for input validation and response serialization.

**Pattern:** Each domain has schemas for `Create`, `Update`, `Response`, and `List` operations.

**Key schema:** `common.py` contains shared types used across all domains:
- `PaginationParams` — reusable `offset`, `limit`, `sort_by`, `sort_order`
- `PaginatedResponse[T]` — generic paginated wrapper
- `ErrorResponse` — standardized error payload matching exception handlers

**Security in schemas:** `UserProfile` response masks Aadhaar to `XXXX-XXXX-1234`. The full value is never serialized.

---

### 3.5 `app/repositories/` — Data Access Layer

**What it contains:** All database queries. No business logic.

**Key design decision:** The `base.py` repository provides automatic `school_id` filtering:

```
BaseRepository.get_all(school_id) → SELECT * FROM table WHERE school_id = :school_id
```

Every child repository inherits this. A developer cannot accidentally write a cross-school query without explicitly bypassing the base class (which code review would catch).

**Interactions:**
- Called by **services** only — routes never call repositories directly.
- Uses **prepared statements** for all queries (SQL injection prevention).
- Provides `explain_analyze()` wrapper for performance debugging.

---

### 3.6 `app/services/` — Business Logic Layer

**What it contains:** All business rules, orchestration, and domain logic.

| Service | Responsibility | Key Dependencies |
|---------|---------------|-----------------|
| `school_config_service.py` | Cache management, module/feature lookups | Redis client, school_repo |
| `audit_service.py` | Async audit log writing | audit_repo |
| `academic_service.py` | Student, teacher, exam workflows | academic_repo, audit_service |
| `finance_service.py` | Invoicing, payment reconciliation | finance_repo, razorpay_gateway, audit_service |
| `timetable_service.py` | Timetable CRUD, AI generation orchestration | timetable_repo, AI subsystem |

**Pattern:** Services use repositories for data access and infrastructure clients for external services. They never import from `api/` or `middleware/`.

---

### 3.7 `app/services/ai/` — AI Subsystem

**What it contains:** Everything related to AI features. **No AI calls happen outside this package.**

```
┌──────────────────────────────────────────────────────────┐
│                    AI SUBSYSTEM                           │
│                                                          │
│  prompt_builder.py  → Build & sanitize prompts           │
│  cost_estimator.py  → Count tokens, estimate cost        │
│  quota_manager.py   → Check/reserve/refund/log quotas    │
│  circuit_breaker.py → Global spend safety switch         │
│  llm_proxy.py       → ONLY file that calls OpenRouter    │
│                                                          │
└──────────────────────────────────────────────────────────┘
```

**Why isolated:** Centralizing AI logic means:
- Cost control is enforced in one place
- API key exposure surface is minimal (only `llm_proxy.py` holds the key)
- Adding a new AI feature only requires a new prompt template and route

---

### 3.8 `app/services/payment/` — Payment Subsystem

**What it contains:** Razorpay integration for school fee collection.

**Security-critical design:**
- Each school has its own Razorpay key_id and key_secret (encrypted in `schools` table).
- Keys are decrypted at runtime per-request — never cached in plaintext.
- Webhook handler verifies HMAC-SHA256 signatures before processing events.
- Idempotency: duplicate webhook event IDs are rejected.

---

### 3.9 `app/dependencies/` — FastAPI Injection Guards

**What it contains:** Reusable `Depends()` functions that enforce security, modules, and quotas at the routing layer.

**This is the most critical package for security enforcement.** It implements the dependency chain:

```
auth.py          → WHO is calling? (JWT → user_id, school_id, role)
module_guard.py  → CAN their school access this module/feature?
ai_guard.py      → CAN they afford this AI call? (quota, rate, circuit breaker)
database.py      → Inject DB session and typed repositories
```

**Route example showing the chain:**
```python
@router.post("/generate-timetable",
    dependencies=[
        Depends(require_module("timetable")),
        Depends(require_feature("ai_timetable")),
        Depends(check_rate_limit),
        Depends(check_circuit_breaker),
    ])
async def generate_timetable(
    user=Depends(get_current_user),
    quota_ctx=Depends(check_and_reserve_quota),
    ...
):
    # If we reach here, ALL checks passed
    ...
```

---

### 3.10 `app/middleware/` — Request Pipeline

**What it contains:** FastAPI middleware that processes every request.

**Execution order** (outermost → innermost):
1. `cors.py` — Handle CORS preflight
2. `request_logging.py` — Generate correlation ID, start timer
3. `auth.py` — Verify JWT, extract claims, attach to `request.state`
4. `school_context.py` — Load school config, attach to `request.state`
5. `rate_limiter.py` — Check token bucket, reject if exhausted

**After middleware, FastAPI dependency injection runs** (auth deps → module guards → AI guards → route handler).

---

### 3.11 `app/infrastructure/` — External Service Clients

**What it contains:** Thin wrappers around third-party SDKs.

| Client | Wraps | Used By |
|--------|-------|---------|
| `redis_client.py` | Upstash Redis (redis-py async) | school_config_service, quota_manager, rate_limiter, circuit_breaker |
| `storage_client.py` | Cloudflare R2 (boto3 S3-compatible) | File upload/download routes |
| `encryption.py` | cryptography.fernet.Fernet | Razorpay key decrypt, Aadhaar encrypt, API key encrypt |
| `http_client.py` | httpx.AsyncClient | LLM proxy (OpenRouter), future integrations |

**Design principle:** Infrastructure clients are stateless wrappers. They don't contain business logic — they translate between our internal interfaces and external APIs.

---

### 3.12 `app/api/v1/` — Route Definitions

**What it contains:** FastAPI router definitions — endpoint paths, HTTP methods, request/response types, and dependency chains.

**What it does NOT contain:** Business logic. Routes are thin: validate input, call service, return response.

**Routing convention:**
- All routes under `/api/v1/` prefix
- Grouped by domain (students, finance, ai, etc.)
- Each file exports a `router = APIRouter()` that's registered in `api/router.py`
- Module guards applied at router level, not per-endpoint (unless mixed)

**Special routes:**
- `health.py` — No auth, no rate limit. Used by Render health checks.
- `webhooks.py` — No JWT auth. Verified by HMAC signature instead.

---

### 3.13 `app/workers/` — Background Jobs

**What it contains:** Scheduled tasks that run independently of the API process.

| Worker | Schedule | What It Does |
|--------|----------|-------------|
| `scheduler.py` | Entry point | Registers all jobs with APScheduler |
| `quota_reset.py` | Monthly (1st) | Reset Redis AI counters, archive to DB |
| `key_rotation.py` | Weekly | Rotate internal service keys with 24hr overlap |
| `usage_sync.py` | Every 15 min | Sync Redis counters ↔ Postgres (drift correction) |
| `report_generation.py` | Nightly | AI report generation per school (quota-checked) |
| `partition_maintenance.py` | Monthly (25th) | Create next month's table partitions |

**Safety guarantees for every worker:**
1. Check module enablement before processing a school
2. Check quota before consuming AI credits
3. Log to audit trail
4. Skip gracefully on failure (don't block other schools)
5. Idempotent (safe to re-run)

---

## 4. Data Flow Diagrams

### 4.1 Regular API Call — `GET /api/v1/students`

```
Client                  FastAPI                     Dependencies              Service                    Repository               Postgres
  │                       │                            │                        │                           │                       │
  │── GET /students ──►   │                            │                        │                           │                       │
  │   + Authorization:    │                            │                        │                           │                       │
  │     Bearer <JWT>      │                            │                        │                           │                       │
  │                       │                            │                        │                           │                       │
  │                    ┌──┴──┐                          │                        │                           │                       │
  │                    │MIDDLEWARE PIPELINE             │                        │                           │                       │
  │                    │ 1. CORS check                 │                        │                           │                       │
  │                    │ 2. Correlation ID              │                        │                           │                       │
  │                    │ 3. JWT verify ─────► Supabase public key (RS256)       │                           │                       │
  │                    │    Extract: school_id, user_id, role                   │                           │                       │
  │                    │ 4. Load school config ──► Redis GET school:{id}:config │                           │                       │
  │                    │    (cache hit: use cached)     │ (cache miss: query DB, rebuild, SET in Redis)     │                       │
  │                    │ 5. Rate limit check ──► Redis DECR school:{id}:rate_limit_bucket                  │                       │
  │                    └──┬──┘                          │                        │                           │                       │
  │                       │                            │                        │                           │                       │
  │                       │── Depends(require_module   │                        │                           │                       │
  │                       │    ("academics")) ────────►│                        │                           │                       │
  │                       │                            │── Check config          │                           │                       │
  │                       │                            │   ["modules"]           │                           │                       │
  │                       │                            │   ["academics"]         │                           │                       │
  │                       │                            │   ["enabled"] == True   │                           │                       │
  │                       │                            │                        │                           │                       │
  │                       │── Depends(require_role     │                        │                           │                       │
  │                       │    ("teacher","admin")) ──►│                        │                           │                       │
  │                       │                            │── Check role from JWT   │                           │                       │
  │                       │                            │                        │                           │                       │
  │                       │── Call route handler ─────────────────────────────► │                           │                       │
  │                       │                            │                        │── list_students ─────────►│                       │
  │                       │                            │                        │   (school_id=<from JWT>)  │── SELECT * FROM       │
  │                       │                            │                        │                           │   students             │
  │                       │                            │                        │                           │   WHERE school_id=...  │
  │                       │                            │                        │                           │   ORDER BY created_at  │
  │                       │                            │                        │                           │   LIMIT 20 OFFSET 0   │
  │                       │                            │                        │                           │◄── rows ──────────────│
  │                       │                            │                        │◄── [Student] ─────────────│                       │
  │                       │◄──── PaginatedResponse ────────────────────────────│                           │                       │
  │◄── 200 JSON ──────── │                            │                        │                           │                       │
```

---

### 4.2 AI-Powered Endpoint — `POST /api/v1/ai/timetable/generate` (12 Protection Layers)

```
Client                 Middleware            Dependencies (ai_guard.py)         AI Subsystem                   Redis                  Postgres
  │                       │                       │                               │                             │                       │
  │── POST /ai/timetable/│                       │                               │                             │                       │
  │   generate ──────────►│                       │                               │                             │                       │
  │                       │                       │                               │                             │                       │
  │                  [Layer 1: JWT Verify]         │                               │                             │                       │
  │                  middleware/auth.py            │                               │                             │                       │
  │                  Extract school_id,           │                               │                             │                       │
  │                  user_id, role                │                               │                             │                       │
  │                       │                       │                               │                             │                       │
  │                  [Layer 2: Module Check] ─────►│                               │                             │                       │
  │                  dependencies/module_guard.py  │                               │                             │                       │
  │                  require_module("timetable")   │── GET school:{id}:config ──────────────────────────────────►│                       │
  │                  Is timetable enabled?         │◄── config JSON ─────────────────────────────────────────────│                       │
  │                  YES → continue                │                               │                             │                       │
  │                       │                       │                               │                             │                       │
  │                  [Layer 3: Feature Flag] ─────►│                               │                             │                       │
  │                  dependencies/ai_guard.py      │                               │                             │                       │
  │                  require_ai_feature(           │── Check config.feature_flags   │                             │                       │
  │                    "ai_timetable")             │   .ai_timetable.enabled       │                             │                       │
  │                  YES → continue                │                               │                             │                       │
  │                       │                       │                               │                             │                       │
  │                  [Layer 4: Rate Limit] ───────►│                               │                             │                       │
  │                  middleware/rate_limiter.py     │── GET school:{id}:            │                             │                       │
  │                  Token bucket check            │   rate_limit_bucket ──────────────────────────────────────►│                       │
  │                                                │◄── tokens_remaining ───────────────────────────────────────│                       │
  │                                                │── DECR bucket (consume 1) ────────────────────────────────►│                       │
  │                  tokens > 0 → continue         │                               │                             │                       │
  │                       │                       │                               │                             │                       │
  │                  [Layer 5: Cost Estimation] ──►│───────────────────────────────►│                             │                       │
  │                  dependencies/ai_guard.py      │                               │── cost_estimator.py          │                       │
  │                                                │                               │   tiktoken count: ~500 tok   │                       │
  │                                                │                               │   Model: claude-3-haiku      │                       │
  │                                                │                               │   Est cost: $0.0012          │                       │
  │                                                │                               │   + 20% safety = $0.00144    │                       │
  │                       │                       │                               │                             │                       │
  │                  [Layer 6: Quota Pre-Check] ──►│                               │                             │                       │
  │                  dependencies/ai_guard.py      │── GET school:{id}:            │                             │                       │
  │                                                │   ai_used_month ─────────────────────────────────────────►│                       │
  │                                                │◄── $45.50 ────────────────────────────────────────────────│                       │
  │                                                │── GET school:{id}:            │                             │                       │
  │                                                │   monthly_limit ─────────────────────────────────────────►│                       │
  │                                                │◄── $50.00 ────────────────────────────────────────────────│                       │
  │                  $45.50 + $0.00144 ≤ $50.00    │                               │                             │                       │
  │                  YES → continue                │                               │                             │                       │
  │                       │                       │                               │                             │                       │
  │                  [Layer 7: Atomic Increment] ─►│                               │                             │                       │
  │                  services/ai/quota_manager.py   │── INCRBYFLOAT school:{id}:   │                             │                       │
  │                  Reserve estimated cost        │   ai_used_month 0.00144 ─────────────────────────────────►│                       │
  │                  (atomic — no race condition)   │◄── $45.50144 ─────────────────────────────────────────────│                       │
  │                       │                       │                               │                             │                       │
  │                  [Layer 8: Circuit Breaker] ──►│                               │                             │                       │
  │                  services/ai/circuit_breaker.py│── GET global:circuit_          │                             │                       │
  │                                                │   breaker:state ─────────────────────────────────────────►│                       │
  │                                                │◄── "CLOSED" ──────────────────────────────────────────────│                       │
  │                                                │── GET global:ai_spend_5min ──────────────────────────────►│                       │
  │                                                │◄── $12.00 ────────────────────────────────────────────────│                       │
  │                  $12.00 < $50.00 threshold     │                               │                             │                       │
  │                  State=CLOSED → continue       │                               │                             │                       │
  │                       │                       │                               │                             │                       │
  │                  [Layer 9: LLM Proxy Call] ────────────────────────────────────►│                             │                       │
  │                  services/ai/llm_proxy.py      │                               │── Build prompt               │                       │
  │                                                │                               │   (prompt_builder.py)        │                       │
  │                                                │                               │── POST openrouter.ai/api/v1  │                       │
  │                                                │                               │   Authorization: Bearer       │                       │
  │                                                │                               │     OPENROUTER_API_KEY        │                       │
  │                                                │                               │── Parse response              │                       │
  │                                                │                               │   actual: 520 in + 180 out   │                       │
  │                       │                       │                               │                             │                       │
  │                  [Layer 10: Usage Logging] ────────────────────────────────────►│                             │                       │
  │                  services/ai/quota_manager.py   │                               │── actual_cost = $0.0014      │                       │
  │                                                │                               │── INSERT ai_usage_records ───────────────────────────►│
  │                                                │                               │   (school_id, feature,        │                       │
  │                                                │                               │    model, tokens, cost)       │                       │
  │                                                │── INCRBYFLOAT school:{id}:   │                             │                       │
  │                                                │   ai_used_month              │                             │                       │
  │                                                │   ($0.0014 - $0.00144) ──────────────────────────────────►│                       │
  │                                                │   (delta correction: -$0.00004)                            │                       │
  │                       │                       │                               │                             │                       │
  │                  [Layer 11: Alert Check] ──────────────────────────────────────►│                             │                       │
  │                  services/ai/quota_manager.py   │                               │── usage_pct = 91%           │                       │
  │                                                │                               │── > 80% threshold?           │                       │
  │                                                │                               │── YES → queue alert email    │                       │
  │                       │                       │                               │                             │                       │
  │                  [Layer 12: Response] ─────────────────────────────────────────►│                             │                       │
  │◄── 200 JSON ──────── │                        │                               │── Return timetable JSON      │                       │
  │   { timetable: ... }  │                       │                               │                             │                       │
```

**On LLM failure (Layer 9 throws):**
```
  │                  [FAILURE BRANCH]
  │                  services/ai/quota_manager.py
  │                  → quota_ctx.refund()
  │                  → INCRBYFLOAT school:{id}:ai_used_month -0.00144  (reverse the reservation)
  │                  → INSERT ai_usage_records with status="failed"
  │◄── 502 Bad Gateway ─ │
```

---

### 4.3 Background Job — Nightly AI Report Generation

```
Scheduler (APScheduler)           Worker                     SchoolConfigService            AI Subsystem               Redis              Postgres
  │                                  │                            │                            │                         │                    │
  │── Trigger nightly job ──────────►│                            │                            │                         │                    │
  │   (report_generation.py)         │                            │                            │                         │                    │
  │                                  │── Query all active         │                            │                         │                    │
  │                                  │   schools ─────────────────────────────────────────────────────────────────────────────────────────────►│
  │                                  │◄── [school_1, school_2, ...] ─────────────────────────────────────────────────────────────────────────│
  │                                  │                            │                            │                         │                    │
  │                                  │── FOR EACH school: ────────►                            │                         │                    │
  │                                  │                            │                            │                         │                    │
  │                                  │   Step 1: Module check     │                            │                         │                    │
  │                                  │   is_module_enabled(        │                            │                         │                    │
  │                                  │     "ai_reports") ─────────►── Redis → config            │                         │                    │
  │                                  │                            │   ai_reports.enabled?       │                         │                    │
  │                                  │   If FALSE → SKIP school   │                            │                         │                    │
  │                                  │   Log: "Skipped, module    │                            │                         │                    │
  │                                  │          disabled"          │                            │                         │                    │
  │                                  │                            │                            │                         │                    │
  │                                  │   Step 2: Quota check      │                            │                         │                    │
  │                                  │   has_sufficient_quota? ──────────────────────────────────── GET ai_used_month ──►│                    │
  │                                  │                            │                            │◄── $45.50 ──────────────│                    │
  │                                  │   If INSUFFICIENT → SKIP   │                            │                         │                    │
  │                                  │   Log: "Skipped, quota     │                            │                         │                    │
  │                                  │          exhausted"         │                            │                         │                    │
  │                                  │                            │                            │                         │                    │
  │                                  │   Step 3: Generate report ────────────────────────────►│                         │                    │
  │                                  │   (Full AI protection:     │                            │── cost_estimator         │                    │
  │                                  │    quota reserve, LLM call,│                            │── quota reserve          │                    │
  │                                  │    usage logging, refund   │                            │── llm_proxy call         │                    │
  │                                  │    on failure)             │                            │── usage logging          │                    │
  │                                  │                            │                            │                         │                    │
  │                                  │   Step 4: Audit log ───────────────────────────────────────────────────────────────────────────────────►│
  │                                  │   INSERT audit_logs         │                            │                         │                    │
  │                                  │                            │                            │                         │                    │
  │                                  │── NEXT school              │                            │                         │                    │
  │                                  │                            │                            │                         │                    │
  │◄── Job complete ─────────────────│                            │                            │                         │                    │
```

---

### 4.4 Admin Action — Enable Module for a School (Cache Invalidation)

```
Admin UI              API (admin.py)         SchoolConfigService          Redis                   Postgres               Audit
  │                       │                       │                        │                        │                      │
  │── POST /admin/        │                       │                        │                        │                      │
  │   modules/toggle      │                       │                        │                        │                      │
  │   {module: "finance", │                       │                        │                        │                      │
  │    enabled: true}     │                       │                        │                        │                      │
  │                       │                       │                        │                        │                      │
  │                  [Auth: JWT verify]            │                        │                        │                      │
  │                  [Role: require_role("admin")] │                        │                        │                      │
  │                       │                       │                        │                        │                      │
  │                       │── toggle_module ──────►│                        │                        │                      │
  │                       │   (school_id, module,  │                        │                        │                      │
  │                       │    enabled=True)       │                        │                        │                      │
  │                       │                       │                        │                        │                      │
  │                       │                       │── Step 1: Update DB ───────────────────────────►│                      │
  │                       │                       │   UPDATE school_modules │                        │                      │
  │                       │                       │   SET enabled=true      │                        │                      │
  │                       │                       │   WHERE school_id=...   │                        │                      │
  │                       │                       │   AND module_id=...     │                        │                      │
  │                       │                       │                        │                        │                      │
  │                       │                       │── Step 2: Invalidate ──►│                        │                      │
  │                       │                       │   cache                 │                        │                      │
  │                       │                       │   DEL school:{id}:config│                        │                      │
  │                       │                       │   (Next request will    │                        │                      │
  │                       │                       │    rebuild from DB)     │                        │                      │
  │                       │                       │                        │                        │                      │
  │                       │                       │── Step 3: Audit log ───────────────────────────────────────────────────►│
  │                       │                       │   actor: admin_user_id  │                        │                      │
  │                       │                       │   action: module_toggle │                        │                      │
  │                       │                       │   before: {enabled:false}                       │                      │
  │                       │                       │   after: {enabled:true} │                        │                      │
  │                       │                       │                        │                        │                      │
  │                       │◄── ModuleStatusResponse│                        │                        │                      │
  │◄── 200 OK ───────────│                       │                        │                        │                      │
  │   {module: "finance", │                       │                        │                        │                      │
  │    enabled: true}     │                       │                        │                        │                      │
```

**Key insight:** The cache is **deleted, not updated**. The next request for this school triggers a cache miss, which rebuilds the full config from Postgres. This avoids partial cache updates that could lead to inconsistency.

---

## 5. Security Implementation Guide

### 5.1 Security Mechanism → File Location Map

| Security Mechanism | Primary File(s) | Description |
|-------------------|-----------------|-------------|
| **JWT Verification** | `middleware/auth.py`, `core/security.py` | RS256 signature verification using Supabase public key. Runs on every request. |
| **School Isolation** | `middleware/auth.py`, `repositories/base.py` | school_id from JWT (never from request). Base repo filters all queries. |
| **RLS Assumptions** | `db/base.py` (documented), Supabase dashboard | Backend assumes RLS is active. Even if app has a bug, Postgres blocks cross-school access. |
| **Role-Based Access** | `dependencies/auth.py` | `require_role("admin")` dependency. Checked after JWT, before route handler. |
| **Module Enforcement** | `dependencies/module_guard.py` | `require_module("finance")` dependency. Loads config from Redis/DB. |
| **Rate Limiting** | `middleware/rate_limiter.py` | Token bucket in Redis. Per-school (API) + per-IP (auth endpoints). |
| **Encryption at Rest** | `infrastructure/encryption.py` | Fernet symmetric encryption for Aadhaar, Razorpay keys, API keys. |
| **Secrets Management** | `core/config.py`, `.env.example` | All secrets from environment variables. Never hardcoded. Never logged. |
| **Audit Logging** | `services/audit_service.py`, `repositories/audit_repo.py` | Partitioned `audit_logs` table. Captures who, what, when, before/after. |
| **HMAC Signatures** | `core/security.py` | Signed requests for agent/batch operations. Prevents tampering. |
| **Webhook Verification** | `services/payment/webhook_handler.py` | Razorpay HMAC-SHA256 signature verification. |
| **Input Validation** | `schemas/*.py` | Pydantic V2 validates all inputs before they reach business logic. |
| **SQL Injection Prevention** | `repositories/base.py` | All queries use SQLAlchemy parameterized statements. |
| **CORS** | `middleware/cors.py` | Strict origin allowlist in production. |
| **Key Rotation** | `workers/key_rotation.py`, `models/audit.py` (ServiceAPIKey) | 24-hour overlap. Verification accepts active_key or previous_key. |

### 5.2 What is NEVER Done

| Anti-Pattern | Why Prohibited | Where Documented |
|-------------|----------------|-----------------|
| Trust school_id from request body | Client can forge school_id | `middleware/auth.py` |
| Cache decrypted Razorpay keys | Memory dump could expose keys | `services/payment/razorpay_gateway.py` |
| Log decrypted secrets | Log aggregation is not secure storage | `core/logging.py`, `infrastructure/encryption.py` |
| Bypass RLS with service role key | Service role key is for migrations only | `db/session.py` |
| Hardcode API keys | Rotation requires redeployment | `core/config.py` |
| Return full Aadhaar in API responses | PII exposure | `schemas/user.py` (masked) |

---

## 6. Redis Caching Strategy

### 6.1 Key Patterns

| Key Pattern | Value Type | TTL | Description |
|-------------|-----------|-----|-------------|
| `school:{id}:config` | JSON object | 1 hour | Full school config: modules, features, settings |
| `school:{id}:ai_used_month` | Float | Until monthly reset | Atomic counter: total AI spend this month (USD) |
| `school:{id}:monthly_limit` | Float | 1 hour | Cached monthly AI budget limit (USD) |
| `school:{id}:rate_limit_bucket` | Integer | Auto-refill | Token bucket: remaining requests |
| `school:{id}:rate_limit_last_refill` | Timestamp | No TTL | Last refill time for token bucket calculation |
| `ip:{ip}:login_rate_limit` | Integer | 15 minutes | IP-based rate limit for auth endpoints |
| `global:circuit_breaker:state` | String | Auto-recovery | `CLOSED` / `OPEN` / `HALF_OPEN` |
| `global:circuit_breaker:opened_at` | Timestamp | No TTL | When circuit breaker was last opened |
| `global:ai_spend_5min` | Float | 5 minutes (rolling) | Rolling 5-minute global AI spend window |

### 6.2 Cache Invalidation Triggers

| Event | Keys Invalidated | Trigger Location |
|-------|-----------------|-----------------|
| Admin toggles module | `school:{id}:config` | `services/school_config_service.py` |
| Admin updates feature flag | `school:{id}:config` | `services/school_config_service.py` |
| Admin changes AI quota | `school:{id}:monthly_limit` | `services/ai/quota_manager.py` |
| Monthly quota reset | `school:{id}:ai_used_month` | `workers/quota_reset.py` |
| Circuit breaker trips | `global:circuit_breaker:state` | `services/ai/circuit_breaker.py` |
| Super admin updates school | `school:{id}:config` | `services/school_config_service.py` |

### 6.3 Cache Miss Strategy

When a cache key is missing:
1. Query Postgres for canonical data (via repository)
2. Build the cache value object
3. `SET` in Redis with appropriate TTL
4. Return to caller

**This happens transparently** inside `school_config_service.py`. Callers don't know whether data came from cache or DB.

### 6.4 Redis Failure Handling

If Redis is unreachable:
- **Config lookups**: Fall back to direct Postgres query (slower but functional)
- **Atomic counters**: Fail-safe to Postgres query for current usage (degraded performance)
- **Rate limiting**: Switch to in-memory fallback (per-process, not perfect but prevents total outage)
- **Circuit breaker**: Default to `CLOSED` (allow requests, but log Redis failure to Sentry)

---

## 7. AI Quota Protection Mapping (12-Layer)

Each layer maps to specific files in the project:

| Layer | Protection | File(s) | Redis Keys Used |
|-------|-----------|---------|----------------|
| **1. JWT Verify** | Authentication | `middleware/auth.py`, `core/security.py` | — |
| **2. Module Check** | Module enablement | `dependencies/module_guard.py`, `services/school_config_service.py` | `school:{id}:config` |
| **3. Feature Flag** | AI feature enablement | `dependencies/ai_guard.py` | `school:{id}:config` (feature_flags section) |
| **4. Rate Limit** | DDoS prevention | `middleware/rate_limiter.py`, `infrastructure/redis_client.py` | `school:{id}:rate_limit_bucket` |
| **5. Cost Estimation** | Pre-call cost calculation | `services/ai/cost_estimator.py` | — (uses tiktoken locally) |
| **6. Quota Pre-Check** | Can school afford it? | `dependencies/ai_guard.py`, `services/ai/quota_manager.py` | `school:{id}:ai_used_month`, `school:{id}:monthly_limit` |
| **7. Atomic Increment** | Reserve estimated cost | `services/ai/quota_manager.py`, `infrastructure/redis_client.py` | `school:{id}:ai_used_month` (INCRBYFLOAT) |
| **8. Circuit Breaker** | Global panic switch | `services/ai/circuit_breaker.py` | `global:circuit_breaker:state`, `global:ai_spend_5min` |
| **9. LLM Proxy Call** | Actual AI request | `services/ai/llm_proxy.py`, `services/ai/prompt_builder.py`, `infrastructure/http_client.py` | — |
| **10. Usage Logging** | Record actual cost | `services/ai/quota_manager.py`, `repositories/ai_quota_repo.py` | `school:{id}:ai_used_month` (delta correction) |
| **11. Alert Check** | Usage threshold alert | `services/ai/quota_manager.py` | `school:{id}:ai_used_month`, `school:{id}:monthly_limit` |
| **12. Response** | Return result | `api/v1/ai.py` (route handler) | — |

### Failure Handling

| Failure Point | Action | File |
|--------------|--------|------|
| Layer 9 fails (LLM error) | Refund reserved cost via `INCRBYFLOAT -amount` | `services/ai/quota_manager.py` |
| Layer 9 timeout | Refund + log timeout | `services/ai/llm_proxy.py`, `services/ai/quota_manager.py` |
| Layer 10 fails (DB write error) | Redis counter is source of truth until next sync | `workers/usage_sync.py` reconciles |
| Circuit breaker trips mid-request | Return 503, other in-flight requests also blocked | `services/ai/circuit_breaker.py` |

---

## 8. Scaling & Extension Guide

### 8.1 Adding a New Module (e.g., "Transport")

Files to create/modify:

| Step | File | Action |
|------|------|--------|
| 1 | `app/models/transport.py` | New SQLAlchemy models (Route, Vehicle, Trip, etc.) |
| 2 | `app/schemas/transport.py` | New Pydantic schemas (Create/Update/Response) |
| 3 | `app/repositories/transport_repo.py` | New repository extending BaseRepository |
| 4 | `app/services/transport_service.py` | New service with business logic |
| 5 | `app/api/v1/transport.py` | New router with `Depends(require_module("transport"))` |
| 6 | `app/api/router.py` | Register new router: `api_router.include_router(transport.router)` |
| 7 | `alembic/versions/` | New migration for transport tables (auto-generated) |
| 8 | Supabase dashboard | Add RLS policies for new tables |
| 9 | `modules` table (DB) | INSERT new module record |

**Files you DON'T touch:** `core/`, `middleware/`, `dependencies/`, `infrastructure/`. The module guard system works automatically when you add the module record to the database and use `require_module()` on your routes.

### 8.2 Adding a New AI Feature (e.g., "AI Lesson Plans")

| Step | File | Action |
|------|------|--------|
| 1 | `feature_flags` table (DB) | INSERT `ai_lesson_plans` flag under relevant module |
| 2 | `app/services/ai/prompt_builder.py` | Add `build_lesson_plan_prompt()` template |
| 3 | `app/schemas/ai.py` | Add `LessonPlanGenerateRequest/Response` |
| 4 | `app/api/v1/ai.py` | Add route with `Depends(require_ai_feature("ai_lesson_plans"))` |

**The 12-layer protection applies automatically** when you use `ai_guard.py` dependencies. No need to implement quota checking, rate limiting, or circuit breaker logic — it's all provided by the dependency chain.

### 8.3 Adding a New Background Job

| Step | File | Action |
|------|------|--------|
| 1 | `app/workers/my_new_job.py` | New worker with module check + quota check + error handling |
| 2 | `app/workers/scheduler.py` | Register job with cron expression |
| 3 | `render.yaml` | If separate process needed, add worker service |

### 8.4 Connection Pooling Configuration

Located in: `app/core/config.py` (settings) and `app/db/session.py` (engine creation).

```
Render Starter (0.5 CPU / 512MB):
  DB_POOL_SIZE=5
  DB_MAX_OVERFLOW=10

Render Standard (1 CPU / 2GB):
  DB_POOL_SIZE=10
  DB_MAX_OVERFLOW=20

Render Pro (2+ CPU / 4GB+):
  DB_POOL_SIZE=20
  DB_MAX_OVERFLOW=40
```

Supabase free tier allows up to 60 direct connections. With transaction pooling (port 6543), each backend connection is short-lived and reused.

---

## 9. Developer Onboarding

### 9.1 Prerequisites

- **Python 3.11+** — install via pyenv or system package manager
- **Docker & Docker Compose** — for local Redis and optional full-stack dev
- **Git** — version control
- **Supabase account** — for database (or use local Supabase CLI)
- **Upstash account** — for Redis (or use local Redis via Docker)

### 9.2 Environment Setup

```bash
# 1. Clone the repository
git clone https://github.com/uh-bhinav/AcadionAI.git
cd AcadionAI/backend

# 2. Create virtual environment
python3.11 -m venv .venv
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set up environment variables
cp .env.example .env
# Edit .env with your Supabase, Upstash, and other credentials

# 5. Run database migrations
alembic upgrade head

# 6. Start the development server
uvicorn app.main:app --reload --port 8000

# OR use Docker Compose for full stack
docker-compose up
```

### 9.3 Running Locally

| Command | What It Does |
|---------|-------------|
| `uvicorn app.main:app --reload` | Start API server with hot-reload |
| `python -m app.workers.scheduler` | Start background worker process |
| `docker-compose up` | Start API + Redis + Worker together |
| `alembic upgrade head` | Apply all pending migrations |
| `alembic revision --autogenerate -m "description"` | Generate new migration |
| `pytest` | Run test suite |
| `pytest tests/unit/test_dependencies/` | Run specific test folder |

### 9.4 Key Configuration Files

| File | Purpose | When to Edit |
|------|---------|-------------|
| `backend/.env` | Local environment variables | After initial setup, when adding new secrets |
| `backend/.env.example` | Template for env vars | When adding new environment variables |
| `backend/app/core/config.py` | Settings class definition | When adding new settings |
| `backend/app/core/constants.py` | System-wide constants | When tuning thresholds, TTLs, limits |
| `backend/render.yaml` | Render deployment config | When changing deployment topology |
| `backend/logging.yaml` | Logging levels and formats | When debugging or changing log verbosity |
| `backend/alembic.ini` | Alembic config | Rarely — only if migration setup changes |
| `backend/pyproject.toml` | pytest, ruff, mypy config | When changing code quality rules |

### 9.5 Testing Module Enforcement Locally

To verify module guards work correctly:

1. **Create a test school** with specific modules enabled/disabled in Supabase.
2. **Generate a JWT** for a user in that school (via Supabase Auth).
3. **Call an endpoint** for a disabled module (e.g., `GET /api/v1/finance/invoices` when Finance is off).
4. **Expected:** 403 Forbidden with message "Finance module not enabled for this school."
5. **Enable the module** in `school_modules` table.
6. **Call again** — should succeed.

The `tests/conftest.py` file provides fixtures (`auth_headers(school_id, role)`, `sample_school_config`) that make writing these tests easy.

### 9.6 Project Conventions

| Convention | Example | Rationale |
|-----------|---------|-----------|
| File naming | `snake_case.py` | Python standard |
| Class naming | `PascalCase` | Python standard |
| Route naming | `kebab-case` in URL, `snake_case` function | REST convention + Python standard |
| Import order | stdlib → third-party → local | Enforced by ruff |
| Dependency injection | Always use `Depends()` | Testable, composable |
| Error handling | Raise custom exceptions, catch in handlers | Centralized error formatting |
| Logging | `logger = get_logger(__name__)` | Structured, contextualized |
| DB queries | Always via repository, never raw SQL in services | Separation of concerns |
| Secrets | Always from `settings.*`, never hardcoded | Rotatable, environment-specific |

---

## Architecture Decision Records

### ADR-001: Why FastAPI Dependencies Over Middleware for Module Guards
**Decision:** Module enforcement uses `Depends()` on routes, not middleware.
**Reason:** Middleware runs on ALL requests. Module guards should only run on routes that need them. Dependencies are composable, testable, and route-specific.

### ADR-002: Why Redis INCRBYFLOAT Over Postgres UPDATE for AI Counters
**Decision:** Atomic counters in Redis, synced to Postgres periodically.
**Reason:** Redis `INCRBYFLOAT` is atomic and sub-millisecond. Postgres `UPDATE ... SET counter = counter + X` requires a row lock, which under concurrent AI requests would create contention. Redis handles 100k+ ops/sec.

### ADR-003: Why Cache Deletion Over Cache Update on Config Changes
**Decision:** When a module is toggled, we DELETE the cache key, not UPDATE it.
**Reason:** Cache updates can partially fail (delete + set is not atomic). Deletion is simple and safe — the next request rebuilds from the source of truth (Postgres). One cache miss is acceptable for rare admin operations.

### ADR-004: Why Single AI Package Over Per-Feature AI Code
**Decision:** All AI logic lives in `services/ai/`, not spread across domain services.
**Reason:** Centralizes cost control, API key management, and circuit breaker logic. When adding a new AI feature, you add a prompt template and a route — the protection infrastructure is inherited automatically.

### ADR-005: Why Separate Worker Process Over In-Process Background Tasks
**Decision:** Background jobs run in a separate worker process (Render worker service).
**Reason:** API process should be stateless and fast. Long-running jobs (report generation, partition maintenance) would compete for CPU/memory on the 512MB API instance. Separate worker isolates concerns and can be scaled independently.

---

*This document is the single source of truth for the AcadionAI backend architecture. Keep it updated as the system evolves.*
