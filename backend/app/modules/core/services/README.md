# Core Module Services — Complete Technical Reference

**Last Updated:** 18 February 2026  
**Version:** 1.0  
**Framework:** FastAPI + SQLAlchemy 2.0 (Async)  
**Database:** PostgreSQL 15+ (Supabase)

---

## Table of Contents

1. [Overview](#overview)
2. [Architecture Principles](#architecture-principles)
3. [Service Inventory](#service-inventory)
4. [Detailed Service Documentation](#detailed-service-documentation)
   - [SchoolService](#1-schoolservice)
   - [ProfileService](#2-profileservice)
   - [RoleService](#3-roleservice)
   - [ModuleService](#4-moduleservice)
   - [AIQuotaService](#5-aiquotaservice)
   - [AuditService](#6-auditservice)
   - [APIKeyService](#7-apikeyservice)
   - [SettingsService](#8-settingsservice)
5. [Dependency Injection & Constructor Signatures](#dependency-injection--constructor-signatures)
6. [Transaction & Error Handling Patterns](#transaction--error-handling-patterns)
7. [Redis Cache Key Map](#redis-cache-key-map)
8. [Audit Logging Strategy](#audit-logging-strategy)
9. [Usage Examples](#usage-examples)

---

## Overview

The **services** package is the **business logic layer** of the core module. It sits between the API endpoints and the repository (data-access) layer, enforcing business rules, managing transactions, writing audit logs, and orchestrating infrastructure concerns (Redis caching, encryption, file storage).

### What Belongs in a Service?

| ✅ **Service Responsibility**             | ❌ **NOT a Service Responsibility**        |
| ----------------------------------------- | ------------------------------------------ |
| Business rule validation                  | SQL query construction (→ Repository)      |
| Transaction commit / rollback             | HTTP request/response shaping (→ API)      |
| Audit log creation                        | Database column definitions (→ Model)      |
| Redis cache invalidation                  | Request validation (→ Schema/Pydantic)     |
| Encryption / decryption orchestration     | Middleware concerns (→ Middleware)          |
| Cross-repository coordination             | Background job scheduling (→ Workers)      |
| Converting ORM models → response schemas  | Direct SQL execution (→ Repository)        |

### Quantitative Summary

| Metric                  | Count     |
| ----------------------- | --------- |
| **Service Classes**     | 8         |
| **Public Methods**      | 58        |
| **Private Methods**     | 7         |
| **Total Lines**         | ~3,570    |
| **Repository Dependencies** | 10 (across all services) |
| **Redis-Dependent Services** | 5 of 8    |
| **Encryption-Dependent Services** | 3 of 8 |
| **Files**               | 9 (8 services + `__init__.py`) |

### File Layout

```
services/
├── __init__.py               # 39 lines  — Public re-exports for all 8 services
├── school_service.py         # 754 lines — School CRUD, payment config, academic years
├── profile_service.py        # 634 lines — Profile CRUD, Aadhaar encryption, photo upload
├── role_service.py           # 380 lines — RBAC roles, user-role assignment, admin access
├── module_service.py         # 521 lines — Module subscriptions, feature flags
├── ai_quota_service.py       # 416 lines — AI credit quotas, usage recording
├── audit_service.py          # 273 lines — Audit trail queries, login attempt tracking
├── api_key_service.py        # 375 lines — Encrypted API key vault management
└── settings_service.py       # 400 lines — School settings, user preferences, config cache
```

---

## Architecture Principles

### 1. Constructor-Injected Dependencies

Every service receives its dependencies via the constructor — **no global state**. This makes services fully testable with mocked dependencies.

```python
class SchoolService:
    def __init__(
        self,
        session: AsyncSession,      # Database session — injected by FastAPI Depends
        redis: RedisClient,          # Redis client — injected by FastAPI Depends
        encryption: EncryptionService,  # Encryption service — injected by FastAPI Depends
    ) -> None:
        self.session = session
        self.school_repo = SchoolRepository(session)
        self.audit_repo = AuditRepository(session)
```

### 2. Service Owns the Transaction

Services call `session.commit()` on success and `session.rollback()` on failure. The repository layer only calls `session.flush()` to write to the DB buffer without committing.

```
API Endpoint
    └── Service.method()
            ├── repo.create(...)      # flush only
            ├── audit_repo.log(...)   # flush only
            └── session.commit()      # service commits the transaction
                  or
              session.rollback()      # service rolls back on error
```

**Why this matters:** Multiple repository operations within a single service method are transactional — they all succeed or all fail together.

### 3. Multi-Tenant Safety

Every school-scoped operation extracts `school_id` from `current_user` (which comes from the JWT via the auth middleware). The `school_id` is **never** accepted from request body, query params, or headers.

```python
async def get_school(self, school_id: int, current_user: dict) -> SchoolResponse:
    school = await self.school_repo.get(school_id)
    if school.school_id != current_user["school_id"]:
        raise AuthorizationError(...)  # Cross-tenant access blocked
```

### 4. Schema Boundary Enforcement

Services always return **Pydantic response schemas** — never raw ORM models. This ensures:
- Encrypted fields are excluded from responses
- Sensitive data is redacted
- Response structure is consistent and documented

```python
return SchoolResponse.model_validate(school)  # ORM → Pydantic
```

### 5. Audit-First Design

Every **mutation** (create, update, delete) writes an audit log entry before committing. The audit log captures:
- Who (`user_id`)
- What (`action`, `table_name`, `record_id`)
- When (`created_at`)
- Before/After (`old_data`, `new_data`)
- Context (`ip_address`, `request_id`)

---

## Service Inventory

| # | Service            | Lines | Methods | Repository Dependencies              | Infrastructure     | Scope       |
| - | ------------------ | ----- | ------- | ------------------------------------ | ------------------- | ----------- |
| 1 | `SchoolService`    | 754   | 9       | `SchoolRepository`, `AuditRepository` | Redis, Encryption  | School-scoped |
| 2 | `ProfileService`   | 634   | 9       | `ProfileRepository`, `SettingsRepository`, `AuditRepository` | Redis, Encryption, Storage | School-scoped |
| 3 | `RoleService`      | 380   | 12      | `RoleRepository`, `AdminAccessRepository`, `AuditRepository` | None | Global + School |
| 4 | `ModuleService`    | 521   | 11      | `ModuleRepository`, `FeatureFlagRepository`, `AuditRepository` | Redis | Global + School |
| 5 | `AIQuotaService`   | 416   | 8       | `AIQuotaRepository`, `AuditRepository` | Redis | School-scoped |
| 6 | `AuditService`     | 273   | 8       | `AuditRepository`                    | None                | School + Global |
| 7 | `APIKeyService`    | 375   | 7       | `ServiceAPIKeyRepository`, `AuditRepository` | Encryption | School-scoped |
| 8 | `SettingsService`  | 400   | 9       | `SettingsRepository`, `AuditRepository` | Redis | School + User |

---

## Detailed Service Documentation

---

### 1. SchoolService

**File:** `school_service.py` — 754 lines  
**Manages:** `School`, `AcademicYear`  
**Dependencies:** `AsyncSession`, `RedisClient`, `EncryptionService`

#### Purpose

The root entity service. Handles school CRUD, payment gateway configuration (Razorpay) with encryption, and academic year lifecycle management (create, activate, update).

#### Method Reference

| Method | Params | Returns | Description |
| ------ | ------ | ------- | ----------- |
| `get_school(school_id, current_user)` | `int`, `dict` | `SchoolResponse` | Get school with ownership validation |
| `get_school_with_active_year(current_user)` | `dict` | `dict` | School + active academic year |
| `get_school_config_summary(current_user)` | `dict` | `dict` | Cached dashboard summary (Redis 10min TTL) |
| `create_school(data, current_user, ip, request_id)` | `SchoolCreate`, ... | `SchoolResponse` | Create new school (super-admin) |
| `update_school(data, current_user, ip, request_id)` | `SchoolUpdate`, ... | `SchoolResponse` | Update school profile |
| `update_payment_config(keys, current_user, ip, request_id)` | Razorpay keys, ... | `SchoolResponse` | Encrypt & store payment credentials |
| `list_academic_years(current_user)` | `dict` | `list[AcademicYearResponse]` | List all academic years for school |
| `create_academic_year(data, current_user, ip, request_id)` | `AcademicYearCreate`, ... | `AcademicYearResponse` | Create with overlap validation |
| `set_active_academic_year(year_id, current_user, ip, request_id)` | `int`, ... | `AcademicYearResponse` | Deactivate all others, activate target |
| `update_academic_year(year_id, data, current_user, ip, request_id)` | `int`, `AcademicYearUpdate`, ... | `AcademicYearResponse` | Update metadata, optionally activate |

#### Business Rules

1. **Ownership validation** — `get_school()` verifies `school.school_id == current_user["school_id"]`
2. **Payment encryption** — Razorpay keys are encrypted via `EncryptionService` before storage. Raw keys are never persisted or returned.
3. **Academic year overlap check** — `create_academic_year()` validates that no existing year has an overlapping date range
4. **Single active year** — `set_active_academic_year()` deactivates ALL other years before activating the target
5. **Cache invalidation** — All mutations invalidate `school:{id}:config` in Redis

#### Redis Keys

| Key | TTL | Operations | Purpose |
| --- | --- | ---------- | ------- |
| `school:{id}:config` | 600s (10min) | GET/SET/DELETE | Dashboard config summary cache |

#### Error Scenarios

| Exception | When |
| --------- | ---- |
| `ResourceNotFoundError` | School or academic year doesn't exist |
| `AuthorizationError` | Cross-school access attempt |
| `DuplicateResourceError` | School name or academic year name conflict |
| `InvalidDataError` | Overlapping academic year dates |
| `EncryptionError` | Payment key encryption failure |

---

### 2. ProfileService

**File:** `profile_service.py` — 634 lines  
**Manages:** `Profile`, `UserPreference`  
**Dependencies:** `AsyncSession`, `RedisClient`, `EncryptionService`, `StorageClient`

#### Purpose

User identity management with PII protection. Handles profile CRUD, Aadhaar encryption, profile photo upload to Cloudflare R2, and user preference management with upsert pattern.

#### Method Reference

| Method | Returns | Description |
| ------ | ------- | ----------- |
| `get_own_profile(current_user)` | `ProfileResponse` | Get authenticated user's profile |
| `get_profile_by_id(user_id, current_user)` | `ProfileResponse` | Get any profile (admin) with school validation |
| `list_profiles(current_user, limit, offset, is_active)` | `list[ProfileResponse]` | Paginated profile list for school |
| `update_own_profile(data, current_user, ip, request_id)` | `ProfileResponse` | Update own profile fields |
| `update_aadhaar(user_id, aadhaar, current_user, ip, request_id)` | `ProfileResponse` | Encrypt & store Aadhaar number |
| `upload_profile_photo(user_id, file_data, content_type, current_user, ip, request_id)` | `ProfileResponse` | Upload photo to R2, update URL |
| `activate_profile(user_id, current_user, ip, request_id)` | `ProfileResponse` | Activate a user profile (admin) |
| `deactivate_profile(user_id, current_user, ip, request_id)` | `ProfileResponse` | Deactivate a user profile (admin) |
| `get_or_create_preferences(current_user)` | `UserPreferenceResponse` | Get prefs, creating defaults if missing |
| `update_preferences(data, current_user)` | `UserPreferenceResponse` | Merge-update user preferences |

#### Business Rules

1. **Cross-school detection** — `get_profile_by_id()` checks if the profile exists in a different school and raises `AuthorizationError` (not `ResourceNotFoundError`) to prevent information leakage
2. **Aadhaar handling** — Only the last 4 digits are logged in the audit trail: `"****{last4}"`
3. **Photo upload** — Files go to R2 path `student-photos/{user_id}.jpg` with 2MB max size
4. **Preference defaults** — First access creates: `{theme: "light", language: "en", timezone: "Asia/Kolkata", notifications: {sms: true, push: true, email: true}}`
5. **Preference merging** — `update_preferences()` merges incoming keys with existing (partial updates supported)

#### Infrastructure Dependencies

| Dependency | Purpose |
| ---------- | ------- |
| `EncryptionService` | Aadhaar encryption (`encrypt_aadhaar()`) |
| `StorageClient` | R2 photo upload (`upload_file()`) |
| `RedisClient` | Injected but not directly used in current implementation |

#### Error Scenarios

| Exception | When |
| --------- | ---- |
| `ResourceNotFoundError` | Profile doesn't exist |
| `AuthorizationError` | Profile belongs to different school |
| `EncryptionError` | Aadhaar encryption failure |
| `InvalidDataError` | Invalid Aadhaar format or photo file validation |

---

### 3. RoleService

**File:** `role_service.py` — 380 lines  
**Manages:** `Role`, `UserRole`, `AdminSchoolAccess`  
**Dependencies:** `AsyncSession` only (no Redis, no encryption)

#### Purpose

RBAC management. Handles role queries (global catalogue), user-role assignment/revocation with safety checks, and cross-school admin access grants.

#### Method Reference

| Method | Returns | Description |
| ------ | ------- | ----------- |
| `list_roles(is_system_role)` | `list[RoleResponse]` | List all platform roles |
| `get_role(role_id)` | `RoleResponse` | Get role by ID |
| `get_role_by_name(role_name)` | `RoleResponse` | Get role by unique name |
| `list_user_roles(user_id)` | `list[UserRoleResponse]` | List all roles for a user |
| `assign_role(user_id, role_id, current_user)` | `UserRoleResponse` | Assign role with audit |
| `revoke_role(user_id, role_id, current_user)` | `None` | Revoke role (minimum-one check) |
| `check_role(user_id, role_name)` | `bool` | Check if user holds a role |
| `list_users_with_role(role_name, current_user)` | `list[ProfileResponse]` | List users with a given role |
| `grant_admin_access(user_id, school_id, current_user)` | `AdminAccessResponse` | Grant cross-school admin access |
| `revoke_admin_access(access_id, current_user)` | `None` | Revoke admin access grant |
| `check_admin_access(user_id, school_id)` | `bool` | Check cross-school admin access |
| `list_admin_schools(user_id)` | `list[dict]` | List schools a user can admin |
| `list_school_admins(current_user)` | `list[ProfileResponse]` | List admins for caller's school |

#### Business Rules

1. **Roles are global** — No `school_id` on roles. They are system-seeded and read-only through the API.
2. **Minimum one role** — `revoke_role()` refuses to remove the last role from a user (raises `InvalidDataError`)
3. **Duplicate guard** — `assign_role()` lets `DuplicateResourceError` propagate if user already has the role
4. **Admin access duplicate guard** — `grant_admin_access()` explicitly checks `has_access()` before granting

#### Scope Notes

| Entity | Scope | `school_id` Filter? |
| ------ | ----- | ------------------- |
| `Role` | Global | No |
| `UserRole` | Global (joins user + role) | No |
| `AdminSchoolAccess` | Per-school grant | Yes (target school) |

---

### 4. ModuleService

**File:** `module_service.py` — 521 lines  
**Manages:** `Module`, `SchoolModule`, `FeatureFlag`, `SchoolFeatureFlag`  
**Dependencies:** `AsyncSession`, `RedisClient` (optional)

#### Purpose

Manages the platform module catalogue (global, read-only), per-school module subscriptions (enable/disable/update), and per-school feature flag toggles.

#### Method Reference

| Method | Returns | Description |
| ------ | ------- | ----------- |
| `list_modules(is_ai_powered, default_enabled)` | `list[ModuleResponse]` | List global module catalogue |
| `get_module(module_id)` | `ModuleResponse` | Get module by ID |
| `get_module_by_slug(slug)` | `ModuleResponse` | Get module by slug |
| `list_school_modules(current_user, enabled_only)` | `list[SchoolModuleResponse]` | List school's module subscriptions (cached) |
| `enable_module(payload, current_user)` | `SchoolModuleResponse` | Enable module for school |
| `disable_module(module_id, current_user)` | `None` | Disable module + cascade feature flags |
| `update_school_module(module_id, payload, current_user)` | `SchoolModuleResponse` | Update plan/settings |
| `is_module_enabled(module_slug, current_user)` | `bool` | Quick check for middleware/guards |
| `list_feature_flags(module_id, requires_credits)` | `list[FeatureFlagResponse]` | List global feature flags |
| `list_school_feature_flags(current_user, enabled_only)` | `list[SchoolFeatureFlagResponse]` | List school's flag states (cached) |
| `toggle_feature(flag_id, enabled, current_user, reason)` | `SchoolFeatureFlagResponse` | Enable/disable a feature flag |
| `is_feature_enabled(flag_name, current_user)` | `bool` | Quick check for middleware/guards |

#### Business Rules

1. **Cascade disable** — Disabling a module cascades: all feature flags belonging to that module are deactivated for the school
2. **Cache-first reads** — `list_school_modules()` and `list_school_feature_flags()` check Redis cache before DB
3. **Cache invalidation on writes** — Every mutation deletes `school:{id}:modules` and/or `school:{id}:features`
4. **Default disable reason** — If disabling a feature without a reason, defaults to `"Manually disabled"`
5. **Enrichment pattern** — Private helpers `_enrich_school_module()` and `_enrich_school_feature_flag()` resolve relationship metadata (module name, slug, flag name) from eagerly loaded ORM relationships

#### Redis Keys

| Key | TTL | Operations | Purpose |
| --- | --- | ---------- | ------- |
| `school:{id}:modules` | 1800s (30min) | GET/SET/DELETE | Cached enabled module subscriptions |
| `school:{id}:features` | 1800s (30min) | GET/SET/DELETE | Cached enabled feature flag states |

---

### 5. AIQuotaService

**File:** `ai_quota_service.py` — 416 lines  
**Manages:** `SchoolAIQuota`, `AIUsageRecord`  
**Dependencies:** `AsyncSession`, `RedisClient` (optional)

#### Purpose

Manages per-school AI credit quotas and records individual AI feature invocations. The critical path for AI feature gating — every AI endpoint checks quota availability before proceeding.

#### Method Reference

| Method | Returns | Description |
| ------ | ------- | ----------- |
| `get_quota(current_user)` | `AIQuotaResponse` | Get school's AI quota config |
| `create_quota(payload, current_user)` | `AIQuotaResponse` | Create initial quota (one per school) |
| `update_quota(payload, current_user)` | `AIQuotaResponse` | Update quota limits |
| `record_usage(feature, credits, current_user, **kwargs)` | `AIUsageResponse` | Record AI invocation + decrement quota |
| `list_usage(current_user, limit, offset, start_date, end_date)` | `list[AIUsageResponse]` | List usage records with pagination |
| `get_monthly_summary(year, month, current_user)` | `AIUsageSummary` | Aggregated monthly usage stats |
| `get_remaining_credits(current_user)` | `int` | Remaining credits (Redis fast-path) |
| `check_quota_available(credits_needed, current_user)` | `bool` | Quick availability check |
| `reset_monthly_usage(school_id)` | `None` | Internal: reset counters (called by worker) |

#### Business Rules

1. **One quota per school** — `SchoolAIQuota` has a UNIQUE constraint on `school_id`
2. **Quota enforcement** — `record_usage()` checks remaining credits before recording. If exhausted and `auto_disable_on_limit=True`, raises `QuotaExceededError`
3. **Atomic counter increment** — `increment_usage()` atomically increases `credits_used_current_month` and `usd_spent_current_month` in DB
4. **Partitioned table awareness** — Every `AIUsageRecord` INSERT includes explicit `created_at` for correct PostgreSQL partition routing
5. **Redis fast-path** — `get_remaining_credits()` checks Redis first (`school:{id}:ai_quota`), falls back to DB, then seeds cache
6. **Redis counter sync** — After recording usage, Redis counter is decremented. After creating/updating quota, Redis is seeded with the new remaining value.

#### Redis Keys

| Key | TTL | Operations | Purpose |
| --- | --- | ---------- | ------- |
| `school:{id}:ai_quota` | `CACHE_TTL_AI_QUOTA` | GET/SETEX/DELETE | Remaining credits counter cache |

#### Usage Recording Flow

```
record_usage(feature, credits, current_user)
    │
    ├── Get quota from DB
    ├── Check: remaining ≥ credits_used?
    │   ├── NO + auto_disable → raise QuotaExceededError
    │   └── YES → continue
    ├── Insert AIUsageRecord (with explicit created_at for partitioning)
    ├── Atomically increment DB counters
    ├── session.commit()
    ├── Decrement Redis counter
    └── Return AIUsageResponse
```

#### `record_usage()` Parameters

| Parameter | Type | Required | Description |
| --------- | ---- | -------- | ----------- |
| `feature` | `str` | ✅ | Feature name (e.g., `"ai_grading"`, `"ai_report"`) |
| `credits_used` | `int` | ✅ | Number of credits consumed |
| `estimated_cost_usd` | `float` | ❌ | Pre-call cost estimate |
| `actual_cost_usd` | `float` | ❌ | Post-call actual cost |
| `provider` | `str` | ❌ | AI provider (e.g., `"openrouter"`) |
| `model` | `str` | ❌ | Model name (e.g., `"gpt-4o"`) |
| `prompt_tokens` | `int` | ❌ | Input tokens |
| `completion_tokens` | `int` | ❌ | Output tokens |
| `total_tokens` | `int` | ❌ | Total tokens |
| `latency_ms` | `int` | ❌ | Request latency |
| `status` | `str` | ❌ | `"success"` (default) or `"error"` |
| `error_message` | `str` | ❌ | Error details if status is `"error"` |

---

### 6. AuditService

**File:** `audit_service.py` — 273 lines  
**Manages:** `AuditLog`, `LoginAttempt`  
**Dependencies:** `AsyncSession` only

#### Purpose

Read-only queries for audit logs and login attempts, plus an internal `write_audit_log()` helper used by other services. Also provides brute-force detection via `count_failed_attempts()`.

#### Method Reference

| Method | Returns | Description |
| ------ | ------- | ----------- |
| `list_audit_logs(filters, current_user)` | `list[AuditLogResponse]` | Query audit logs (default: last 30 days) |
| `count_audit_logs(filters, current_user)` | `int` | Count matching audit entries |
| `get_record_history(table, record_id, current_user)` | `list[AuditLogResponse]` | Full change history for a record |
| `list_user_actions(user_id, current_user, limit)` | `list[AuditLogResponse]` | Recent actions by a specific user |
| `log_login_attempt(email, ip, success, user_agent)` | `LoginAttemptResponse` | Record login attempt (pre-auth) |
| `list_recent_login_attempts(email, hours)` | `list[LoginAttemptResponse]` | Recent attempts for an email |
| `count_failed_attempts(email, ip, minutes)` | `int` | Brute-force detection counter |
| `write_audit_log(school_id, user_id, action, table, ...)` | `None` | Internal: write audit entry (flush only) |

#### Business Rules

1. **Partition pruning** — Every audit log query MUST include a date range. If none supplied, defaults to last 30 days so PostgreSQL can prune monthly partitions.
2. **Login attempts are global** — No `school_id` because login happens pre-authentication
3. **Sensitive field redaction** — `write_audit_log()` automatically redacts the following fields from `old_data` / `new_data` payloads:
   ```python
   _REDACTED_FIELDS = {
       "api_key_encrypted", "api_secret_encrypted", "webhook_secret_encrypted",
       "active_key", "previous_key", "aadhaar_encrypted",
       "razorpay_key_encrypted", "razorpay_secret_encrypted", "password_hash",
   }
   ```
4. **Flush-only writes** — `write_audit_log()` only flushes; the calling service must commit. This ensures the audit log is part of the same transaction as the mutation it records.

#### Transaction Ownership

| Method Type | Commits? | Notes |
| ----------- | -------- | ----- |
| Read methods (`list_*`, `count_*`, `get_*`) | No | SELECT only |
| `log_login_attempt()` | Yes | Self-contained transaction |
| `write_audit_log()` | **No** (flush only) | Caller must commit |

---

### 7. APIKeyService

**File:** `api_key_service.py` — 375 lines  
**Manages:** `ServiceAPIKey`  
**Dependencies:** `AsyncSession`, `encryption_service` (module-level import)

#### Purpose

Encrypted key vault for external service API keys (OpenRouter, Razorpay, SMS gateways). Keys are encrypted before storage and never returned in API responses. Supports key rotation with grace period via `previous_key`.

#### Method Reference

| Method | Returns | Description |
| ------ | ------- | ----------- |
| `list_keys(current_user, key_type, is_active)` | `list[ServiceAPIKeyResponse]` | List keys (metadata only) |
| `get_key(key_id, current_user)` | `ServiceAPIKeyResponse` | Get key metadata |
| `create_key(payload, current_user)` | `ServiceAPIKeyResponse` | Encrypt & store new key |
| `rotate_key(key_id, payload, current_user)` | `ServiceAPIKeyResponse` | Rotate key (old → `previous_key`) |
| `deactivate_key(key_id, current_user)` | `None` | Soft-deactivate key |
| `get_decrypted_key(school_id, key_type)` | `dict` | Internal: decrypt for service-to-service use |

#### Business Rules

1. **Never return raw keys** — `ServiceAPIKeyResponse` exposes metadata only: `key_name`, `key_type`, `is_active`, `has_secret`, `has_webhook_secret`. Encrypted fields are excluded.
2. **Key rotation preserves old key** — On rotation, the current `active_key` moves to `previous_key` for a grace period. Services checking authentication should accept both.
3. **School-scoped or platform-wide** — Keys with `school_id = None` are platform-wide (e.g., OpenRouter key). School-scoped keys (e.g., Razorpay) are tenant-isolated.
4. **Deactivation is soft** — The row remains for audit purposes; `is_active = False`.
5. **`get_decrypted_key()` is internal** — Never exposed through the API layer. Used by other services for service-to-service authentication.

#### Encryption Flow

```
create_key(payload)
    │
    ├── encryption_service.encrypt(payload.api_key)        → api_key_encrypted
    ├── encryption_service.encrypt(payload.api_secret)     → api_secret_encrypted (optional)
    ├── encryption_service.encrypt(payload.webhook_secret) → webhook_secret_encrypted (optional)
    │
    ├── Store encrypted values in DB
    └── Return metadata-only response (no encrypted fields)

get_decrypted_key(school_id, key_type)  [INTERNAL ONLY]
    │
    ├── Fetch active key from DB
    ├── encryption_service.decrypt(key.api_key_encrypted)        → api_key
    ├── encryption_service.decrypt(key.api_secret_encrypted)     → api_secret
    └── encryption_service.decrypt(key.webhook_secret_encrypted) → webhook_secret
```

#### Error Scenarios

| Exception | When |
| --------- | ---- |
| `ResourceNotFoundError` | Key doesn't exist, inactive key rotation, or cross-school access |
| `DuplicateResourceError` | Key name + type already exists for school |
| `EncryptionError` | Encryption or decryption failure |

---

### 8. SettingsService

**File:** `settings_service.py` — 400 lines  
**Manages:** `SchoolSetting`, `UserPreference`, `SchoolConfigCache`  
**Dependencies:** `AsyncSession`, `RedisClient` (optional)

#### Purpose

Three-in-one service managing per-school key-value settings, per-user preferences, and the materialized school config cache. All school setting mutations invalidate the Redis and DB config caches.

#### Method Reference

| Method | Returns | Description |
| ------ | ------- | ----------- |
| `list_settings(current_user)` | `list[SchoolSettingResponse]` | List all settings for school |
| `get_setting(setting_key, current_user)` | `SchoolSettingResponse` | Get single setting by key |
| `upsert_setting(payload, current_user)` | `SchoolSettingResponse` | Create or update a setting |
| `bulk_upsert_settings(payload, current_user)` | `list[SchoolSettingResponse]` | Batch upsert (all-or-nothing) |
| `delete_setting(setting_key, current_user)` | `None` | Delete a setting |
| `get_preferences(current_user)` | `UserPreferenceResponse` | Get prefs (create defaults if missing) |
| `update_preferences(payload, current_user)` | `UserPreferenceResponse` | Merge-update preferences |
| `get_config_cache(current_user)` | `SchoolConfigCacheResponse` | Get materialized config (Redis-first) |
| `refresh_config_cache(config_data, current_user)` | `SchoolConfigCacheResponse` | Rebuild config cache |

#### Business Rules

1. **Cache invalidation on every setting mutation** — `upsert_setting()`, `bulk_upsert_settings()`, and `delete_setting()` all call `_invalidate_config_cache()` which deletes both the Redis key and marks the DB cache as stale
2. **Batch upsert is transactional** — All settings in `bulk_upsert_settings()` succeed or all fail (single transaction)
3. **User preferences are user-scoped** — No `school_id` on `UserPreference`. Preferences are per-user across all schools.
4. **Default preference creation** — `get_preferences()` auto-creates defaults (`{theme: "light", language: "en"}`) on first access
5. **Preference merge** — `update_preferences()` merges incoming keys with existing preferences (partial update pattern: `{**existing, **incoming}`)

#### Redis Keys

| Key | TTL | Operations | Purpose |
| --- | --- | ---------- | ------- |
| `school:{id}:config` | `CACHE_TTL_SCHOOL_CONFIG` (3600s) | GET/SET/DELETE | Materialized school config cache |

#### Cache Invalidation Flow

```
upsert_setting(payload, current_user)
    │
    ├── repo.upsert_setting(...)
    ├── audit_repo.log_action(...)
    ├── session.commit()
    └── _invalidate_config_cache(school_id)
            ├── redis.delete("school:{id}:config")
            └── repo.invalidate_cache(school_id)  [marks DB cache stale]
```

---

## Dependency Injection & Constructor Signatures

### Constructor Dependency Matrix

| Service | `session` | `redis` | `encryption` | `storage` |
| ------- | --------- | ------- | ------------ | --------- |
| `SchoolService` | ✅ Required | ✅ Required | ✅ Required | ❌ |
| `ProfileService` | ✅ Required | ✅ Required | ✅ Required | ✅ Required |
| `RoleService` | ✅ Required | ❌ | ❌ | ❌ |
| `ModuleService` | ✅ Required | ⚠️ Optional | ❌ | ❌ |
| `AIQuotaService` | ✅ Required | ⚠️ Optional | ❌ | ❌ |
| `AuditService` | ✅ Required | ❌ | ❌ | ❌ |
| `APIKeyService` | ✅ Required | ❌ | ✅ Module-level | ❌ |
| `SettingsService` | ✅ Required | ⚠️ Optional | ❌ | ❌ |

**Legend:**
- ✅ Required — passed to constructor, service fails without it
- ⚠️ Optional — `None` default, gracefully degrades (no caching)
- ❌ Not needed

### How to Instantiate (in API Endpoints)

```python
from fastapi import Depends
from app.dependencies.database import get_db
from app.infrastructure.redis_client import get_redis
from app.infrastructure.encryption import get_encryption
from app.infrastructure.storage_client import get_storage
from app.modules.core.services import SchoolService

@router.get("/school")
async def get_school(
    db: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis),
    encryption: EncryptionService = Depends(get_encryption),
    current_user: dict = Depends(get_current_user),
):
    service = SchoolService(session=db, redis=redis, encryption=encryption)
    return await service.get_school(current_user["school_id"], current_user)
```

---

## Transaction & Error Handling Patterns

### Standard Pattern (Used by All Services)

Every mutation method follows this exact pattern:

```python
async def some_mutation(self, data, current_user):
    school_id = current_user["school_id"]
    user_id = UUID(current_user["user_id"])

    try:
        # 1. Validate preconditions
        old_record = await self.repo.get(...)
        if old_record is None:
            raise ResourceNotFoundError(...)

        # 2. Perform mutation (repository flushes, does NOT commit)
        new_record = await self.repo.update(...)

        # 3. Write audit log (flushes, does NOT commit)
        await self.audit_repo.log_action({...})

        # 4. Invalidate cache if applicable
        await self.redis.delete(cache_key)

        # 5. Commit the entire transaction
        await self.session.commit()

        # 6. Return Pydantic response
        return ResponseSchema.model_validate(new_record)

    except (DomainError1, DomainError2):
        await self.session.rollback()
        raise  # Re-raise known domain exceptions

    except Exception:
        await self.session.rollback()
        raise  # Re-raise unexpected exceptions
```

### Exception Hierarchy

| Exception | HTTP Status | When Used |
| --------- | ----------- | --------- |
| `ResourceNotFoundError` | 404 | Entity doesn't exist |
| `AuthorizationError` | 403 | Cross-school access, insufficient permissions |
| `DuplicateResourceError` | 409 | Unique constraint violation |
| `InvalidDataError` | 422 | Business rule violation (overlapping dates, last role, etc.) |
| `EncryptionError` | 500 | Encryption/decryption failure |
| `QuotaExceededError` | 429 | AI credits exhausted |

---

## Redis Cache Key Map

Complete map of all Redis keys used by core services:

| Key Pattern | TTL | Service(s) | Read | Write | Delete |
| ----------- | --- | ---------- | ---- | ----- | ------ |
| `school:{id}:config` | 600s / 3600s | SchoolService, SettingsService | ✅ | ✅ | ✅ |
| `school:{id}:modules` | 1800s | ModuleService | ✅ | ✅ | ✅ |
| `school:{id}:features` | 1800s | ModuleService | ✅ | ✅ | ✅ |
| `school:{id}:ai_quota` | `CACHE_TTL_AI_QUOTA` | AIQuotaService | ✅ | ✅ | ✅ |

### Cache Consistency Rules

1. **Read-Through** — All reads check Redis first, fall back to DB, then populate Redis
2. **Write-Invalidate** — All writes DELETE the cache key (not update). The next read re-populates.
3. **TTL Safety Net** — All keys have a TTL so stale data self-expires even if invalidation fails
4. **Optional Redis** — Services with `redis: RedisClient | None` degrade gracefully — they skip caching and hit the DB directly

---

## Audit Logging Strategy

### Which Services Write Audit Logs?

| Service | Audit Actions Logged |
| ------- | -------------------- |
| `SchoolService` | `CREATE`, `UPDATE`, `UPDATE_PAYMENT_CONFIG`, `SET_ACTIVE_ACADEMIC_YEAR` (on schools, academic_years) |
| `ProfileService` | `UPDATE`, `UPDATE_AADHAAR`, `UPLOAD_PHOTO`, `ACTIVATE_PROFILE`, `DEACTIVATE_PROFILE` (on profiles) |
| `RoleService` | `ASSIGN_ROLE`, `REVOKE_ROLE`, `GRANT_ADMIN_ACCESS`, `REVOKE_ADMIN_ACCESS` (on user_roles, admin_school_access) |
| `ModuleService` | `ENABLE_MODULE`, `DISABLE_MODULE`, `UPDATE_MODULE`, `ENABLE_FEATURE`, `DISABLE_FEATURE` (on school_modules, school_feature_flags) |
| `AIQuotaService` | `CREATE`, `UPDATE` (on school_ai_quotas) |
| `AuditService` | `write_audit_log()` (internal helper for other services) |
| `APIKeyService` | `CREATE`, `ROTATE_KEY`, `DEACTIVATE_KEY` (on service_api_keys) |
| `SettingsService` | `UPSERT`, `BULK_UPSERT`, `DELETE` (on school_settings) |

### Audit Log Entry Structure

Every audit entry contains:

```python
{
    "school_id": int,           # Tenant identifier
    "user_id": UUID,            # Who performed the action
    "action": str,              # e.g., "CREATE", "UPDATE", "ROTATE_KEY"
    "table_name": str,          # Target table
    "record_id": str | None,    # Target record identifier
    "old_data": dict | None,    # State before mutation
    "new_data": dict | None,    # State after mutation
    "changes": dict | None,     # Changed fields only (alternative to old/new)
    "ip_address": str | None,   # Caller's IP address
    "request_id": UUID | None,  # Request correlation ID
    "created_at": datetime,     # UTC timestamp
}
```

---

## Usage Examples

### Creating a School and Setting Up AI Quotas

```python
# In an API endpoint
school_svc = SchoolService(session=db, redis=redis, encryption=enc)
quota_svc = AIQuotaService(session=db, redis=redis)

# Create school
school = await school_svc.create_school(
    SchoolCreate(name="Springfield Academy", city="Bangalore", state="Karnataka"),
    current_user=current_user,
    ip_address=request.client.host,
)

# Set up AI quota for the school
quota = await quota_svc.create_quota(
    AIQuotaCreate(ai_credits_monthly=1000, auto_disable_on_limit=True),
    current_user=current_user,
)
```

### Checking Module & Feature Access (in a Guard)

```python
module_svc = ModuleService(session=db, redis=redis)

# Check if AI module is enabled for the school
if not await module_svc.is_module_enabled("ai_features", current_user):
    raise HTTPException(403, "AI module not enabled")

# Check if specific feature flag is on
if not await module_svc.is_feature_enabled("ai_grading", current_user):
    raise HTTPException(403, "AI Grading feature not enabled")
```

### Recording AI Usage

```python
quota_svc = AIQuotaService(session=db, redis=redis)

# Check quota before making AI call
available = await quota_svc.check_quota_available(
    credits_needed=5, current_user=current_user,
)
if not available:
    raise HTTPException(429, "Insufficient AI credits")

# After AI call completes — record usage
usage = await quota_svc.record_usage(
    feature="ai_grading",
    credits_used=5,
    current_user=current_user,
    provider="openrouter",
    model="gpt-4o",
    prompt_tokens=1200,
    completion_tokens=350,
    total_tokens=1550,
    latency_ms=2340,
    actual_cost_usd=0.0123,
)
```

### Managing API Keys Securely

```python
key_svc = APIKeyService(session=db)

# Store a new API key (encrypted automatically)
key = await key_svc.create_key(
    ServiceAPIKeyCreate(
        key_name="openrouter_production",
        key_type="openrouter",
        api_key="sk-or-v1-abc123...",
        api_secret=None,
    ),
    current_user=current_user,
)
# key.api_key_encrypted is stored — raw key is never returned

# Later — decrypt for service-to-service use (internal only)
decrypted = await key_svc.get_decrypted_key(
    school_id=current_user["school_id"],
    key_type="openrouter",
)
# decrypted = {"api_key": "sk-or-v1-abc123...", "api_secret": None, ...}
```

### Querying Audit Logs

```python
audit_svc = AuditService(session=db)

# List recent audit logs with filters
logs = await audit_svc.list_audit_logs(
    AuditLogFilter(
        table_name="schools",
        action="UPDATE",
        start_date=datetime(2026, 2, 1),
        end_date=datetime(2026, 2, 18),
        limit=50,
    ),
    current_user=current_user,
)

# Check for brute-force login attempts
failed_count = await audit_svc.count_failed_attempts(
    email="user@example.com",
    ip_address="203.0.113.42",
    minutes=15,
)
if failed_count >= 5:
    raise HTTPException(429, "Too many failed login attempts")
```

---

*This README was generated by analyzing every file in the services package (~3,570 total lines across 9 files). All method signatures, business rules, and architectural patterns are based on the actual codebase as of the document date.*
