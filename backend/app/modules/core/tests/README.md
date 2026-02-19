# Core Module — Testing Suite

> **263 tests** · **100 % pass rate** · **3 200+ lines** · **Python 3.10 / pytest-asyncio**

Comprehensive unit test coverage for the `app/modules/core/` module of the
AcadionAI multi-tenant school ERP backend. Every layer — Pydantic schemas,
repository queries, and service-layer business logic — is tested in isolation
using mocks and in-memory factories.

---

## Table of Contents

1. [Quick Start](#quick-start)
2. [File Overview](#file-overview)
3. [Test Breakdown](#test-breakdown)
   - [conftest.py — Fixtures & Factories](#confestpy--fixtures--factories)
   - [test_models.py — Schema Validation (90 tests)](#test_modelspy--schema-validation-90-tests)
   - [test_repositories.py — Data Access (60 tests)](#test_repositoriespy--data-access-60-tests)
   - [test_services.py — Business Logic (113 tests)](#test_servicespy--business-logic-113-tests)
4. [Architecture & Design Decisions](#architecture--design-decisions)
5. [Factory Reference](#factory-reference)
6. [Fixture Reference](#fixture-reference)
7. [Adding New Tests](#adding-new-tests)
8. [Troubleshooting](#troubleshooting)

---

## Quick Start

```bash
# From the backend/ directory
source venv/bin/activate

# Run the full core test suite
python -m pytest app/modules/core/tests/ -v

# Run a single layer
python -m pytest app/modules/core/tests/test_models.py -v
python -m pytest app/modules/core/tests/test_repositories.py -v
python -m pytest app/modules/core/tests/test_services.py -v

# Run a specific test class
python -m pytest app/modules/core/tests/test_services.py::TestSchoolService -v

# Run a single test
python -m pytest app/modules/core/tests/test_services.py::TestSchoolService::test_create_school_success -v
```

**Requirements** (already in `requirements.txt`):

| Package | Version | Purpose |
|---|---|---|
| `pytest` | 7.4.4 | Test runner |
| `pytest-asyncio` | 0.23.4 | `async/await` support |

> **Note:** `asyncio_mode = auto` is configured in `pytest.ini`, so you never
> need `@pytest.mark.asyncio` on async tests — they are detected automatically.

---

## File Overview

```
app/modules/core/tests/
├── __init__.py              # Package marker
├── conftest.py              # 738 lines — fixtures, factories, mocks
├── test_models.py           # 720 lines —  90 tests (Pydantic schemas)
├── test_repositories.py     # 611 lines —  60 tests (repository layer)
├── test_services.py         # 1133 lines — 113 tests (service layer)
├── test_api.py              # Reserved for future API / endpoint tests
└── README.md                # This file
```

| File | Tests | Lines | Layer |
|---|---|---|---|
| `test_models.py` | 90 | 720 | Pydantic schema validation |
| `test_repositories.py` | 60 | 611 | AsyncSession query mocking |
| `test_services.py` | 113 | 1 133 | Business logic, caching, encryption |
| **Total** | **263** | **3 202** | |

---

## Test Breakdown

### `conftest.py` — Fixtures & Factories

Central configuration shared by all three test files. Contains:

#### Mock Infrastructure (4 fixtures)

| Fixture | Description |
|---|---|
| `mock_session` | Fully mocked `AsyncSession` — commit, rollback, execute, etc. |
| `mock_redis` | Mocked `RedisClient` — get/set/delete, JSON, TTL ops |
| `mock_encryption` | Mocked `EncryptionService` — deterministic encrypt/decrypt |
| `mock_storage` | Mocked `StorageClient` — upload, delete, presigned URLs |

#### User-Context Fixtures (4 fixtures)

| Fixture | Role | School ID | Purpose |
|---|---|---|---|
| `admin_user` | `admin` | 1 | Standard admin operations |
| `teacher_user` | `teacher` | 1 | Permission boundary tests |
| `student_user` | `student` | 1 | Permission boundary tests |
| `other_school_user` | `admin` | 999 | Cross-tenant isolation tests |

#### ORM Model Factories (19 factories)

Every factory returns a lightweight `_Attr` object that behaves like a
SQLAlchemy model instance (attribute access) without requiring a database.
All fields have sensible defaults and can be overridden via keyword arguments.

See the [Factory Reference](#factory-reference) section for full signatures.

---

### `test_models.py` — Schema Validation (90 tests)

Tests every Pydantic schema in `app/modules/core/schemas/` for:

- ✅ Valid construction with minimal and full data
- ✅ Field constraints (min/max length, regex patterns, enums)
- ✅ Custom validators (phone prefix, date ordering, Aadhaar masking)
- ✅ `model_config = ConfigDict(from_attributes=True)` ORM round-tripping
- ✅ Sensitive field exclusion from responses
- ✅ `extra = "forbid"` enforcement
- ✅ Factory self-test coverage

| Test Class | Tests | Schema Under Test |
|---|---|---|
| `TestSchoolCreate` | 9 | `SchoolCreate` |
| `TestSchoolUpdate` | 3 | `SchoolUpdate` |
| `TestSchoolResponse` | 3 | `SchoolResponse` |
| `TestSchoolSummary` | 1 | `SchoolSummary` |
| `TestSuspendSchoolRequest` | 2 | `SuspendSchoolRequest` |
| `TestAcademicYearCreate` | 3 | `AcademicYearCreate` |
| `TestAcademicYearResponse` | 1 | `AcademicYearResponse` |
| `TestAcademicYearUpdate` | 1 | `AcademicYearUpdate` |
| `TestProfileCreate` | 8 | `ProfileCreate` |
| `TestProfileUpdate` | 2 | `ProfileUpdate` |
| `TestProfileResponse` | 3 | `ProfileResponse` |
| `TestProfilePublic` | 1 | `ProfilePublic` |
| `TestRoleResponse` | 1 | `RoleResponse` |
| `TestAssignRoleRequest` | 1 | `AssignRoleRequest` |
| `TestRevokeRoleRequest` | 1 | `RevokeRoleRequest` |
| `TestUserRoleResponse` | 1 | `UserRoleResponse` |
| `TestGrantAdminAccessRequest` | 1 | `GrantAdminAccessRequest` |
| `TestAdminAccessResponse` | 1 | `AdminAccessResponse` |
| `TestModuleResponse` | 1 | `ModuleResponse` |
| `TestSchoolModuleEnable` | 2 | `SchoolModuleEnable` |
| `TestSchoolModuleUpdate` | 1 | `SchoolModuleUpdate` |
| `TestSchoolModuleResponse` | 1 | `SchoolModuleResponse` |
| `TestFeatureFlagResponse` | 1 | `FeatureFlagResponse` |
| `TestSchoolFeatureToggle` | 1 | `SchoolFeatureToggle` |
| `TestSchoolFeatureFlagResponse` | 1 | `SchoolFeatureFlagResponse` |
| `TestAIQuotaCreate` | 2 | `AIQuotaCreate` |
| `TestAIQuotaUpdate` | 1 | `AIQuotaUpdate` |
| `TestAIQuotaResponse` | 1 | `AIQuotaResponse` |
| `TestAIUsageResponse` | 1 | `AIUsageResponse` |
| `TestAIUsageSummary` | 1 | `AIUsageSummary` |
| `TestAuditLogResponse` | 1 | `AuditLogResponse` |
| `TestAuditLogFilter` | 3 | `AuditLogFilter` |
| `TestLoginAttemptResponse` | 1 | `LoginAttemptResponse` |
| `TestServiceAPIKeyCreate` | 2 | `ServiceAPIKeyCreate` |
| `TestServiceAPIKeyRotate` | 1 | `ServiceAPIKeyRotate` |
| `TestServiceAPIKeyResponse` | 2 | `ServiceAPIKeyResponse` |
| `TestSchoolSettingUpsert` | 1 | `SchoolSettingUpsert` |
| `TestBulkSchoolSettingUpsert` | 1 | `BulkSchoolSettingUpsert` |
| `TestSchoolSettingResponse` | 1 | `SchoolSettingResponse` |
| `TestUserPreferenceUpdate` | 1 | `UserPreferenceUpdate` |
| `TestUserPreferenceResponse` | 1 | `UserPreferenceResponse` |
| `TestSchoolConfigCacheResponse` | 1 | `SchoolConfigCacheResponse` |
| `TestFactories` | 17 | All 17 conftest model factories |

---

### `test_repositories.py` — Data Access (60 tests)

Tests every repository in `app/modules/core/repositories/` by mocking
`AsyncSession.execute()` and verifying the correct ORM operations are called.

**What is tested:**

- ✅ CRUD operations (get, list, create, update, delete)
- ✅ `None` returns for missing records
- ✅ `DuplicateResourceError` on `IntegrityError`
- ✅ Filter and pagination parameters
- ✅ Aggregate queries (count, exists)
- ✅ Multi-tenant isolation (school_id scoping)
- ✅ Primary-key field configuration

| Test Class | Tests | Repository Under Test |
|---|---|---|
| `TestSchoolRepository` | 11 | `SchoolRepository` |
| `TestProfileRepository` | 8 | `ProfileRepository` |
| `TestRoleRepository` | 6 | `RoleRepository` |
| `TestAdminAccessRepository` | 3 | `AdminAccessRepository` |
| `TestModuleRepository` | 4 | `ModuleRepository` |
| `TestFeatureFlagRepository` | 3 | `FeatureFlagRepository` |
| `TestAIQuotaRepository` | 5 | `AIQuotaRepository` |
| `TestServiceAPIKeyRepository` | 5 | `ServiceAPIKeyRepository` |
| `TestSettingsRepository` | 4 | `SettingsRepository` |
| `TestAuditRepository` | 3 | `AuditRepository` |
| `TestMultiTenantIsolation` | 8 | Cross-repo isolation checks |

#### Multi-Tenant Isolation Tests

The `TestMultiTenantIsolation` class verifies that:

- Tenant-scoped repos (`ProfileRepository`, `SettingsRepository`, etc.)
  declare a `school_id` filter field.
- Platform-scoped repos (`SchoolRepository`, `RoleRepository`,
  `ModuleRepository`) do **not** have a `school_id` field.
- Primary-key fields are correctly set per repo.

---

### `test_services.py` — Business Logic (113 tests)

Tests every service in `app/modules/core/services/` end-to-end with full
mock injection. This is the most comprehensive layer — every public method
is tested for its happy path **and** error paths.

**What is tested:**

- ✅ Happy-path CRUD with commit assertions
- ✅ `ResourceNotFoundError` when records are missing
- ✅ `DuplicateResourceError` on conflicts
- ✅ `InvalidDataError` on empty/invalid payloads
- ✅ `PermissionDeniedError` on role boundary violations
- ✅ `EncryptionError` propagation + rollback
- ✅ `QuotaExceededError` when AI credits are exhausted
- ✅ Redis cache hit / miss / invalidation cycles
- ✅ Field encryption for sensitive data (Aadhaar, payment keys, API keys)
- ✅ Audit log creation on state changes
- ✅ Transaction rollback on unhandled exceptions
- ✅ Cross-tenant school_id verification
- ✅ Cascading operations (disable module → disable feature flags)
- ✅ Sensitive field redaction in audit logs

| Test Class | Tests | Service Under Test |
|---|---|---|
| `TestSchoolService` | 13 | `SchoolService` |
| `TestProfileService` | 10 | `ProfileService` |
| `TestRoleService` | 10 | `RoleService` |
| `TestModuleService` | 22 | `ModuleService` |
| `TestAIQuotaService` | 10 | `AIQuotaService` |
| `TestAuditService` | 14 | `AuditService` |
| `TestAPIKeyService` | 13 | `APIKeyService` |
| `TestSettingsService` | 18 | `SettingsService` |
| `TestTransactionRollback` | 1 | Cross-cutting rollback |
| `TestCacheInvalidation` | 2 | Cross-cutting cache |

---

## Architecture & Design Decisions

### 1. Pure Unit Tests — No Database Required

Every test runs against in-memory mocks. There are **zero** external
dependencies — no PostgreSQL, no Redis, no Supabase. Tests execute in
**~2 seconds** for the full 263-test suite.

### 2. Three-Layer Testing Pyramid

```
┌─────────────────────────────────────┐
│   test_services.py  (113 tests)     │  ← Business logic + integration
│   Most comprehensive, slowest       │     between repos, cache, encryption
├─────────────────────────────────────┤
│   test_repositories.py (60 tests)   │  ← Data access patterns
│   Verifies ORM calls, error mapping │
├─────────────────────────────────────┤
│   test_models.py (90 tests)         │  ← Schema validation, fastest
│   Pure Pydantic, no async           │
└─────────────────────────────────────┘
```

### 3. Factory Pattern over Fixtures for Data

Model factories (`make_school()`, `make_profile()`, etc.) are plain
functions — not fixtures. This gives tests full control:

```python
# Override only what matters for this test
school = make_school(name="Custom", status="suspended")
```

### 4. `_Attr` — Lightweight ORM Stand-in

Instead of importing actual SQLAlchemy models (which require metadata,
engine binding, etc.), factories return `_Attr` instances — simple
objects with `__getattr__` that mimic ORM attribute access:

```python
class _Attr:
    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)
```

This keeps tests **completely decoupled** from the database layer.

### 5. Environment Isolation

`conftest.py` sets all required environment variables (`SUPABASE_URL`,
`DATABASE_URL`, `ENCRYPTION_KEY`, etc.) **before** any application code
is imported, preventing configuration errors in CI.

### 6. Python 3.10 Compatibility

All datetime operations use `dt.timezone.utc` instead of `dt.UTC`
(which was only added in Python 3.11).

---

## Factory Reference

All factories live in `conftest.py` and return `_Attr` instances.

| Factory | Key Default Fields |
|---|---|
| `make_user(role, school_id, email)` | Admin at school 1 |
| `make_school(school_id, name, status)` | "Test School", active |
| `make_profile(user_id, school_id, first_name)` | "Test", "User" |
| `make_role(id, name, slug)` | "Admin", "admin" |
| `make_user_role(user_id, role_id)` | Links user → role |
| `make_academic_year(school_id, year_label)` | "2025–2026" |
| `make_admin_access(user_id, school_id)` | Active admin access |
| `make_module(id, name, slug)` | "Finance", "finance" |
| `make_school_module(school_id, module_id)` | Enabled, basic plan |
| `make_feature_flag(id, flag, module_id)` | "ai_summarise", enabled |
| `make_school_feature_flag(school_id, feature_flag_id)` | Enabled |
| `make_ai_quota(school_id, ai_credits_monthly)` | 1 000 credits |
| `make_ai_usage_record(school_id, feature, credits_used)` | 10 credits |
| `make_audit_log(school_id, action, table_name)` | UPDATE on schools |
| `make_login_attempt(email, ip_address, success)` | Successful login |
| `make_service_api_key(id, key_name, key_type)` | "OpenRouter API" |
| `make_school_setting(setting_key, setting_value)` | theme = dark |
| `make_user_preference(user_id, preferences)` | Default prefs dict |
| `make_school_config_cache(school_id, config_data)` | Cached config blob |

---

## Fixture Reference

| Fixture | Scope | Provides |
|---|---|---|
| `mock_session` | function | `AsyncMock` mimicking `AsyncSession` |
| `mock_redis` | function | `AsyncMock` mimicking `RedisClient` |
| `mock_encryption` | function | `MagicMock` mimicking `EncryptionService` |
| `mock_storage` | function | `MagicMock` mimicking `StorageClient` |
| `admin_user` | function | `dict` — admin context for school 1 |
| `teacher_user` | function | `dict` — teacher context for school 1 |
| `student_user` | function | `dict` — student context for school 1 |
| `other_school_user` | function | `dict` — admin context for school 999 |

---

## Adding New Tests

### Adding a Schema Test

```python
# test_models.py

class TestNewSchemaCreate:
    def test_valid(self):
        from app.modules.core.schemas import NewSchemaCreate
        obj = NewSchemaCreate(name="Test")
        assert obj.name == "Test"

    def test_name_too_short(self):
        from app.modules.core.schemas import NewSchemaCreate
        with pytest.raises(ValidationError):
            NewSchemaCreate(name="")
```

### Adding a Repository Test

```python
# test_repositories.py

class TestNewRepository:
    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.core.repositories import NewRepository
        self.session = mock_session
        self.repo = NewRepository(mock_session)

    async def test_get_found(self):
        expected = make_new_entity(id=1)
        self.session.execute.return_value.scalars.return_value.first.return_value = expected
        result = await self.repo.get(1)
        assert result.id == 1
```

### Adding a Service Test

```python
# test_services.py

class TestNewService:
    @pytest.fixture(autouse=True)
    def _setup(self, mock_session, mock_redis):
        from app.modules.core.services import NewService
        self.session = mock_session
        self.redis = mock_redis
        self.service = NewService(mock_session, mock_redis)
        self.service.new_repo = AsyncMock()          # mock the repo
        self.service.audit_repo = AsyncMock()         # mock audit

    async def test_create_success(self, admin_user):
        entity = make_new_entity(school_id=admin_user["school_id"])
        self.service.new_repo.create = AsyncMock(return_value=entity)
        self.service.audit_repo.log_action = AsyncMock()
        result = await self.service.create(payload, admin_user)
        self.session.commit.assert_called()
```

### Adding a New Factory

```python
# conftest.py

def make_new_entity(
    *,
    id: int = 1,
    school_id: int = 1,
    name: str = "Default",
    created_at: dt.datetime | None = None,
    updated_at: dt.datetime | None = None,
) -> _Attr:
    now = dt.datetime.now(dt.timezone.utc)
    return _Attr(
        id=id,
        school_id=school_id,
        name=name,
        created_at=created_at or now,
        updated_at=updated_at or now,
    )
```

---

## Troubleshooting

### `ModuleNotFoundError: No module named 'app'`

Run pytest from the `backend/` directory:

```bash
cd backend
source venv/bin/activate
python -m pytest app/modules/core/tests/ -v
```

### `datetime.UTC` — `AttributeError`

We target **Python 3.10** where `datetime.UTC` does not exist. Always use
`dt.timezone.utc` instead.

### Pydantic `ValidationError` in test data

Schema constraints (min length, enum values, etc.) apply to test data too.
Check the schema source for field constraints before constructing test
payloads. For example, `api_key` in `ServiceAPIKeyCreate` requires ≥ 8
characters.

### `_Attr` missing attribute errors

If a service accesses a field that the factory doesn't provide, add it to
the factory's keyword arguments and `_Attr` constructor in `conftest.py`.

### Tests are slow

They shouldn't be — the full suite runs in ~2 s. If tests are slow, check
for accidental real DB/Redis connections. All infra should be mocked via
`conftest.py` fixtures.

---

## Coverage Domains

The suite covers every entity in the core module:

| Domain | Schemas | Repository | Service |
|---|---|---|---|
| **Schools** | ✅ | ✅ | ✅ |
| **Academic Years** | ✅ | — | ✅ (via SchoolService) |
| **Profiles** | ✅ | ✅ | ✅ |
| **Roles & User Roles** | ✅ | ✅ | ✅ |
| **Admin Access** | ✅ | ✅ | ✅ (via RoleService) |
| **Modules** | ✅ | ✅ | ✅ |
| **Feature Flags** | ✅ | ✅ | ✅ (via ModuleService) |
| **AI Quotas & Usage** | ✅ | ✅ | ✅ |
| **Audit Logs** | ✅ | ✅ | ✅ |
| **Login Attempts** | ✅ | — | ✅ (via AuditService) |
| **API Keys** | ✅ | ✅ | ✅ |
| **School Settings** | ✅ | ✅ | ✅ |
| **User Preferences** | ✅ | — | ✅ (via SettingsService) |
| **Config Cache** | ✅ | — | ✅ (via SettingsService) |

---

*Generated for `app/modules/core/` · AcadionAI Backend · February 2026*
