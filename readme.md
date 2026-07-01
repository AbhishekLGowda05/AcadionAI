# Acadion AI — Multi-Tenant School ERP Platform

> A production-grade, multi-tenant School ERP SaaS built on **FastAPI + Supabase + PostgreSQL**, with a **Next.js** admin dashboard, three **Flutter** mobile apps, and an AI layer powered by **Google Gemini**. Designed from the ground up for strict school-level data isolation and financial-grade reliability.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Repository Structure](#2-repository-structure)
3. [Backend Stack](#3-backend-stack)
4. [Architecture](#4-architecture)
5. [Multi-Tenancy & Security](#5-multi-tenancy--security)
6. [Authentication Flow](#6-authentication-flow)
7. [Database Models](#7-database-models)
8. [API Modules & Endpoints](#8-api-modules--endpoints)
9. [Repository Pattern](#9-repository-pattern)
10. [Services Layer](#10-services-layer)
11. [Middleware Stack](#11-middleware-stack)
12. [Configuration & Environment Variables](#12-configuration--environment-variables)
13. [Redis & Caching](#13-redis--caching)
14. [AI Module](#14-ai-module)
15. [Background Workers (APScheduler)](#15-background-workers-apscheduler)
16. [File Storage (Cloudflare R2)](#16-file-storage-cloudflare-r2)
17. [Finance Module & Razorpay](#17-finance-module--razorpay)
18. [Frontend (Next.js)](#18-frontend-nextjs)
19. [Mobile Apps (Flutter)](#19-mobile-apps-flutter)
20. [Database Migrations (Supabase)](#20-database-migrations-supabase)
21. [Tests](#21-tests)
22. [School Ingestion CLI](#22-school-ingestion-cli)
23. [Deployment (Render + Docker)](#23-deployment-render--docker)
24. [Security Design](#24-security-design)
25. [Error Handling](#25-error-handling)
26. [Local Development](#26-local-development)

---

## 1. Project Overview

Acadion AI is a **multi-tenant School ERP** that manages the full operational lifecycle of a school: academics, students, HR, finance, communication, and AI-powered reporting — all in one platform.

| Dimension | Detail |
|---|---|
| **Architecture** | Layered: Middleware → Dependencies → Services → Repositories → DB |
| **Tenancy model** | Strict `school_id` isolation at ORM, repository, and Supabase RLS levels |
| **Auth** | Supabase Auth (JWT ES256/HS256), custom JWT hook injects `school_id` and `app_role` |
| **Primary language** | Python 3.11 (backend), TypeScript (frontend), Dart (mobile) |
| **Database** | Supabase PostgreSQL (asyncpg, SQLAlchemy 2.0 ORM) |
| **Cache** | Upstash Redis (TLS, hiredis) |
| **Storage** | Cloudflare R2 (S3-compatible) |
| **AI** | Google Gemini 2.0 Flash (primary), Gemini 1.5 Pro (fallback) |
| **Payments** | Razorpay (3-phase online flow + offline cash/NEFT) |
| **Deployment** | Render (Docker, 2 services: API + Background Worker) |
| **Error tracking** | Sentry SDK |

---

## 2. Repository Structure

```
ACADIONAI/
├── backend/                   # FastAPI async API — production backend
│   ├── app/
│   │   ├── api/               # Router registry (v1/)
│   │   ├── core/              # Config, exceptions, security, constants, mixins
│   │   ├── db/                # SQLAlchemy base, session, base_repository
│   │   ├── dependencies/      # get_current_user, require_module, require_role
│   │   ├── infrastructure/    # Redis, Encryption (Fernet), R2 storage, HTTP, SMS, OTP, FCM
│   │   ├── middleware/        # Auth, CORS, RateLimiter, SchoolContext, Logging, BodySize
│   │   ├── modules/           # Domain modules (see §8)
│   │   │   ├── academic/      # Streams, subjects, exams, marks, report cards
│   │   │   ├── ai/            # AI quota, report generation, Gemini integration
│   │   │   ├── auth/          # Login, JWT, OTP, password reset, bulk user import
│   │   │   ├── communication/ # Announcements, tickets, reactions
│   │   │   ├── core/          # Schools, profiles, roles, modules, audit, API keys
│   │   │   ├── finance/       # Fees, invoices, payments, Razorpay, reports, Tally
│   │   │   ├── hr/            # Teachers, attendance, biometric, leave, collaboration
│   │   │   ├── inventory/     # (Planned)
│   │   │   ├── library/       # (Planned)
│   │   │   ├── lms/           # (Planned)
│   │   │   ├── puc/           # PUC combinations, sessions, IA, board exams
│   │   │   ├── student_management/ # Students, contacts, documents, history
│   │   │   ├── timetable/     # (Planned)
│   │   │   └── transport/     # (Planned)
│   │   └── workers/           # APScheduler jobs
│   ├── tests/                 # Unit + integration tests
│   ├── alembic/               # Alembic env (minimal, primary migrations in supabase/)
│   ├── Dockerfile
│   ├── render.yaml
│   ├── pyproject.toml
│   └── requirements.txt
│
├── frontend/
│   └── web-app/               # Next.js 16 admin dashboard (TypeScript, shadcn/ui)
│
├── apps/
│   ├── parents_app/           # Flutter app for parents
│   ├── teachers_app/          # Flutter app for teachers
│   └── unified_app/           # Flutter unified app
│
├── supabase/
│   └── migrations/            # 56 SQL migrations (schema + RLS + triggers + JWT hook)
│
├── school_ingestion/          # Standalone CLI: Excel → Supabase bulk provisioning
│   ├── pipeline.py            # 11-phase ingestion engine
│   ├── excel_parser.py        # openpyxl → Pydantic models
│   ├── auth_service.py        # Supabase Admin API wrapper
│   └── run.py                 # CLI entry point
│
└── data_upload/               # Sample Excel templates for ingestion
```

---

## 3. Backend Stack

| Component | Version / Detail |
|---|---|
| **Python** | ≥ 3.11 |
| **FastAPI** | 0.109.2 |
| **SQLAlchemy** | 2.0.27 (async, type-safe ORM) |
| **asyncpg** | 0.29.0 (PostgreSQL async driver) |
| **Pydantic** | 2.6.1 + pydantic-settings 2.1.0 |
| **Uvicorn** | 0.27.1 (uvloop + httptools) |
| **Redis** | redis[hiredis] 5.0.1 (Upstash TLS) |
| **APScheduler** | 3.10.4 (AsyncIOScheduler, PostgreSQL job store) |
| **Razorpay** | 1.4.1 SDK + HMAC webhook verification |
| **Google Generative AI** | google-generativeai 0.8.4 (Gemini) |
| **Cryptography** | Fernet AES-128-CBC + HMAC-SHA256 (PII encryption) |
| **python-jose** | 3.3.0 (HS256 JWT legacy) + PyJWT (ES256 JWKS) |
| **boto3** | 1.34.34 (Cloudflare R2 / S3-compatible) |
| **firebase-admin** | FCM push notifications |
| **Sentry SDK** | 1.40.4 (FastAPI integration) |
| **Ruff** | 0.15.0 (linter) + mypy strict (py311) |
| **pytest** | 9.0.2 + pytest-asyncio 1.3.0 |

---

## 4. Architecture

```
HTTP Request
     │
     ▼
┌─────────────────────────────────────┐
│           Middleware Stack          │
│  RequestLogging → Auth → CORS →     │
│  SchoolContext → RateLimiter →      │
│  BodySizeLimit                      │
└──────────────────┬──────────────────┘
                   │
                   ▼
┌─────────────────────────────────────┐
│         FastAPI Router Layer        │
│  (Dependencies: get_current_user,   │
│   require_module, require_role)     │
└──────────────────┬──────────────────┘
                   │
                   ▼
┌─────────────────────────────────────┐
│           Services Layer            │
│  Business logic, transactions,      │
│  session.commit() owner             │
└──────────────────┬──────────────────┘
                   │
                   ▼
┌─────────────────────────────────────┐
│        Repository Layer             │
│  BaseRepository[ModelT] — data      │
│  access only, session.flush() only  │
└──────────────────┬──────────────────┘
                   │
                   ▼
┌─────────────────────────────────────┐
│   Supabase PostgreSQL (asyncpg)     │
│   + Supabase RLS policies           │
└─────────────────────────────────────┘
```

**Strict layer rules:**
- Repositories: `session.flush()` only — never `session.commit()`
- Services: own `session.commit()` at the end of each complete operation
- Routes: no business logic, no raw DB access
- `school_id` always sourced from JWT — never from request body

---

## 5. Multi-Tenancy & Security

Tenant isolation is enforced at **three independent layers**:

### Layer 1 — ORM Mixin

```python
# app/core/mixins.py
class SchoolIsolatedMixin:
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
        index=True,
        comment="Tenant isolation key — always sourced from JWT, never user input",
    )
```

All tenant-scoped models inherit `SchoolIsolatedMixin`.

### Layer 2 — Repository Filter

```python
# app/db/base_repository.py
def _apply_school_filter(self, stmt, school_id: int | None) -> Select:
    if self.school_id_field is not None:
        if school_id is None:
            raise ValueError("school_id is required for tenant-scoped repository queries")
        col = getattr(self.model, self.school_id_field)
        stmt = stmt.where(col == school_id)
    return stmt
```

Every `list`, `get`, `update`, `delete`, and `count` call automatically enforces `WHERE school_id = <jwt_school_id>`.

### Layer 3 — Supabase Row-Level Security

SQL RLS policies on every sensitive table enforce isolation at the database engine level, even if application code were to be bypassed. Example from finance migrations:

```sql
CREATE POLICY "iso_expense_categories"
  ON expense_categories
  USING (school_id = (auth.jwt() ->> 'school_id')::int);
```

### school_id extraction

`school_id` flows **exclusively** from the verified JWT:

```
Supabase Auth → custom_access_token_hook() injects school_id + app_role into JWT
→ AuthenticationMiddleware.verify_supabase_jwt() → extract_user_claims()
→ request.state.school_id → get_current_user() dependency → services
```

---

## 6. Authentication Flow

### JWT Verification (`app/core/security.py`)

1. **ES256 (primary)** — Fetches JWKS from `{SUPABASE_URL}/auth/v1/.well-known/jwks.json`, cached in-process for 5 minutes behind an `asyncio.Lock` to prevent thundering-herd.
2. **HS256 (legacy fallback)** — Verifies with `SUPABASE_JWT_SECRET` via `python-jose`.

### Middleware exemptions (`app/middleware/auth.py`)

```python
PUBLIC_AUTH_UNAUTHENTICATED_PATHS = frozenset({
    "/api/v1/auth/login",
    "/api/v1/auth/refresh",
    "/api/v1/auth/forgot-password",
    "/api/v1/auth/verify-otp",
    "/api/v1/auth/reset-password",
})
PUBLIC_PATH_PREFIXES = (
    "/api/v1/auth/",
    "/api/v1/finance/webhooks/",  # HMAC-verified, not JWT
    "/static/",
)
```

### Dependency Chain (`app/dependencies/auth.py`)

```
get_current_user()
  → verify_supabase_jwt(token)
  → extract_user_claims(payload)        # user_id, school_id, role, email
  → Redis: user:{id}:is_active          # deactivation check (fail-open)
  → Redis: user:{id}:role_override      # live role changes
  → returns JwtUserClaims

require_module("finance")               # school_modules.enabled check
require_role("admin", "teacher")        # role allowlist check
```

### Supabase JWT Hook

Migration `20260221160000_handle_new_user_trigger_and_jwt_hook.sql` installs a PostgreSQL function `custom_access_token_hook()` that injects `app_role` and `school_id` as custom claims into every JWT issued by Supabase Auth.

---

## 7. Database Models

All models use **SQLAlchemy 2.0 typed `Mapped[]` syntax** and inherit from `app.db.base.Base`. Tenant-scoped models additionally inherit `SchoolIsolatedMixin`.

### Core Module (`app/modules/core/models/`)

| Model | Key Fields | Purpose |
|---|---|---|
| `School` | `school_id` (PK int), `name`, `configuration` (JSONB), `razorpay_*_encrypted` (bytes), `is_active` | Root tenant entity |
| `Profile` | `user_id` (PK UUID → auth.users), `school_id`, `first_name`, `last_name`, `phone`, `aadhaar_number` (Fernet-encrypted) | User profiles |
| `AcademicYear` | `id`, `school_id`, `name`, `is_active`, date range | Academic periods |
| `Role`, `UserRole` | Role definitions + per-school user assignments | RBAC |
| `Module`, `SchoolModule` | Module catalog + per-school enablement flags | Feature gating |
| `SchoolSetting`, `UserPreference` | Key-value settings store | Configuration |
| `AuditLog`, `LoginAttempt` | Audit trail, login tracking | Compliance |
| `SchoolAIQuota`, `AIUsageRecord` | Per-school AI credits + partitioned usage log | AI billing |
| `ServiceAPIKey` | Encrypted API keys per school | External API access |

### Academic Module (`app/modules/academic/models/`) — 35+ models

`Stream`, `Subject`, `StreamSubject`, `Class`, `ClassSubject`, `ClassPeriod`, `CurriculumStructure`, `TeachingPlanTemplate`, `TeachingPlan`, `SyllabusCoverage`, `ExamType`, `Exam`, `ExamClassMapping`, `Mark`, `GradingScale`, `GradeDefinition`, `QuestionBank`, `ObjectiveExam`, `ObjectiveExamQuestion`, `StudentObjectiveAnswer`, `ObjectiveExamResult`, `BaselineAssessment`, `BaselineAssessmentScore`, `CoScholasticArea`, `CoScholasticGrade`, `ReportCardTemplate`, `StudentReportCard`, `ClassAssessmentConfig`, `SubjectExamComponent`, `ExamSubjectScope`, `FoundationalSkillEntry`, `AssessmentPlanAssignment`

### Student Management (`app/modules/student_management/models/`)

| Model | Mixins | Key Fields |
|---|---|---|
| `Student` | `SchoolIsolatedMixin`, `TimestampMixin` | `student_id`, `user_id`, `current_class_id`, `admission_number`, `roll_number`, `academic_status` |
| `StudentContact` | — | Guardian contacts |
| `StudentDocument` | `SchoolIsolatedMixin` | Document metadata |
| `ClassHistory` | `SchoolIsolatedMixin` | Enrollment history |
| `StudentMeasurement` | `SchoolIsolatedMixin` | Physical measurements |
| `StudentAchievement` | — | Achievements |

### HR Module (`app/modules/hr/models/`)

`Teacher`, `TeacherSubject`, `EmploymentStatus`, `StaffShift`, `StaffShiftAssignment`, `StaffAttendance`, `StaffLateArrival`, `BiometricDevice`, `BiometricLog`, `StaffLeave`, `StaffProfessionalDevelopment`, `StaffFeedbackCycle`, `StaffFeedback`, `StaffWallPost`, `StaffWallComment`, `StaffWallLike`, `StaffTask`, `StaffInventoryAssignment`

### Finance Module (`app/modules/finance/models/`) — 30+ models

| Category | Models |
|---|---|
| Fee Structure | `FeeComponent`, `FeeTerm`, `FeeTemplate`, `FeeTemplateComponent`, `ClassFeeAssignment`, `FeePaymentPolicy` |
| Invoicing | `Invoice`, `InvoiceItem`, `InvoiceNumberSequence`, `InvoicePdfTemplate`, `InvoiceAppliedDiscount`, `InvoiceWaiver` |
| Payments | `Payment`, `PaymentAllocation`, `ReceiptBookSequence` |
| Discounts | `Discount`, `StudentFeeDiscount`, `StudentFeeOverride`, `SiblingDiscountConfig`, `StudentFamilyLink` |
| Ledger | `StudentCreditLedger`, `StudentBalanceForward`, `StudentAdhocCharge` |
| Reporting | `FeeLateFeeLog`, `TransportFeeZone`, `StudentTransportFeeZoneLog` |
| Vouchers | `ExpenseCategory`, `VoucherNumberSequence`, `ExpenseVoucher` |
| Banking | `BankReconciliationUpload`, `BankCreditEntry` |
| Tally | `TallyLedgerMapping`, `TallySyncBatch` |
| Certificates | `FeeCertificateSequence`, `FeeCertificateLog` |
| Reminders | `FeeReminderSettings`, `FeeReminderLog` |

### Communication (`app/modules/communication/models/`)

`Announcement`, `Ticket`, `TicketMessage`, `TicketParticipant`, `TicketNumberSequence`, `MessageReaction`

### PUC Module (`app/modules/puc/models/`)

`PucCombination`, `PucCombinationSubject`, `PucStudentSubject`, `PucSubjectOffering`, `PucOfferingStudent`, `PucInstructionalSession`, `PucSubjectAttendance`, `PucIaConfig`, `PucInternalAssessment`, `PucPracticalRecord`, `PucBoardExamAttempt`, `PucEligibilitySnapshot`, `PucSchedule`, `PucCalendarEvent`

---

## 8. API Modules & Endpoints

All routes are mounted under `/api/v1/`. Health check at `/health`.

### Auth — `/api/v1/auth`

| Method | Path | Purpose |
|---|---|---|
| POST | `/login` | Username + password → JWT token pair |
| POST | `/refresh` | Refresh access token |
| POST | `/forgot-password` | Send SMS OTP to registered phone |
| POST | `/verify-otp` | Verify OTP → one-time reset token |
| POST | `/reset-password` | Set new password (204 No Content) |
| POST | `/logout` | Invalidate session |
| GET | `/me` | Current user profile |
| POST | `/change-password` | Change own password |
| POST | `/admin/reset-password` | Admin reset user password |
| POST | `/admin/users` | Create user with Supabase Auth provisioning |
| POST | `/admin/users/bulk-import` | Start async bulk import job |
| GET | `/admin/users/bulk-import/{job_id}` | Poll bulk import status |

### Core — `/api/v1/core`

50+ endpoints covering:
- Schools CRUD, suspend/activate, logo upload, payment config (Razorpay credentials)
- Profiles CRUD, bulk operations, Aadhaar upload (encrypted at rest), photo management
- Roles assign/revoke/bulk-assign per school
- Modules enable/disable per school plan
- AI quota management: `/ai/quota`, `/ai/remaining-credits`, `/ai/usage`, `/ai/usage/summary`
- Audit logs and login attempt history
- API keys CRUD, rotate, deactivate
- School settings and user preferences
- Dashboard stats, onboarding status, activity feed

### Academic — `/api/v1/academic`

100+ endpoints across:
- Streams, subjects, classes, class periods
- Curriculum and teaching plans
- Syllabus coverage tracking
- Exam types, exams, marks entry
- Grading scales and grade definitions
- Question banks and objective exams
- Baseline assessments
- Co-scholastic areas and grades
- Report card templates and student report cards

Requires `require_module("academic")` on the router.

### Student Management — `/api/v1/students`

Student CRUD, class history, guardians, documents, measurements, achievements, reports, bulk operations.

### HR — `/api/v1/hr`

60+ endpoints: employment statuses, teacher records, shift management, attendance, biometric device + log management, leave management, professional development, feedback cycles, staff wall (posts/comments/likes), tasks, inventory assignments.

### Finance — `/api/v1/finance`

9 registered sub-routers:

| Sub-router | Prefix | Key Endpoints |
|---|---|---|
| `fee_structure_router` | `/fee-structure` | Components, terms, templates, class assignments, payment policies |
| `invoice_router` | `/invoices` | Generate, list, get PDF, waive, apply discount |
| `payment_router` | `/payments` | `/offline`, `/razorpay/create-order`, `/razorpay/confirm`, `/allocate` |
| `discount_router` | — | Discount CRUD, student-level overrides |
| `late_fee_router` | — | Late fee config + batch run |
| `voucher_router` | — | Expense categories, vouchers, PDF receipts |
| `report_router` | `/reports` | 20+ financial reports (outstanding, collection, fee register, etc.) |
| `fee_certificate_router` | — | Fee certificates with PDF generation |
| `transport_zone_router` | — | Transport fee zone management |
| **Webhook** | `/webhooks/razorpay` | Razorpay payment events (NO JWT — HMAC-verified) |

### Communication — `/api/v1/communication`

Announcements CRUD + publish, message reactions; support tickets CRUD, assign, status transitions, messages, participant management.

### PUC — `/api/v1/puc`

Combinations, student enrollment, attendance, internal assessments, board exam attempts, schedules, calendar events, eligibility snapshots, reports.

### System

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | DB ping + Redis ping health check |
| GET | `/` | API info (version, environment) |

---

## 9. Repository Pattern

**Base class:** `app/db/base_repository.py` — `BaseRepository(Generic[ModelT])`

### Class Attributes

```python
class BaseRepository(Generic[ModelT]):
    model: type[ModelT]                # SQLAlchemy ORM model class
    pk_field: str = "id"               # Primary key column name
    school_id_field: str | None = None # None for global tables
    supports_soft_delete: bool = False # SoftDeleteMixin support
    default_order_field: str = "created_at"
    default_order_desc: bool = True
```

### Core Methods

| Method | Signature | Purpose |
|---|---|---|
| `get` | `(pk, *, school_id, include_deleted) → Model \| None` | Fetch by PK with tenant filter |
| `list` | `(*, school_id, limit, offset, filters, order_*) → list[Model]` | Paginated listing |
| `create` | `(data: dict) → Model` | Insert with IntegrityError → DuplicateResourceError translation |
| `update` | `(pk, updates: dict, *, school_id) → Model \| None` | Patch by PK |
| `delete` | `(pk, *, school_id, hard=False) → bool` | Soft or hard delete |
| `exists` | `(pk, *, school_id) → bool` | Existence check |
| `exists_by` | `(*, school_id, **filters) → bool` | Arbitrary filter existence check |
| `count` | `(*, school_id, filters) → int` | Count with filters |
| `bulk_create` | `(items: list[dict]) → list[Model]` | Batch insert |
| `bulk_update` | `(updates: list[dict], *, school_id) → list[Model]` | Batch patch |

**Transaction discipline:** repositories use `session.flush()` only. `session.commit()` is owned by the service layer.

---

## 10. Services Layer

### Auth (`app/modules/auth/services/`)
`AuthService` — `login`, `refresh_token`, `forgot_password`, `verify_otp`, `reset_password`, `logout`, `get_me`, `create_single_user`, `start_bulk_import`

### Core (`app/modules/core/services/`)
`SchoolService`, `ProfileService`, `RoleService`, `ModuleService`, `SettingsService`, `AuditService`, `AIQuotaService`, `APIKeyService`

### Finance (`app/modules/finance/services/`) — 26 service files

| Service | Responsibility |
|---|---|
| `PaymentService` | Offline/online payment recording, allocation, reconciliation |
| `RazorpayService` | Order creation, HMAC signature verification |
| `RazorpayWebhookService` | Idempotent webhook processing for `payment.captured` events |
| `InvoiceGenerationService` | Atomic invoice creation with sequence locking |
| `AnnualInvoiceService` | Batch annual fee invoice generation |
| `AdmissionInvoiceService` | One-time admission invoice generation |
| `FeeStructureService` | Fee components, terms, templates, class assignments |
| `DiscountService` | Flat/percentage discounts, student-level overrides |
| `SiblingDiscountService` | Family-linked sibling discount automation |
| `LateeFeeService` | Late fee computation and batch application |
| `FeeWaiverService` | Partial/full invoice waivers with approval workflow |
| `CreditService` | Student credit ledger management |
| `BalanceCarryForwardService` | Year-end balance carry-forward |
| `VoucherService` | Expense vouchers with PDF receipts |
| `ReportService` | 20+ financial reports |
| `PDFService` | Invoice and certificate PDF generation |
| `FeeCertificateService` | Fee certificates with sequential numbering |
| `FeeReminderCronService` | Scheduled fee reminder SMS/FCM dispatch |
| `BankReconciliationService` | Bank statement upload and credit matching |
| `TallyExportService` | Tally-compatible ledger export |
| `TransportZoneService` | Transport fee zone CRUD |
| `GSTInvoiceService` | GST-compliant invoice generation |
| `PDCService` | Post-dated cheque management |
| `FeeCloneService` | Clone fee structure across academic years |
| `FinancialYearService` | Financial year management |
| `PaymentReversalService` | Payment reversal with allocation rollback |

### HR (`app/modules/hr/services/`)
`TeacherService`, `AttendanceService`, `BiometricService`, `LeaveService`, `CollaborationService`

### Student Management (`app/modules/student_management/services/`)
Student CRUD, class history, guardian management, document management.

### Academic (`app/modules/academic/domain_services/`)
Domain services for marks computation, report card generation, grade resolution, syllabus tracking.

---

## 11. Middleware Stack

Middleware executes in this order (innermost to outermost wrapping):

| Middleware | File | Purpose |
|---|---|---|
| `RequestLoggingMiddleware` | `request_logging.py` | JSON structured request/response logging with correlation ID (`X-Request-ID`) |
| `AuthenticationMiddleware` | `auth.py` | JWT extraction, ES256/HS256 verification, `request.state` population |
| `CORSMiddleware` | `cors.py` | Configurable `ALLOWED_ORIGINS`, handles preflight |
| `SchoolContextMiddleware` | `school_context.py` | Loads school config from Redis (TTL 3600s) into `request.state.school_config`; validates school active status |
| `RateLimiterMiddleware` | `rate_limiter.py` | Token bucket per school (100 req/min general, 10/min AI, 5/min auth per IP) |
| `BodySizeLimitMiddleware` | `body_size_limit.py` | Rejects oversized request bodies before they reach handlers |

---

## 12. Configuration & Environment Variables

All settings loaded via `pydantic-settings` (`Settings` class in `app/core/config.py`). Critical secrets have **no defaults** — the app crashes on startup if missing.

### Required

| Variable | Description |
|---|---|
| `SUPABASE_URL` | Supabase project URL (`https://xxx.supabase.co`) |
| `SUPABASE_ANON_KEY` | Supabase anon/public key |
| `SUPABASE_SERVICE_ROLE_KEY` | Service role key (bypasses RLS — backend only) |
| `SUPABASE_JWT_SECRET` | JWT secret from Supabase Settings → API (≥ 32 chars) |
| `DATABASE_URL` | `postgresql+asyncpg://...` (Transaction pooler, port 6543) |
| `REDIS_URL` | `rediss://...` (Upstash TLS) |
| `GEMINI_API_KEY` | Google AI Studio API key |
| `ENCRYPTION_KEY` | 32-byte Fernet key (base64-encoded) — for PII encryption |
| `HMAC_SIGNING_SECRET` | ≥ 32 chars — for Razorpay webhook HMAC verification |

### Optional / Defaults

| Variable | Default | Description |
|---|---|---|
| `APP_ENV` | `development` | `development \| staging \| production` |
| `APP_DEBUG` | `false` | Must be `false` in production |
| `DATABASE_URL_MIGRATION` | `None` | Sync URL for Alembic (Session pooler, port 5432) |
| `DB_POOL_SIZE` | `20` | SQLAlchemy connection pool |
| `DB_MAX_OVERFLOW` | `30` | Extra connections under load |
| `GEMINI_PRIMARY_MODEL` | `gemini-2.0-flash-exp` | Primary Gemini model |
| `GEMINI_FALLBACK_MODEL` | `gemini-1.5-pro` | Fallback model |
| `R2_ACCOUNT_ID` | — | Cloudflare account ID |
| `R2_ACCESS_KEY_ID` | — | R2 S3-compatible access key |
| `R2_SECRET_ACCESS_KEY` | — | R2 S3-compatible secret |
| `R2_BUCKET_NAME` | `acadionai-files` | R2 bucket |
| `SENTRY_DSN` | `None` | Sentry project DSN (omit to disable) |
| `SMS_PROVIDER` | `msg91` | `msg91 \| fast2sms \| twilio` |
| `MSG91_API_KEY` | — | MSG91 API key |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` | `60` | General rate limit per school |
| `RATE_LIMIT_AI_REQUESTS_PER_MINUTE` | `10` | AI rate limit per school |
| `CIRCUIT_BREAKER_THRESHOLD_USD` | `50.0` | AI spend emergency shutdown |
| `DEFAULT_MONTHLY_LIMIT_USD` | `100.0` | Max AI spend per school/month |
| `KEY_ROTATION_INTERVAL_DAYS` | `90` | Fernet key rotation interval |
| `FCM_PROJECT_ID` | — | Firebase project ID for push notifications |

---

## 13. Redis & Caching

**Provider:** Upstash Redis (TLS, `rediss://` protocol, hiredis binary parser)

**Client:** `app/infrastructure/redis_client.py` — `RedisClient` wrapper with graceful fail-open on all operations (every method catches exceptions and returns safe defaults).

### Cache Key Patterns & TTLs

| Key Pattern | TTL | Purpose |
|---|---|---|
| `school:{id}:config` | 3600s (1h) | School configuration JSON |
| `user:{id}:is_active` | 1800s (30m) | Deactivation check |
| `user:{id}:role_override` | 1800s (30m) | Live role changes |
| `school:{id}:ai_used_month` | Monthly reset | Running AI spend counter (float) |
| `school:{id}:rate_limit_count` | 60s (1m) | Rate limit token bucket |
| `ip:{ip}:auth_rate_limit` | 60s (1m) | IP-based auth rate limit |
| `otp:{phone}` | `OTP_EXPIRY_MINUTES` | SHA-256 hashed OTP |
| `otp_attempts:{phone}` | 3600s (1h) | Per-phone OTP attempt counter |
| `sms_school:{id}:d` | Until midnight | Per-school daily SMS counter |
| `sms_global:d` | Until midnight | Global daily SMS cap |
| `reset:{token}` | 900s (15m) | Password reset token payload |

**Fallback behavior:** Redis failure never crashes the system. Authentication falls back to DB validation; school config is re-fetched from DB on cache miss; rate limiting is skipped gracefully.

---

## 14. AI Module

**Provider:** Google Gemini via `google-generativeai` SDK

| Setting | Value |
|---|---|
| Primary model | `gemini-2.0-flash-exp` |
| Fallback model | `gemini-1.5-pro` |
| Max retries | 3 |
| Request timeout | 60 seconds |
| Safety margin | 20% buffer on cost estimates |

### Quota Management (6-layer protection)

1. **Redis counter** `school:{id}:ai_used_month` — fast check before any AI call
2. **DB quota record** `school_ai_quotas` — source of truth
3. **Per-school rate limit** — 10 AI requests/minute
4. **Usage alert thresholds** — 80% / 90% / 95% progressive warnings
5. **Circuit breaker** — trips if $50 spent in any 5-minute window (10-minute cooldown)
6. **Monthly limit** — hard stop at `DEFAULT_MONTHLY_LIMIT_USD` ($100 default)

### AI Features

- **Nightly report generation** (worker: `report_generation.py`) — daily AI-powered school analytics
- **AI timetable generator** — frontend page at `/ai-timetable-generator`
- **AI quota API** — `GET /api/v1/core/ai/quota`, `/ai/remaining-credits`, `/ai/usage`
- **Module guard** (`app/dependencies/ai_guard.py`) — enforces school-level AI feature enablement

### Circuit Breaker

```
Constants:
  CIRCUIT_BREAKER_PANIC_THRESHOLD_USD = 50.0    # Trip threshold
  CIRCUIT_BREAKER_WINDOW_SECONDS = 300          # 5-min rolling window
  CIRCUIT_BREAKER_RECOVERY_SECONDS = 600        # 10-min cooldown
  CIRCUIT_BREAKER_FAILURE_THRESHOLD = 5         # Consecutive failures to open
  CIRCUIT_BREAKER_SUCCESS_THRESHOLD = 3         # Consecutive successes to close
```

---

## 15. Background Workers (APScheduler)

**Scheduler:** `app/workers/scheduler.py` — `AsyncIOScheduler` with **PostgreSQL job store** (persistent across Render restarts).

| Worker | File | Schedule | Purpose |
|---|---|---|---|
| `reset_monthly_quotas` | `quota_reset.py` | 1st of month, 00:00 UTC | Reset Redis AI counters + archive usage to DB |
| `check_key_rotation` | `key_rotation.py` | 1st of month, 04:00 UTC | 90-day Fernet key rotation |
| `sync_redis_to_db` | `usage_sync.py` | Every 15 minutes | Flush Redis AI usage counters to `ai_usage_records` |
| `run_partition_maintenance` | `partition_maintenance.py` | 25th of month, 02:00 UTC | PostgreSQL partition management for partitioned tables |
| `generate_nightly_reports` | `report_generation.py` | Daily, 02:00 UTC | AI-powered school reports for enabled schools |
| `generate_puc_sessions` | `puc_session_generation.py` | Configurable | PUC instructional session auto-generation |

**Deployed as a separate Render worker service** (`acadionai-worker`) running `python -m app.workers.scheduler`.

---

## 16. File Storage (Cloudflare R2)

**Provider:** Cloudflare R2 (S3-compatible, boto3 sync calls offloaded via `asyncio.to_thread`)

### Bucket Organization

All paths are automatically prefixed with `school-{school_id}/` enforcing multi-tenant isolation at the storage level:

```
school-{id}/
├── student-photos/{student_id}.jpg
├── documents/{document_type}/{filename}
├── exports/{export_type}/{timestamp}.csv
├── invoices/{year}/{month}/{invoice_id}.pdf
└── certificates/{student_id}/{cert_type}.pdf
```

### StorageClient API (`app/infrastructure/storage_client.py`)

| Method | Purpose |
|---|---|
| `upload_file(file_data, file_path, content_type, school_id)` | Upload with size/MIME validation + school isolation |
| `download_file(file_path, school_id)` | Download with school ownership verification |
| `delete_file(file_path, school_id)` | Admin-only deletion |
| `list_files(prefix, school_id)` | List objects scoped to school prefix |
| `generate_presigned_url(file_path, school_id, expires_in)` | Temporary signed URL for frontend |
| `get_file_metadata(file_path, school_id)` | Size, content-type, last-modified |

**Security:** Frontend never receives R2 credentials. All file access is via presigned URLs with configurable TTL.

---

## 17. Finance Module & Razorpay

The finance module is treated as a **financial system** with atomic operations, not a CRUD module.

### Razorpay 3-Phase Online Payment Flow

```
Phase 1 — Order Creation:
  POST /api/v1/finance/payments/razorpay/create-order
  → RazorpayService.create_order(invoice)
  → Decrypt school's Razorpay credentials from DB (Fernet)
  → POST https://api.razorpay.com/v1/orders
  → Store gateway_order_id on invoice
  → Return {order_id, amount_paise, currency, key_id} to frontend

Phase 2 — Client Confirmation:
  POST /api/v1/finance/payments/razorpay/confirm
  → RazorpayService.verify_signature(order_id, payment_id, signature)
  → HMAC-SHA256 verification
  → If invalid: PaymentSignatureInvalidError (400)
  → If valid: mark payment pending_webhook

Phase 3 — Webhook (Razorpay → backend async):
  POST /api/v1/finance/webhooks/razorpay  (NO JWT)
  → HMAC-SHA256 webhook body verification
  → RazorpayWebhookService.process_payment_captured()
  → Idempotent: skip if payment already recorded
  → record_online_payment() → allocate → update invoice status → commit
```

### Offline Payment Flow (Cash/NEFT/Cheque/DD/UPI)

1. Validate invoice is `issued`/`partial` and amount ≤ `balance_due`
2. If `cash_at_school` channel → generate sequential receipt number (`SELECT FOR UPDATE` on sequence)
3. Insert `Payment` (is_offline=True)
4. `allocate_payment_to_invoice()` — inserts `PaymentAllocation`, atomically increments `amount_paid`
5. `session.refresh(invoice, ["balance_due"])` — critical: `balance_due` is a DB computed column
6. `invoice.invalidate_pdf_cache()` — marks PDF for regeneration
7. Update invoice status: `issued → partial → paid`
8. `session.commit()`

### Financial Invariants

- `balance_due` is NEVER assigned directly — it is a PostgreSQL computed column
- Always `refresh(invoice, ["balance_due"])` after any `amount_paid` change
- No float in financial math — `Decimal` everywhere
- Never hard-delete payments — use `is_voided=True` for corrections
- Razorpay credentials are stored Fernet-encrypted, decrypted per-call, and never logged

---

## 18. Frontend (Next.js)

**Path:** `frontend/web-app/`

| Tech | Version |
|---|---|
| Next.js | 16.2.2 |
| React | 19.2.4 |
| TypeScript | Yes |
| UI | shadcn/ui + Radix UI + Tailwind CSS |
| State | Redux Toolkit + Zustand |
| Charts | Recharts 3.8.0 |
| Forms | react-hook-form + Zod 4 |
| HTTP | axios |

### Route Structure (`frontend/web-app/src/app/`)

| Route | Purpose |
|---|---|
| `/(auth)` | Login, forgot-password, verify-otp, reset-password |
| `/(main)/dashboard` | School dashboard with stats and charts |
| `/(main)/academics` | Academic management (classes, subjects, exams, marks) |
| `/(main)/students` | Student directory and profiles |
| `/(main)/hr` | HR — teacher management, attendance |
| `/(main)/finance` | Fee management, invoices, payments, reports |
| `/(main)/communication` | Announcements and support tickets |
| `/(main)/ai-timetable-generator` | AI-powered timetable generation |
| `/(main)/announcements` | School announcements |
| `/(main)/profile` | User profile management |
| `/(main)/media` | Media and documents |
| `/(main)/events` | School events |
| `/(main)/messages` | Internal messaging |

---

## 19. Mobile Apps (Flutter)

Three Flutter apps in `apps/`:

| App | Path | Target Users |
|---|---|---|
| **Parents App** | `apps/parents_app/` | Parents — student tracking, fee payments, announcements |
| **Teachers App** | `apps/teachers_app/` | Teachers — attendance, marks, assignments, timetable |
| **Unified App** | `apps/unified_app/` | Combined app with role-based UI switching |

Each app follows standard Flutter project structure: `lib/`, `android/`, `ios/`, `pubspec.yaml`.

---

## 20. Database Migrations (Supabase)

**56 migration files** in `supabase/migrations/` — SQL-first, applied via Supabase CLI.

Key migrations:

| Migration | Purpose |
|---|---|
| `20260208200310_remote_schema.sql` | Initial schema |
| `20260208203109_create_app_roles.sql` | Role definitions |
| `20260221160000_handle_new_user_trigger_and_jwt_hook.sql` | `custom_access_token_hook()` — injects `school_id` + `app_role` into JWT; `handle_new_user` trigger creates profile on signup |
| `20260222120000_role_model_alignment.sql` | Role model normalization |
| `20260225120000_fix_rls_after_admin_access_drop.sql` | RLS policy fixes |
| `20260226000000_auto_assign_role_on_profile_create.sql` | Auto role assignment trigger |
| Finance migrations | RLS policies on all finance tables |

Alembic (`backend/alembic/`) is present for schema patches but the primary migration source is `supabase/migrations/`.

---

## 21. Tests

**Framework:** pytest 9.0.2 + pytest-asyncio (session-scoped event loop)

**Structure:**

```
backend/tests/
├── conftest.py               # DB session, app fixtures
├── fixtures/                 # Shared test fixtures
├── unit/                     # Unit tests (no DB)
│   ├── conftest.py
│   ├── hr/
│   ├── student/
│   ├── test_auth/
│   ├── test_db_session.py
│   ├── test_dependencies/
│   ├── test_infrastructure/
│   ├── test_middleware/
│   ├── test_services/
│   └── test_workers/
└── integration/              # Integration tests (real DB)
    ├── conftest.py
    ├── test_connectivity.py  # DB + Redis connectivity
    └── test_fcm.py           # FCM notification test
```

**Rules:**
- Repository tests: real async DB session from `conftest.py` fixture
- Service tests: mock repository layer (no DB hit)
- Endpoint tests: `httpx.AsyncClient` with app fixture
- Every test: `async def test_*()`
- Fixtures in `conftest.py` only

**Run tests:**

```bash
cd backend
pytest tests/ -v --tb=short
```

---

## 22. School Ingestion CLI

**Path:** `school_ingestion/`

A **standalone, autonomous, idempotent** CLI tool for bulk-provisioning a school from Excel files into Supabase. Completely independent of the backend server — runs locally against Supabase directly.

### 11-Phase Pipeline

| Phase | Name | Action |
|---|---|---|
| 0 | Verify Seeds | Check seed tables are populated |
| 1 | School + Academic Year | Upsert school and academic year |
| 2 | Subjects | Upsert subject catalog |
| 3 | Teachers | Create Supabase Auth users + profiles for all staff |
| 4 | Classes | Upsert class+section combinations |
| 5 | Class-Subject Mapping | Link subjects to classes with teacher assignments |
| 6 | Students | Bulk upsert students (batches of 50) |
| 7 | Exams | Upsert exam definitions |
| 8 | Fee Structure | Fee terms + components |
| 9 | Discounts | Student-level discount records |
| 10 | Holidays | School holiday calendar |

### Usage

```bash
cd school_ingestion
pip install -r requirements.txt

# Configure .env with: SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, DATABASE_URL, ADMIN_UUID

# Full ingestion
python run.py --academic data/academic.xlsx --financial data/financial.xlsx

# Force re-run (skip SHA-256 duplicate check)
python run.py --academic data/academic.xlsx --force

# Exit codes: 0 = success, 1 = errors
```

### Idempotency

SHA-256 hash of the Excel file is stored in `school_settings`. Re-running the same file is a no-op unless `--force` is passed. All SQL uses `INSERT ... ON CONFLICT DO NOTHING` or `UPDATE WHERE`.

---

## 23. Deployment (Render + Docker)

### Docker — Multi-stage build (`backend/Dockerfile`)

```
Stage 1 (base): python:3.11-slim
Stage 2 (dependencies): pip install -r requirements.txt
Stage 3 (application): copy app code, non-root user, EXPOSE 8000

CMD: uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2 --loop uvloop --http httptools
HEALTHCHECK: httpx.get('http://localhost:8000/api/v1/health')
```

### Render Blueprint (`render.yaml`)

Two services:

| Service | Type | Spec | Purpose |
|---|---|---|---|
| `acadionai-api` | Web | Starter (0.5 CPU / 512MB RAM) | FastAPI API server |
| `acadionai-worker` | Worker | Starter | APScheduler background jobs (`python -m app.workers.scheduler`) |

Both services use the same Docker image from `./backend/Dockerfile`, region `oregon`, branch `main`.

### Environment Variable Groups (Render)

- `supabase-credentials` — DATABASE_URL, SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY, SUPABASE_JWT_SECRET
- `upstash-credentials` — REDIS_URL
- `ai-credentials` — GEMINI_API_KEY / OPENROUTER_API_KEY
- `security-keys` — ENCRYPTION_KEY, HMAC_SIGNING_SECRET
- `monitoring` — SENTRY_DSN

---

## 24. Security Design

### PII Encryption (`app/infrastructure/encryption.py`)

**Algorithm:** Fernet (AES-128-CBC + HMAC-SHA256)  
**Key management:** 32-byte key from `ENCRYPTION_KEY` env var, rotated every 90 days  
**Encrypted fields:**
- `profiles.aadhaar_number` (UIDAI regulatory requirement)
- `schools.razorpay_key_id_encrypted`, `schools.razorpay_key_secret_encrypted` (PCI-DSS)
- `service_api_keys.encrypted_key`

Decrypted values are **never logged** — only metadata is emitted.

### OTP Store (`app/infrastructure/otp_store.py`)

- OTPs stored as **SHA-256 hash**, never plaintext
- 3-tier rate limiting: per-phone (5/hour), per-school (500/day), global (10,000/day)
- GETDEL atomicity — OTP consumed on first verification

### Rate Limiting

Token bucket algorithm via Redis atomic INCR:
- General API: 100 requests/minute per school
- AI endpoints: 10 requests/minute per school
- Auth endpoints: 5 requests/minute per IP

### HMAC Webhook Verification

Razorpay webhooks verified via `HMAC-SHA256(body, HMAC_SIGNING_SECRET)` — no JWT required on webhook endpoints.

### Additional Controls

- `BodySizeLimitMiddleware` — rejects oversized requests before deserialization
- Non-root Docker user (`appuser`)
- DB connection pool recycling (1800s) — prevents stale connections
- Supabase RLS as defense-in-depth layer independent of application code

---

## 25. Error Handling

All errors use the `AcadionAIException` hierarchy (`app/core/exceptions.py`). Every exception carries an HTTP status code, machine-readable `error_code`, user-safe message, and a `details` dict for logging (never exposed to clients).

### Exception Hierarchy

```
AcadionAIException (base)
├── AuthenticationError (401)
│   ├── InvalidTokenError           INVALID_TOKEN
│   └── TokenExpiredError           TOKEN_EXPIRED
├── AuthorizationError (403)
│   ├── UnauthorizedSchoolAccessError  UNAUTHORIZED_SCHOOL_ACCESS
│   └── InsufficientPermissionsError   INSUFFICIENT_PERMISSIONS
├── ModuleNotEnabledError (403)     MODULE_NOT_ENABLED
├── FeatureNotEnabledError (403)    FEATURE_NOT_ENABLED
├── SchoolSuspendedError (403)      SCHOOL_SUSPENDED
├── QuotaExceededError (402)        QUOTA_EXCEEDED
├── RateLimitExceededError (429)    RATE_LIMIT_EXCEEDED
├── CircuitBreakerOpenError (503)   CIRCUIT_BREAKER_OPEN
├── ResourceNotFoundError (404)     RESOURCE_NOT_FOUND
│   ├── SchoolNotFoundError
│   ├── StudentNotFoundError
│   └── TeacherNotFoundError
├── InvalidDataError (422)          INVALID_DATA
├── DuplicateResourceError (409)    DUPLICATE_RESOURCE
├── ExternalServiceError (502)      EXTERNAL_SERVICE_ERROR
├── DatabaseError (500)             DATABASE_ERROR
├── CacheError (500)                CACHE_ERROR
├── EncryptionError (500)           ENCRYPTION_ERROR
├── PaymentWebhookVerificationError (400)  PAYMENT_WEBHOOK_VERIFICATION_FAILED
└── AuditLogError (500)             AUDIT_LOG_ERROR
```

### Error Response Format

```json
{
  "error": "QUOTA_EXCEEDED",
  "message": "Monthly AI quota exceeded. Used: $95.00, Limit: $100.00",
  "status_code": 402,
  "timestamp": "2026-07-01T07:20:00.000000+00:00"
}
```

Internal `details` (e.g. raw SQL errors, stack traces) are logged with full context (`school_id`, `request_id`, `user_id`) but **never included in API responses**.

---

## 26. Local Development

### Prerequisites

- Python 3.11+
- A Supabase project (free tier works)
- Upstash Redis instance
- Cloudflare R2 bucket (optional for local dev)
- Google AI Studio API key (for AI features)

### Setup

```bash
# 1. Clone and enter backend
cd backend

# 2. Create virtual environment
python -m venv venv && source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Create .env file
cp .env.example .env
# Fill in: SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY,
#          SUPABASE_JWT_SECRET, DATABASE_URL, REDIS_URL, GEMINI_API_KEY,
#          ENCRYPTION_KEY, HMAC_SIGNING_SECRET

# 5. Apply Supabase migrations
# In Supabase dashboard → SQL Editor, run each file in supabase/migrations/ in order

# 6. Start development server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# API docs available at:
# http://localhost:8000/docs  (Swagger UI)
# http://localhost:8000/redoc (ReDoc)
```

### Frontend Setup

```bash
cd frontend/web-app
pnpm install
pnpm dev
# Runs at http://localhost:3000
```

### School Ingestion

```bash
cd school_ingestion
pip install -r requirements.txt
# Configure .env, then:
python run.py --academic data/academic.xlsx --financial data/financial.xlsx
```

### Running Tests

```bash
cd backend
pytest tests/unit/ -v           # Unit tests (no DB required)
pytest tests/integration/ -v    # Integration tests (requires live DB + Redis)
```

---

## License

Proprietary — All rights reserved.

---

*Built with FastAPI · SQLAlchemy 2.0 · Supabase · Upstash Redis · Cloudflare R2 · Google Gemini · Razorpay · Render*
