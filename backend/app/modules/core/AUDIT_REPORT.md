# 🔍 Core Module — Comprehensive Audit Report

> **Module**: `app/modules/core/`
> **Audit Date**: 2025-07-18
> **Auditor**: GitHub Copilot (AI-Assisted)
> **Purpose**: Complete technical reference for backend engineers building on top of the core module

---

## Table of Contents

1. [High-Level Overview](#1-high-level-overview)
2. [Data Model Documentation](#2-data-model-documentation)
3. [Repository Layer Analysis](#3-repository-layer-analysis)
4. [Service Layer Analysis](#4-service-layer-analysis)
5. [API / Endpoint Coverage](#5-api--endpoint-coverage)
6. [Schema Layer Analysis](#6-schema-layer-analysis)
7. [Test Coverage Analysis](#7-test-coverage-analysis)
8. [Feature Coverage Checklist](#8-feature-coverage-checklist)
9. [Architecture & Risk Assessment](#9-architecture--risk-assessment)
10. [Security & Multi-Tenant Audit](#10-security--multi-tenant-audit)
11. [Scores, Gaps & Recommendations](#11-scores-gaps--recommendations)

---

## 1. High-Level Overview

### 1.1 Module Purpose

The **core module** is the foundational backbone of the entire AcadionAI platform. It owns:

- **Multi-tenant school management** — provisioning, suspension, configuration
- **User identity & RBAC** — profiles, roles, role assignment, admin cross-school access
- **Platform module catalogue** — module/feature flag definitions, per-school subscriptions
- **AI quota & usage tracking** — credit management, rate limiting, cost tracking
- **Audit & compliance** — action audit trails, login attempt logging, brute-force detection
- **API key vault** — encrypted external service key storage with rotation
- **Settings & configuration** — school settings, user preferences, materialized config cache
- **Academic year lifecycle** — school-scoped academic year management

### 1.2 Quantitative Summary

| Metric                     | Count     | Status   |
| -------------------------- | --------- | -------- |
| **ORM Models**             | 19        | ✅ Built  |
| **Model Files**            | 9         | ✅ Built  |
| **Repository Classes**     | 10        | ✅ Built  |
| **Repository Methods**     | 70+       | ✅ Built  |
| **Service Classes**        | 8         | ✅ Built  |
| **API Endpoints**          | 67        | ✅ Built  |
| **Pydantic Schemas**       | 40        | ✅ Built  |
| **Schema Files**           | 10        | ✅ Built  |
| **Test Files**             | 4         | ❌ EMPTY  |
| **Test Cases**             | 0         | ❌ EMPTY  |
| **Total Model Lines**      | ~1,800    | —        |
| **Total Repository Lines** | 2,815     | —        |
| **Total Schema Lines**     | ~1,700    | —        |
| **Total Service Lines**    | ~2,400    | —        |
| **Total API Lines**        | ~1,707    | —        |

### 1.3 File Layout

```
modules/core/
├── __init__.py                   # EMPTY — no public exports
├── AUDIT_REPORT.md               # THIS FILE
├── api.py                        # 1,707 lines — 67 endpoints across 11 groups
├── repositories.py               # 2,815 lines — 10 repository classes
├── services.py                   # ~2,400 lines — 8 service classes
├── models/
│   ├── __init__.py               # 96 lines — re-exports 19 models
│   ├── README.md                 # 1,313 lines — comprehensive model reference
│   ├── school.py                 # 273 lines — School model (root entity)
│   ├── role.py                   # ~180 lines — Role + UserRole
│   ├── profile.py                # ~200 lines — Profile (user identity)
│   ├── module.py                 # 231 lines — Module + SchoolModule
│   ├── feature_flag.py           # ~190 lines — FeatureFlag + SchoolFeatureFlag
│   ├── academic_year.py          # ~120 lines — AcademicYear
│   ├── admin_access.py           # ~80 lines — AdminSchoolAccess
│   ├── ai_usage.py               # 313 lines — SchoolAIQuota + AIUsageRecord
│   ├── audit_log.py              # ~200 lines — AuditLog + LoginAttempt
│   ├── service_api_key.py        # ~180 lines — ServiceAPIKey
│   └── settings.py               # ~250 lines — SchoolSetting + UserPreference + SchoolConfigCache
├── schemas/
│   ├── __init__.py               # 208 lines — re-exports 40 schemas
│   ├── school.py                 # 235 lines
│   ├── role.py                   # 126 lines
│   ├── profile.py                # 192 lines
│   ├── module.py                 # 149 lines
│   ├── feature_flag.py           # 92 lines
│   ├── academic_year.py          # 106 lines
│   ├── ai_usage.py               # 201 lines
│   ├── audit.py                  # 90 lines
│   ├── api_key.py                # 161 lines
│   └── settings.py               # 142 lines
└── tests/
    ├── __init__.py               # EMPTY
    ├── test_api.py               # EMPTY (0 bytes)
    ├── test_models.py            # EMPTY (0 bytes)
    ├── test_repositories.py      # EMPTY (0 bytes)
    └── test_services.py          # EMPTY (0 bytes)
```

### 1.4 Domain Grouping

The 19 models span **7 business domains**:

| Domain                     | Models                                  | Table Count |
| -------------------------- | --------------------------------------- | ----------- |
| **School & Academic Year** | `School`, `AcademicYear`                | 2           |
| **Identity & RBAC**        | `Profile`, `Role`, `UserRole`           | 3           |
| **Admin Access**           | `AdminSchoolAccess`                     | 1           |
| **Modules & Features**     | `Module`, `SchoolModule`, `FeatureFlag`, `SchoolFeatureFlag` | 4 |
| **AI Quota & Usage**       | `SchoolAIQuota`, `AIUsageRecord`        | 2           |
| **Audit & Security**       | `AuditLog`, `LoginAttempt`              | 2           |
| **API Key Vault**          | `ServiceAPIKey`                         | 1           |
| **Settings & Cache**       | `SchoolSetting`, `UserPreference`, `SchoolConfigCache` | 3 |
| **Cross-module join**      | `AdminSchoolAccess`                     | 1           |

---

## 2. Data Model Documentation

### 2.1 Model: `School` — Multi-Tenant Root Entity

**File**: `models/school.py` (273 lines)
**Table**: `schools`
**Primary Key**: `school_id` (Integer, auto-increment)
**Mixins**: `TimestampMixin` (created_at, updated_at)
**Multi-Tenant**: This IS the tenant root — no school_id FK on itself

#### Columns

| Column                  | Type               | Nullable | Default         | Constraints / Notes                     |
| ----------------------- | ------------------ | -------- | --------------- | --------------------------------------- |
| `school_id`             | `Integer`          | No       | Auto            | PK                                      |
| `name`                  | `String(255)`      | No       | —               | School name                             |
| `address`               | `Text`             | Yes      | `None`          | Full postal address                     |
| `city`                  | `String(100)`      | Yes      | `None`          | —                                       |
| `state`                 | `String(100)`      | Yes      | `None`          | —                                       |
| `country`               | `String(100)`      | Yes      | `'India'`       | Defaults to India                       |
| `pincode`               | `String(10)`       | Yes      | `None`          | Indian postal code                      |
| `phone_number`          | `String(20)`       | Yes      | `None`          | CHECK: regex `^\+?[0-9\s\-]+$`         |
| `email`                 | `String(255)`      | Yes      | `None`          | CHECK: regex `^[^@]+@[^@]+\.[^@]+$`    |
| `website`               | `String(500)`      | Yes      | `None`          | —                                       |
| `logo_url`              | `String(1024)`     | Yes      | `None`          | —                                       |
| `board_affiliation`     | `String(100)`      | Yes      | `None`          | CBSE, ICSE, State Board, etc.           |
| `established_year`      | `Integer`          | Yes      | `None`          | —                                       |
| `is_active`             | `Boolean`          | No       | `True`          | Indexed                                 |
| `is_suspended`          | `Boolean`          | No       | `False`         | Indexed                                 |
| `suspended_reason`      | `Text`             | Yes      | `None`          | —                                       |
| `suspended_at`          | `DateTime(tz)`     | Yes      | `None`          | —                                       |
| `configuration`         | `JSONB`            | No       | `{}`            | School-level config blob                |
| `data_retention_policy` | `JSONB`            | No       | `{}`            | Retention rules                         |
| `razorpay_key_id`       | `LargeBinary`      | Yes      | `None`          | **ENCRYPTED** Fernet                    |
| `razorpay_key_secret`   | `LargeBinary`      | Yes      | `None`          | **ENCRYPTED** Fernet                    |

#### Relationships (12 total)

| Relationship        | Target Model       | Loading Strategy | Cascade           |
| ------------------- | ------------------ | ---------------- | ------------------ |
| `academic_years`    | `AcademicYear`     | `selectinload`   | `all, delete-orphan` |
| `profiles`          | `Profile`          | `noload`         | `all, delete-orphan` |
| `modules`           | `SchoolModule`     | `noload`         | `all, delete-orphan` |
| `feature_flags`     | `SchoolFeatureFlag` | `noload`        | `all, delete-orphan` |
| `settings`          | `SchoolSetting`    | `noload`         | `all, delete-orphan` |
| `api_keys`          | `ServiceAPIKey`    | `noload`         | `all, delete-orphan` |
| `audit_logs`        | `AuditLog`         | `noload`         | `all, delete-orphan` |
| `ai_quota`          | `SchoolAIQuota`    | `noload`         | `all, delete-orphan` |
| `ai_usage_records`  | `AIUsageRecord`    | `noload`         | `all, delete-orphan` |
| `admin_access`      | `AdminSchoolAccess` | `noload`        | `all, delete-orphan` |
| `config_cache`      | `SchoolConfigCache` | `noload`        | `all, delete-orphan` |
| `login_attempts`    | **NONE**           | —                | — (LoginAttempt has no school_id FK) |

#### Key Design Notes
- **Encrypted Fields**: `razorpay_key_id` and `razorpay_key_secret` are stored as `LargeBinary` — Fernet-encrypted by the `EncryptionService` before persistence
- **Loading Strategy**: Only `academic_years` uses `selectinload` (always needed with school); everything else is `noload` to avoid N+1
- **Cascade**: All relationships use `all, delete-orphan` — deleting a school cascades to all child entities
- **CHECK Constraints**: Phone and email have regex-based CHECK constraints enforced at the database level
- **JSONB Defaults**: Both `configuration` and `data_retention_policy` default to `{}` (empty JSON object)

---

### 2.2 Model: `AcademicYear`

**File**: `models/academic_year.py`
**Table**: `academic_years`
**Primary Key**: `id` (Integer, auto-increment)
**Mixins**: `TimestampMixin`
**Multi-Tenant**: `school_id` FK → `schools.school_id`

#### Columns

| Column      | Type           | Nullable | Default | Constraints                                   |
| ----------- | -------------- | -------- | ------- | --------------------------------------------- |
| `id`        | `Integer`      | No       | Auto    | PK                                            |
| `school_id` | `Integer`      | No       | —       | FK → `schools.school_id`                      |
| `name`      | `String(100)`  | No       | —       | e.g. "2025–2026"                              |
| `start_date`| `Date`         | No       | —       | First day of academic year                    |
| `end_date`  | `Date`         | No       | —       | Last day of academic year                     |
| `is_active` | `Boolean`      | Yes      | `False` | **Only one active per school** (invariant)    |
| `meta_data` | `JSONB`        | Yes      | `None`  | Arbitrary metadata (terms, holidays, etc.)    |

#### Constraints
- **`UniqueConstraint('school_id', 'name')`** — prevents duplicate year names within a school
- **Active Year Invariant**: At most one `is_active=True` per school. Enforced by `SchoolRepository.set_active_academic_year()` which deactivates all others before activating the target
- **No DB-level enforcement** of the single-active invariant — relies entirely on application logic

#### Relationships
| Relationship | Target   | Type     |
| ------------ | -------- | -------- |
| `school`     | `School` | back_ref |

---

### 2.3 Model: `Profile` — User Identity

**File**: `models/profile.py`
**Table**: `profiles`
**Primary Key**: `user_id` (UUID) — **FK to `auth.users.id`** (Supabase)
**Mixins**: `TimestampMixin`
**Multi-Tenant**: `school_id` FK → `schools.school_id`

#### Columns

| Column               | Type            | Nullable | Default  | Notes                                     |
| -------------------- | --------------- | -------- | -------- | ----------------------------------------- |
| `user_id`            | `UUID`          | No       | —        | PK **and** FK → `auth.users.id`           |
| `school_id`          | `Integer`       | No       | —        | FK → `schools.school_id`, indexed         |
| `first_name`         | `String(100)`   | Yes      | `None`   | —                                         |
| `last_name`          | `String(100)`   | Yes      | `None`   | —                                         |
| `phone_number`       | `String(20)`    | Yes      | `None`   | —                                         |
| `gender`             | `String(50)`    | Yes      | `None`   | —                                         |
| `date_of_birth`      | `Date`          | Yes      | `None`   | —                                         |
| `profile_picture_url`| `String(2048)`  | Yes      | `None`   | —                                         |
| `aadhaar_encrypted`  | `LargeBinary`   | Yes      | `None`   | **ENCRYPTED** — full Aadhaar, Fernet AES  |
| `aadhaar_last4`      | `String(4)`     | Yes      | `None`   | Last 4 digits for display only            |
| `is_active`          | `Boolean`       | No       | `True`   | Soft deactivation flag                    |
| `email_verified_at`  | `DateTime(tz)`  | Yes      | `None`   | Set when email is verified                |
| `last_login_at`      | `DateTime(tz)`  | Yes      | `None`   | Updated by `ProfileRepository.update_last_login()` |

#### Relationships

| Relationship   | Target         | Loading Strategy | Notes                              |
| -------------- | -------------- | ---------------- | ---------------------------------- |
| `user_roles`   | `UserRole`     | `selectinload`   | Always loaded with profile         |
| `preference`   | `UserPreference` | `noload`       | Loaded on-demand                   |
| `school`       | `School`       | back_ref         | —                                  |

#### Key Design Notes
- **UUID PK from Supabase**: The `user_id` is NOT auto-generated — it comes from Supabase's `auth.users` table. Profile creation requires a pre-existing Supabase auth user
- **Email NOT on Profile**: Email lives in `auth.users` — the profile table does not duplicate it. This means email lookups require a join or Supabase API call
- **PII Encryption**: `aadhaar_encrypted` is Fernet-encrypted; `aadhaar_last4` is the safe display fragment
- **No SoftDeleteMixin**: Uses manual `is_active` flag instead of the SoftDeleteMixin available in `app/core/mixins.py`

---

### 2.4 Model: `Role` — Global RBAC Definition

**File**: `models/role.py`
**Table**: `roles_definition`
**Primary Key**: `role_id` (Integer, auto-increment)
**Mixins**: `TimestampMixin`
**Multi-Tenant**: **NONE** — global/platform-wide

#### Columns

| Column           | Type           | Nullable | Default | Constraints                                   |
| ---------------- | -------------- | -------- | ------- | --------------------------------------------- |
| `role_id`        | `Integer`      | No       | Auto    | PK                                            |
| `role_name`      | `String(50)`   | No       | —       | UNIQUE + CHECK: one of allowed values below   |
| `description`    | `Text`         | Yes      | `None`  | Human-readable description                    |
| `permissions`    | `JSONB`        | No       | `[]`    | Array of permission strings                   |
| `is_system_role` | `Boolean`      | No       | `False` | System roles cannot be deleted/modified        |

#### CHECK Constraint on `role_name`
```
role_name IN ('super_admin', 'school_admin', 'principal', 'teacher',
              'student', 'parent', 'accountant', 'librarian',
              'transport_manager', 'inventory_manager')
```

---

### 2.5 Model: `UserRole` — Role Assignment (M2M Join)

**File**: `models/role.py`
**Table**: `user_roles`
**Primary Key**: **Composite** (`user_id`, `role_id`)
**Multi-Tenant**: **NONE** — global table

#### Columns

| Column        | Type          | Nullable | Default    | Notes                          |
| ------------- | ------------- | -------- | ---------- | ------------------------------ |
| `user_id`     | `UUID`        | No       | —          | PK part 1, FK → `profiles.user_id` |
| `role_id`     | `Integer`     | No       | —          | PK part 2, FK → `roles_definition.role_id` |
| `assigned_at` | `DateTime(tz)`| No       | `utcnow()` | When the role was assigned     |
| `assigned_by` | `UUID`        | Yes      | `None`     | FK → `profiles.user_id`, audit trail |

#### Relationships

| Relationship | Target  | Loading Strategy |
| ------------ | ------- | ---------------- |
| `role`       | `Role`  | `selectinload`   |

---

### 2.6 Model: `Module` — Global Platform Module Catalogue

**File**: `models/module.py` (231 lines)
**Table**: `modules`
**Primary Key**: `id` (Integer, auto-increment)
**Mixins**: `TimestampMixin`
**Multi-Tenant**: **NONE** — global catalogue

#### Columns

| Column              | Type            | Nullable | Default | Constraints                                    |
| ------------------- | --------------- | -------- | ------- | ---------------------------------------------- |
| `id`                | `Integer`       | No       | Auto    | PK                                             |
| `slug`              | `String(100)`   | No       | —       | UNIQUE + CHECK: `^[a-z][a-z0-9_-]+$`           |
| `name`              | `String(255)`   | No       | —       | Human-readable module name                     |
| `description`       | `Text`          | Yes      | `None`  | —                                              |
| `category`          | `String(100)`   | Yes      | `None`  | Module category                                |
| `base_cost_monthly` | `Numeric(10,2)` | No       | `0.00`  | Monthly base price                             |
| `is_ai_powered`     | `Boolean`       | No       | `False` | Flags AI-dependent modules                     |
| `default_enabled`   | `Boolean`       | No       | `False` | Auto-enable for new schools                    |

#### Key Notes
- **Slug CHECK constraint**: Ensures slugs are lowercase, start with a letter, and contain only `[a-z0-9_-]`
- Modules are **seeded data** — the API should expose them as read-only
- `is_ai_powered` is used by the AI guard to determine if AI quota checks are needed

---

### 2.7 Model: `SchoolModule` — Per-School Module Subscription

**File**: `models/module.py`
**Table**: `school_modules`
**Primary Key**: `id` (Integer, auto-increment)
**Mixins**: `TimestampMixin`
**Multi-Tenant**: `school_id` FK → `schools.school_id`

#### Columns

| Column       | Type           | Nullable | Default | Constraints                                       |
| ------------ | -------------- | -------- | ------- | ------------------------------------------------- |
| `id`         | `Integer`      | No       | Auto    | PK                                                |
| `school_id`  | `Integer`      | No       | —       | FK → `schools.school_id`                          |
| `module_id`  | `Integer`      | No       | —       | FK → `modules.id`                                 |
| `enabled`    | `Boolean`      | No       | `True`  | Subscription active flag                          |
| `plan`       | `String(50)`   | Yes      | `None`  | CHECK: `basic|pro|enterprise|trial|custom`        |
| `settings`   | `JSONB`        | No       | `{}`    | Per-school module config overrides                |
| `enabled_at` | `DateTime(tz)` | Yes      | `None`  | When subscription was activated                   |
| `expires_at` | `DateTime(tz)` | Yes      | `None`  | NULL = no expiry                                  |
| `auto_renew` | `Boolean`      | No       | `True`  | Auto-renew on expiry                              |
| `enabled_by` | `UUID`         | Yes      | `None`  | FK → `profiles.user_id`, audit                    |

#### Relationships

| Relationship | Target   | Loading Strategy |
| ------------ | -------- | ---------------- |
| `module`     | `Module` | `selectinload`   |

#### Constraints
- **`UniqueConstraint('school_id', 'module_id')`** — one subscription per module per school
- Plan CHECK: `plan IN ('basic', 'pro', 'enterprise', 'trial', 'custom')`

---

### 2.8 Model: `FeatureFlag` — Global Feature Definition

**File**: `models/feature_flag.py`
**Table**: `feature_flags`
**Primary Key**: `id` (Integer, auto-increment)
**Mixins**: `TimestampMixin`
**Multi-Tenant**: **NONE** — global catalogue

#### Columns

| Column                    | Type            | Nullable | Default | Notes                             |
| ------------------------- | --------------- | -------- | ------- | --------------------------------- |
| `id`                      | `Integer`       | No       | Auto    | PK                                |
| `module_id`               | `Integer`       | Yes      | `None`  | FK → `modules.id` (nullable — cross-module flags possible) |
| `flag`                    | `String(100)`   | No       | —       | UNIQUE — the flag key string      |
| `description`             | `Text`          | Yes      | `None`  | —                                 |
| `default_enabled`         | `Boolean`       | No       | `False` | Default state for new schools     |
| `requires_credits`        | `Boolean`       | No       | `False` | Whether this feature consumes AI credits |
| `estimated_cost_per_use`  | `Numeric(10,4)` | No       | `0.00`  | Per-invocation cost estimate (USD) |

---

### 2.9 Model: `SchoolFeatureFlag` — Per-School Feature Toggle

**File**: `models/feature_flag.py`
**Table**: `school_feature_flags`
**Primary Key**: `id` (Integer, auto-increment)
**Mixins**: `TimestampMixin`
**Multi-Tenant**: `school_id` FK → `schools.school_id`

#### Columns

| Column             | Type           | Nullable | Default | Notes                                |
| ------------------ | -------------- | -------- | ------- | ------------------------------------ |
| `id`               | `Integer`      | No       | Auto    | PK                                   |
| `school_id`        | `Integer`      | No       | —       | FK → `schools.school_id`             |
| `feature_flag_id`  | `Integer`      | No       | —       | FK → `feature_flags.id`              |
| `enabled`          | `Boolean`      | No       | `True`  | Current enablement state             |
| `manually_disabled`| `Boolean`      | No       | `False` | Admin manually disabled (overrides)  |
| `disabled_reason`  | `Text`         | Yes      | `None`  | Reason for manual disable            |
| `enabled_by`       | `UUID`         | Yes      | `None`  | FK → `profiles.user_id`             |

#### Relationships

| Relationship   | Target        | Loading Strategy |
| -------------- | ------------- | ---------------- |
| `feature_flag` | `FeatureFlag` | `selectinload`   |

#### Constraints
- **`UniqueConstraint('school_id', 'feature_flag_id')`** — one toggle per feature per school

---

### 2.10 Model: `AdminSchoolAccess` — Cross-School Admin Grants

**File**: `models/admin_access.py`
**Table**: `admin_school_access`
**Primary Key**: `access_id` (Integer, auto-increment)
**Multi-Tenant**: `school_id` FK → `schools.school_id`

#### Columns

| Column       | Type           | Nullable | Default    | Notes                          |
| ------------ | -------------- | -------- | ---------- | ------------------------------ |
| `access_id`  | `Integer`      | No       | Auto       | PK                             |
| `user_id`    | `UUID`         | No       | —          | FK → `profiles.user_id`       |
| `school_id`  | `Integer`      | No       | —          | FK → `schools.school_id`      |
| `granted_at` | `DateTime(tz)` | No       | `utcnow()` | —                              |
| `granted_by` | `UUID`         | Yes      | `None`     | FK → `profiles.user_id`       |

#### Constraints
- **`UniqueConstraint('user_id', 'school_id')`** — one grant per admin per school

---

### 2.11 Model: `SchoolAIQuota` — AI Credit & Rate Limit Configuration

**File**: `models/ai_usage.py` (313 lines)
**Table**: `school_ai_quotas`
**Primary Key**: `id` (Integer, auto-increment)
**Mixins**: `TimestampMixin`
**Multi-Tenant**: `school_id` FK → `schools.school_id` (UNIQUE)

#### Columns

| Column                         | Type            | Nullable | Default  | Constraints                    |
| ------------------------------ | --------------- | -------- | -------- | ------------------------------ |
| `id`                           | `Integer`       | No       | Auto     | PK                             |
| `school_id`                    | `Integer`       | No       | —        | **UNIQUE** FK → `schools.school_id` |
| `ai_credits_monthly`           | `Integer`       | No       | `1000`   | Monthly credit allocation      |
| `ai_requests_per_minute`       | `Integer`       | No       | `5`      | Rate limit (RPM)               |
| `concurrent_agent_jobs`        | `Integer`       | No       | `2`      | Max concurrent AI jobs         |
| `monthly_limit_usd`            | `Numeric(10,2)` | No       | `100.00` | Monthly spend cap              |
| `usage_alert_threshold_pct`    | `Integer`       | No       | `80`     | CHECK: `50–100`                |
| `credits_used_current_month`   | `Integer`       | No       | `0`      | Running counter                |
| `usd_spent_current_month`      | `Numeric(10,2)` | No       | `0.00`   | Running counter                |
| `current_month_start`          | `Date`          | Yes      | `None`   | Month boundary marker          |
| `reset_day`                    | `Integer`       | No       | `1`      | CHECK: `1–28`                  |
| `auto_disable_on_limit`        | `Boolean`       | No       | `True`   | Kill switch when limits hit    |

#### Key Design Notes
- **UNIQUE on school_id** — exactly one quota record per school
- **Running Counters**: `credits_used_current_month` and `usd_spent_current_month` are incremented atomically via SQL `SET col = col + value` in `AIQuotaRepository.increment_usage()`
- **Monthly Reset**: `reset_day` CHECK `BETWEEN 1 AND 28` — avoids month-length edge cases (no 29/30/31)
- **Alert Threshold**: CHECK `BETWEEN 50 AND 100` — prevents misconfiguration

---

### 2.12 Model: `AIUsageRecord` — Per-Request AI Usage Log

**File**: `models/ai_usage.py`
**Table**: `ai_usage_records`
**Primary Key**: **Composite** (`id`, `created_at`) — required for partitioning
**Mixins**: NONE (has own `created_at`)
**Multi-Tenant**: `school_id` FK → `schools.school_id`
**⚠️ PARTITIONED**: Monthly by `created_at` (RANGE partitioning)

#### Columns

| Column              | Type            | Nullable | Default    | Notes                                |
| ------------------- | --------------- | -------- | ---------- | ------------------------------------ |
| `id`                | `Integer`       | No       | Auto       | PK part 1                           |
| `created_at`        | `DateTime(tz)`  | No       | `utcnow()` | PK part 2 (partition key)           |
| `school_id`         | `Integer`       | No       | —          | FK → `schools.school_id`            |
| `user_id`           | `UUID`          | Yes      | `None`     | FK → `profiles.user_id`             |
| `feature`           | `String(100)`   | No       | —          | Feature name string                  |
| `feature_flag_id`   | `Integer`       | Yes      | `None`     | FK → `feature_flags.id`             |
| `credits_used`      | `Integer`       | No       | `0`        | Credits consumed                     |
| `estimated_cost_usd`| `Numeric(10,4)` | No       | `0.00`     | Pre-execution cost estimate          |
| `actual_cost_usd`   | `Numeric(10,4)` | Yes      | `None`     | Post-execution actual cost           |
| `provider`          | `String(50)`    | Yes      | `None`     | e.g. "openrouter", "openai"         |
| `model`             | `String(100)`   | Yes      | `None`     | e.g. "gemini-2.0-flash-exp"         |
| `prompt_tokens`     | `Integer`       | Yes      | `None`     | Input token count                    |
| `completion_tokens` | `Integer`       | Yes      | `None`     | Output token count                   |
| `total_tokens`      | `Integer`       | Yes      | `None`     | Total token count                    |
| `latency_ms`        | `Integer`       | Yes      | `None`     | Request latency in milliseconds      |
| `request_id`        | `UUID`          | Yes      | `None`     | Correlation ID for request tracing   |
| `ip_address`        | `INET`          | Yes      | `None`     | PostgreSQL `INET` type               |
| `status`            | `String(20)`    | No       | `'success'`| CHECK: `success|error|timeout|rate_limited` |

#### Partition Strategy
- **RANGE partition** on `created_at` — one partition per calendar month
- Partitions are **pre-created 3 months ahead** by `partition_maintenance.py` worker
- Old partitions are **detached after 12 months** (configurable via `PARTITION_RETENTION_MONTHS`)
- **Composite PK required**: PostgreSQL requires partition key to be part of the primary key

#### Indexes
- `(school_id, created_at)` — partition-pruned date-range queries per school
- `(feature)` — feature-based aggregation queries

---

### 2.13 Model: `AuditLog` — Action Audit Trail

**File**: `models/audit_log.py`
**Table**: `audit_logs`
**Primary Key**: **Composite** (`id`, `created_at`) — required for partitioning
**Multi-Tenant**: `school_id` FK → `schools.school_id`
**⚠️ PARTITIONED**: Monthly by `created_at` (RANGE partitioning)

#### Columns

| Column       | Type           | Nullable | Default    | Notes                            |
| ------------ | -------------- | -------- | ---------- | -------------------------------- |
| `id`         | `Integer`      | No       | Auto       | PK part 1                       |
| `created_at` | `DateTime(tz)` | No       | `utcnow()` | PK part 2 (partition key)        |
| `school_id`  | `Integer`      | No       | —          | FK → `schools.school_id`         |
| `user_id`    | `UUID`         | Yes      | `None`     | FK → `profiles.user_id`          |
| `action`     | `String(50)`   | No       | —          | CREATE / UPDATE / DELETE / etc.  |
| `table_name` | `String(100)`  | No       | —          | Affected table                   |
| `record_id`  | `String(100)`  | Yes      | `None`     | PK of affected record (as string)|
| `old_data`   | `JSONB`        | Yes      | `None`     | Snapshot before change           |
| `new_data`   | `JSONB`        | Yes      | `None`     | Snapshot after change            |
| `changes`    | `JSONB`        | Yes      | `None`     | Diff of changed fields           |
| `ip_address` | `INET`         | Yes      | `None`     | PostgreSQL `INET` type           |
| `user_agent` | `Text`         | Yes      | `None`     | Browser/client user agent        |
| `request_id` | `UUID`         | Yes      | `None`     | Request correlation ID           |

#### Partition Strategy
Same as `AIUsageRecord` — monthly RANGE on `created_at`, pre-created 3 months ahead, detached after 12 months.

#### Indexes
- `(school_id, created_at)` — partition-pruned date-range queries
- `(user_id)` — user-specific audit trails
- `(table_name, record_id)` — record-specific change history

---

### 2.14 Model: `LoginAttempt` — Pre-Authentication Security Log

**File**: `models/audit_log.py`
**Table**: `login_attempts`
**Primary Key**: `id` (Integer, auto-increment)
**Multi-Tenant**: **NONE** — global/pre-auth (no school context before login)

#### Columns

| Column         | Type           | Nullable | Default    | Notes                        |
| -------------- | -------------- | -------- | ---------- | ---------------------------- |
| `id`           | `Integer`      | No       | Auto       | PK                           |
| `email`        | `String(255)`  | No       | —          | Indexed (for brute-force)    |
| `ip_address`   | `String(45)`   | No       | —          | Indexed (for brute-force)    |
| `attempt_time` | `DateTime(tz)` | No       | `utcnow()` | —                            |
| `success`      | `Boolean`      | No       | —          | True/False                   |
| `user_agent`   | `Text`         | Yes      | `None`     | —                            |

#### Indexes
- `(email, ip_address)` — compound index for brute-force detection queries
- Used by `AuditRepository.count_failed_attempts(email, ip, window)` for rate limiting

---

### 2.15 Model: `ServiceAPIKey` — Encrypted Key Vault

**File**: `models/service_api_key.py`
**Table**: `service_api_keys`
**Primary Key**: `id` (Integer, auto-increment)
**Mixins**: `TimestampMixin`
**Multi-Tenant**: `school_id` FK → `schools.school_id` (NULLABLE — platform-wide keys have `NULL`)

#### Columns

| Column                      | Type           | Nullable | Default    | Constraints / Notes                    |
| --------------------------- | -------------- | -------- | ---------- | -------------------------------------- |
| `id`                        | `Integer`      | No       | Auto       | PK                                     |
| `school_id`                 | `Integer`      | Yes      | `None`     | FK → `schools.school_id`, **nullable** |
| `key_name`                  | `String(100)`  | No       | —          | Human-readable label                   |
| `key_type`                  | `String(50)`   | No       | —          | CHECK: see list below                  |
| `api_key_encrypted`         | `LargeBinary`  | No       | —          | **ENCRYPTED** Fernet                   |
| `api_secret_encrypted`      | `LargeBinary`  | Yes      | `None`     | **ENCRYPTED** Fernet                   |
| `webhook_secret_encrypted`  | `LargeBinary`  | Yes      | `None`     | **ENCRYPTED** Fernet                   |
| `active_key`                | `LargeBinary`  | Yes      | `None`     | Current rotation key                   |
| `previous_key`              | `LargeBinary`  | Yes      | `None`     | Previous key (grace period)            |
| `is_active`                 | `Boolean`      | No       | `True`     | Deactivation flag                      |
| `last_rotated_at`           | `DateTime(tz)` | No       | `utcnow()` | —                                      |
| `rotation_schedule_days`    | `Integer`      | No       | `90`       | Auto-rotation interval                 |
| `created_by`                | `UUID`         | Yes      | `None`     | FK → `profiles.user_id`               |

#### CHECK Constraint on `key_type`
```
key_type IN ('openrouter', 'openai', 'anthropic', 'razorpay',
             'sms_gateway', 'whatsapp', 'internal_agent', 'hmac_signing')
```

#### Key Rotation Design
- **`active_key`** = current encryption key used for this service
- **`previous_key`** = previous key kept for a grace period during rotation
- `ServiceAPIKeyRepository.rotate_key()` moves `active_key` → `previous_key`, sets new `active_key`
- Worker `key_rotation.py` runs quarterly (`CRON_ROTATE_KEYS = "0 4 1 */3 *"`) to rotate expired keys

---

### 2.16 Model: `SchoolSetting` — Per-School Key-Value Configuration

**File**: `models/settings.py`
**Table**: `school_settings`
**Primary Key**: `id` (Integer, auto-increment)
**Mixins**: `TimestampMixin`
**Multi-Tenant**: `school_id` FK → `schools.school_id`

#### Columns

| Column          | Type           | Nullable | Default | Notes                          |
| --------------- | -------------- | -------- | ------- | ------------------------------ |
| `id`            | `Integer`      | No       | Auto    | PK                             |
| `school_id`     | `Integer`      | No       | —       | FK → `schools.school_id`       |
| `setting_key`   | `String(100)`  | No       | —       | Config key name                |
| `setting_value` | `JSONB`        | No       | `{}`    | Any JSON-serializable value    |
| `description`   | `Text`         | Yes      | `None`  | Human-readable description     |
| `is_encrypted`  | `Boolean`      | No       | `False` | Whether value is encrypted     |
| `updated_by`    | `UUID`         | Yes      | `None`  | FK → `profiles.user_id`        |

#### Constraints
- **`UniqueConstraint('school_id', 'setting_key')`** — one value per key per school

---

### 2.17 Model: `UserPreference` — Per-User Preferences Blob

**File**: `models/settings.py`
**Table**: `user_preferences`
**Primary Key**: `user_id` (UUID) — FK to `profiles.user_id`
**Mixins**: `TimestampMixin`
**Multi-Tenant**: **NONE** — user-scoped (via `user_id`)

#### Columns

| Column        | Type     | Nullable | Default                                | Notes                    |
| ------------- | -------- | -------- | -------------------------------------- | ------------------------ |
| `user_id`     | `UUID`   | No       | —                                      | PK + FK → `profiles.user_id` |
| `preferences` | `JSONB`  | No       | `{"theme": "light", "language": "en", "timezone": "Asia/Kolkata", "notifications": {"email": true, "sms": false, "push": true}}` | Default structure |

#### Key Design Notes
- **JSONB with default structure**: The default value defines the expected schema but there is no JSON Schema validation at the DB level
- **Service layer responsibility**: The service layer should validate expected keys (theme, language, timezone, notifications) when updating

---

### 2.18 Model: `SchoolConfigCache` — Materialized Configuration Snapshot

**File**: `models/settings.py`
**Table**: `school_config_cache`
**Primary Key**: `school_id` (Integer) — FK to `schools.school_id`
**Multi-Tenant**: `school_id` IS the PK

#### Columns

| Column                | Type           | Nullable | Default    | Constraints                       |
| --------------------- | -------------- | -------- | ---------- | --------------------------------- |
| `school_id`           | `Integer`      | No       | —          | PK + FK → `schools.school_id`     |
| `config_json`         | `JSONB`        | No       | `{}`       | CHECK: must contain `modules`, `quotas`, `billing` keys |
| `config_version`      | `String(50)`   | No       | `'1.0.0'`  | Semantic version for cache busting |
| `last_updated`        | `DateTime(tz)` | No       | `utcnow()` | —                                 |
| `cache_invalidated_at`| `DateTime(tz)` | Yes      | `None`     | When cache was manually invalidated |

#### CHECK Constraint on `config_json`
```sql
config_json ? 'modules' AND config_json ? 'quotas' AND config_json ? 'billing'
```
Ensures the materialized JSON always has the three required top-level keys.

#### Usage Pattern
1. `SettingsRepository.refresh_config_cache()` aggregates all school config into a single JSONB blob
2. This blob is pushed to Redis by the `module_guard.py` dependency (1-hour TTL)
3. API reads hit Redis first → fall back to this table → fall back to computing from source tables

---

## 3. Repository Layer Analysis

**File**: `repositories.py` — 2,815 lines, 10 repository classes
**Base Class**: All extend `BaseRepository[Model]` from `app/db/base_repository.py`

### 3.1 Repository Architecture

```
BaseRepository[T]
├── SchoolRepository           (school_id_field = None)
├── ProfileRepository          (school_id_field = "school_id")
├── RoleRepository             (school_id_field = None)        # Global
├── AdminAccessRepository      (school_id_field = "school_id")
├── ModuleRepository           (school_id_field = None)        # Global catalogue
├── FeatureFlagRepository      (school_id_field = None)        # Global catalogue
├── AIQuotaRepository          (school_id_field = "school_id")
├── ServiceAPIKeyRepository    (school_id_field = "school_id")
├── AuditRepository            (school_id_field = "school_id")
└── SettingsRepository         (school_id_field = "school_id")
```

### 3.2 SchoolRepository (lines 68–340)

**Model**: `School`
**school_id_field**: `None` (School IS the tenant — no FK on itself)

| Method                              | Params                                                     | Returns            | Notes                                              |
| ----------------------------------- | ---------------------------------------------------------- | ------------------ | -------------------------------------------------- |
| `get_with_academic_years(id)`       | `school_id: int`                                           | `School \| None`   | `selectinload(academic_years)`                     |
| `list_schools(**filters)`           | `is_active, is_suspended, skip, limit`                     | `list[School]`     | Chainable filters                                  |
| `suspend_school(id, reason)`        | `school_id: int, reason: str`                              | `School`           | Sets `is_suspended=True`, `suspended_at`, `suspended_reason` |
| `activate_school(id)`               | `school_id: int`                                           | `School`           | Clears suspension, sets `is_active=True`           |
| `create_academic_year(**data)`      | `school_id: int, **data`                                   | `AcademicYear`     | Creates under school                               |
| `list_academic_years(school_id)`    | `school_id: int`                                           | `list[AcademicYear]` | All years for school                             |
| `set_active_academic_year(sid, id)` | `school_id: int, year_id: int`                             | `AcademicYear`     | **Deactivates ALL → activates target** (not atomic)|

⚠️ **Mixed Concern**: `SchoolRepository` manages both `School` and `AcademicYear` entities. AcademicYear should ideally have its own repository.

⚠️ **set_active_academic_year** — performs `UPDATE academic_years SET is_active=False WHERE school_id=X` then `UPDATE academic_years SET is_active=True WHERE id=Y`. These are **two separate SQL statements** — not wrapped in an explicit transaction block within the method (relies on session-level transaction).

### 3.3 ProfileRepository (lines 345–660)

**Model**: `Profile`
**school_id_field**: `"school_id"`

| Method                          | Params                                     | Returns              | Notes                                    |
| ------------------------------- | ------------------------------------------ | -------------------- | ---------------------------------------- |
| `get_profile_with_roles(uid)`   | `user_id: UUID`                            | `Profile \| None`    | `selectinload(user_roles→role)`          |
| `search_profiles_by_name(q)`    | `school_id, query, skip, limit`            | `list[Profile]`      | `ILIKE` on first_name OR last_name       |
| `deactivate_profile(uid)`       | `user_id: UUID`                            | `Profile`            | Sets `is_active=False`                   |
| `update_last_login(uid)`        | `user_id: UUID`                            | `Profile`            | Sets `last_login_at=utcnow()`            |
| `bulk_create_profiles(list)`    | `profiles: list[dict]`                     | `list[Profile]`      | Bulk insert                              |

### 3.4 RoleRepository (lines 665–930)

**Model**: `Role`
**school_id_field**: `None` (global)

| Method                         | Params                                     | Returns           | Notes                                     |
| ------------------------------ | ------------------------------------------ | ----------------- | ----------------------------------------- |
| `get_role(role_id)`            | `role_id: int`                             | `Role \| None`    | —                                         |
| `get_role_by_name(name)`       | `role_name: str`                           | `Role \| None`    | —                                         |
| `list_roles()`                 | —                                          | `list[Role]`      | All platform roles                        |
| `assign_role(uid, rid, by)`    | `user_id: UUID, role_id: int, assigned_by` | `UserRole`        | Creates `UserRole` record                 |
| `revoke_role(uid, rid)`        | `user_id: UUID, role_id: int`              | `bool`            | Deletes `UserRole` record                 |
| `has_role(uid, role_name)`     | `user_id: UUID, role_name: str`            | `bool`            | JOIN query `UserRole → Role`              |
| `list_users_with_role(name)`   | `role_name: str, school_id, skip, limit`   | `list[Profile]`   | Triple JOIN: `Profile → UserRole → Role`  |
| `bulk_assign_roles(list)`      | `assignments: list[dict]`                  | `list[UserRole]`  | Bulk insert                               |

### 3.5 AdminAccessRepository (lines 935–1050)

**Model**: `AdminSchoolAccess`
**school_id_field**: `"school_id"`

| Method                         | Params                                     | Returns                    | Notes                   |
| ------------------------------ | ------------------------------------------ | -------------------------- | ----------------------- |
| `grant_access(uid, sid, by)`   | `user_id, school_id, granted_by`           | `AdminSchoolAccess`        | Creates grant           |
| `revoke_access(uid, sid)`      | `user_id: UUID, school_id: int`            | `bool`                     | Deletes grant           |
| `list_admin_schools(uid)`      | `user_id: UUID`                            | `list[AdminSchoolAccess]`  | Schools an admin can access |
| `list_school_admins(sid)`      | `school_id: int`                           | `list[AdminSchoolAccess]`  | Admins for a school     |
| `has_access(uid, sid)`         | `user_id: UUID, school_id: int`            | `bool`                     | Check access            |

### 3.6 ModuleRepository (lines 1055–1425)

**Model**: `Module` + `SchoolModule`
**school_id_field**: `None` (global catalogue)

| Method                            | Params                                        | Returns              | Notes                                        |
| --------------------------------- | --------------------------------------------- | -------------------- | -------------------------------------------- |
| `get_module(id)`                  | `module_id: int`                              | `Module \| None`     | —                                            |
| `get_module_by_slug(slug)`        | `slug: str`                                   | `Module \| None`     | —                                            |
| `list_modules()`                  | `category, is_ai_powered, skip, limit`        | `list[Module]`       | Filterable listing                           |
| `enable_module(sid, mid, **)`     | `school_id, module_id, plan, settings, ...`   | `SchoolModule`       | **UPSERT** — updates if exists               |
| `disable_module(sid, mid)`        | `school_id, module_id`                        | `SchoolModule`       | Sets `enabled=False`                         |
| `is_module_enabled(sid, slug)`    | `school_id, module_slug`                      | `bool`               | JOIN query, checks `enabled=True` + `expires_at` |
| `update_module_plan(sid, mid, **)` | `school_id, module_id, plan, settings, ...`  | `SchoolModule`       | Updates subscription                         |
| `count_school_modules(sid)`       | `school_id: int`                              | `int`                | Count of enabled modules                     |

⚠️ **`is_module_enabled`** checks `expires_at` — if expiry is past, returns `False` even if `enabled=True`. This logic should also exist in the service layer (currently no service layer exists).

### 3.7 FeatureFlagRepository (lines 1430–1630)

**Model**: `FeatureFlag` + `SchoolFeatureFlag`
**school_id_field**: `None` (global catalogue)

| Method                            | Params                                     | Returns                  | Notes                                      |
| --------------------------------- | ------------------------------------------ | ------------------------ | ------------------------------------------ |
| `get_feature(id)`                 | `flag_id: int`                             | `FeatureFlag \| None`    | —                                          |
| `get_feature_by_flag(flag)`       | `flag: str`                                | `FeatureFlag \| None`    | Lookup by flag key string                  |
| `list_features()`                 | `module_id, skip, limit`                   | `list[FeatureFlag]`      | Filterable by module                       |
| `enable_feature(sid, fid, by)`    | `school_id, flag_id, enabled_by`           | `SchoolFeatureFlag`      | **UPSERT** + clears `manually_disabled`    |
| `disable_feature(sid, fid, reason)` | `school_id, flag_id, reason`             | `SchoolFeatureFlag`      | Sets `manually_disabled=True`              |
| `is_feature_enabled(sid, flag)`   | `school_id, flag_key`                      | `bool`                   | JOIN query: `SchoolFeatureFlag → FeatureFlag` |
| `count_school_feature_flags(sid)` | `school_id: int`                           | `int`                    | Count of enabled features                  |

### 3.8 AIQuotaRepository (lines 1635–1970)

**Model**: `SchoolAIQuota` + `AIUsageRecord`
**school_id_field**: `"school_id"`

| Method                            | Params                                           | Returns                 | Notes                                          |
| --------------------------------- | ------------------------------------------------ | ----------------------- | ---------------------------------------------- |
| `get_quota(sid)`                  | `school_id: int`                                 | `SchoolAIQuota \| None` | —                                              |
| `create_quota(**data)`            | `school_id, ai_credits_monthly, ...`             | `SchoolAIQuota`         | —                                              |
| `update_quota(sid, **data)`       | `school_id, **updates`                           | `SchoolAIQuota`         | Partial update                                 |
| **`increment_usage(sid, credits, usd)`** | `school_id, credits_delta, usd_delta`     | `SchoolAIQuota`         | ⚡ **ATOMIC SQL** `SET col=col+value`          |
| `reset_monthly_usage(sid)`        | `school_id: int`                                 | `SchoolAIQuota`         | Zeros counters, updates `current_month_start`  |
| `check_quota_available(sid)`      | `school_id: int`                                 | `bool`                  | Checks credits AND USD against limits          |
| `log_usage(**data)`               | `school_id, user_id, feature, credits, cost, ...` | `AIUsageRecord`        | Creates usage record                           |
| `list_usage_records(sid, start, end)` | `school_id, start_date, end_date, skip, limit` | `list[AIUsageRecord]` | **Partition-pruned** date-range query          |
| `get_monthly_usage_summary(sid)`  | `school_id: int, month: date`                    | `dict`                  | Aggregates + per-feature GROUP BY breakdown    |
| `bulk_log_usage(records)`         | `records: list[dict]`                            | `list[AIUsageRecord]`   | Batch insert                                   |

#### Critical Implementation Detail: Atomic Increment
```python
# In increment_usage():
await session.execute(
    update(SchoolAIQuota)
    .where(SchoolAIQuota.school_id == school_id)
    .values(
        credits_used_current_month=SchoolAIQuota.credits_used_current_month + credits_delta,
        usd_spent_current_month=SchoolAIQuota.usd_spent_current_month + usd_delta,
    )
)
```
This is **race-condition safe** — the increment happens at the SQL level, not in Python. Multiple concurrent requests can safely increment without read-modify-write conflicts.

### 3.9 ServiceAPIKeyRepository (lines 1975–2195)

**Model**: `ServiceAPIKey`
**school_id_field**: `"school_id"`

| Method                           | Params                                     | Returns                | Notes                                    |
| -------------------------------- | ------------------------------------------ | ---------------------- | ---------------------------------------- |
| `get_active_key(sid, type)`      | `school_id, key_type`                      | `ServiceAPIKey \| None`| Filters `is_active=True`                 |
| `create_key(**data)`             | `school_id, key_name, key_type, ...`       | `ServiceAPIKey`        | Raw keys encrypted by service layer      |
| `rotate_key(kid, new_key, ...)`  | `key_id, new_api_key, new_api_secret`      | `ServiceAPIKey`        | Moves `active→previous`, sets new        |
| `deactivate_key(kid)`            | `key_id: int`                              | `ServiceAPIKey`        | Sets `is_active=False`                   |
| `exists_active_key(sid, type)`   | `school_id, key_type`                      | `bool`                 | —                                        |
| `list_keys(sid)`                 | `school_id: int`                           | `list[ServiceAPIKey]`  | All keys for school                      |

### 3.10 AuditRepository (lines 2200–2495)

**Model**: `AuditLog` + `LoginAttempt`
**school_id_field**: `"school_id"`

| Method                                 | Params                                            | Returns               | Notes                                              |
| -------------------------------------- | ------------------------------------------------- | --------------------- | -------------------------------------------------- |
| `log_action(**data)`                   | `school_id, user_id, action, table, record_id, ...` | `AuditLog`         | Creates audit entry                                |
| `list_audit_logs(sid, **filters)`      | `school_id, user_id, table, action, dates, skip, limit` | `list[AuditLog]` | Comprehensive filtering with **partition pruning** |
| `count_audit_logs(sid, **filters)`     | Same as `list_audit_logs`                         | `int`                 | Count for pagination                               |
| `get_record_history(sid, table, rid)`  | `school_id, table_name, record_id`                | `list[AuditLog]`      | All changes to a specific record                   |
| `list_user_actions(sid, uid, ...)`     | `school_id, user_id, start, end, skip, limit`     | `list[AuditLog]`     | User-specific audit trail                          |
| `log_login_attempt(**data)`            | `email, ip_address, success, user_agent`          | `LoginAttempt`        | Pre-auth, no school context                        |
| `list_recent_login_attempts(email)`    | `email, limit`                                    | `list[LoginAttempt]`  | —                                                  |
| **`count_failed_attempts(email, ip, window)`** | `email, ip_address, time_window`         | `int`                 | **Brute-force detection** — counts failures in time window |

#### Partition Pruning Pattern
```python
# In list_audit_logs():
if start_date:
    query = query.where(AuditLog.created_at >= start_date)
if end_date:
    query = query.where(AuditLog.created_at <= end_date)
# PostgreSQL optimizer prunes partitions based on created_at range
```

### 3.11 SettingsRepository (lines 2500–2815)

**Model**: `SchoolSetting` + `UserPreference` + `SchoolConfigCache`
**school_id_field**: `"school_id"`

| Method                           | Params                                     | Returns                  | Notes                                       |
| -------------------------------- | ------------------------------------------ | ------------------------ | ------------------------------------------- |
| `get_setting(sid, key)`          | `school_id, setting_key`                   | `SchoolSetting \| None`  | —                                           |
| `upsert_setting(sid, **data)`    | `school_id, key, value, description, by`   | `SchoolSetting`          | Insert or update                            |
| **`bulk_upsert_settings(sid, settings)`** | `school_id, settings: dict`      | `list[SchoolSetting]`    | ⚠️ **N+1 loop** — calls `upsert_setting()` per key |
| `delete_setting(sid, key)`       | `school_id, setting_key`                   | `bool`                   | Hard delete                                 |
| `list_settings(sid)`             | `school_id`                                | `list[SchoolSetting]`    | All settings for school                     |
| `get_preferences(uid)`          | `user_id: UUID`                            | `UserPreference \| None` | —                                           |
| `upsert_preferences(uid, prefs)`| `user_id, preferences`                     | `UserPreference`         | Merge/replace preferences                   |
| `get_config_cache(sid)`          | `school_id: int`                           | `SchoolConfigCache \| None` | —                                        |
| `refresh_config_cache(sid)`      | `school_id: int`                           | `SchoolConfigCache`      | Re-materializes from source tables          |
| `invalidate_cache(sid)`          | `school_id: int`                           | `SchoolConfigCache`      | Sets `cache_invalidated_at`                 |

#### ⚠️ Performance Issue: N+1 in bulk_upsert_settings
```python
async def bulk_upsert_settings(self, school_id: int, settings: dict):
    results = []
    for key, value in settings.items():
        result = await self.upsert_setting(school_id, key, value)  # N separate DB calls!
        results.append(result)
    return results
```
**Should be**: A single `INSERT ... ON CONFLICT ... DO UPDATE` batch statement.

---

## 4. Service Layer Analysis

### 4.1 Current State: EMPTY

```python
# services.py — 0 bytes, 0 lines
```

**The service layer does not exist.** This is the most critical gap in the core module.

### 4.2 Impact of Missing Service Layer

Without a service layer, the following responsibilities are **unowned**:

| Responsibility                    | Current Owner                  | Should Be              |
| --------------------------------- | ------------------------------ | ---------------------- |
| Business rule validation          | ❌ Nobody                      | Service layer          |
| Cross-repository transactions     | ❌ Nobody                      | Service layer          |
| Encryption before persistence     | ❌ Nobody                      | Service layer          |
| Audit log creation on mutations   | ❌ Nobody                      | Service layer          |
| Redis cache invalidation          | ❌ Nobody                      | Service layer          |
| Event emission                    | ❌ Nobody                      | Service layer          |
| Authorization enforcement         | ❌ Nobody                      | Service layer          |
| Input sanitization beyond schema  | ❌ Nobody                      | Service layer          |
| Rate limit enforcement            | ❌ Nobody (partially in guard)  | Service + guard        |
| Cost calculation for AI calls     | ❌ Nobody                      | Service layer          |

### 4.3 Service Classes That Need to Be Built

Based on the repository layer and schemas, the following service classes are needed:

| Service Class              | Repository Dependencies                        | Primary Operations                              |
| -------------------------- | ---------------------------------------------- | ------------------------------------------------ |
| `SchoolService`            | `SchoolRepository`, `SettingsRepository`        | CRUD, suspend/activate, onboard, config management |
| `ProfileService`           | `ProfileRepository`, `RoleRepository`           | CRUD, search, deactivate, bulk create with RBAC  |
| `RoleService`              | `RoleRepository`                                | Assign/revoke, bulk assign, authorization checks |
| `AdminAccessService`       | `AdminAccessRepository`                         | Grant/revoke cross-school access with audit      |
| `ModuleService`            | `ModuleRepository`, `FeatureFlagRepository`     | Enable/disable modules, plan management          |
| `FeatureFlagService`       | `FeatureFlagRepository`                         | Toggle features, check enablement                |
| `AIQuotaService`           | `AIQuotaRepository`                             | Quota CRUD, usage logging, cost calculation      |
| `AuditService`             | `AuditRepository`                               | Log actions, query audit trails, brute-force     |
| `ServiceAPIKeyService`     | `ServiceAPIKeyRepository`, `EncryptionService`  | Key CRUD, rotation, encryption/decryption        |
| `SettingsService`          | `SettingsRepository`                            | Settings CRUD, preferences, cache management     |
| `AcademicYearService`      | `SchoolRepository` (currently)                  | Year CRUD, active year management                |

---

## 5. API / Endpoint Coverage

### 5.1 Overview

**File**: `api.py` (1,707 lines)
**Total Endpoints**: 67
**Router Prefix**: `/api/v1/core` (registered via `app/api/v1/core_router.py` → `app/api/router.py`)
**Tags**: 11 groups (Schools, Academic Years, Profiles, Roles, Admin Access, Modules, Feature Flags, AI Quota, AI Usage, Audit, API Keys, Settings, Preferences)
**App Startup Verified**: ✅ All 67 routes registered and reachable

#### Registration Chain

```
app/main.py
  └─ app.include_router(api_router, prefix="/api")
      └─ app/api/router.py
          └─ api_router.include_router(core_router.router, prefix="/v1/core", tags=["Core"])
              └─ app/api/v1/core_router.py
                  └─ from app.modules.core.api import router   (67 endpoints)
```

### 5.2 Architecture & Conventions

| Convention | Implementation |
| --- | --- |
| **Multi-tenant isolation** | `school_id` extracted from JWT (`user["school_id"]`); never accepted from request body/params |
| **Role-based auth** | Reusable `Depends()` singletons: `_any_authenticated`, `_admin`, `_super_admin`, `_admin_teacher` |
| **Request context** | `_extract_request_context(request)` → `(ip_address, request_id)` for every mutating endpoint |
| **Service delegation** | All business logic delegated to service classes; api.py is pure routing |
| **Error handling** | No try/except in endpoints — relies on global `AcadionAIException` handler in `main.py` |
| **Pagination** | `limit`/`offset` with `MAX_PAGE_SIZE` guard on list endpoints |
| **Encryption** | `encryption_service` singleton injected into `SchoolService`, `ProfileService`, `APIKeyService` |
| **Caching** | `RedisClient` injected into services that manage cached config (School, Module, Settings, AI Quota) |

### 5.3 Service Wiring

| Service | Dependencies Injected | Scope |
| --- | --- | --- |
| `SchoolService(db, redis, encryption_service)` | DB + Redis + Encryption | Schools, Academic Years, Payment Config |
| `ProfileService(db, redis, encryption_service, storage_client)` | DB + Redis + Encryption + R2 Storage | Profiles, Aadhaar, Photo Upload |
| `RoleService(db)` | DB only | Roles, RBAC, Admin Access |
| `ModuleService(db, redis)` | DB + Redis | Modules, Feature Flags |
| `AIQuotaService(db, redis)` | DB + Redis | AI Quota, Usage Tracking |
| `AuditService(db)` | DB only | Audit Logs, Login Attempts |
| `APIKeyService(db)` | DB only | Encrypted API Key Vault |
| `SettingsService(db, redis)` | DB + Redis | Settings, Preferences, Config Cache |

### 5.4 Endpoint Registry — All 67 Endpoints

#### 5.4.1 School Management (8 endpoints)

| # | Method | Path | Function | Auth | Status | Request Schema | Response Schema |
|---|--------|------|----------|------|--------|---------------|-----------------|
| 1 | `POST` | `/schools` | `create_school` | `super_admin` | 201 | `SchoolCreate` | `SchoolResponse` |
| 2 | `GET` | `/schools/me/config` | `get_my_school_config` | `admin` | 200 | — | `dict[str, Any]` |
| 3 | `GET` | `/schools/me/with-active-year` | `get_my_school_with_active_year` | `any_authenticated` | 200 | — | `dict[str, Any]` |
| 4 | `GET` | `/schools/{school_id}` | `get_school` | `any_authenticated` | 200 | — | `SchoolResponse` |
| 5 | `PATCH` | `/schools/{school_id}` | `update_school` | `admin` | 200 | `SchoolUpdate` | `SchoolResponse` |
| 6 | `PATCH` | `/schools/{school_id}/payment-config` | `update_payment_config` | `admin` | 200 | `dict[str, Any]` (razorpay keys) | `SchoolResponse` |
| 7 | `POST` | `/schools/{school_id}/suspend` | `suspend_school` | `super_admin` | 200 | `SuspendSchoolRequest` | `SchoolResponse` |
| 8 | `POST` | `/schools/{school_id}/activate` | `activate_school` | `super_admin` | 200 | — | `SchoolResponse` |

**Notes**:
- `suspend_school` and `activate_school` use inline repository calls + manual audit logging + Redis cache invalidation
- `update_payment_config` encrypts Razorpay credentials via `encryption_service` before storage; raw keys are **never** returned
- `get_my_school_config` uses a Redis-cached config summary (10 min TTL)

#### 5.4.2 Academic Years (4 endpoints)

| # | Method | Path | Function | Auth | Status | Request Schema | Response Schema |
|---|--------|------|----------|------|--------|---------------|-----------------|
| 9 | `GET` | `/schools/{school_id}/academic-years` | `list_academic_years` | `any_authenticated` | 200 | — | `list[AcademicYearResponse]` |
| 10 | `POST` | `/schools/{school_id}/academic-years` | `create_academic_year` | `admin` | 201 | `AcademicYearCreate` | `AcademicYearResponse` |
| 11 | `PATCH` | `/academic-years/{year_id}` | `update_academic_year` | `admin` | 200 | `AcademicYearUpdate` | `AcademicYearResponse` |
| 12 | `POST` | `/academic-years/{year_id}/activate` | `activate_academic_year` | `admin` | 200 | — | `AcademicYearResponse` |

**Notes**:
- `create_academic_year` validates no date overlap with existing years; if `is_active=True`, deactivates all others
- `activate_academic_year` atomically sets the target as active and deactivates all others (single-active invariant)

#### 5.4.3 Profiles (11 endpoints)

| # | Method | Path | Function | Auth | Status | Request Schema | Response Schema |
|---|--------|------|----------|------|--------|---------------|-----------------|
| 13 | `GET` | `/profiles/me` | `get_my_profile` | `any_authenticated` | 200 | — | `ProfileResponse` |
| 14 | `GET` | `/profiles` | `list_profiles` | `admin` | 200 | `?limit&offset&is_active` | `list[ProfileResponse]` |
| 15 | `GET` | `/profiles/search` | `search_profiles` | `admin` | 200 | `?q&limit&offset&is_active` | `list[ProfileResponse]` |
| 16 | `GET` | `/profiles/{user_id}` | `get_profile` | `admin` | 200 | — | `ProfileResponse` |
| 17 | `POST` | `/profiles` | `create_profile` | `admin` | 201 | `ProfileCreate` | `ProfileResponse` |
| 18 | `POST` | `/profiles/bulk` | `bulk_create_profiles` | `admin` | 201 | `list[ProfileCreate]` | `list[ProfileResponse]` |
| 19 | `PATCH` | `/profiles/{user_id}` | `update_profile` | `any_authenticated` | 200 | `ProfileUpdate` | `ProfileResponse` |
| 20 | `POST` | `/profiles/{user_id}/deactivate` | `deactivate_profile` | `admin` | 200 | — | `ProfileResponse` |
| 21 | `POST` | `/profiles/{user_id}/activate` | `activate_profile` | `admin` | 200 | — | `ProfileResponse` |
| 22 | `PATCH` | `/profiles/{user_id}/aadhaar` | `update_aadhaar` | `any_authenticated` | 200 | `{"aadhaar": "..."}` | `ProfileResponse` |
| 23 | `POST` | `/profiles/{user_id}/photo` | `upload_profile_photo` | `any_authenticated` | 200 | `UploadFile` (multipart) | `ProfileResponse` |

**Notes**:
- `update_profile` supports dual-path: self-update (any user updating own profile) OR admin update (requires `admin`/`super_admin` role)
- `update_aadhaar` encrypts via Fernet AES before storage; raw Aadhaar is **never** returned in responses; only `aadhaar_last4` is exposed
- `upload_profile_photo` streams file to R2 storage via `storage_client`; validates self-or-admin access
- `search_profiles` uses direct `ProfileRepository.search_profiles_by_name()` call for optimised ILIKE queries
- `create_profile` and `bulk_create_profiles` use inline repository calls + manual audit logging

#### 5.4.4 Roles & RBAC (6 endpoints)

| # | Method | Path | Function | Auth | Status | Request Schema | Response Schema |
|---|--------|------|----------|------|--------|---------------|-----------------|
| 24 | `GET` | `/roles` | `list_roles` | `any_authenticated` | 200 | — | `list[RoleResponse]` |
| 25 | `GET` | `/roles/me` | `get_my_roles` | `any_authenticated` | 200 | — | `list[UserRoleResponse]` |
| 26 | `POST` | `/roles/assign` | `assign_role` | `admin` | 201 | `AssignRoleRequest` | `UserRoleResponse` |
| 27 | `POST` | `/roles/revoke` | `revoke_role` | `admin` | 200 | `RevokeRoleRequest` | `dict[str, bool]` |
| 28 | `POST` | `/roles/bulk-assign` | `bulk_assign_roles` | `admin` | 201 | `list[AssignRoleRequest]` | `list[UserRoleResponse]` |
| 29 | `GET` | `/roles/{role_name}/users` | `list_users_with_role` | `admin` | 200 | — | `list[ProfileResponse]` |

**Notes**:
- `revoke_role` enforces the invariant that a user must always have at least one role — cannot revoke the last one
- `bulk_assign_roles` iterates assignments sequentially (not batch) to respect per-assignment validation

#### 5.4.5 Admin Access (4 endpoints)

| # | Method | Path | Function | Auth | Status | Request Schema | Response Schema |
|---|--------|------|----------|------|--------|---------------|-----------------|
| 30 | `POST` | `/admin-access/grant` | `grant_admin_access` | `super_admin` | 201 | `GrantAdminAccessRequest` | `AdminAccessResponse` |
| 31 | `POST` | `/admin-access/revoke` | `revoke_admin_access` | `super_admin` | 200 | `{"access_id": int}` | `dict[str, bool]` |
| 32 | `GET` | `/admin-access/users/{user_id}` | `list_admin_schools` | `super_admin` | 200 | — | `list[dict[str, Any]]` |
| 33 | `GET` | `/admin-access/schools/{school_id}/admins` | `list_school_admins` | `super_admin` | 200 | — | `list[ProfileResponse]` |

**Notes**:
- All 4 endpoints are **super-admin only** — manages cross-school admin access grants
- Used for platform-level administration where a user needs access to multiple schools

#### 5.4.6 Modules (6 endpoints)

| # | Method | Path | Function | Auth | Status | Request Schema | Response Schema |
|---|--------|------|----------|------|--------|---------------|-----------------|
| 34 | `GET` | `/modules` | `list_modules` | `any_authenticated` | 200 | `?is_ai_powered&default_enabled` | `list[ModuleResponse]` |
| 35 | `GET` | `/modules/school` | `list_school_modules` | `admin` | 200 | `?enabled_only` | `list[SchoolModuleResponse]` |
| 36 | `POST` | `/modules/enable` | `enable_module` | `admin` | 201 | `SchoolModuleEnable` | `SchoolModuleResponse` |
| 37 | `POST` | `/modules/disable` | `disable_module` | `admin` | 200 | `{"module_id": int}` | `dict[str, bool]` |
| 38 | `PATCH` | `/modules/plan` | `update_module_plan` | `admin` | 200 | `SchoolModuleUpdate` + `?module_id` | `SchoolModuleResponse` |
| 39 | `GET` | `/modules/{module_id}/status` | `get_module_status` | `admin` | 200 | — | `dict[str, Any]` |

**Notes**:
- `enable_module` uses UPSERT — re-enabling a previously disabled module is idempotent
- `disable_module` cascades: all related feature flags are deactivated when a module is disabled
- `get_module_status` uses a try/except pattern — returns `{"enabled": false}` if module not found

#### 5.4.7 Feature Flags (4 endpoints)

| # | Method | Path | Function | Auth | Status | Request Schema | Response Schema |
|---|--------|------|----------|------|--------|---------------|-----------------|
| 40 | `GET` | `/features` | `list_features` | `any_authenticated` | 200 | `?module_id` | `list[FeatureFlagResponse]` |
| 41 | `GET` | `/features/school` | `list_school_features` | `admin` | 200 | `?enabled_only` | `list[SchoolFeatureFlagResponse]` |
| 42 | `POST` | `/features/toggle` | `toggle_feature` | `admin` | 200 | `SchoolFeatureToggle` | `SchoolFeatureFlagResponse` |
| 43 | `GET` | `/features/{flag_key}/status` | `get_feature_status` | `any_authenticated` | 200 | — | `dict[str, bool]` |

**Notes**:
- `get_feature_status` is a lightweight check suitable for feature-flag guards in frontend code
- Feature flags are scoped to modules — toggling is validated against the parent module's enabled state

#### 5.4.8 AI Quota & Usage (6 endpoints)

| # | Method | Path | Function | Auth | Status | Request Schema | Response Schema |
|---|--------|------|----------|------|--------|---------------|-----------------|
| 44 | `GET` | `/ai/quota` | `get_ai_quota` | `admin` | 200 | — | `AIQuotaResponse` |
| 45 | `POST` | `/ai/quota` | `create_ai_quota` | `super_admin` | 201 | `AIQuotaCreate` | `AIQuotaResponse` |
| 46 | `PATCH` | `/ai/quota` | `update_ai_quota` | `super_admin` | 200 | `AIQuotaUpdate` | `AIQuotaResponse` |
| 47 | `GET` | `/ai/remaining-credits` | `get_remaining_credits` | `any_authenticated` | 200 | — | `dict[str, Any]` |
| 48 | `GET` | `/ai/usage` | `list_ai_usage` | `admin` | 200 | `?start_date&end_date&limit&offset` | `list[AIUsageResponse]` |
| 49 | `GET` | `/ai/usage/summary` | `get_ai_usage_summary` | `admin` | 200 | `?month=YYYY-MM` | `AIUsageSummary` |

**Notes**:
- `create_ai_quota` and `update_ai_quota` are **super-admin only** — controls per-school AI credit allocation
- `get_remaining_credits` is accessible to all authenticated users — enables in-app credit display
- `get_ai_usage_summary` requires `?month=YYYY-MM` format (regex-validated)

#### 5.4.9 Audit Logs (5 endpoints)

| # | Method | Path | Function | Auth | Status | Request Schema | Response Schema |
|---|--------|------|----------|------|--------|---------------|-----------------|
| 50 | `GET` | `/audit/logs` | `list_audit_logs` | `admin` | 200 | `?table_name&action&user_id&start_date&end_date&limit&offset` | `list[AuditLogResponse]` |
| 51 | `GET` | `/audit/logs/count` | `count_audit_logs` | `admin` | 200 | `?table_name&action&user_id&start_date&end_date` | `dict[str, int]` |
| 52 | `GET` | `/audit/records/{table_name}/{record_id}` | `get_record_history` | `admin` | 200 | — | `list[AuditLogResponse]` |
| 53 | `GET` | `/audit/users/{user_id}/activity` | `get_user_activity` | `admin` | 200 | `?limit` | `list[AuditLogResponse]` |
| 54 | `GET` | `/audit/login-attempts` | `list_login_attempts` | `super_admin` | 200 | `?email&hours` | `list[LoginAttemptResponse]` |

**Notes**:
- `list_audit_logs` uses `AuditLogFilter` to construct rich query filters; defaults to last 30 days for efficient partition pruning
- `count_audit_logs` provides pagination metadata without fetching full records
- `get_record_history` returns the complete change trail for any database record across time
- `list_login_attempts` is **super-admin only** — used for brute-force detection and security audits

#### 5.4.10 API Keys (4 endpoints)

| # | Method | Path | Function | Auth | Status | Request Schema | Response Schema |
|---|--------|------|----------|------|--------|---------------|-----------------|
| 55 | `POST` | `/api-keys` | `create_api_key` | `admin` | 201 | `ServiceAPIKeyCreate` | `ServiceAPIKeyResponse` |
| 56 | `GET` | `/api-keys` | `list_api_keys` | `admin` | 200 | — | `list[ServiceAPIKeyResponse]` |
| 57 | `POST` | `/api-keys/{key_id}/rotate` | `rotate_api_key` | `admin` | 200 | `ServiceAPIKeyRotate` | `ServiceAPIKeyResponse` |
| 58 | `POST` | `/api-keys/{key_id}/deactivate` | `deactivate_api_key` | `admin` | 200 | — | `dict[str, bool]` |

**Notes**:
- Raw API key values are encrypted before storage and are **never** returned in any response — only metadata is exposed
- `rotate_api_key` preserves the old key as `previous_key` for graceful rollover (zero-downtime key rotation)
- `deactivate_api_key` performs a soft delete — the key remains in the database for audit trail purposes

#### 5.4.11 Settings & Preferences (9 endpoints)

| # | Method | Path | Function | Auth | Status | Request Schema | Response Schema |
|---|--------|------|----------|------|--------|---------------|-----------------|
| 59 | `GET` | `/settings` | `list_settings` | `admin` | 200 | — | `list[SchoolSettingResponse]` |
| 60 | `GET` | `/settings/{setting_key}` | `get_setting` | `admin` | 200 | — | `SchoolSettingResponse` |
| 61 | `PUT` | `/settings` | `upsert_setting` | `admin` | 200 | `SchoolSettingUpsert` | `SchoolSettingResponse` |
| 62 | `PUT` | `/settings/bulk` | `bulk_upsert_settings` | `admin` | 200 | `BulkSchoolSettingUpsert` | `list[SchoolSettingResponse]` |
| 63 | `DELETE` | `/settings/{setting_key}` | `delete_setting` | `admin` | 200 | — | `dict[str, bool]` |
| 64 | `GET` | `/preferences` | `get_preferences` | `any_authenticated` | 200 | — | `UserPreferenceResponse` |
| 65 | `PATCH` | `/preferences` | `update_preferences` | `any_authenticated` | 200 | `UserPreferenceUpdate` | `UserPreferenceResponse` |
| 66 | `GET` | `/config-cache` | `get_config_cache` | `admin` | 200 | — | `SchoolConfigCacheResponse` |
| 67 | `POST` | `/config-cache/refresh` | `refresh_config_cache` | `admin` | 200 | — | `SchoolConfigCacheResponse` |

**Notes**:
- `upsert_setting` uses UPSERT semantics — creates or updates a setting in a single call
- `bulk_upsert_settings` is transactional — all or nothing
- `get_preferences` creates default preferences on first access if none exist
- `update_preferences` performs a merge with existing preferences (not full replacement)
- `refresh_config_cache` re-materialises the `SchoolConfigCache` from current settings — used after bulk settings changes

### 5.5 Auth Distribution Summary

| Auth Level | Endpoints | Percentage |
| --- | --- | --- |
| `any_authenticated` | 15 | 22.4% |
| `admin` | 43 | 64.2% |
| `super_admin` | 9 | 13.4% |
| **Total** | **67** | **100%** |

### 5.6 HTTP Method Distribution

| Method | Count | Percentage |
| --- | --- | --- |
| `GET` | 30 | 44.8% |
| `POST` | 22 | 32.8% |
| `PATCH` | 8 | 11.9% |
| `PUT` | 3 | 4.5% |
| `DELETE` | 1 | 1.5% |
| `POST` (status-change) | 3 | 4.5% |
| **Total** | **67** | **100%** |

### 5.7 Schema Consumption

All **40 Pydantic schemas** defined in `schemas/` are now consumed by at least one endpoint:

| Schema | Consumed By | Type |
| --- | --- | --- |
| `SchoolCreate` | `create_school` | Request body |
| `SchoolUpdate` | `update_school` | Request body |
| `SchoolResponse` | 7 endpoints | Response |
| `SchoolSummary` | — (available for listing, not yet used) | — |
| `SuspendSchoolRequest` | `suspend_school` | Request body |
| `AcademicYearCreate` | `create_academic_year` | Request body |
| `AcademicYearUpdate` | `update_academic_year` | Request body |
| `AcademicYearResponse` | 4 endpoints | Response |
| `ProfileCreate` | `create_profile`, `bulk_create_profiles` | Request body |
| `ProfileUpdate` | `update_profile` | Request body |
| `ProfileResponse` | 11 endpoints | Response |
| `ProfilePublic` | — (available for public-facing views) | — |
| `RoleResponse` | `list_roles` | Response |
| `UserRoleResponse` | `get_my_roles`, `assign_role`, `bulk_assign_roles` | Response |
| `AssignRoleRequest` | `assign_role`, `bulk_assign_roles` | Request body |
| `RevokeRoleRequest` | `revoke_role` | Request body |
| `GrantAdminAccessRequest` | `grant_admin_access` | Request body |
| `AdminAccessResponse` | `grant_admin_access` | Response |
| `ModuleResponse` | `list_modules` | Response |
| `SchoolModuleEnable` | `enable_module` | Request body |
| `SchoolModuleUpdate` | `update_module_plan` | Request body |
| `SchoolModuleResponse` | 4 endpoints | Response |
| `FeatureFlagResponse` | `list_features` | Response |
| `SchoolFeatureToggle` | `toggle_feature` | Request body |
| `SchoolFeatureFlagResponse` | `list_school_features`, `toggle_feature` | Response |
| `AIQuotaCreate` | `create_ai_quota` | Request body |
| `AIQuotaUpdate` | `update_ai_quota` | Request body |
| `AIQuotaResponse` | 3 endpoints | Response |
| `AIUsageResponse` | `list_ai_usage` | Response |
| `AIUsageSummary` | `get_ai_usage_summary` | Response |
| `AuditLogFilter` | `list_audit_logs`, `count_audit_logs` | Query construction |
| `AuditLogResponse` | 4 endpoints | Response |
| `LoginAttemptResponse` | `list_login_attempts` | Response |
| `ServiceAPIKeyCreate` | `create_api_key` | Request body |
| `ServiceAPIKeyRotate` | `rotate_api_key` | Request body |
| `ServiceAPIKeyResponse` | 4 endpoints | Response |
| `SchoolSettingUpsert` | `upsert_setting` | Request body |
| `BulkSchoolSettingUpsert` | `bulk_upsert_settings` | Request body |
| `SchoolSettingResponse` | 4 endpoints | Response |
| `UserPreferenceUpdate` | `update_preferences` | Request body |
| `UserPreferenceResponse` | `get_preferences`, `update_preferences` | Response |
| `SchoolConfigCacheResponse` | `get_config_cache`, `refresh_config_cache` | Response |

### 5.8 Security Patterns in API Layer

| Pattern | Implementation | Endpoints Affected |
| --- | --- | --- |
| **Encrypted fields never exposed** | `razorpay_key_*`, `aadhaar_encrypted`, API key secrets are encrypted before storage; responses contain metadata only | `update_payment_config`, `update_aadhaar`, all API key endpoints |
| **Self-or-admin guard** | Manual check: `if str(user["user_id"]) == str(user_id)` else require admin role | `update_profile`, `update_aadhaar`, `upload_profile_photo` |
| **Audit trail on mutations** | Every CREATE/UPDATE/DELETE writes to `AuditLog` with IP, request ID, timestamp | All `POST`/`PATCH`/`PUT`/`DELETE` endpoints |
| **Redis cache invalidation** | `redis.delete(f"school:{school_id}:config")` after school state changes | `suspend_school`, `activate_school` |
| **Pagination guards** | `MAX_PAGE_SIZE` constant enforced via `Query(le=MAX_PAGE_SIZE)` | All list endpoints |

### 5.9 Direct Repository Usage (Bypass Service Layer)

Some endpoints bypass the service layer for performance or simplicity. These are noted for architectural awareness:

| Endpoint | Repos Used Directly | Reason |
| --- | --- | --- |
| `suspend_school` | `SchoolRepository`, `AuditRepository` | Direct state toggle + manual audit + Redis invalidation |
| `activate_school` | `SchoolRepository`, `AuditRepository` | Same pattern as suspend |
| `create_profile` | `ProfileRepository`, `AuditRepository` | Direct create + manual audit |
| `bulk_create_profiles` | `ProfileRepository`, `AuditRepository` | Batch create + audit |
| `update_profile` (admin path) | `ProfileRepository`, `AuditRepository` | Admin updating another user's profile |
| `search_profiles` | `ProfileRepository` | Direct ILIKE query optimisation |

**Total estimated endpoints**: 67 ✅

---

## 6. Schema Layer Analysis

### 6.1 Summary

**Files**: 10 schema files + `__init__.py`
**Total Schemas**: 40
**Total Lines**: ~1,700

All schemas use **Pydantic v2** with `model_config = ConfigDict(...)`.

### 6.2 Schema Inventory

| File                | Schemas                                                                                   | Patterns Used                  |
| ------------------- | ----------------------------------------------------------------------------------------- | ------------------------------ |
| `school.py`         | `SchoolCreate`, `SchoolUpdate`, `SchoolResponse`, `SchoolSummary`, `SuspendSchoolRequest` | strict+extra=forbid, validators|
| `role.py`           | `RoleResponse`, `AssignRoleRequest`, `RevokeRoleRequest`, `UserRoleResponse`, `GrantAdminAccessRequest`, `AdminAccessResponse` | strict+extra=forbid |
| `profile.py`        | `ProfileCreate`, `ProfileUpdate`, `ProfileResponse`, `ProfilePublic`                      | field_validator (dob, phone)   |
| `module.py`         | `ModuleResponse`, `SchoolModuleEnable`, `SchoolModuleUpdate`, `SchoolModuleResponse`      | field_validator (plan tier)    |
| `feature_flag.py`   | `FeatureFlagResponse`, `SchoolFeatureToggle`, `SchoolFeatureFlagResponse`                 | strict+extra=forbid            |
| `academic_year.py`  | `AcademicYearCreate`, `AcademicYearUpdate`, `AcademicYearResponse`                        | model_validator (date range)   |
| `ai_usage.py`       | `AIQuotaCreate`, `AIQuotaUpdate`, `AIQuotaResponse`, `AIUsageResponse`, `AIUsageSummary`  | ge/le validators               |
| `audit.py`          | `AuditLogResponse`, `AuditLogFilter`, `LoginAttemptResponse`                              | Read-only schemas              |
| `api_key.py`        | `ServiceAPIKeyCreate`, `ServiceAPIKeyRotate`, `ServiceAPIKeyResponse`                     | field_validator (key_type)     |
| `settings.py`       | `SchoolSettingUpsert`, `BulkSchoolSettingUpsert`, `SchoolSettingResponse`, `UserPreferenceUpdate`, `UserPreferenceResponse`, `SchoolConfigCacheResponse` | Mixed |

### 6.3 Schema Design Patterns

#### Pattern 1: Strict Mode + Extra Forbid (Create/Mutate schemas)
```python
model_config = ConfigDict(strict=True, extra="forbid")
```
- Used by: `SchoolCreate`, `ProfileCreate`, `AssignRoleRequest`, `RevokeRoleRequest`, `SchoolModuleEnable`, `SchoolFeatureToggle`, `ServiceAPIKeyCreate`, `ServiceAPIKeyRotate`, `AcademicYearCreate`, `SchoolSettingUpsert`, `BulkSchoolSettingUpsert`, `GrantAdminAccessRequest`
- **`strict=True`**: Disables coercion (e.g., string "123" won't become int 123)
- **`extra="forbid"`**: Unknown fields cause validation error → prevents accidental data injection

#### Pattern 2: From Attributes (Response schemas)
```python
model_config = ConfigDict(from_attributes=True)
```
- Used by: ALL response schemas
- Enables `SchemaClass.model_validate(orm_instance)` — direct ORM → Pydantic conversion

#### Pattern 3: Sensitive Field Exclusion
- `SchoolResponse`: Excludes `razorpay_key_id`, `razorpay_key_secret`
- `ProfileResponse`: Excludes `aadhaar_encrypted`
- `ServiceAPIKeyResponse`: Excludes `api_key_encrypted`, `api_secret_encrypted`, `webhook_secret_encrypted`, `active_key`, `previous_key`

#### Pattern 4: JWT-Injected Fields
The following fields are **never** accepted from the request body — they are injected from the JWT by the service layer:
- `school_id` — always from `user.app_metadata.school_id`
- `user_id` — always from the JWT `sub` claim
- `enabled_by`, `assigned_by`, `granted_by`, `updated_by`, `created_by` — from current user

### 6.4 Validators in Detail

| Schema                | Validator             | Field             | Rule                                              |
| --------------------- | --------------------- | ----------------- | ------------------------------------------------- |
| `SchoolCreate`        | `field_validator`     | `phone_number`    | Strips whitespace, defaults `+91` prefix if absent |
| `SchoolCreate`        | `EmailStr`            | `email`           | Pydantic's built-in email validation               |
| `ProfileCreate`       | `field_validator`     | `date_of_birth`   | Must be ≤ today                                   |
| `ProfileCreate`       | `field_validator`     | `phone_number`    | 10–15 digits after cleaning                       |
| `ProfileCreate`       | `Field(pattern=...)`  | `aadhaar_last4`   | Regex `^\d{4}$`                                   |
| `AcademicYearCreate`  | `model_validator`     | `start/end_date`  | `end_date > start_date`                           |
| `SchoolModuleEnable`  | `field_validator`     | `plan`            | Must be in `('basic','pro','enterprise','trial','custom')` |
| `ServiceAPIKeyCreate` | `field_validator`     | `key_type`        | Must be in `KEY_TYPES` tuple (8 values)           |
| `AIQuotaCreate`       | `Field(ge=...,le=..)` | Multiple          | Range validators on credits, RPM, USD, etc.       |
| `AuditLogFilter`      | `Field(ge=1,le=1000)` | `limit`           | Pagination limit bounds                           |

---

## 7. Test Coverage Analysis

### 7.1 Current State: ZERO COVERAGE

All four test files are **completely empty** (0 bytes each):

| File                    | Lines | Test Cases |
| ----------------------- | ----- | ---------- |
| `test_api.py`           | 0     | 0          |
| `test_models.py`        | 0     | 0          |
| `test_repositories.py`  | 0     | 0          |
| `test_services.py`      | 0     | 0          |

### 7.2 Estimated Test Cases Needed

| Category              | Test File              | Estimated Cases | Priority |
| --------------------- | ---------------------- | --------------- | -------- |
| Model validation      | `test_models.py`       | ~60             | Medium   |
| Repository CRUD       | `test_repositories.py` | ~120            | High     |
| Service business logic| `test_services.py`     | ~150            | Critical |
| API endpoint tests    | `test_api.py`          | ~100            | Critical |
| **Total**             | —                      | **~430**        | —        |

### 7.3 High-Priority Test Cases (For Service Layer — when built)

1. **SchoolService**: Create school → verify encrypted Razorpay fields, suspend/activate lifecycle, config cache invalidation
2. **ProfileService**: Create with Aadhaar encryption, bulk create, deactivation cascade
3. **RoleService**: Assign → verify `has_role`, revoke → verify removed, prevent self-escalation
4. **ModuleService**: Enable → verify subscription, disable → verify feature flags cascade, expiry check
5. **AIQuotaService**: Increment → verify atomic counters, check_quota near limit boundaries, monthly reset
6. **AuditService**: Log action → verify JSONB diff, count_failed_attempts → brute-force threshold
7. **ServiceAPIKeyService**: Create → verify encryption, rotate → verify previous_key preserved
8. **SettingsService**: Upsert → verify merge, cache refresh → verify version bump, invalidation

---

## 8. Feature Coverage Checklist

### 8.1 Implementation Status Matrix

| Feature                          | Model | Repo | Schema | Service | API | Tests | Status         |
| -------------------------------- | ----- | ---- | ------ | ------- | --- | ----- | -------------- |
| School CRUD                      | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| School Suspend/Activate          | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Academic Year CRUD               | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Active Year Management           | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Profile CRUD                     | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Profile Search (ILIKE)           | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Bulk Profile Creation            | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Aadhaar Encryption               | ✅    | —    | ✅     | ❌      | ❌  | ❌    | 🔴 Not wired   |
| Role Management (RBAC)           | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Role Assignment/Revocation       | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Admin Cross-School Access        | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Module Catalogue (read-only)     | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Module Subscription              | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Module Expiry Check              | ✅    | ✅   | —      | ❌      | ❌  | ❌    | 🟡 Partial     |
| Feature Flag Catalogue           | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Feature Toggle (enable/disable)  | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| AI Quota Management              | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| AI Usage Logging                 | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Atomic Usage Increment           | ✅    | ✅   | —      | ❌      | ❌  | ❌    | 🟡 Partial     |
| Monthly Usage Summary            | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| API Key Vault                    | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Key Rotation                     | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Audit Log Trail                  | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Login Attempt Tracking           | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Brute-Force Detection            | ✅    | ✅   | —      | ❌      | ❌  | ❌    | 🟡 Partial     |
| School Settings CRUD             | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| User Preferences                 | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Config Cache                     | ✅    | ✅   | ✅     | ❌      | ❌  | ❌    | 🟡 Partial     |
| Razorpay Key Encryption          | ✅    | —    | ✅     | ❌      | ❌  | ❌    | 🔴 Not wired   |
| Partition Management             | ✅    | —    | —      | —       | —   | ❌    | 🟡 Worker only  |

**Legend**: ✅ Built | ❌ Missing | — Not Applicable | 🟡 Partial | 🔴 Critical Gap

---

## 9. Architecture & Risk Assessment

### 9.1 Architecture Diagram (Current State)

```
┌──────────────────────────────────────────────────────────────┐
│                        HTTP Clients                          │
└────────────────────────────┬─────────────────────────────────┘
                             │
                             ▼
┌──────────────────────────────────────────────────────────────┐
│  Middleware: CORS → Rate Limiter → Request Logging → Auth   │
└────────────────────────────┬─────────────────────────────────┘
                             │
                             ▼
┌──────────────────────────────────────────────────────────────┐
│  Dependencies: get_current_user → require_role →             │
│                require_module (Redis) → ai_quota_guard        │
└────────────────────────────┬─────────────────────────────────┘
                             │
                             ▼
┌──────────────────────────────────────────────────────────────┐
│  API Layer (core_router.py / api.py)                         │
│  ❌ EMPTY — 0 endpoints                                      │
└────────────────────────────┬─────────────────────────────────┘
                             │
                             ▼
┌──────────────────────────────────────────────────────────────┐
│  Service Layer (services.py)                                  │
│  ❌ EMPTY — 0 business logic                                  │
└────────────────────────────┬─────────────────────────────────┘
                             │
                             ▼
┌──────────────────────────────────────────────────────────────┐
│  Repository Layer (repositories.py — 2,815 lines)            │
│  ✅ 10 classes, 70+ methods                                   │
│  SchoolRepo │ ProfileRepo │ RoleRepo │ AdminAccessRepo       │
│  ModuleRepo │ FeatureFlagRepo │ AIQuotaRepo                  │
│  ServiceAPIKeyRepo │ AuditRepo │ SettingsRepo                │
└────────────────────────────┬─────────────────────────────────┘
                             │
                             ▼
┌──────────────────────────────────────────────────────────────┐
│  Database (PostgreSQL via Supabase)                           │
│  ✅ 19 tables, 2 partitioned                                  │
│  Encryption: Fernet AES (Razorpay, Aadhaar, API Keys)        │
└──────────────────────────────────────────────────────────────┘
```

### 9.2 Critical Risks

#### RISK 1: No Service Layer (Severity: 🔴 CRITICAL)
- **Impact**: No business logic enforcement, no encryption wiring, no audit automation, no cache invalidation
- **Blast Radius**: Every feature in the module is data-layer only — no safe entry point for other modules
- **Mitigation**: Build service layer immediately — this blocks all API development

#### RISK 2: No API Endpoints (Severity: 🔴 CRITICAL)
- **Impact**: The core module is functionally inaccessible to frontend clients
- **Blast Radius**: Other modules (academic, finance, etc.) cannot interact with core entities via HTTP
- **Mitigation**: Build API layer after service layer

#### RISK 3: Zero Test Coverage (Severity: 🔴 CRITICAL)
- **Impact**: Any changes to the 2,815-line repository layer are unverified. Regression risk is extreme
- **Blast Radius**: All consumers of core module
- **Mitigation**: Prioritize repository tests → service tests → integration tests

#### RISK 4: Mixed Concerns in SchoolRepository (Severity: 🟡 MEDIUM)
- **Description**: `SchoolRepository` manages both `School` and `AcademicYear` entities
- **Impact**: Violates single-responsibility, makes testing harder, unclear ownership
- **Mitigation**: Extract `AcademicYearRepository` as a separate class

#### RISK 5: N+1 in bulk_upsert_settings (Severity: 🟡 MEDIUM)
- **Description**: `bulk_upsert_settings` loops calling `upsert_setting()` per key — N separate DB round-trips
- **Impact**: Slow for large config sets, unnecessary DB load
- **Mitigation**: Replace with single `INSERT ... ON CONFLICT ... DO UPDATE` batch

#### RISK 6: module_guard.py Uses Raw SQL (Severity: 🟡 MEDIUM)
- **Description**: `require_module` dependency uses `text(...)` raw SQL to query school config instead of going through the repository layer
- **Impact**: Bypasses ORM, breaks abstraction, harder to test, not type-safe
- **Mitigation**: Inject `SettingsRepository` or `ModuleRepository` into the dependency

#### RISK 7: set_active_academic_year Not Explicitly Atomic (Severity: 🟡 MEDIUM)
- **Description**: Two separate UPDATE statements (deactivate all → activate one) without explicit `BEGIN/COMMIT`
- **Impact**: If the process crashes between the two UPDATEs, all years could be deactivated with none active
- **Mitigation**: Wrap in explicit transaction block or use a single UPDATE with CASE expression

#### RISK 8: No SoftDeleteMixin Usage (Severity: 🟢 LOW)
- **Description**: `SoftDeleteMixin` exists in `app/core/mixins.py` but no core model uses it. Profile uses manual `is_active` flag
- **Impact**: Inconsistency with other modules that might use the mixin
- **Mitigation**: Evaluate adopting SoftDeleteMixin for Profile, SchoolModule, SchoolFeatureFlag

#### RISK 9: SchoolIsolatedMixin Not Used (Severity: 🟢 LOW)
- **Description**: `SchoolIsolatedMixin` exists but models define `school_id` manually
- **Impact**: Inconsistency, potential for missing index or constraint on school_id
- **Mitigation**: Evaluate adopting the mixin for all school-scoped models

---

## 10. Security & Multi-Tenant Audit

### 10.1 Multi-Tenant Isolation

| Model               | Isolation Method          | school_id FK | Indexed | Notes                                    |
| -------------------- | ------------------------ | ------------ | ------- | ---------------------------------------- |
| `School`             | IS the tenant            | N/A          | N/A     | Root entity                              |
| `AcademicYear`       | FK → schools             | ✅            | ✅       | UniqueConstraint(school_id, name)        |
| `Profile`            | FK → schools             | ✅            | ✅       | —                                        |
| `Role`               | **NONE (global)**        | N/A          | N/A     | Platform-wide, acceptable                |
| `UserRole`           | **NONE (global)**        | N/A          | N/A     | Linked via user_id → Profile.school_id   |
| `Module`             | **NONE (global)**        | N/A          | N/A     | Global catalogue                         |
| `SchoolModule`       | FK → schools             | ✅            | ✅       | —                                        |
| `FeatureFlag`        | **NONE (global)**        | N/A          | N/A     | Global catalogue                         |
| `SchoolFeatureFlag`  | FK → schools             | ✅            | ✅       | —                                        |
| `AdminSchoolAccess`  | FK → schools             | ✅            | ✅       | Cross-school by design                   |
| `SchoolAIQuota`      | FK → schools (UNIQUE)    | ✅            | ✅       | —                                        |
| `AIUsageRecord`      | FK → schools             | ✅            | ✅       | Partition-pruned                         |
| `AuditLog`           | FK → schools             | ✅            | ✅       | Partition-pruned                         |
| `LoginAttempt`       | **NONE (pre-auth)**      | N/A          | N/A     | No school context before login           |
| `ServiceAPIKey`      | FK → schools (NULLABLE)  | ✅            | ✅       | NULL = platform-wide key                 |
| `SchoolSetting`      | FK → schools             | ✅            | ✅       | UniqueConstraint(school_id, setting_key) |
| `UserPreference`     | **Via user_id**          | N/A          | N/A     | Linked through profile                   |
| `SchoolConfigCache`  | school_id IS PK          | ✅            | ✅       | —                                        |

### 10.2 Encryption at Rest

| Field                          | Model           | Algorithm    | Managed By                    |
| ------------------------------ | --------------- | ------------ | ----------------------------- |
| `razorpay_key_id`              | `School`        | Fernet (AES) | `EncryptionService`           |
| `razorpay_key_secret`          | `School`        | Fernet (AES) | `EncryptionService`           |
| `aadhaar_encrypted`            | `Profile`       | Fernet (AES) | `EncryptionService`           |
| `api_key_encrypted`            | `ServiceAPIKey` | Fernet (AES) | `EncryptionService`           |
| `api_secret_encrypted`         | `ServiceAPIKey` | Fernet (AES) | `EncryptionService`           |
| `webhook_secret_encrypted`     | `ServiceAPIKey` | Fernet (AES) | `EncryptionService`           |
| `active_key`                   | `ServiceAPIKey` | Fernet (AES) | `EncryptionService`           |
| `previous_key`                 | `ServiceAPIKey` | Fernet (AES) | `EncryptionService`           |

**⚠️ Gap**: The encryption is NOT wired anywhere currently — no service layer exists to call `EncryptionService.encrypt()` before persistence or `decrypt()` on retrieval. This must be implemented in the service layer.

### 10.3 Authentication & Authorization Infrastructure

| Layer               | Component                   | Location                      | Status     |
| ------------------- | --------------------------- | ----------------------------- | ---------- |
| JWT Verification    | `verify_supabase_jwt()`     | `app/core/security.py`        | ✅ Built    |
| User Extraction     | `get_current_user`          | `app/dependencies/auth.py`    | ✅ Built    |
| Role Guard          | `require_role(role_name)`   | `app/dependencies/auth.py`    | ✅ Built    |
| Module Guard        | `require_module(slug)`      | `app/dependencies/module_guard.py` | ✅ Built |
| AI Quota Guard      | `ai_quota_guard(feature)`   | `app/dependencies/ai_guard.py`| ✅ Built    |
| Service Layer Auth  | —                           | `services.py`                 | ❌ MISSING  |

#### Auth Flow Detail (from `app/dependencies/auth.py`)
```
Request → Authorization header → Bearer token
  → verify_supabase_jwt(token)  [HS256, Supabase JWT secret]
  → extract_user_claims(payload) → {user_id, school_id, email, roles}
  → school_id from app_metadata (NEVER from request body)
  → require_role checks user.roles list
```

#### Module Guard Flow (from `app/dependencies/module_guard.py`)
```
Request → require_module("ai") dependency
  → Redis GET school:{school_id}:config  [1-hour TTL]
  → Cache miss? → raw SQL: SELECT * FROM schools WHERE school_id = X
  → Redis SET school:{school_id}:config (JSON blob)
  → Check module enabled in config JSON
  → Check module not expired
  → 403 ModuleNotEnabled if check fails
```

#### AI Guard Flow (from `app/dependencies/ai_guard.py`)
```
Request → ai_quota_guard("feature_name") dependency
  Layer 1: require_module("ai") → module enabled?
  Layer 2: is_feature_enabled(school_id, flag) → feature on?
  Layer 3: JWT → get_current_user → valid token?
  Layer 4: school.is_active AND NOT school.is_suspended?
  Layer 5: Rate limiting — token bucket (ai_requests_per_minute)
  Layer 6: [gap — no service layer to check credits]
  Layer 7: [gap — no service layer to check USD cap]
  Layer 8: Circuit breaker — $50 spend in 5 minutes triggers break
           → 10-min recovery, 5 failures to open, 3 successes to close
```

### 10.4 HMAC Signatures (from `app/core/security.py`)

- **`generate_hmac_signature(payload, secret)`** — HMAC-SHA256 for webhook verification
- **Max age**: `HMAC_SIGNATURE_MAX_AGE_SECONDS = 60` — reject signatures older than 60 seconds
- **Usage**: Used by `ServiceAPIKey` model for webhook_secret_encrypted keys

### 10.5 Key Rotation (from `workers/key_rotation.py`)

- **Schedule**: Quarterly — `CRON_ROTATE_KEYS = "0 4 1 */3 *"` (1st of Jan/Apr/Jul/Oct at 04:00)
- **Default rotation interval**: `rotation_schedule_days = 90`
- **Warning threshold**: `KEY_EXPIRY_WARNING_DAYS = 7` — warn 7 days before rotation
- **Rotation process**: `active_key → previous_key` (grace period), new key generated

---

## 11. Scores, Gaps & Recommendations

### 11.1 Module Maturity Scores

| Dimension             | Score | Max | Pct  | Grade |
| --------------------- | ----- | --- | ---- | ----- |
| Data Modeling         | 9     | 10  | 90%  | A     |
| Repository Layer      | 8     | 10  | 80%  | B+    |
| Schema Layer          | 9     | 10  | 90%  | A     |
| Service Layer         | 0     | 10  | 0%   | F     |
| API Layer             | 0     | 10  | 0%   | F     |
| Test Coverage         | 0     | 10  | 0%   | F     |
| Security Design       | 8     | 10  | 80%  | B+    |
| Multi-Tenant Design   | 9     | 10  | 90%  | A     |
| Documentation         | 7     | 10  | 70%  | B-    |
| **OVERALL**           | **50**| **90** | **56%** | **D+** |

### 11.2 Critical Gaps (Must Fix Before Production)

| #  | Gap                                | Severity    | Effort  | Impact                                  |
| -- | ---------------------------------- | ----------- | ------- | --------------------------------------- |
| 1  | **Empty service layer**            | 🔴 Critical  | ~3 days | Blocks all API development              |
| 2  | **Empty API layer**                | 🔴 Critical  | ~2 days | Module is inaccessible to clients       |
| 3  | **Zero test coverage**             | 🔴 Critical  | ~4 days | No regression protection                |
| 4  | **Encryption not wired**           | 🔴 Critical  | ~1 day  | PII stored unencrypted if API used      |
| 5  | **Audit logging not automated**    | 🟠 High     | ~1 day  | Mutations not tracked                   |
| 6  | **Cache invalidation not wired**   | 🟠 High     | ~0.5 day| Stale Redis config after changes        |
| 7  | **N+1 in bulk_upsert_settings**    | 🟡 Medium   | ~0.5 day| Performance under bulk updates          |
| 8  | **AcademicYear mixed into SchoolRepo** | 🟡 Medium | ~0.5 day| Separation of concerns               |
| 9  | **Raw SQL in module_guard.py**     | 🟡 Medium   | ~0.5 day| Abstraction leak                        |
| 10 | **set_active_academic_year not atomic** | 🟡 Medium | ~0.5 day| Data integrity risk                 |

### 11.3 Recommendations for Backend Engineers

#### Immediate Priority (Week 1)

1. **Build the Service Layer** (`services.py`)
   - Create 10-11 service classes (see Section 4.3)
   - Each service should:
     - Accept repository as constructor dependency (dependency injection)
     - Handle encryption/decryption via `EncryptionService`
     - Emit audit logs via `AuditRepository` on every mutation
     - Invalidate Redis cache via `redis_client` when config changes
     - Enforce business rules (e.g., only one active academic year)
     - Inject `school_id` and `user_id` from JWT — never trust request body

2. **Build the API Layer** (`api.py` or `core_router.py`)
   - Create FastAPI router with ~55 endpoints (see Section 5.3)
   - Wire dependencies: `get_current_user`, `require_role`, `get_db`
   - Follow existing patterns from `app/api/v1/academic.py` (if available)

3. **Wire Encryption**
   - In `SchoolService`: encrypt Razorpay keys before `SchoolRepository.create()`
   - In `ProfileService`: encrypt Aadhaar before `ProfileRepository.create()`
   - In `ServiceAPIKeyService`: encrypt all key fields before persistence, decrypt on retrieval

#### Short-Term Priority (Week 2-3)

4. **Write Tests**
   - Start with repository tests (highest value — most complex logic)
   - Then service tests (business logic validation)
   - Finally integration tests (API endpoint tests)
   - Use fixtures from `tests/fixtures/` and conftest from `tests/conftest.py`

5. **Fix Performance Issues**
   - Replace N+1 in `bulk_upsert_settings` with batch INSERT ON CONFLICT
   - Extract `AcademicYearRepository` from `SchoolRepository`
   - Wrap `set_active_academic_year` in explicit transaction

6. **Automate Audit Logging**
   - Every CREATE/UPDATE/DELETE through the service layer should auto-log to `AuditLog`
   - Consider a decorator or mixin pattern: `@audit_logged`
   - Include `old_data`, `new_data`, and computed `changes` diff

#### Medium-Term Priority (Week 3-4)

7. **Redis Cache Integration**
   - Invalidate `school:{id}:config` on SchoolSetting/SchoolModule/SchoolFeatureFlag changes
   - Implement cache-aside pattern in service layer
   - Use `SchoolConfigCache` as fallback when Redis is unavailable

8. **Event System**
   - Emit domain events on key mutations:
     - `school.suspended`, `school.activated`
     - `module.enabled`, `module.disabled`
     - `role.assigned`, `role.revoked`
     - `quota.exceeded`, `quota.reset`
   - Other modules can subscribe to these events

9. **Replace Raw SQL in module_guard.py**
   - Inject `SettingsRepository.get_config_cache()` instead of `text(SELECT ...)`
   - Keeps the repository abstraction clean

### 11.4 Constants Reference (from `app/core/constants.py`)

Engineers building on top of this module should reference these constants:

| Constant                            | Value        | Usage                                   |
| ----------------------------------- | ------------ | --------------------------------------- |
| `CACHE_TTL_SCHOOL_CONFIG`           | `3600` (1hr) | Redis TTL for school config cache       |
| `CACHE_TTL_USER_PROFILE`            | `1800` (30m) | Redis TTL for user profile cache        |
| `CACHE_TTL_RATE_LIMIT`              | `60` (1min)  | Redis TTL for rate limit counters       |
| `CACHE_TTL_AI_QUOTA`                | `300` (5min) | Redis TTL for AI quota cache            |
| `CACHE_TTL_FEATURE_FLAGS`           | `1800` (30m) | Redis TTL for feature flags cache       |
| `AI_CREDITS_MONTHLY_DEFAULT`        | `1000`       | Default monthly AI credits per school   |
| `AI_REQUESTS_PER_MINUTE_DEFAULT`    | `5`          | Default AI RPM limit                    |
| `AI_MONTHLY_USD_CAP_DEFAULT`        | `100.00`     | Default monthly USD spend cap           |
| `RATE_LIMIT_GENERAL`                | `100/min`    | General API rate limit                  |
| `RATE_LIMIT_AI`                     | `10/min`     | AI-specific rate limit                  |
| `RATE_LIMIT_AUTH`                   | `5/min`      | Authentication rate limit               |
| `CIRCUIT_BREAKER_USD_THRESHOLD`     | `$50/5min`   | Emergency circuit breaker               |
| `CIRCUIT_BREAKER_RECOVERY_SECONDS`  | `600` (10min)| Recovery time after circuit break       |
| `PARTITION_RETENTION_MONTHS`        | `12`         | Keep partitions for 12 months           |
| `PARTITION_PRE_CREATE_MONTHS`       | `3`          | Pre-create partitions 3 months ahead    |
| `KEY_ROTATION_INTERVAL_DAYS`        | `30`         | Auto-rotate encryption keys every 30 days |
| `AUDIT_LOG_RETENTION_DAYS`          | `365`        | Keep audit logs for 1 year              |
| `SESSION_TIMEOUT_MINUTES`           | `60`         | Inactive session expiry                 |
| `DEFAULT_PAGE_SIZE`                 | `20`         | Default pagination size                 |
| `MAX_PAGE_SIZE`                     | `100`        | Maximum pagination size                 |
| `GEMINI_FLASH_INPUT_COST_PER_1K`    | `0.000075`   | Gemini 2.0 Flash input cost/1K tokens   |
| `GEMINI_FLASH_OUTPUT_COST_PER_1K`   | `0.00030`    | Gemini 2.0 Flash output cost/1K tokens  |
| `GEMINI_PRO_INPUT_COST_PER_1K`      | `0.00125`    | Gemini 1.5 Pro input cost/1K tokens     |
| `GEMINI_PRO_OUTPUT_COST_PER_1K`     | `0.00500`    | Gemini 1.5 Pro output cost/1K tokens    |

### 11.5 Worker Jobs Reference

| Worker File                  | Job Function               | Schedule                     | Purpose                            |
| ---------------------------- | -------------------------- | ---------------------------- | ---------------------------------- |
| `key_rotation.py`            | `rotate_expired_keys`      | `0 4 1 */3 *` (quarterly)   | Rotate API keys past schedule      |
| `key_rotation.py`            | `check_rotation_warnings`  | Daily                        | Warn about upcoming rotations      |
| `usage_sync.py`              | `sync_usage_to_database`   | `0 * * * *` (hourly)        | Flush Redis usage counters to DB   |
| `partition_maintenance.py`   | `verify_partitions`        | `0 2 25 * *` (25th monthly) | Pre-create partitions              |
| `partition_maintenance.py`   | `detach_old_partitions`    | Monthly                      | Remove partitions > 12 months old  |
| `quota_reset.py`             | `reset_monthly_quotas`     | `0 0 1 * *` (1st monthly)   | Zero out monthly AI counters       |
| `scheduler.py`               | `create_scheduler`         | On startup                   | Initializes APScheduler            |

### 11.6 Cross-Module Dependency Map

Other modules depend on core module entities:

```
core.School          ← Every other module (via school_id FK)
core.Profile         ← Every module that references users
core.AcademicYear    ← academic, timetable, lms
core.Module          ← module_guard.py dependency
core.FeatureFlag     ← ai_guard.py dependency
core.SchoolAIQuota   ← ai module, ai_guard dependency
core.AuditLog        ← Every module (via audit logging)
core.ServiceAPIKey   ← ai module (API keys), finance (Razorpay)
core.SchoolSetting   ← module_guard (Redis config cache)
core.Role/UserRole   ← auth dependency (require_role)
```

**The core module is the most critical module in the platform. Every other module depends on it. Building the service and API layers is the highest-priority task.**

---

## End of Audit Report

**Next Steps for the Engineering Team:**
1. Build `services.py` with 10-11 service classes
2. Build `api.py` with ~55 endpoints
3. Wire encryption for all PII fields
4. Write ~430 test cases across 4 test files
5. Fix the 6 medium-priority issues identified in Section 9.2

---

*This audit report was generated by analyzing every file in the core module (19 models, 2,815 lines of repository code, 1,700 lines of schemas, and all supporting infrastructure). All findings are based on the actual codebase as of the audit date.*
