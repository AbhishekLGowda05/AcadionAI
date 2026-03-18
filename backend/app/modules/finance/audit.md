# AcadionAI — Finance Module: Developer Handoff & Audit Report

> **Document type:** Internal Engineering Handoff  
> **Last updated:** March 2026  
> **Written by:** Lead Backend Architect  
> **Intended reader:** Backend developer taking over Sprints 2–9 of the Finance Module  
> **Classification:** Internal — Not for external distribution

---

## Table of Contents

1. [What This Document Is](#1-what-this-document-is)
2. [The Big Picture — What Are We Building](#2-the-big-picture--what-are-we-building)
3. [The Domain Model — Read This First](#3-the-domain-model--read-this-first)
4. [What Has Been Completed](#4-what-has-been-completed)
5. [Database — Migrations Applied](#5-database--migrations-applied)
6. [ORM Models — What Was Built and Why](#6-orm-models--what-was-built-and-why)
7. [Pydantic Schemas — What Was Built and Why](#7-pydantic-schemas--what-was-built-and-why)
8. [Your Responsibility From Here](#8-your-responsibility-from-here)
9. [Sprint-by-Sprint Breakdown](#9-sprint-by-sprint-breakdown)
10. [Critical Architecture Rules — Never Break These](#10-critical-architecture-rules--never-break-these)
11. [The Invoice Generation Engine — Full Specification](#11-the-invoice-generation-engine--full-specification)
12. [The Payment Flow — Online and Offline](#12-the-payment-flow--online-and-offline)
13. [The Razorpay Webhook — The Safety Net](#13-the-razorpay-webhook--the-safety-net)
14. [Transport Zone Resolution — How Invoice Engine Resolves Amounts](#14-transport-zone-resolution--how-invoice-engine-resolves-amounts)
15. [Reports Catalogue](#15-reports-catalogue)
16. [Key Utilities Already in the Codebase](#16-key-utilities-already-in-the-codebase)
17. [Risk Flags — Things That Will Bite You](#17-risk-flags--things-that-will-bite-you)
18. [File and Directory Map](#18-file-and-directory-map)
19. [Pre-Start Verification Checklist](#19-pre-start-verification-checklist)

---

## 1. What This Document Is

This is the complete engineering handoff document for the AcadionAI Finance Module. It captures:

- Everything that has already been designed, decided, and built
- The architectural reasoning behind every decision
- Your exact responsibilities from Sprint 2 onwards
- Every critical rule, risk, and gotcha documented in one place

**The original architecture plan (`AcadionAI_Finance_Module_Plan.docx`) remains the master design reference.** This document is its operational translation — what got built, how, and what you need to build next.

If anything in this document contradicts the architecture plan document, the architecture plan takes precedence and the discrepancy should be flagged immediately.

---

## 2. The Big Picture — What Are We Building

AcadionAI is a multi-tenant SaaS school ERP for Indian private schools (CBSE, ICSE, State Board). The Finance Module is the most critical module in the system — it handles:

- **Fee structure configuration** per school, per academic year, per class, per student gender/segment
- **Invoice generation** — individual and bulk — with full GST breakdown, discounts, and transport zone pricing
- **Payment recording** — both online (Razorpay) and offline (cash/cheque/NEFT/UPI)
- **Late fee computation and application** via a nightly APScheduler cron
- **Daily expense vouchers** with async principal approval via FCM push
- **PDF generation** — invoices, receipts, and voucher PDFs via WeasyPrint + Jinja2, cached in Cloudflare R2
- **Tally export** — Phase 1 Excel/CSV, Phase 2 XML push (future)
- **20+ financial reports** — fee collection, outstanding balances, demand summary, concession reports, Tally-compatible exports

The backend is **FastAPI + SQLAlchemy 2.0 (async) + Supabase (PostgreSQL 15)**. File storage is **Cloudflare R2**. The app is hosted on Render. Redis (Upstash) is used for caching and rate limiting.

**Multi-tenancy is enforced at three layers simultaneously:**
1. `school_id` filter in every SQLAlchemy query (app layer)
2. `SchoolIsolatedMixin` on every ORM model (ORM layer)
3. Supabase RLS policies on every table (DB layer)

Never trust user input for `school_id`. It always comes from the verified JWT.

---

## 3. The Domain Model — Read This First

The finance module is built on a **strict 6-level hierarchy**. Understand this before touching any code.

```
L1  FeeComponent      — Atomic fee item. e.g., "Tuition Fee", "Transport Fee", "Uniform Fee (Boys)"
     │                   Each has: gst_rate, frequency (annual/per_term/one_time),
     │                   is_zone_priced, is_tally_reportable, tally_ledger_name
     │
L2  FeeTemplate       — Named collection of components with per-component amounts.
     │                   e.g., "Class 5 Boys 2025-26", "High School Hosteller"
     │                   One template per (school, academic_year, segment).
     │
L3  ClassFeeAssignment — Maps a template to (class_id + segment + academic_year_id).
     │                    UNIQUE(class_id, segment, academic_year_id).
     │                    Replaces the broken old class_fee_structure table.
     │                    A class CAN have multiple assignments (one per segment).
     │
L4  FeeTerm           — Billing period within the academic year.
     │                   e.g., "Term 1 (April–June)", "Term 2 (July–September)"
     │                   Each has a due_date, grace_days, term_number.
     │                   term_number=1 is where annual-frequency components are charged.
     │
L5  Invoice           — Generated per student per fee term.
     │                   invoice_number = {SCHOOL_CODE}/{YEAR}/{PADDED_SEQ}
     │                   idempotency_key = "{school_id}:{student_id}:{fee_term_id}"
     │                   Contains: subtotal, tax_total, discount_total, late_fee_applied,
     │                   total_amount, amount_paid, balance_due (DB COMPUTED COLUMN).
     │
L6  Payment           — Financial transaction against one or more invoices.
                         Linked via payment_allocations (one payment → many invoices/components).
                         Can be online (Razorpay) or offline (cash/NEFT/cheque/DD/UPI).
```

### Why Boys/Girls templates matter

The original `class_fee_structure` had `UNIQUE(class_id)` — one template per class. This is wrong for Indian schools. A real school (Brain Center, Blossoms) charges different fees for boys vs girls because uniform costs differ. The new `class_fee_assignments` table uses a `segment` ENUM (`all`, `boys`, `girls`, `hosteller`, `day_scholar`, `other`) and allows multiple templates per class. **The old table still exists for backward compat but is deprecated** — all new code uses `class_fee_assignments`.

---

## 4. What Has Been Completed

The following work has been **fully completed and merged**. Do not redo any of this.

### 4.1 Database Migrations (7 files — all executed on production)

| File | Status | What It Does |
|------|--------|--------------|
| `20260315090000_finance_module_enums.sql` | ✅ Applied | 14 PostgreSQL ENUM types |
| `20260315100000_finance_module_fee_structure.sql` | ✅ Applied | school_code, fee_components extensions, fee_template_components extensions, class_fee_assignments (new), class_fee_structure deprecated |
| `20260315110000_finance_module_payment_policy_discounts.sql` | ✅ Applied | fee_payment_policies, student_fee_overrides, discounts extensions, student_fee_discounts extensions, tally_ledger_mappings |
| `20260315120000_finance_module_invoices.sql` | ✅ Applied (fixed) | invoices.status → ENUM, invoice columns, invoice_items GST columns, receipt_book_sequences, invoice_number_sequences, generate_invoice_number() function, invoice_pdf_templates |
| `20260315130000_finance_module_expense_vouchers.sql` | ✅ Applied | expense_categories, voucher_number_sequences, generate_voucher_number() function, expense_vouchers |
| `20260315140000_finance_module_payments_late_fees.sql` | ✅ Applied | payments extensions, payment_allocations extensions, fee_late_fee_log, fee_terms extensions, transport_fee_zones, transport_stops.fee_zone_id, student_transport_fee_zone_log |
| `20260315150000_finance_module_rls_and_indexes.sql` | ✅ Applied | RLS policies, performance indexes, v_student_fee_summary view, v_invoice_component_breakdown view, v_transport_zone_pricing view |

> **Important:** All 7 migrations are also copied to the `supabase/migrations/` folder in the repository.

### 4.2 ORM Models (9 files — Sprint 1 complete)

Location: `app/modules/finance/models/`

| File | Models |
|------|--------|
| `__init__.py` | Barrel imports — registers all finance models with SQLAlchemy mapper |
| `fee_structure.py` | `FeeComponent`, `FeeTerm`, `FeeTemplate`, `FeeTemplateComponent`, `ClassFeeAssignment`, `FeePaymentPolicy` |
| `discount.py` | `Discount`, `StudentFeeDiscount`, `StudentFeeOverride` |
| `invoice.py` | `InvoiceNumberSequence`, `InvoicePdfTemplate`, `Invoice`, `InvoiceItem`, `InvoiceAppliedDiscount` |
| `payment.py` | `ReceiptBookSequence`, `Payment`, `PaymentAllocation` |
| `transport_zone.py` | `TransportFeeZone`, `StudentTransportFeeZoneLog` |
| `voucher.py` | `ExpenseCategory`, `VoucherNumberSequence`, `ExpenseVoucher` |
| `late_fee.py` | `FeeLateFeeLog` |
| `tally.py` | `TallyLedgerMapping` |

### 4.3 Pydantic Schemas (12 files — Sprint 1 complete)

Location: `app/modules/finance/` (enums.py) and `app/modules/finance/schemas/`

| File | Contents |
|------|----------|
| `enums.py` | 14 Python `str, Enum` classes mirroring all PostgreSQL ENUMs exactly |
| `schemas/base.py` | `BaseSchema` (root Pydantic class), `PaginatedResponse[T]` |
| `schemas/fee_structure.py` | Create/Update/Response schemas for all fee structure entities |
| `schemas/discount.py` | Create/Update/Response for Discount, StudentFeeDiscount, StudentFeeOverride |
| `schemas/invoice.py` | Generate request, bulk generate request/response, invoice response shapes |
| `schemas/payment.py` | Offline payment, Razorpay order/confirm, payment response shapes |
| `schemas/transport_zone.py` | Zone create/update/response, stop assignment, zone log response |
| `schemas/voucher.py` | Category and voucher create/update/response, approval request |
| `schemas/late_fee.py` | Late fee log response, waive request |
| `schemas/tally.py` | Tally ledger mapping create/update/response |
| `schemas/reports.py` | Filter schemas + lightweight summary response shapes for all 8 reports |
| `schemas/__init__.py` | Barrel exports — import all schemas from here |

---

## 5. Database — Migrations Applied

### 5.1 The 14 Finance PostgreSQL ENUMs

These ENUM types exist in the `public` schema. When you use them in SQLAlchemy, **always use `create_type=False`** — they already exist and SQLAlchemy must not try to CREATE TYPE.

| ENUM Name | Values |
|-----------|--------|
| `class_fee_segment` | `all`, `boys`, `girls`, `hosteller`, `day_scholar`, `other` |
| `fee_component_frequency` | `per_term`, `annual`, `one_time` |
| `fee_discount_scope` | `template`, `component` |
| `fee_gst_type` | `none`, `cgst_sgst`, `igst` |
| `fee_late_fee_type` | `flat_per_day`, `pct_per_month`, `none` |
| `fee_override_type` | `remove`, `amount_override` |
| `fee_partial_allocation_method` | `school_choice`, `fifo_priority`, `pro_rata` |
| `fee_payment_mode` | `term_based`, `annual_upfront`, `flexible` |
| `invoice_status_type` | `draft`, `issued`, `partial`, `paid`, `overdue`, `cancelled` |
| `late_fee_log_status` | `pending`, `applied`, `waived` |
| `payment_channel_type` | `online_razorpay`, `cash_at_school`, `neft_rtgs`, `cheque_at_school`, `dd_at_school`, `upi_at_school`, `card_at_school`, `other_offline` |
| `expense_voucher_status` | `pending`, `approved`, `rejected` |
| `pdf_template_type` | `invoice`, `receipt`, `voucher` |
| `tally_voucher_type` | `receipt`, `payment`, `contra`, `journal` |

### 5.2 Key DB Functions

These PostgreSQL functions exist on production. Call them from Python via `sqlalchemy.text()`:

```sql
-- Generate next invoice number (call within the same transaction as INSERT)
SELECT generate_invoice_number(:school_id, :academic_year_id);
-- Returns: "DPS/2025-26/000042"

-- Generate next voucher number
SELECT generate_voucher_number(:school_id, :academic_year_id, :prefix);
-- Returns: "EXP/2025-26/000017"
```

### 5.3 Key DB Views

These views already exist. Use them in repositories — do not rewrite their logic in Python.

| View | Purpose |
|------|---------|
| `v_student_fee_summary` | Full-year fee position per student. Maps to `StudentFeeSummaryResponse`. |
| `v_invoice_component_breakdown` | Flattened invoice lines with component metadata. Used by Tally export. |
| `v_transport_zone_pricing` | Resolves a student's transport zone amount for invoice generation. Query: `WHERE student_id=? AND academic_year_id=?` |

### 5.4 Critical Column: `invoices.balance_due`

This is a `GENERATED ALWAYS AS (total_amount - amount_paid) STORED` column in PostgreSQL. It is mapped in SQLAlchemy as `Computed(...)`. **Never assign to it in Python.** After any `amount_paid` change, call:

```python
await session.refresh(invoice, ["balance_due"])
```

If you skip this, your Python object has the old value while the DB has the correct one.

---

## 6. ORM Models — What Was Built and Why

### 6.1 Base Pattern

Every finance model that holds school-specific data uses:

```python
class SomeModel(Base, SchoolIsolatedMixin, TimestampMixin):
    __tablename__ = "table_name"
```

- `Base` — SQLAlchemy declarative base with constraint naming convention
- `SchoolIsolatedMixin` — Adds `school_id` column. Always sourced from JWT. Never from user input.
- `TimestampMixin` — Adds `created_at` + `updated_at` with `server_default=func.now()`

Tables without `updated_at` (e.g., `FeeTerm`, `FeeLateFeeLog`) declare their own `created_at` inline without `TimestampMixin`.

### 6.2 ENUM Columns

All ENUM columns use `create_type=False`:

```python
status = Column(
    Enum("draft", "issued", "partial", "paid", "overdue", "cancelled",
         name="invoice_status_type",
         create_type=False),   # ← CRITICAL — ENUM already exists in DB
    nullable=False,
    server_default="draft",
)
```

### 6.3 Important Model Properties

Each model that has a status ENUM exposes:

```python
@property
def is_terminal(self) -> bool:
    return self.status in ("paid", "cancelled")  # Invoice example
```

**Never mutate a terminal record.** Services must check `is_terminal` before any write and raise the appropriate domain exception.

### 6.4 The `balance_due` Computed Column

In `invoice.py`:

```python
balance_due = Column(
    Numeric(12, 2),
    Computed("total_amount - amount_paid", persisted=True),
    nullable=True,
)
```

After payment allocation:

```python
# In PaymentService, after updating amount_paid:
await session.flush()
await session.refresh(invoice, ["balance_due"])
# Now invoice.balance_due is accurate
```

### 6.5 Relationship Loading Strategy

| Relationship | Loading | Reason |
|---|---|---|
| `Invoice.items` | `lazy="selectin"` | Items always needed when loading an invoice |
| `FeeTemplate.template_components` | `lazy="selectin"` | Components always needed with template |
| `FeeTemplateComponent.component` | `lazy="selectin"` | Component details always needed with line |
| Everything else | `lazy="select"` | Explicit, on-demand loading |

Never use `lazy="joined"` on large tables — it causes N+1 cartesian joins at scale.

---

## 7. Pydantic Schemas — What Was Built and Why

### 7.1 BaseSchema

All schemas inherit from `BaseSchema`:

```python
class BaseSchema(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,      # ORM mode
        populate_by_name=True,
        use_enum_values=True,      # serialises "paid" not InvoiceStatus.PAID
        str_strip_whitespace=True,
        json_encoders={
            Decimal: str,           # prevents float precision loss in JSON
            dt.datetime: lambda v: v.isoformat(),
        },
    )
```

**Why `use_enum_values=True`?** Without it, your JSON response contains `"PAID"` (enum object repr) instead of `"paid"` (the DB value). The frontend would break.

**Why `Decimal: str`?** Without it, `Decimal("1234.56")` becomes `1234.5600000001` in JSON due to floating-point representation. Indian finance amounts must be exact.

### 7.2 PaginatedResponse

All list endpoints return:

```python
PaginatedResponse[InvoiceListResponse]
# Shape: { "total": 120, "limit": 20, "offset": 40, "items": [...] }
```

This matches the existing `get_pagination_params()` pagination contract in `app/core/pagination.py`. The fields are `total`, `limit`, `offset`, `items` — not `data`, `page`, `page_size`. Do not deviate from this shape.

### 7.3 Decimal Precision

Every monetary field:

```python
amount: Decimal = Field(..., gt=Decimal("0"), max_digits=12, decimal_places=2)
```

- `max_digits=12` — matches `NUMERIC(12,2)` in the DB
- `decimal_places=2` — enforces ₹1234.56 precision
- `gt=Decimal("0")` for amounts that must be positive; `ge=Decimal("0")` for amounts that can be zero (e.g., override_amount)

**Never use `float` anywhere in the financial calculation chain.**

### 7.4 Schemas Are NOT Validation for Service Logic

Schemas validate the **shape and type** of request data. **Business rule validation lives in services**, not schemas. For example:

- Schema validates: `override_amount >= 0` (type rule)
- Service validates: `override_type='amount_override'` means the component actually exists in this student's template (business rule)

### 7.5 Denormalised Fields on Response Schemas

Many response schemas have optional denormalised fields:

```python
class InvoiceListResponse(BaseSchema):
    ...
    student_name: str | None = None      # populated via join in repo
    class_name: str | None = None        # populated via join in repo
```

These are `None` by default. Your repositories must populate them when you do a joined query. If you return a plain ORM object without joining, they'll be `None` — that's fine for some endpoints (detail view can do a separate query) but not for list views.

---

## 8. Your Responsibility From Here

Sprint 1 (Models + Schemas) is **complete**. You are taking over from **Sprint 2** onwards.

### Summary of What You Build

| Sprint | Weeks | What You Deliver |
|--------|-------|-----------------|
| **S2** | Week 3 | All 9 repository files |
| **S3** | Weeks 4–5 | FeeStructureService + transport zone service + fee terms. CRUD endpoints live. |
| **S4** | Weeks 6–7 | `InvoiceGenerationService` — the critical engine. 100% unit test coverage before opening endpoint. |
| **S5** | Weeks 8–9 | `RazorpayService` + `PaymentService` (offline + online). Full payment flow in Razorpay test mode. |
| **S6** | Week 10 | `DiscountService`, overrides endpoints, `LateFeeService` + APScheduler cron. |
| **S7** | Week 11 | `PDFService` (WeasyPrint + R2). `VoucherService`. FCM notifications. |
| **S8** | Week 12 | `ReportService` + all 8 report endpoints. `TallyExportService`. |
| **S9** | Week 13 | Integration test: full fee cycle end-to-end. Security audit. Performance test with 500 students. |

---

## 9. Sprint-by-Sprint Breakdown

### Sprint 2 — Repositories

Create `app/modules/finance/repositories/`. All repositories extend `BaseRepository[ModelT]` from `app/db/base_repository.py`. Only add methods NOT covered by the base class (get, list, exists, count, create, update, delete, bulk_create are already there).

**Required files:**

```
fee_structure_repo.py
invoice_repo.py          ← most critical methods here
payment_repo.py
discount_repo.py
transport_zone_repo.py
voucher_repo.py
late_fee_repo.py
tally_repo.py
report_repo.py           ← read-only, no BaseRepository inheritance
```

**Critical repository methods that MUST be implemented (InvoiceRepository):**

```python
async def get_by_idempotency_key(session, key: str) -> Invoice | None
async def get_with_items(session, invoice_id: int, school_id: int) -> Invoice
async def bulk_get_for_class(session, class_id, fee_term_id, school_id) -> list[Invoice]
async def mark_pdf_generated(session, invoice_id: int, r2_key: str) -> None
async def invalidate_pdf(session, invoice_id: int) -> None
async def get_outstanding(session, school_id, academic_year_id, filters) -> list[Invoice]
```

**Critical repository methods (PaymentRepository):**

```python
async def get_next_receipt_number(session, school_id, academic_year_id) -> str
    # Uses SELECT ... FOR UPDATE on receipt_book_sequences
async def get_payments_for_invoice(session, invoice_id) -> list[Payment]
async def get_unallocated_amount(session, payment_id) -> Decimal
```

**Critical repository method (InvoiceNumberSequenceRepository):**

```python
async def next_invoice_number(session, school_id, academic_year_id) -> str
    # Calls generate_invoice_number() DB function via text()
    # MUST be called inside the same transaction as Invoice INSERT
```

**ReportRepository** does NOT extend `BaseRepository`. It contains only read-only queries against the views (`v_student_fee_summary`, `v_invoice_component_breakdown`) and aggregate queries for reports. Return typed dataclasses or Pydantic models — never raw dicts.

### Sprint 3 — FeeStructureService

**Important business rules to enforce:**

1. When a `FeeTemplate` amount changes → all DRAFT invoices referencing it must be flagged for regeneration
2. When a `ClassFeeAssignment` is created → validate no conflicting issued invoice exists for same term with different template
3. When `is_zone_priced=True` on a `FeeComponent` → validate `component_type == 'transport'` (raise `ComponentTypeMismatchError`)
4. `FeePaymentPolicy` is **immutable** once any issued invoice exists for that school+year (raise `PolicyLockedError`)

### Sprint 4 — Invoice Generation Engine

**This is the highest-risk sprint.** Do not open any endpoint until unit tests reach 100% coverage of the calculation engine.

See Section 11 for the full specification.

### Sprint 5 — Razorpay + Payment Service

See Section 12 for the payment flow specification.  
See Section 13 for the webhook specification.

**CRITICAL:** The webhook endpoint at `POST /api/v1/finance/webhooks/razorpay` must:
- Have **NO JWT authentication** (Razorpay cannot pass a JWT)
- Authenticate via **HMAC-SHA256 signature** in `X-Razorpay-Signature` header
- Read raw body with `await request.body()` **BEFORE** any JSON parsing
- Store every webhook in `gateway_webhook_events` FIRST, return `200` immediately, process async

### Sprint 6 — Discounts, Overrides, Late Fees

**APScheduler late fee cron:**

```python
@scheduler.scheduled_job("cron", hour=2, minute=0, id="nightly_late_fee_computation")
async def compute_late_fees_nightly():
    # Query all invoices WHERE status IN ('issued', 'partial', 'overdue')
    #   AND due_date < today()
    # For each: check if FeeLateFeeLog already exists for today (idempotent)
    # Insert FeeLateFeeLog with status='pending'
    # Do NOT apply to invoice — accountant applies manually
```

### Sprint 7 — PDF Service + Voucher Service

**PDF generation is synchronous (WeasyPrint) — wrap in executor:**

```python
import asyncio
from functools import partial

async def generate_pdf(html: str) -> bytes:
    loop = asyncio.get_event_loop()
    func = partial(weasyprint.HTML(string=html).write_pdf)
    return await loop.run_in_executor(None, func)
```

**R2 key patterns for finance PDFs:**

```
invoices/{school_id}/{academic_year_label}/{term_id}/{invoice_number}.pdf
receipts/{school_id}/{academic_year_label}/{receipt_number}.pdf
vouchers/{school_id}/{academic_year_label}/{voucher_number}.pdf
reports/{school_id}/{report_type}/{timestamp}_{filters_hash}.xlsx
voucher_receipts/{school_id}/{year}/{voucher_id}_{timestamp}.jpg
```

### Sprint 8 — Reports + Tally Export

**Tally export uses `v_invoice_component_breakdown` view.** For each row, join `tally_ledger_mappings` to get the `tally_ledger` column. Resolution order:
1. `school_id` + `component_id` + `voucher_type` (most specific)
2. `school_id` + `component_id=NULL` + `voucher_type` (school default)
3. Raise `TallyMappingMissingError`

Use `openpyxl` for Excel generation. Return bytes to be streamed as a file download with `Content-Disposition: attachment; filename=...`.

---

## 10. Critical Architecture Rules — Never Break These

These rules are **non-negotiable**. Breaking any of them creates bugs that are difficult to detect and catastrophic in finance.

### Rule 1: Service Layer Owns Transactions

```
Repository  →  session.flush() only — NEVER commit or rollback
Service     →  session.commit() / session.rollback() — owns the boundary
Router      →  calls service, never touches session directly
```

A payment + invoice update **must** be one atomic transaction. If `PaymentService.record_offline_payment()` calls `flush()` and the caller (router) crashes before `commit()`, the whole thing rolls back cleanly.

### Rule 2: school_id Always From JWT

```python
# ✅ CORRECT
school_id = current_user["school_id"]  # from verified JWT

# ❌ WRONG — NEVER DO THIS
school_id = request.body.school_id
school_id = query_params.get("school_id")
```

Even though Supabase RLS would catch a cross-tenant leak, defence-in-depth requires enforcement at every layer.

### Rule 3: Decimal Everywhere — Never Float

```python
# ✅ CORRECT
amount = Decimal("1234.56")
gst = amount * Decimal("0.18")

# ❌ WRONG
amount = 1234.56  # float loses precision
gst = amount * 0.18
```

### Rule 4: Never Assign balance_due

```python
# ✅ CORRECT
invoice.amount_paid += payment.amount
await session.flush()
await session.refresh(invoice, ["balance_due"])

# ❌ WRONG
invoice.balance_due = invoice.total_amount - invoice.amount_paid
```

### Rule 5: Never Hard-Delete Finance Records

```python
# ✅ CORRECT — soft delete
invoice.status = "cancelled"
invoice.notes = f"Cancelled by {user_id}: {reason}"

# ❌ WRONG
await session.delete(invoice)
```

Finance records have legal implications. Every mutation is audited.

### Rule 6: PDF Cache Must Be Invalidated on Financial Changes

After ANY of these operations, call `invoice.invalidate_pdf_cache()` (the model method that sets `pdf_r2_key = None`):
- Late fee applied
- Discount added post-generation
- Payment recorded (amount changes)

The model method:

```python
def invalidate_pdf_cache(self) -> None:
    self.pdf_r2_key = None
    self.pdf_generated_at = None
```

### Rule 7: Idempotency Key is a DB Guard, Not an App Guard

The `UNIQUE` partial index on `invoices.idempotency_key` is your **last line of defence** against duplicate invoices under concurrent load. But do NOT rely on catching `IntegrityError` as your only check — always query first:

```python
existing = await invoice_repo.get_by_idempotency_key(session, key)
if existing:
    return existing  # return existing, don't re-notify
```

### Rule 8: Webhook Raw Body Before JSON

```python
# ✅ CORRECT — read raw bytes first
@router.post("/webhooks/razorpay")
async def razorpay_webhook(request: Request):
    raw_body = await request.body()        # read FIRST
    payload = json.loads(raw_body)         # then parse
    signature = request.headers.get("X-Razorpay-Signature")
    # verify HMAC using raw_body, not payload

# ❌ WRONG
async def razorpay_webhook(payload: dict = Body(...)):  # FastAPI parses first
    # raw_body is gone — HMAC verification will fail
```

---

## 11. The Invoice Generation Engine — Full Specification

This is the most complex piece of logic in the module. Every step must be atomic and every calculation must be Decimal.

### Step 1 — Resolve Student's Template

```python
# Query with segment priority: specific (boys/girls) > general (all)
assignment = await query(
    class_fee_assignments
    WHERE class_id = student.current_class_id
    AND academic_year_id = fee_term.academic_year_id
    AND segment IN ('all', student_gender_segment)
    AND is_active = True
    ORDER BY CASE segment WHEN student_gender THEN 0 ELSE 1 END
    LIMIT 1
)
if not assignment:
    log.warning(f"No template for student {student_id} in class {class_id}")
    return None  # skip — do NOT raise
```

### Step 2 — Check Idempotency

```python
key = f"{school_id}:{student_id}:{fee_term_id}"
existing = await invoice_repo.get_by_idempotency_key(session, key)
if existing:
    return InvoiceGenerateResult(invoice=existing, already_existed=True)
```

### Step 3 — Compute Line Items

For each component in `template.template_components` (ordered by `display_order`):

```python
# A. Check override
override = get_active_override(student_id, academic_year_id, component_id, term_due_date)
if override and override.override_type == 'remove':
    continue  # skip entirely

# B. Check applicable_terms
if ftc.applicable_terms is not None and fee_term.id not in ftc.applicable_terms:
    continue  # skip (e.g., uniform — term 1 only)

# C. Resolve base_amount
if override and override.override_type == 'amount_override':
    base_amount = override.override_amount
elif component.is_zone_priced:
    zone_amount = await query(v_transport_zone_pricing WHERE student_id=? AND academic_year_id=?)
    if zone_amount:
        base_amount = zone_amount
    else:
        log.warning(f"No zone for student {student_id} — using template fallback")
        base_amount = ftc.amount  # fallback
else:
    base_amount = ftc.amount

# D. Compute GST
effective_gst_rate = ftc.gst_rate_override if ftc.gst_rate_override is not None else component.gst_rate
if ftc.is_tax_inclusive:
    gst_amount = base_amount - (base_amount / (1 + effective_gst_rate / 100))
    base_amount = base_amount - gst_amount
else:
    gst_amount = base_amount * effective_gst_rate / 100
total_amount = base_amount + gst_amount

# E. Apply component-scope discounts
discount_amount = compute_component_discounts(student_id, component_id, academic_year_id, total_amount, fee_term)
net_amount = total_amount - discount_amount
assert net_amount >= 0, "Negative line item — discount exceeds total"
```

### Step 4 — Compute Invoice Totals

```python
subtotal = sum(item.base_amount for item in items)
tax_total = sum(item.gst_amount for item in items)
component_discount_total = sum(item.discount_amount for item in items)
template_discount_total = compute_template_discounts(student_id, academic_year_id, subtotal + tax_total, fee_term)
discount_total = component_discount_total + template_discount_total
total_amount = subtotal + tax_total - discount_total
assert total_amount >= Decimal("0.00"), f"Negative invoice total for student {student_id}"
```

### Step 5 — Insert Atomically

```python
invoice_number = await invoice_number_seq_repo.next_invoice_number(session, school_id, academic_year_id)
# The above calls generate_invoice_number() DB function within this transaction

invoice = Invoice(
    school_id=school_id,
    student_id=student_id,
    fee_term_id=fee_term_id,
    invoice_number=invoice_number,
    idempotency_key=key,
    ...
)
session.add(invoice)
await session.flush()  # NOT commit — caller commits

# If flush raises IntegrityError on idempotency_key → fetch and return existing
```

### Step 6 — Post-Commit Tasks (Background)

After the outer transaction commits:

```python
# These are fire-and-forget — failure does NOT roll back the invoice
background_tasks.add_task(generate_and_cache_invoice_pdf, invoice.id)
if send_notification:
    background_tasks.add_task(send_fee_notification_to_parent, invoice.id)
```

### Bulk Generation

```python
for student in active_students_in_class:
    async with session.begin_nested() as savepoint:  # ← savepoint per student
        try:
            result = await generate_for_student(session, student, fee_term_id)
            results.append(result)
        except Exception as e:
            await savepoint.rollback()  # ← only this student fails
            errors.append(InvoiceGenerationError(student_id=student.id, ...))
            continue  # ← next student
```

---

## 12. The Payment Flow — Online and Offline

### Online Flow (Razorpay)

```
Parent clicks "Pay Online"
    → POST /payments/razorpay/create-order
    → RazorpayService.create_order(invoice.total_amount_paise, receipt=invoice_number)
    → Razorpay returns order_id
    → Store order_id on invoice.gateway_order_id
    → Return RazorpayOrderResponse to frontend

Frontend opens Razorpay checkout
    → Parent completes payment in checkout modal
    → Checkout returns: { razorpay_order_id, razorpay_payment_id, razorpay_signature }

Frontend calls POST /payments/razorpay/confirm
    → RazorpayService.verify_signature(order_id, payment_id, signature)
    → If invalid: raise PaymentSignatureInvalidError (400)
    → If valid: record payment (pending confirmation from webhook)

Razorpay fires webhook: payment.captured
    → RazorpayWebhookService processes (see Section 13)
```

### Offline Flow (Cash/NEFT/Cheque)

```
POST /payments/offline
    → PaymentService.record_offline_payment(invoice_id, amount, channel, method, ...)
    → Validate: invoice must be issued/partial, amount > 0, amount <= balance_due
    → If channel = cash_at_school: generate receipt_number from receipt_book_sequences
    → Insert Payment (is_offline=True)
    → allocate_payment_to_invoice(payment_id, invoice_id, amount)
    → UPDATE invoices SET amount_paid = amount_paid + amount
    → session.flush()
    → await session.refresh(invoice, ["balance_due"])
    → invoice.invalidate_pdf_cache()
    → return PaymentResponse
```

### Payment Allocation

```python
async def allocate_payment_to_invoice(session, payment_id, invoice_id, amount, component_id=None):
    # Validate: payment has enough unallocated balance
    unallocated = await payment_repo.get_unallocated_amount(session, payment_id)
    if amount > unallocated:
        raise PaymentOverAllocationError(...)

    # Validate: invoice has enough outstanding
    invoice = await invoice_repo.get(session, invoice_id)
    if amount > invoice.balance_due:
        raise PaymentAmountMismatchError(...)

    # Insert allocation
    alloc = PaymentAllocation(payment_id=payment_id, invoice_id=invoice_id,
                              amount_allocated=amount, component_id=component_id)
    session.add(alloc)

    # Update invoice
    await session.execute(
        update(Invoice)
        .where(Invoice.id == invoice_id, Invoice.school_id == school_id)
        .values(amount_paid=Invoice.amount_paid + amount)
    )
    await session.flush()
    await session.refresh(invoice, ["balance_due"])
    invoice.invalidate_pdf_cache()
```

---

## 13. The Razorpay Webhook — The Safety Net

The webhook handler is the **single most failure-prone component** of any payment integration. A missed webhook = a payment that went through but was never recorded.

### Endpoint Registration

```python
# This router has NO JWT dependency — Razorpay cannot send a JWT
@router.post("/webhooks/razorpay")
async def razorpay_webhook(request: Request, session: AsyncSession = Depends(get_db)):
    raw_body = await request.body()  # MUST be before any JSON parsing
    signature = request.headers.get("X-Razorpay-Signature", "")
    ...
```

### Processing Order

```
1. Verify HMAC-SHA256 signature
   ↓ fail → return 400, log CRITICAL
2. Store entire payload in gateway_webhook_events (status='received')
   ↓ Check if event_id already exists → if yes, return 200 (duplicate webhook)
3. Return 200 immediately (Razorpay retries on non-200 for 24 hours)
4. Process ASYNC in background task
   ↓
   payment.captured:
     - Find invoice by gateway_order_id
     - Verify paise amount matches invoice.total_amount * 100
     - Record Payment + allocate
     - Update gateway_webhook_events.status = 'processed'
     - Send FCM push to parent
   ↓
   payment.failed:
     - Update gateway_webhook_events.status = 'processed'
     - Send FCM push: "Payment failed, please try again"
   ↓
   refund.created:
     - Find Refund record, update status = 'processing'
     - Send FCM push: "Refund initiated"
```

### Amount Mismatch Handling

```python
if entity.amount != int(invoice.total_amount * 100):
    # Store event with status='amount_mismatch'
    # DO NOT record payment
    # Log CRITICAL — needs human review
    return  # async task ends here
```

---

## 14. Transport Zone Resolution — How Invoice Engine Resolves Amounts

When `component.is_zone_priced = True`, the invoice engine resolves the transport fee as follows:

```
Priority 1: v_transport_zone_pricing view
  → student → student_transport_assignments.pickup_stop_id
  → transport_stops.fee_zone_id
  → transport_fee_zones.amount
  → If found: use this amount

Priority 2: student_fee_overrides (if priority 1 not found)
  → If override.override_type = 'amount_override' and is_active: use override.override_amount
  → If override.override_type = 'remove': skip component entirely

Priority 3: fee_template_components.amount (fallback)
  → Log WARNING: "No zone found for student X — using template fallback"
  → Use template amount
```

**Mid-year zone changes:**
- Already-issued invoices are **immutable** — they keep the old amount
- The `student_transport_fee_zone_log` table records the change for audit/disputes
- New zone applies from the next invoice generation run only
- The admin assigns a stop to a zone via `POST /transport-stops/{id}/zone`

---

## 15. Reports Catalogue

All 20+ reports from the architecture plan are supported. The 8 reports with full schema support in `schemas/reports.py`:

| Report | Filter Schema | Summary Schema | Row Schema |
|--------|--------------|----------------|------------|
| Fee Collection | `FeeCollectionReportFilter` | `FeeCollectionSummary` | `FeeCollectionReportRow` |
| Outstanding | `OutstandingReportFilter` | `OutstandingSummary` | `OutstandingReportRow` |
| Student Summary | `StudentFeeSummaryFilter` | — | `StudentFeeSummaryResponse` |
| Demand Summary | `DemandSummaryFilter` | `DemandSummaryResponse` | `DemandSummaryRow` |
| Concession | `ConcessionReportFilter` | `ConcessionSummary` | `ConcessionReportRow` |
| Tally Export | `TallyExportFilter` | `TallyExportSummary` | `TallyExportRow` |
| Expense Voucher | `ExpenseVoucherReportFilter` | `ExpenseVoucherSummary` | — |
| Late Fee | `LateFeeReportFilter` | `LateFeeSummary` | — |

**For the additional 12+ reports in the architecture plan catalogue** (Cash Book, Bank Report, Income & Expenditure, etc.) — the filter and response schemas should follow the same pattern when you implement them in Sprint 8. Use `BaseSchema` as the base class and follow `{total, limit, offset, items}` pagination.

**Tally export note:** Default `export_format` is `"xlsx"`. When `export_format != "json"`, the router must return a `StreamingResponse` with `Content-Disposition: attachment; filename="tally_export_{date}.xlsx"`.

---

## 16. Key Utilities Already in the Codebase

These exist and you **must** use them — do not rewrite:

| Utility | Location | What it does |
|---------|----------|-------------|
| `EncryptionService` | `app/infrastructure/encryption.py` | `encrypt_payment_key()` / `decrypt_payment_key()` — for Razorpay credentials stored on `schools` table |
| `StorageClient` | `app/infrastructure/storage_client.py` | R2 upload/download/presigned URLs with school isolation |
| `HttpClient` | `app/infrastructure/http_client.py` | Async HTTP with retry, backoff, rate-limit handling — use for Razorpay API calls |
| `get_pagination_params` | `app/core/pagination.py` | FastAPI `Depends()` for `{page, page_size, offset, limit}` |
| `BaseRepository` | `app/db/base_repository.py` | Generic CRUD base — all finance repos extend this |
| `get_current_user` | `app/dependencies/auth.py` | JWT authentication dependency |
| `require_role` | `app/dependencies/auth.py` | Role-based access control — wrap finance endpoints |
| `AcadionAIException` and subclasses | `app/core/exceptions.py` | Domain exception base — extend for finance exceptions |
| `get_logger` | `app/core/logging.py` | Structured logging — use everywhere |

**Razorpay credential decryption pattern:**

```python
from app.infrastructure.encryption import EncryptionService

enc = EncryptionService()
key_id = enc.decrypt_payment_key(school.razorpay_key_id_encrypted)
key_secret = enc.decrypt_payment_key(school.razorpay_key_secret_encrypted)
webhook_secret = enc.decrypt_payment_key(school.razorpay_webhook_secret_encrypted)
```

---

## 17. Risk Flags — Things That Will Bite You

These were documented in the architecture plan and carry forward as hard warnings:

### ⚠️ RACE CONDITION — Bulk Invoice Generation

Two accountants triggering bulk generation for the same class simultaneously will create duplicate attempts. The `idempotency_key` DB constraint catches this but you must also use **savepoints per student** (shown in Section 11) so one conflict doesn't abort the entire class batch.

### ⚠️ GST COMPLIANCE

The system stores GST rates but does NOT validate them against current GST notifications. A school admin could set an incorrect rate. Consider adding a **validation warning** in `FeeStructureService` if `gst_rate > 18%` on a component flagged as education service (tuition), since education services are typically GST-exempt in India.

### ⚠️ BALANCE_DUE DRIFT

After every `amount_paid` change, you **must** call `await session.refresh(invoice, ["balance_due"])`. If you forget even once, your service returns stale data. Consider adding a nightly reconciliation check: `SELECT id FROM invoices WHERE balance_due != (total_amount - amount_paid)` — this should always return 0 rows.

### ⚠️ ANNUAL COMPONENT DOUBLE-BILLING

Components with `frequency='annual'` should only appear on Term 1 invoices (`term_number=1`). This is controlled by `fee_template_components.applicable_terms`. If `applicable_terms` is NULL (unrestricted) for an annual component, it will bill every term. Add a **validation warning** in `FeeStructureService.create_template_component()` if `component.frequency == 'annual'` and `applicable_terms` is not set.

### ⚠️ PARTIAL PAYMENT REVERSAL

If an accountant allocates a partial payment to Tuition only and later needs to re-allocate — there is no reversal mechanism yet. The `PaymentService` needs to support **allocation reversal** with a full audit trail before any financial period is closed. Design this as a separate `reverse_allocation(allocation_id, reason)` method.

### ⚠️ WEBHOOK AMOUNT MISMATCH

If Razorpay reports a different amount than what the invoice expects (rare but possible due to rounding or multi-currency scenarios), **do not automatically record the payment**. Store the event as `status='amount_mismatch'`, log `CRITICAL`, and require human resolution. Never silently accept a mismatched payment.

### ⚠️ SCHOOL_CODE MUST EXIST BEFORE FIRST INVOICE

`generate_invoice_number()` DB function requires `schools.school_code` to be non-NULL. Before generating any invoice for a school, verify:

```sql
SELECT school_code FROM schools WHERE school_id = ? AND school_code IS NOT NULL;
```

The migration back-fills existing schools, but if a school was created after the migration and `school_code` was not set, invoice generation will fail with a DB exception.

---

## 18. File and Directory Map

```
app/
└── modules/
    └── finance/
        ├── __init__.py
        ├── enums.py                    ← ✅ DONE — 14 Python ENUM classes
        ├── exceptions.py               ← ⬜ YOU BUILD — finance-specific exceptions
        ├── constants.py                ← ⬜ YOU BUILD — GST rates, R2 key patterns
        ├── dependencies.py             ← ⬜ YOU BUILD — FastAPI Depends() helpers
        │
        ├── models/                     ← ✅ DONE — Sprint 1
        │   ├── __init__.py
        │   ├── fee_structure.py
        │   ├── discount.py
        │   ├── invoice.py
        │   ├── payment.py
        │   ├── transport_zone.py
        │   ├── voucher.py
        │   ├── late_fee.py
        │   └── tally.py
        │
        ├── schemas/                    ← ✅ DONE — Sprint 1
        │   ├── __init__.py
        │   ├── base.py
        │   ├── fee_structure.py
        │   ├── discount.py
        │   ├── invoice.py
        │   ├── payment.py
        │   ├── transport_zone.py
        │   ├── voucher.py
        │   ├── late_fee.py
        │   ├── tally.py
        │   └── reports.py
        │
        ├── repositories/               ← ⬜ YOU BUILD — Sprint 2
        │   ├── __init__.py
        │   ├── fee_structure_repo.py
        │   ├── invoice_repo.py
        │   ├── payment_repo.py
        │   ├── discount_repo.py
        │   ├── transport_zone_repo.py
        │   ├── voucher_repo.py
        │   ├── late_fee_repo.py
        │   ├── tally_repo.py
        │   └── report_repo.py
        │
        ├── services/                   ← ⬜ YOU BUILD — Sprints 3–8
        │   ├── __init__.py
        │   ├── fee_structure_service.py
        │   ├── invoice_generation_service.py
        │   ├── payment_service.py
        │   ├── razorpay_service.py
        │   ├── razorpay_webhook_service.py
        │   ├── discount_service.py
        │   ├── late_fee_service.py
        │   ├── voucher_service.py
        │   ├── pdf_service.py
        │   ├── tally_export_service.py
        │   └── report_service.py
        │
        └── api/                        ← ⬜ YOU BUILD — Sprints 3–8
            ├── __init__.py
            ├── fee_structure_router.py
            ├── invoice_router.py
            ├── payment_router.py
            ├── webhook_router.py       ← No JWT auth on this router
            ├── discount_router.py
            ├── transport_zone_router.py
            ├── voucher_router.py
            ├── late_fee_router.py
            ├── report_router.py
            └── tally_router.py
```

**After building the router files, register the finance module in `app/modules/router.py`:**

```python
from app.modules.finance.api import router as finance_router

api_router.include_router(
    finance_router,
    prefix="/v1/finance",
    tags=["Finance"],
)
```

**Also add finance models to `app/modules/model_registry.py`:**

```python
import app.modules.finance.models  # noqa: F401 — registers all ORM models
```

---

## 19. Pre-Start Verification Checklist

Run these queries on production before writing a single line of code. If any check fails, stop and escalate.

```sql
-- Check 1: All 7 finance migration tables exist (must return 7 rows)
SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_name IN (
    'class_fee_assignments', 'fee_payment_policies', 'student_fee_overrides',
    'transport_fee_zones', 'expense_vouchers', 'fee_late_fee_log',
    'invoice_number_sequences'
  )
ORDER BY table_name;

-- Check 2: All 14 finance ENUMs exist (must return 14 rows)
SELECT typname
FROM pg_type
WHERE typnamespace = 'public'::regnamespace
  AND typtype = 'e'
  AND typname IN (
    'class_fee_segment', 'fee_component_frequency', 'fee_discount_scope',
    'fee_gst_type', 'fee_late_fee_type', 'fee_override_type',
    'fee_partial_allocation_method', 'fee_payment_mode', 'invoice_status_type',
    'late_fee_log_status', 'payment_channel_type', 'expense_voucher_status',
    'pdf_template_type', 'tally_voucher_type'
  )
ORDER BY typname;

-- Check 3: invoices.status is ENUM not VARCHAR (must return 'USER-DEFINED')
SELECT data_type
FROM information_schema.columns
WHERE table_schema = 'public'
  AND table_name = 'invoices'
  AND column_name = 'status';

-- Check 4: DB functions exist (must return 2 rows)
SELECT proname
FROM pg_proc
WHERE proname IN ('generate_invoice_number', 'generate_voucher_number');

-- Check 5: All schools have school_code (must return 0 rows — critical for invoice generation)
SELECT school_id, name
FROM schools
WHERE school_code IS NULL;

-- Check 6: Views exist (must return 3 rows)
SELECT table_name
FROM information_schema.views
WHERE table_schema = 'public'
  AND table_name IN (
    'v_student_fee_summary',
    'v_invoice_component_breakdown',
    'v_transport_zone_pricing'
  );
```

If all 6 checks pass, your environment is ready. Begin Sprint 2.

---

*AcadionAI Engineering • Finance Module Handoff v1.0 • March 2026*  
*Architecture plan: `AcadionAI_Finance_Module_Plan.docx` (master reference)*  
*Original roadmap document: `AcadionAI_Finance_Roadmap.docx`*