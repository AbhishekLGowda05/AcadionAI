# Core Module Models — Complete Technical Reference

**Last Updated:** 9 February 2026  
**Version:** 1.0  
**SQLAlchemy Version:** 2.0+  
**Database:** PostgreSQL 15+ (Supabase)

---

## Table of Contents

1. [Overview](#overview)
2. [Architecture Principles](#architecture-principles)
3. [Model Inventory](#model-inventory)
4. [Detailed Model Documentation](#detailed-model-documentation)
   - [School & Academic Year](#1-school--academic-year)
   - [Identity & Access Control](#2-identity--access-control)
   - [Module & Feature Management](#3-module--feature-management)
   - [AI Quota & Usage](#4-ai-quota--usage)
   - [API Key Vault](#5-api-key-vault)
   - [Audit & Security](#6-audit--security)
   - [Settings & Cache](#7-settings--cache)
5. [Relationship Patterns](#relationship-patterns)
6. [Technical Implementation Details](#technical-implementation-details)
7. [Dependencies & Imports](#dependencies--imports)
8. [Usage Examples](#usage-examples)

---

## Overview

The **core module** contains 19 SQLAlchemy ORM models representing the foundational platform-level entities required before any domain-specific functionality (academics, finance, library, etc.) can operate.

### What Belongs in Core?

| ✅ **INCLUDED** | ❌ **EXCLUDED** |
|----------------|-----------------|
| School identity & configuration | Students |
| User profiles & authentication | Teachers |
| Role-based access control (RBAC) | Classes & subjects |
| Platform modules & subscriptions | Exams & marks |
| Feature flags & toggles | Fee structures |
| AI quota & usage tracking | Timetables |
| Encrypted API key storage | Transport routes |
| Audit logging | Library books |
| System settings & cache | Inventory items |

**Rule of thumb:** If a table is needed for platform operation *before* any school-specific academic/operational work begins, it belongs in core.

---

## Architecture Principles

### 1. Multi-Tenancy Enforcement

Every school-specific model includes a `school_id` foreign key to `schools.school_id`:

```python
school_id: Mapped[int] = mapped_column(
    Integer,
    ForeignKey("schools.school_id"),
    nullable=False,
    index=True,
    comment="Tenant isolation key — always sourced from JWT",
)
```

**Defense-in-depth:**
- Application layer: All queries filter by `school_id`
- ORM layer: Foreign key constraints enforce referential integrity
- Database layer: Supabase Row-Level Security (RLS) policies block cross-school reads/writes

### 2. SQLAlchemy 2.0 Typed ORM

All models use the modern `Mapped[T]` annotation style:

```python
# ✅ Correct — SQLAlchemy 2.0
name: Mapped[str] = mapped_column(String, nullable=False)

# ❌ Old style — avoid
name = Column(String, nullable=False)  # type: str
```

**Benefits:**
- Full type-checker support (mypy, Pyright)
- Clearer intent (nullable vs. required)
- Better IDE autocomplete

### 3. Relationship Lazy Loading Strategy

| Strategy | When Used | Reason |
|----------|-----------|--------|
| `lazy="noload"` | Most relationships | Avoid N+1 queries — force explicit loading |
| `lazy="selectin"` | Frequently accessed small collections | Pre-load in a single query (e.g., `Profile.user_roles`) |
| `lazy="dynamic"` | Never used | Core models have finite relationships |

### 4. Partitioned Tables

Two models represent **partitioned tables** (monthly partitions):

- `AuditLog` → `audit_logs` (parent table)
- `AIUsageRecord` → `ai_usage_records` (parent table)

**Key insight:** We model *only* the parent table. PostgreSQL routes INSERTs/SELECTs to the correct partition automatically. Do **not** create separate models for `audit_logs_2026_01`, `audit_logs_2026_02`, etc.

**Composite primary key enables partition pruning:**
```python
id: Mapped[int] = mapped_column(Integer, primary_key=True)
created_at: Mapped[dt.datetime] = mapped_column(
    DateTime(timezone=True),
    primary_key=True,  # ← Part of composite PK
)
```

PostgreSQL uses `created_at` to route queries to the correct partition.

---

## Model Inventory

| Model | Table | PK | School-Scoped? | Partitioned? |
|-------|-------|----|--------------:|:------------:|
| `School` | `schools` | `school_id` (int) | N/A (root) | ❌ |
| `AcademicYear` | `academic_years` | `id` (int) | ✅ | ❌ |
| `Profile` | `profiles` | `user_id` (UUID) | ✅ | ❌ |
| `Role` | `roles_definition` | `role_id` (int) | ❌ (global) | ❌ |
| `UserRole` | `user_roles` | `(user_id, role_id)` | ❌ | ❌ |
| `AdminSchoolAccess` | `admin_school_access` | `access_id` (int) | ✅ | ❌ |
| `Module` | `modules` | `id` (int) | ❌ (global) | ❌ |
| `SchoolModule` | `school_modules` | `id` (int) | ✅ | ❌ |
| `FeatureFlag` | `feature_flags` | `id` (int) | ❌ (global) | ❌ |
| `SchoolFeatureFlag` | `school_feature_flags` | `id` (int) | ✅ | ❌ |
| `SchoolAIQuota` | `school_ai_quotas` | `id` (int) | ✅ (UNIQUE `school_id`) | ❌ |
| `AIUsageRecord` | `ai_usage_records` | `(id, created_at)` | ✅ | ✅ |
| `ServiceAPIKey` | `service_api_keys` | `id` (int) | ✅ (nullable) | ❌ |
| `AuditLog` | `audit_logs` | `(id, created_at)` | ✅ | ✅ |
| `LoginAttempt` | `login_attempts` | `id` (int) | ❌ (pre-auth) | ❌ |
| `SchoolSetting` | `school_settings` | `id` (int) | ✅ | ❌ |
| `UserPreference` | `user_preferences` | `user_id` (UUID) | ❌ | ❌ |
| `SchoolConfigCache` | `school_config_cache` | `school_id` (int) | ✅ | ❌ |

---

## Detailed Model Documentation

---

## 1. School & Academic Year

### 1.1 `School` Model

**File:** `school.py`  
**Table:** `schools`  
**Primary Key:** `school_id` (integer, auto-increment)

#### Purpose
The **root entity** of the entire multi-tenant system. Every piece of data in the ERP ultimately references a school. This is the `1` in the `1:N` relationship for all school-specific tables.

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `school_id` | `school_id` | `INTEGER` | ❌ | PK, auto-increment |
| `name` | `name` | `VARCHAR` | ❌ | — |
| `logo_url` | `logo_url` | `VARCHAR` | ✅ | URL to object storage |
| `address` | `address` | `TEXT` | ✅ | — |
| `city` | `city` | `VARCHAR` | ✅ | — |
| `state` | `state` | `VARCHAR` | ✅ | — |
| `postal_code` | `postal_code` | `VARCHAR` | ✅ | — |
| `country` | `country` | `VARCHAR` | ✅ | Default: `'India'` |
| `phone_number` | `phone_number` | `VARCHAR` | ✅ | CHECK: `is_valid_phone()` |
| `email` | `email` | `VARCHAR` | ✅ | CHECK: `is_valid_email()` |
| `website` | `website` | `VARCHAR` | ✅ | — |
| `configuration` | `configuration` | `JSONB` | ❌ | Default: `{}` |
| `razorpay_key_id_encrypted` | `razorpay_key_id_encrypted` | `BYTEA` | ✅ | AES-encrypted |
| `razorpay_key_secret_encrypted` | `razorpay_key_secret_encrypted` | `BYTEA` | ✅ | AES-encrypted |
| `razorpay_webhook_secret_encrypted` | `razorpay_webhook_secret_encrypted` | `BYTEA` | ✅ | AES-encrypted |
| `is_active` | `is_active` | `BOOLEAN` | ❌ | Default: `true` |
| `is_suspended` | `is_suspended` | `BOOLEAN` | ❌ | Default: `false` |
| `suspension_reason` | `suspension_reason` | `TEXT` | ✅ | — |
| `data_retention_policy` | `data_retention_policy` | `JSONB` | ❌ | Default: retention rules |
| `created_at` | `created_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()` |
| `updated_at` | `updated_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()`, onupdate |

#### Relationships

```python
academic_years: Mapped[list[AcademicYear]]        # lazy="selectin"
profiles: Mapped[list[Profile]]                   # lazy="noload"
admin_accesses: Mapped[list[AdminSchoolAccess]]   # lazy="noload"
school_modules: Mapped[list[SchoolModule]]        # lazy="noload"
school_feature_flags: Mapped[list[SchoolFeatureFlag]]  # lazy="noload"
ai_quota: Mapped[SchoolAIQuota | None]            # lazy="noload", uselist=False
ai_usage_records: Mapped[list[AIUsageRecord]]     # lazy="noload"
audit_logs: Mapped[list[AuditLog]]                # lazy="noload"
settings: Mapped[list[SchoolSetting]]             # lazy="noload"
config_cache: Mapped[SchoolConfigCache | None]    # lazy="noload", uselist=False
service_api_keys: Mapped[list[ServiceAPIKey]]     # lazy="noload"
```

**Why `academic_years` uses `lazy="selectin"`:**  
The active academic year is frequently accessed (e.g., to scope attendance, exams). Pre-loading it in a single SELECT avoids N+1 queries when listing schools.

**Why payment keys are encrypted:**  
`razorpay_*` fields store AES-256 ciphertext (bytea). The `app.infrastructure.encryption` module encrypts/decrypts using a master key stored in environment variables or AWS Secrets Manager.

#### Design Notes

1. **No `SchoolIsolatedMixin`:** The school table doesn't reference itself.
2. **No `SoftDeleteMixin`:** Schools are never deleted (regulatory/compliance requirement).
3. **Timestamps are inline:** Not using `TimestampMixin` because `schools` doesn't have `is_deleted`/`deleted_at`.

---

### 1.2 `AcademicYear` Model

**File:** `academic_year.py`  
**Table:** `academic_years`  
**Primary Key:** `id` (integer, auto-increment)

#### Purpose
Defines a school's operating year (e.g., "2025–2026"). All academic operations (attendance, exams, grades) are scoped to an academic year.

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `id` | `id` | `INTEGER` | ❌ | PK, auto-increment |
| `school_id` | `school_id` | `INTEGER` | ❌ | FK → `schools.school_id`, indexed |
| `name` | `name` | `VARCHAR` | ❌ | E.g., "2025–2026" |
| `start_date` | `start_date` | `DATE` | ❌ | First day of year |
| `end_date` | `end_date` | `DATE` | ❌ | Last day of year |
| `is_active` | `is_active` | `BOOLEAN` | ❌ | Default: `true` |
| `meta_data` | `meta_data` | `JSONB` | ❌ | Default: `{}` |
| `created_at` | `created_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()` |

#### Relationships

```python
school: Mapped[School]  # back_populates="academic_years", lazy="noload"
```

#### Business Rules (Application Layer)

- **At most one active year per school:** Enforced by service layer, not DB constraint.
- **No overlapping years:** Start/end dates should not overlap (application validation).

---

## 2. Identity & Access Control

### 2.1 `Profile` Model

**File:** `profile.py`  
**Table:** `profiles`  
**Primary Key:** `user_id` (UUID)

#### Purpose
Central identity record for every authenticated user. Links to Supabase `auth.users` via the UUID primary key.

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `user_id` | `user_id` | `UUID` | ❌ | PK, FK → `auth.users(id)` |
| `school_id` | `school_id` | `INTEGER` | ❌ | FK → `schools.school_id`, indexed |
| `first_name` | `first_name` | `VARCHAR` | ✅ | — |
| `last_name` | `last_name` | `VARCHAR` | ✅ | — |
| `phone_number` | `phone_number` | `VARCHAR` | ✅ | CHECK: `is_valid_phone()` |
| `gender` | `gender` | `VARCHAR` | ✅ | CHECK: Male/Female/Other/Prefer not to say |
| `date_of_birth` | `date_of_birth` | `DATE` | ✅ | CHECK: ≤ `CURRENT_DATE` |
| `profile_picture_url` | `profile_picture_url` | `VARCHAR` | ✅ | — |
| `aadhaar_last4` | `aadhaar_last4` | `VARCHAR` | ✅ | Last 4 digits (for display) |
| `aadhaar_encrypted` | `aadhaar_encrypted` | `BYTEA` | ✅ | AES-encrypted full Aadhaar |
| `is_active` | `is_active` | `BOOLEAN` | ❌ | Default: `true` |
| `email_verified_at` | `email_verified_at` | `TIMESTAMPTZ` | ✅ | — |
| `last_login_at` | `last_login_at` | `TIMESTAMPTZ` | ✅ | — |
| `created_at` | `created_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()` |
| `updated_at` | `updated_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()`, onupdate |

#### Relationships

```python
school: Mapped[School]                          # lazy="noload"
user_roles: Mapped[list[UserRole]]              # lazy="selectin", foreign_keys="[UserRole.user_id]"
admin_accesses: Mapped[list[AdminSchoolAccess]] # lazy="noload", foreign_keys="[AdminSchoolAccess.user_id]"
preference: Mapped[UserPreference | None]       # lazy="noload", uselist=False
```

**Foreign key specification on `user_roles`:**  
The `user_roles` table has TWO foreign keys to `profiles`:
- `user_id` (the user who has the role)
- `assigned_by` (the user who assigned the role)

SQLAlchemy cannot infer which FK to use for `Profile.user_roles`, so we explicitly specify:
```python
foreign_keys="[UserRole.user_id]"
```

#### Design Notes

1. **UUID as PK:** The `user_id` is **not** auto-generated by this table — it comes from Supabase `auth.users.id`.
2. **Home school:** Every profile belongs to one "home" school (`school_id`). Admins can access multiple schools via `admin_school_access`.
3. **PII encryption:** `aadhaar_encrypted` stores the full Aadhaar number as AES ciphertext.

---

### 2.2 `Role` Model

**File:** `role.py`  
**Table:** `roles_definition`  
**Primary Key:** `role_id` (integer, auto-increment)

#### Purpose
Defines platform-wide roles (super_admin, admin, teacher, parent, student, etc.). These are **global** — not school-specific.

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `role_id` | `role_id` | `INTEGER` | ❌ | PK, auto-increment |
| `role_name` | `role_name` | `VARCHAR` | ❌ | UNIQUE, CHECK: fixed enum |
| `description` | `description` | `TEXT` | ✅ | — |
| `permissions` | `permissions` | `JSONB` | ❌ | Default: `[]` |
| `is_system_role` | `is_system_role` | `BOOLEAN` | ❌ | Default: `false` |
| `created_at` | `created_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()` |

#### Allowed Role Names (DB CHECK Constraint)

```
super_admin
admin
teacher
parent
student
front_office
accountant
librarian
transport_admin
```

#### Relationships

```python
user_roles: Mapped[list[UserRole]]  # lazy="noload"
```

---

### 2.3 `UserRole` Model

**File:** `role.py`  
**Table:** `user_roles`  
**Primary Key:** `(user_id, role_id)` (composite)

#### Purpose
Many-to-many join table linking users to roles. A user can have multiple roles (e.g., a teacher who is also an admin).

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `user_id` | `user_id` | `UUID` | ❌ | PK (1/2), FK → `profiles.user_id` |
| `role_id` | `role_id` | `INTEGER` | ❌ | PK (2/2), FK → `roles_definition.role_id` |
| `assigned_at` | `assigned_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()` |
| `assigned_by` | `assigned_by` | `UUID` | ✅ | FK → `profiles.user_id` |

#### Relationships

```python
user: Mapped[Profile]  # back_populates="user_roles", foreign_keys=[user_id], lazy="noload"
role: Mapped[Role]     # back_populates="user_roles", lazy="selectin"
```

**Why `role` uses `lazy="selectin"`:**  
When fetching a user's roles, we almost always need the role details (name, permissions). Pre-loading avoids N+1.

---

### 2.4 `AdminSchoolAccess` Model

**File:** `admin_access.py`  
**Table:** `admin_school_access`  
**Primary Key:** `access_id` (integer, auto-increment)

#### Purpose
Grants cross-school access to super-admins or platform administrators. A user's `school_id` in `profiles` is their "home" school, but this table allows them to manage multiple schools.

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `access_id` | `access_id` | `INTEGER` | ❌ | PK, auto-increment |
| `user_id` | `user_id` | `UUID` | ❌ | FK → `profiles.user_id`, indexed |
| `school_id` | `school_id` | `INTEGER` | ❌ | FK → `schools.school_id`, indexed |
| `granted_at` | `granted_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()` |
| `granted_by` | `granted_by` | `UUID` | ✅ | FK → `profiles.user_id` |

#### Relationships

```python
user: Mapped[Profile]   # foreign_keys=[user_id], lazy="noload"
school: Mapped[School]  # lazy="noload"
```

---

## 3. Module & Feature Management

### 3.1 `Module` Model

**File:** `module.py`  
**Table:** `modules`  
**Primary Key:** `id` (integer, auto-increment)

#### Purpose
Platform module catalogue. Each row represents a major system module (academics, finance, lms, transport, library, etc.).

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `id` | `id` | `INTEGER` | ❌ | PK, auto-increment |
| `slug` | `slug` | `VARCHAR` | ❌ | UNIQUE, CHECK: `^[a-z][a-z0-9_]*$` |
| `name` | `name` | `VARCHAR` | ❌ | Human-readable name |
| `description` | `description` | `TEXT` | ✅ | — |
| `category` | `category` | `VARCHAR` | ✅ | Grouping (optional) |
| `base_cost_monthly` | `base_cost_monthly` | `NUMERIC` | ❌ | Default: `0.00` |
| `is_ai_powered` | `is_ai_powered` | `BOOLEAN` | ❌ | Default: `false` |
| `default_enabled` | `default_enabled` | `BOOLEAN` | ❌ | Default: `false` |
| `created_at` | `created_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()` |

#### Relationships

```python
feature_flags: Mapped[list[FeatureFlag]]     # lazy="noload"
school_modules: Mapped[list[SchoolModule]]   # lazy="noload"
```

#### Example Slugs

```
academics
finance
library
transport
lms
inventory
communication
hr
timetable
```

---

### 3.2 `SchoolModule` Model

**File:** `module.py`  
**Table:** `school_modules`  
**Primary Key:** `id` (integer, auto-increment)

#### Purpose
Records which modules each school has enabled, on what subscription tier, and when it expires.

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `id` | `id` | `INTEGER` | ❌ | PK, auto-increment |
| `school_id` | `school_id` | `INTEGER` | ❌ | FK → `schools.school_id`, indexed |
| `module_id` | `module_id` | `INTEGER` | ❌ | FK → `modules.id`, indexed |
| `enabled` | `enabled` | `BOOLEAN` | ❌ | Default: `false` |
| `plan` | `plan` | `VARCHAR` | ✅ | CHECK: basic/pro/enterprise/trial/custom |
| `settings` | `settings` | `JSONB` | ❌ | Default: `{}` |
| `enabled_at` | `enabled_at` | `TIMESTAMPTZ` | ✅ | — |
| `expires_at` | `expires_at` | `TIMESTAMPTZ` | ✅ | — |
| `auto_renew` | `auto_renew` | `BOOLEAN` | ❌ | Default: `true` |
| `enabled_by` | `enabled_by` | `UUID` | ✅ | FK → `profiles.user_id` |
| `created_at` | `created_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()` |
| `updated_at` | `updated_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()`, onupdate |

#### Relationships

```python
school: Mapped[School]  # lazy="noload"
module: Mapped[Module]  # lazy="selectin"
```

**Why `module` uses `lazy="selectin"`:**  
When listing a school's enabled modules, we almost always need the module details (name, slug). Pre-loading saves queries.

---

### 3.3 `FeatureFlag` Model

**File:** `feature_flag.py`  
**Table:** `feature_flags`  
**Primary Key:** `id` (integer, auto-increment)

#### Purpose
Defines individual toggleable features within modules (or cross-module). Examples: `ai_report_card`, `bulk_sms`, `gps_tracking`.

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `id` | `id` | `INTEGER` | ❌ | PK, auto-increment |
| `module_id` | `module_id` | `INTEGER` | ✅ | FK → `modules.id` (nullable for global features) |
| `flag` | `flag` | `VARCHAR` | ❌ | Feature key |
| `description` | `description` | `TEXT` | ✅ | — |
| `default_enabled` | `default_enabled` | `BOOLEAN` | ❌ | Default: `false` |
| `requires_credits` | `requires_credits` | `BOOLEAN` | ❌ | Default: `false` |
| `estimated_cost_per_use` | `estimated_cost_per_use` | `NUMERIC` | ❌ | Default: `0.00` |

#### Relationships

```python
module: Mapped[Module | None]                          # lazy="noload"
school_feature_flags: Mapped[list[SchoolFeatureFlag]]  # lazy="noload"
```

---

### 3.4 `SchoolFeatureFlag` Model

**File:** `feature_flag.py`  
**Table:** `school_feature_flags`  
**Primary Key:** `id` (integer, auto-increment)

#### Purpose
Per-school enablement of feature flags with audit trail (who enabled/disabled it, when, why).

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `id` | `id` | `INTEGER` | ❌ | PK, auto-increment |
| `school_id` | `school_id` | `INTEGER` | ❌ | FK → `schools.school_id`, indexed |
| `feature_flag_id` | `feature_flag_id` | `INTEGER` | ❌ | FK → `feature_flags.id`, indexed |
| `enabled` | `enabled` | `BOOLEAN` | ❌ | Default: `false` |
| `manually_disabled` | `manually_disabled` | `BOOLEAN` | ❌ | Default: `false` |
| `disabled_reason` | `disabled_reason` | `TEXT` | ✅ | — |
| `enabled_by` | `enabled_by` | `UUID` | ✅ | FK → `profiles.user_id` |
| `updated_at` | `updated_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()`, onupdate |

#### Relationships

```python
school: Mapped[School]            # lazy="noload"
feature_flag: Mapped[FeatureFlag] # lazy="selectin"
```

---

## 4. AI Quota & Usage

### 4.1 `SchoolAIQuota` Model

**File:** `ai_usage.py`  
**Table:** `school_ai_quotas`  
**Primary Key:** `id` (integer, auto-increment)

#### Purpose
Stores per-school AI credit limits, spend caps, and current-month usage counters. One row per school (enforced by UNIQUE constraint on `school_id`).

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `id` | `id` | `INTEGER` | ❌ | PK, auto-increment |
| `school_id` | `school_id` | `INTEGER` | ❌ | FK → `schools.school_id`, **UNIQUE** |
| `ai_credits_monthly` | `ai_credits_monthly` | `INTEGER` | ❌ | Default: `0` |
| `ai_requests_per_minute` | `ai_requests_per_minute` | `INTEGER` | ❌ | Default: `5` |
| `concurrent_agent_jobs` | `concurrent_agent_jobs` | `INTEGER` | ❌ | Default: `2` |
| `monthly_limit_usd` | `monthly_limit_usd` | `NUMERIC` | ❌ | Default: `100.00` |
| `usage_alert_threshold_pct` | `usage_alert_threshold_pct` | `INTEGER` | ❌ | Default: `80`, CHECK: 50–100 |
| `credits_used_current_month` | `credits_used_current_month` | `INTEGER` | ❌ | Default: `0` |
| `usd_spent_current_month` | `usd_spent_current_month` | `NUMERIC` | ❌ | Default: `0.00` |
| `last_reset_at` | `last_reset_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()` |
| `reset_day` | `reset_day` | `INTEGER` | ❌ | Default: `1`, CHECK: 1–28 |
| `auto_disable_on_limit` | `auto_disable_on_limit` | `BOOLEAN` | ❌ | Default: `true` |
| `created_at` | `created_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()` |
| `updated_at` | `updated_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()`, onupdate |

#### Relationships

```python
school: Mapped[School]  # back_populates="ai_quota", lazy="noload"
```

#### Reset Mechanism

The `reset_day` field (1–28) specifies the day of the month when `credits_used_current_month` and `usd_spent_current_month` are zeroed by a background worker (`app/workers/quota_reset.py`).

---

### 4.2 `AIUsageRecord` Model

**File:** `ai_usage.py`  
**Table:** `ai_usage_records` (partitioned)  
**Primary Key:** `(id, created_at)` (composite)

#### Purpose
Logs every AI feature invocation with cost, token counts, latency, and status. **Partitioned by month** for performance.

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `id` | `id` | `BIGINT` | ❌ | PK (1/2), auto-increment |
| `created_at` | `created_at` | `TIMESTAMPTZ` | ❌ | PK (2/2), default: `now()` |
| `school_id` | `school_id` | `INTEGER` | ❌ | FK → `schools.school_id`, indexed |
| `user_id` | `user_id` | `UUID` | ✅ | FK → `profiles.user_id` |
| `feature` | `feature` | `VARCHAR` | ❌ | E.g., "ai_report_card" |
| `feature_flag_id` | `feature_flag_id` | `INTEGER` | ✅ | FK → `feature_flags.id` |
| `credits_used` | `credits_used` | `INTEGER` | ❌ | Default: `0` |
| `estimated_cost_usd` | `estimated_cost_usd` | `NUMERIC` | ❌ | Default: `0.00` |
| `actual_cost_usd` | `actual_cost_usd` | `NUMERIC` | ✅ | — |
| `provider` | `provider` | `VARCHAR` | ✅ | E.g., "openrouter" |
| `model` | `model` | `VARCHAR` | ✅ | E.g., "gpt-4o" |
| `prompt_tokens` | `prompt_tokens` | `INTEGER` | ✅ | — |
| `completion_tokens` | `completion_tokens` | `INTEGER` | ✅ | — |
| `total_tokens` | `total_tokens` | `INTEGER` | ✅ | — |
| `latency_ms` | `latency_ms` | `INTEGER` | ✅ | — |
| `request_id` | `request_id` | `UUID` | ✅ | DB default: `gen_random_uuid()` |
| `ip_address` | `ip_address` | `INET` | ✅ | — |
| `status` | `status` | `VARCHAR` | ❌ | success/error/rate_limited/quota_exceeded |
| `error_message` | `error_message` | `TEXT` | ✅ | — |

#### Relationships

```python
school: Mapped[School]                    # lazy="noload"
user: Mapped[Profile | None]              # lazy="noload"
feature_flag: Mapped[FeatureFlag | None]  # lazy="noload"
```

#### Partitioning Details

**Parent table:** `ai_usage_records`  
**Partitions:** `ai_usage_records_2026_01`, `ai_usage_records_2026_02`, ..., `ai_usage_records_2026_12`

**Partition key:** `created_at` (RANGE partitioning by month)

**How it works:**
1. Application INSERTs into `ai_usage_records` (parent).
2. PostgreSQL routes the row to the correct partition based on `created_at`.
3. SELECTs with a `WHERE created_at BETWEEN ...` clause use **partition pruning** — only scan relevant partitions.

**Why composite PK `(id, created_at)`?**  
The partition key must be part of the PK. This enables partition pruning on queries filtering by date range.

---

## 5. API Key Vault

### 5.1 `ServiceAPIKey` Model

**File:** `service_api_key.py`  
**Table:** `service_api_keys`  
**Primary Key:** `id` (integer, auto-increment)

#### Purpose
Encrypted storage for third-party API keys (OpenRouter, Razorpay, SMS gateways, etc.). Supports key rotation.

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `id` | `id` | `INTEGER` | ❌ | PK, auto-increment |
| `school_id` | `school_id` | `INTEGER` | ✅ | FK → `schools.school_id` (nullable for platform keys) |
| `key_name` | `key_name` | `VARCHAR` | ❌ | Human-readable label |
| `key_type` | `key_type` | `VARCHAR` | ❌ | CHECK: fixed enum |
| `api_key_encrypted` | `api_key_encrypted` | `BYTEA` | ❌ | AES-encrypted |
| `api_secret_encrypted` | `api_secret_encrypted` | `BYTEA` | ✅ | AES-encrypted |
| `webhook_secret_encrypted` | `webhook_secret_encrypted` | `BYTEA` | ✅ | AES-encrypted |
| `active_key` | `active_key` | `BYTEA` | ❌ | Current encryption envelope |
| `previous_key` | `previous_key` | `BYTEA` | ✅ | Previous envelope (for rotation) |
| `is_active` | `is_active` | `BOOLEAN` | ❌ | Default: `true` |
| `last_rotated_at` | `last_rotated_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()` |
| `rotation_schedule_days` | `rotation_schedule_days` | `INTEGER` | ❌ | Default: `90` |
| `created_at` | `created_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()` |
| `updated_at` | `updated_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()`, onupdate |
| `created_by` | `created_by` | `UUID` | ✅ | FK → `profiles.user_id` |

#### Allowed Key Types (DB CHECK Constraint)

```
openrouter
openai
anthropic
razorpay
sms_gateway
whatsapp
internal_agent
hmac_signing
```

#### Relationships

```python
school: Mapped[School | None]  # lazy="noload"
```

#### Encryption Details

- **Encryption algorithm:** AES-256-GCM
- **Key derivation:** PBKDF2 with salt
- **Master key storage:** Environment variable `ENCRYPTION_MASTER_KEY` or AWS Secrets Manager

**Rotation process:**
1. New master key is generated.
2. `active_key` becomes `previous_key`.
3. All secrets are re-encrypted with the new key and stored in `api_key_encrypted`.
4. `last_rotated_at` is updated.

A background worker (`app/workers/key_rotation.py`) runs every 90 days (configurable via `rotation_schedule_days`).

---

## 6. Audit & Security

### 6.1 `AuditLog` Model

**File:** `audit_log.py`  
**Table:** `audit_logs` (partitioned)  
**Primary Key:** `(id, created_at)` (composite)

#### Purpose
System-wide audit trail. Logs every significant change (INSERT, UPDATE, DELETE) for compliance and forensics.

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `id` | `id` | `BIGINT` | ❌ | PK (1/2), auto-increment |
| `created_at` | `created_at` | `TIMESTAMPTZ` | ❌ | PK (2/2), default: `now()` |
| `school_id` | `school_id` | `INTEGER` | ❌ | FK → `schools.school_id`, indexed |
| `user_id` | `user_id` | `UUID` | ✅ | FK → `profiles.user_id` (NULL for system) |
| `action` | `action` | `VARCHAR` | ❌ | CREATE/UPDATE/DELETE/LOGIN/etc. |
| `table_name` | `table_name` | `VARCHAR` | ❌ | Affected table |
| `record_id` | `record_id` | `VARCHAR` | ✅ | PK of affected record (string for UUIDs) |
| `old_data` | `old_data` | `JSONB` | ✅ | Previous state (UPDATE/DELETE) |
| `new_data` | `new_data` | `JSONB` | ✅ | New state (CREATE/UPDATE) |
| `changes` | `changes` | `JSONB` | ✅ | Diff of changed fields |
| `ip_address` | `ip_address` | `INET` | ✅ | — |
| `user_agent` | `user_agent` | `TEXT` | ✅ | — |
| `request_id` | `request_id` | `UUID` | ✅ | Request correlation ID |

#### Relationships

```python
school: Mapped[School]  # lazy="noload"
```

#### Partitioning Details

Same as `AIUsageRecord` — monthly partitions, partition pruning on `created_at`.

---

### 6.2 `LoginAttempt` Model

**File:** `audit_log.py`  
**Table:** `login_attempts`  
**Primary Key:** `id` (integer, auto-increment)

#### Purpose
Logs all authentication attempts (successful and failed) for security monitoring and brute-force detection.

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `id` | `id` | `BIGINT` | ❌ | PK, auto-increment |
| `email` | `email` | `VARCHAR` | ❌ | Indexed |
| `ip_address` | `ip_address` | `INET` | ❌ | Indexed |
| `attempt_time` | `attempt_time` | `TIMESTAMPTZ` | ❌ | Default: `now()` |
| `success` | `success` | `BOOLEAN` | ❌ | Default: `false` |
| `user_agent` | `user_agent` | `TEXT` | ✅ | — |

#### Design Notes

**NOT school-scoped:** Login attempts happen *before* school context is established (user hasn't authenticated yet). No `school_id` column.

---

## 7. Settings & Cache

### 7.1 `SchoolSetting` Model

**File:** `settings.py`  
**Table:** `school_settings`  
**Primary Key:** `id` (integer, auto-increment)

#### Purpose
Per-school key-value configuration store. Allows flexible school-specific settings without schema changes.

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `id` | `id` | `INTEGER` | ❌ | PK, auto-increment |
| `school_id` | `school_id` | `INTEGER` | ❌ | FK → `schools.school_id`, indexed |
| `setting_key` | `setting_key` | `VARCHAR` | ❌ | E.g., "sms_provider" |
| `setting_value` | `setting_value` | `JSONB` | ❌ | JSON value |
| `description` | `description` | `TEXT` | ✅ | — |
| `is_encrypted` | `is_encrypted` | `BOOLEAN` | ❌ | Default: `false` |
| `updated_by` | `updated_by` | `UUID` | ✅ | FK → `profiles.user_id` |
| `updated_at` | `updated_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()`, onupdate |

#### Relationships

```python
school: Mapped[School]  # lazy="noload"
```

#### Example Settings

```json
{
  "setting_key": "attendance_grace_period_minutes",
  "setting_value": {"value": 15}
}

{
  "setting_key": "sms_provider",
  "setting_value": {"provider": "twilio", "from_number": "+1234567890"}
}
```

---

### 7.2 `UserPreference` Model

**File:** `settings.py`  
**Table:** `user_preferences`  
**Primary Key:** `user_id` (UUID)

#### Purpose
Per-user preferences (theme, language, timezone, notification settings).

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `user_id` | `user_id` | `UUID` | ❌ | PK, FK → `profiles.user_id` |
| `preferences` | `preferences` | `JSONB` | ❌ | Default: theme/language/etc. |
| `updated_at` | `updated_at` | `TIMESTAMPTZ` | ❌ | DB default: `now()`, onupdate |

#### Relationships

```python
user: Mapped[Profile]  # back_populates="preference", lazy="noload"
```

#### Default Preferences

```json
{
  "theme": "light",
  "language": "en",
  "timezone": "Asia/Kolkata",
  "notifications": {
    "sms": true,
    "push": true,
    "email": true
  }
}
```

---

### 7.3 `SchoolConfigCache` Model

**File:** `settings.py`  
**Table:** `school_config_cache`  
**Primary Key:** `school_id` (integer)

#### Purpose
Pre-computed snapshot of a school's full configuration (enabled modules, AI quotas, billing info) for fast cache reads.

#### Schema Mapping

| Python Attribute | DB Column | Type | Nullable | Constraints |
|------------------|-----------|------|:--------:|-------------|
| `school_id` | `school_id` | `INTEGER` | ❌ | PK, FK → `schools.school_id` |
| `config_json` | `config_json` | `JSONB` | ❌ | CHECK: must have modules/quotas/billing keys |
| `config_version` | `config_version` | `VARCHAR` | ❌ | Version tag (hash or timestamp) |
| `last_updated` | `last_updated` | `TIMESTAMPTZ` | ❌ | DB default: `now()` |
| `cache_invalidated_at` | `cache_invalidated_at` | `TIMESTAMPTZ` | ✅ | — |

#### Relationships

```python
school: Mapped[School]  # back_populates="config_cache", lazy="noload"
```

#### Cache Workflow

1. **Read path:** Application checks Redis cache → if miss, read `config_json` from DB → populate Redis.
2. **Write path:** When school config changes (module enabled, quota updated), set `cache_invalidated_at` → background worker recomputes `config_json` → clears Redis.

---

## Relationship Patterns

### 1. One-to-One Relationships

```python
# School → SchoolAIQuota (one school has one quota)
ai_quota: Mapped[SchoolAIQuota | None] = relationship(
    "SchoolAIQuota",
    back_populates="school",
    uselist=False,  # ← Forces 1:1
    lazy="noload",
)
```

### 2. One-to-Many Relationships

```python
# School → Profiles (one school has many users)
profiles: Mapped[list[Profile]] = relationship(
    "Profile",
    back_populates="school",
    lazy="noload",
)
```

### 3. Many-to-Many Relationships

Implemented via association table (`UserRole`):

```python
# Profile → Role (many-to-many via user_roles)
class Profile(Base):
    user_roles: Mapped[list[UserRole]] = relationship(...)

class Role(Base):
    user_roles: Mapped[list[UserRole]] = relationship(...)
```

### 4. Self-Referential Relationships

```python
# AdminSchoolAccess has TWO FKs to Profile:
# - user_id (the admin)
# - granted_by (who granted access)

class AdminSchoolAccess(Base):
    user: Mapped[Profile] = relationship(
        "Profile",
        foreign_keys=[user_id],  # ← Disambiguate
        lazy="noload",
    )
```

### 5. Nullable Foreign Keys

```python
# FeatureFlag.module_id is nullable (for cross-module features)
module_id: Mapped[int | None] = mapped_column(
    Integer,
    ForeignKey("modules.id"),
    nullable=True,  # ← Nullable FK
)

module: Mapped[Module | None] = relationship(...)  # ← Nullable relationship
```

---

## Technical Implementation Details

### 1. Import Organization

Every model file follows this pattern:

```python
from __future__ import annotations  # ← Deferred evaluation of type hints

import datetime as dt  # ← Runtime import (SQLAlchemy 2.0 needs this)
from typing import TYPE_CHECKING  # ← Import guard
from uuid import UUID  # ← Runtime import for PG_UUID

# SQLAlchemy imports
from sqlalchemy import ...
from sqlalchemy.dialects.postgresql import JSONB, INET, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

# Base class
from app.db.base import Base

# TYPE_CHECKING imports (avoid circular dependencies)
if TYPE_CHECKING:
    from app.modules.core.models.school import School
    from app.modules.core.models.profile import Profile
```

**Why `import datetime as dt` at runtime?**  
SQLAlchemy 2.0's `Mapped[dt.datetime]` requires `dt` to be resolvable at runtime, even with `from __future__ import annotations`. Keeping it in `TYPE_CHECKING` causes: `NameError: Could not de-stringify annotation 'dt.datetime'`.

### 2. Foreign Key Targets

All foreign keys target the **actual database column name**, not the Python attribute:

```python
# ✅ Correct
ForeignKey("schools.school_id")  # ← DB column name

# ❌ Wrong
ForeignKey("schools.id")  # ← Python attribute name (doesn't exist in DB)
```

**Exception:** If a model maps `id` to a different column:
```python
id: Mapped[int] = mapped_column("school_id", primary_key=True)
```
Then `ForeignKey("schools.id")` would be ambiguous. Always use the column name.

### 3. Server Defaults vs. Python Defaults

```python
# ✅ DB-side default (preferred)
is_active: Mapped[bool] = mapped_column(
    Boolean,
    nullable=False,
    server_default="true",  # ← PostgreSQL generates the value
)

# ❌ Python-side default (avoid)
is_active: Mapped[bool] = mapped_column(
    Boolean,
    nullable=False,
    default=True,  # ← SQLAlchemy generates the value
)
```

**Why prefer `server_default`?**  
- DB-side defaults work even if a row is INSERTed via raw SQL (e.g., by a migration or another service).
- Ensures consistency across all write paths.

### 4. Timestamps

All timestamp columns use:

```python
created_at: Mapped[dt.datetime] = mapped_column(
    DateTime(timezone=True),  # ← TIMESTAMPTZ in PostgreSQL
    nullable=False,
    server_default=func.now(),  # ← DB function NOW()
)

updated_at: Mapped[dt.datetime] = mapped_column(
    DateTime(timezone=True),
    nullable=False,
    server_default=func.now(),
    onupdate=func.now(),  # ← Auto-refresh on UPDATE
)
```

**Why `timezone=True`?**  
Stores timestamps as `TIMESTAMP WITH TIME ZONE` (TIMESTAMPTZ), eliminating ambiguity about UTC vs. local time.

**Why `func.now()` instead of `datetime.utcnow()`?**  
Delegates to the database clock, avoiding clock-skew issues across app servers.

### 5. JSONB Columns

```python
configuration: Mapped[dict[str, Any]] = mapped_column(
    JSONB,  # ← PostgreSQL-specific type
    nullable=False,
    server_default="{}",  # ← Empty object
)
```

**Why JSONB over JSON?**  
- JSONB is **binary** (faster queries, indexing support).
- Supports GIN indexes for fast key lookups.

### 6. Encrypted Columns

```python
aadhaar_encrypted: Mapped[bytes | None] = mapped_column(
    LargeBinary,  # ← Maps to BYTEA in PostgreSQL
    nullable=True,
)
```

**Encryption flow:**
1. **Write:** `encryption.encrypt(plaintext) → bytes` → store in DB.
2. **Read:** Fetch bytes → `encryption.decrypt(ciphertext) → plaintext`.

The `app.infrastructure.encryption` module handles all cryptographic operations.

---

## Dependencies & Imports

### Core Dependencies

```python
# Standard library
import datetime as dt
from typing import TYPE_CHECKING, Any
from uuid import UUID

# SQLAlchemy 2.0
from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer, 
    LargeBinary, Numeric, String, Text, func
)
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

# Project-specific
from app.db.base import Base
```

### Why PostgreSQL-Specific Dialects?

```python
from sqlalchemy.dialects.postgresql import JSONB, INET, UUID as PG_UUID
```

- **JSONB:** Binary JSON with indexing support.
- **INET:** IPv4/IPv6 address validation.
- **UUID:** Native UUID type (more efficient than `CHAR(36)`).

These types ensure optimal performance on PostgreSQL and fail gracefully if you try to use them with SQLite/MySQL (forcing you to use the correct DB).

---

## Usage Examples

### Example 1: Querying a School with Active Academic Year

```python
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.modules.core.models import School, AcademicYear

async def get_school_with_active_year(db: AsyncSession, school_id: int):
    stmt = (
        select(School)
        .where(School.school_id == school_id)
        .options(selectinload(School.academic_years))  # Pre-load years
    )
    result = await db.execute(stmt)
    school = result.scalar_one_or_none()
    
    if not school:
        return None
    
    # Filter active year in Python (could also be done in SQL)
    active_year = next(
        (y for y in school.academic_years if y.is_active),
        None
    )
    return school, active_year
```

### Example 2: Creating a User with Roles

```python
from app.modules.core.models import Profile, Role, UserRole

async def create_teacher(db: AsyncSession, school_id: int, email: str):
    # 1. Create auth.users entry (via Supabase SDK)
    user_id = await supabase.auth.sign_up(email=email, password="...")
    
    # 2. Create profile
    profile = Profile(
        user_id=user_id,
        school_id=school_id,
        first_name="John",
        last_name="Doe",
    )
    db.add(profile)
    
    # 3. Assign teacher role
    teacher_role = await db.execute(
        select(Role).where(Role.role_name == "teacher")
    )
    teacher_role = teacher_role.scalar_one()
    
    user_role = UserRole(
        user_id=user_id,
        role_id=teacher_role.role_id,
        assigned_by=current_user_id,  # From JWT
    )
    db.add(user_role)
    
    await db.commit()
    return profile
```

### Example 3: Logging AI Usage

```python
from app.modules.core.models import AIUsageRecord

async def log_ai_call(
    db: AsyncSession,
    school_id: int,
    user_id: UUID,
    feature: str,
    tokens: int,
    cost: float,
):
    record = AIUsageRecord(
        school_id=school_id,
        user_id=user_id,
        feature=feature,
        credits_used=1,
        estimated_cost_usd=cost,
        actual_cost_usd=cost,
        provider="openrouter",
        model="gpt-4o",
        total_tokens=tokens,
        status="success",
        # created_at auto-set by DB
    )
    db.add(record)
    await db.commit()
```

### Example 4: Checking AI Quota

```python
from app.modules.core.models import SchoolAIQuota

async def check_quota(db: AsyncSession, school_id: int) -> bool:
    """Returns True if school has quota remaining."""
    quota = await db.execute(
        select(SchoolAIQuota).where(SchoolAIQuota.school_id == school_id)
    )
    quota = quota.scalar_one_or_none()
    
    if not quota:
        return False  # No quota configured
    
    # Check credit limit
    if quota.credits_used_current_month >= quota.ai_credits_monthly:
        return False
    
    # Check spend limit
    if quota.usd_spent_current_month >= quota.monthly_limit_usd:
        return False
    
    return True
```

### Example 5: Audit Logging a Change

```python
from app.modules.core.models import AuditLog

async def log_student_update(
    db: AsyncSession,
    school_id: int,
    user_id: UUID,
    student_id: int,
    old_data: dict,
    new_data: dict,
):
    changes = {
        k: {"old": old_data[k], "new": new_data[k]}
        for k in old_data
        if old_data[k] != new_data.get(k)
    }
    
    log = AuditLog(
        school_id=school_id,
        user_id=user_id,
        action="UPDATE",
        table_name="students",
        record_id=str(student_id),
        old_data=old_data,
        new_data=new_data,
        changes=changes,
        ip_address=request.client.host,
        request_id=request.state.request_id,
        # created_at auto-set by DB
    )
    db.add(log)
    await db.commit()
```

---

## Summary

This README documents **19 production-ready SQLAlchemy 2.0 models** representing the foundational platform-level entities for a multi-tenant school ERP system. Each model:

- Maps precisely to its PostgreSQL table
- Enforces multi-tenancy via `school_id` foreign keys
- Uses modern typed ORM patterns (`Mapped[T]`)
- Handles encryption for PII and API keys
- Supports partitioned tables for high-volume audit/usage data
- Provides clean relationship definitions with explicit lazy-loading strategies

All models have been validated:
- ✅ Syntax-checked (AST parsing)
- ✅ Import-tested (all 19 models load without errors)
- ✅ Relationship-verified (SQLAlchemy mapper inspection passes)

**Next steps:** Implement repositories, services, and API endpoints that consume these models.
