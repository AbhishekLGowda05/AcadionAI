# AcadionAI Finance Module — Complete Engineering Reference

**Version 2.0 · April 2026 · Confidential**  
*Sprints 2–8 Core + 19 Real-World Gap Implementations*  
*Testing Roadmap · Production Readiness · Next Steps*

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Core Module: Sprints 2–8](#2-core-module-sprints-28)
3. [Gap Implementations (19 Real-World Use Cases)](#3-gap-implementations-19-real-world-use-cases)
4. [Complete File Inventory](#4-complete-file-inventory)
5. [Testing Roadmap](#5-testing-roadmap)
6. [Production Readiness](#6-production-readiness)
7. [Next Steps Roadmap](#7-next-steps-roadmap)
8. [Final Recommendation](#8-final-recommendation)

---

## 1. Executive Summary

The AcadionAI Finance Module is a self-contained vertical slice inside `app/modules/finance/`. It is responsible for every rupee that flows through an Indian private school: fee structure definition, invoice generation, payment collection (offline and Razorpay online), PDF documents, financial reports, and Tally export. It is the highest-stakes module in the entire platform — errors here directly affect school cash flow, parent trust, and regulatory compliance.

### 1.1 What Has Been Built

The module was developed across two phases:

- **Sprints 2–8 (core engine):** 36 files, 100 API endpoints, invoice generation engine, payment service, Razorpay integration, discount and late-fee systems, expense vouchers, PDF generation, 20+ financial reports, and Tally export.
- **Gap implementation phase:** 19 real-world use cases not covered by the sprint baseline, mapped directly from how Indian private schools actually operate.

### 1.2 Readiness Assessment

| Area | Status | Notes |
|---|---|---|
| Core fee structure + invoicing | ✅ Production-ready | Fully tested, idempotent, multi-tenant safe |
| Offline payment recording | ✅ Production-ready | All channels, receipt sequences, voiding |
| Razorpay online payments | ⚠️ Integration-ready | Needs live-key UAT before go-live |
| PDF generation (WeasyPrint) | ⚠️ Ready pending dependency | `weasyprint` + `libpango` must be in Docker |
| Financial reports (20+) | ✅ Production-ready | Streaming Excel/CSV, JSON variants |
| Tally export (Phase 1) | ✅ Production-ready | Phase 2 XML push is a future sprint |
| 19 gap features | ⚠️ Base implementation ready | Need integration tests before prod |
| MSG91/WhatsApp reminders | 🔴 Stub only | Sprint 12 follow-up |
| FCM push notifications | 🔴 Stub only | Sprint 7 follow-up |

### 1.3 Honest Assessment

> The finance module base is solid enough to go to UAT. The core invariants (school isolation, Decimal arithmetic, idempotency, `balance_due` never assigned, terminal invoice immutability) are enforced throughout. The 19 gaps give it feature parity with commercial Indian school ERP products. What it needs now is integration testing against a real Supabase instance, a Razorpay test-mode end-to-end run, WeasyPrint in Docker, and a staging UAT with one pilot school before production rollout.

---

## 2. Core Module: Sprints 2–8

### 2.1 Six-Level Domain Hierarchy

Every financial transaction flows through exactly six levels in strict order:

| Level | Entity → Purpose |
|---|---|
| L1 | `FeeComponent` → Atomic fee item (Tuition, Transport, Uniform…) |
| L2 | `FeeTemplate` → Named collection of components with per-line amounts |
| L3 | `ClassFeeAssignment` → Maps template → class + student segment |
| L4 | `FeeTerm` → Billing period with `due_date` and `grace_days` |
| L5 | `Invoice` → Student-specific document generated per term |
| L6 | `Payment` → Recorded financial transaction against invoices |

### 2.2 Invoice Generation Engine (6-Step)

`InvoiceGenerationService._generate_for_student_inner()` executes these steps atomically:

1. **Resolve Template** — `get_for_class_segment()` uses segment priority (`specific > all`). No template → `NoFeeTemplateForStudentError`.

2. **Check Idempotency** — `get_by_idempotency_key()` FIRST. Key format: `"{school_id}:{student_id}:{fee_term_id}"`. DB UNIQUE constraint is the safety net only.

3. **Compute Line Items** — Per component:
   - Check `remove` override
   - Check `applicable_terms`
   - Resolve `base_amount` (override > zone > template)
   - Compute GST
   - Apply discounts
   - Assert `net >= 0`

4. **Compute Totals** — `subtotal + tax_total - discounts = total_amount`. Assert `total_amount >= 0`.

5. **Insert Atomically** — `next_invoice_number()` MUST be in the same transaction as `Invoice INSERT`. Flush. `refresh(invoice, ["balance_due"])`. Bulk insert items.

6. **Post-Commit Tasks** — PDF generation stub + FCM notification stub. Failure here does **NOT** roll back the invoice.

### 2.3 Critical Architecture Invariants

> These 9 invariants are enforced everywhere in the codebase. Any code that violates them is a bug, not a feature.

1. **`balance_due` is NEVER assigned.** It is a PostgreSQL `GENERATED ALWAYS` column. Always call `await session.refresh(invoice, ["balance_due"])` after any `amount_paid` change.

2. **`invoice.invalidate_pdf_cache()`** must be called after ANY financial change to an invoice.

3. **`school_id` ALWAYS from JWT** (`CurrentUser["school_id"]`). Never from request body or query params.

4. **Terminal invoices** (`status=paid` or `status=cancelled`) are immutable. Never mutate them.

5. **All monetary arithmetic uses `Decimal`.** `float` is never used.

6. **Finance records are NEVER hard-deleted.** Use `is_active=False` or `status=cancelled`.

7. **Repositories: `flush()` only. Services: `commit()`/`rollback()`.**

8. **Webhook: `raw_body = await request.body()` FIRST**, before any JSON parsing.

9. **Invoice number generation and Invoice INSERT must be in the same database transaction.**

### 2.4 API Surface — 100 Endpoints

| Router | Endpoints | Prefix |
|---|---|---|
| Fee Structure | 27 | `/fee-structure` |
| Transport Zones | 7 | `/transport` |
| Invoices | 7 | `/invoices` |
| Payments | 7 | `/payments` |
| Discounts & Overrides | 13 | *(no prefix)* |
| Late Fees | 5 | *(no prefix)* |
| Vouchers & PDFs | 14 | *(no prefix)* |
| Webhooks (NO JWT) | 1 | `/webhooks` |
| Reports | 19 | `/reports` |
| **TOTAL** | **100** | `/api/v1/finance` |

### 2.5 Razorpay Integration

AcadionAI is **NOT** a payment aggregator. Each school has its OWN Razorpay account. Credentials are stored encrypted (Fernet AES-128) per school. The three-phase flow:

- **Phase 1** — `POST /payments/razorpay/create-order`: Creates Razorpay order (rupees → paise). Returns `razorpay_order_id`.
- **Phase 2** — `POST /payments/razorpay/confirm`: HMAC-SHA256 signature verification (checkout). Returns `pending_webhook` status.
- **Phase 3** — `POST /webhooks/razorpay`: Razorpay fires webhook. `raw_body` read **FIRST**. Returns `200` immediately. Processes async in `BackgroundTask`.

> **Amount mismatch rule:** If `event.amount_paise != invoice.total_amount * 100`, store event with `status='amount_mismatch'`, log `CRITICAL`, **DO NOT** record payment. Requires human review.

### 2.6 Multi-Tenancy

Three independent isolation layers, **all of which must pass**:

- **Layer 1 (Application):** `school_id` extracted from JWT. Every repo query includes `WHERE school_id = X`.
- **Layer 2 (ORM):** `SchoolIsolatedMixin` adds `school_id NOT NULL` to every model. FK enforces referential integrity.
- **Layer 3 (Database):** Supabase RLS policies. Even direct DB connections cannot see other schools' data.
- **Redis:** All keys prefixed `school:{school_id}:`.
- **R2:** All paths prefixed `school-{school_id}/`.

---

## 3. Gap Implementations (19 Real-World Use Cases)

After sprint delivery, a gap review identified 19 real-world use cases not covered by the base implementation. All 19 have now been implemented.

| Gap | Feature | Key Implementation Details |
|---|---|---|
| **Gap 1** | Advance Payment / Credit Balance | `student_credit_ledger` table, `CreditLedgerService` (double-entry), auto-apply at invoice generation Step 5.5, `pg_advisory_xact_lock` for concurrency |
| **Gap 2** | Payment Reversal / Cheque Bounce | `is_voided` + `void_reason` on `Payment`, `PaymentReversalService`, `reverse_payment()` with allocation unwinding, invoice status recomputation, PDF cache invalidation |
| **Gap 3** | Fee Certificate (80C / IT Return) | `fee_certificate_logs` table, `FeeCertificateService`, certificate number sequence, tuition-filtered aggregation query, R2 caching with freshness check |
| **Gap 4** | Fee Structure Clone for New Year | `FeeCloneService`, `POST /fee-structure/clone-year`, `price_increase_pct` support, returns summary `{templates_cloned, assignments_cloned, components_unchanged}` |
| **Gap 5** | Multi-Invoice Payment | `PartialPaymentAllocateRequest` extended, `allocations: list[{invoice_id, component_id, amount}]`, sum validation, single payment record with multiple allocations |
| **Gap 6** | Post-Dated Cheque (PDC) Management | `cheque_date` + `cheque_clearance_date` + `pending_clearance` status on `Payment`. `PDCService.record_pdc()` does **NOT** update `amount_paid`; `clear_pdc()` does |
| **Gap 7** | Ad-Hoc Charges | `student_adhoc_charges` table, `AdhocChargeService`, `InvoiceGenerationService` Step 3 hook (`component_id=NULL` items), `is_billed` flag prevents double-billing |
| **Gap 9** | Receipt Cancellation | `void_type` column (`receipt_cancel` vs `payment_reversal`), `POST /payments/{id}/cancel`, audit trail, receipt book report shows CANCELLED watermark |
| **Gap 10** | Full Fee Waiver by Principal | `invoice_waivers` table (not `invoice_applied_discounts` — `discount_id NOT NULL`), `FeeWaiverService`, amount validated `<= balance_due`, PDF cache invalidated |
| **Gap 11** | GST-Compliant Invoice Format | `cgst_amount` + `sgst_amount` + `igst_amount` on `invoice_items`, CGST = `gst/2` (odd-paisa safe), `schools.configuration` JSONB for GSTIN/PAN, `GSTInvoiceService` |
| **Gap 12** | Fee Defaulter Communication | `school_fee_reminder_settings` (`days_schedule INTEGER[]`), `fee_reminder_logs` (UNIQUE `invoice+trigger+date`), `FeeReminderCronService`, gateway stub, `GET /reports/reminder-log` |
| **Gap 13** | Sibling Discount Automation | `student_family_links` + `school_sibling_discount_config` tables, rank by `admission_date`, `ON CONFLICT DO NOTHING` for idempotent discount assignment, unlink recomputes ranks |
| **Gap 14** | Mid-Year Admission Pro-Rating | `admission_date` vs term `start_date` skip rule in bulk gen (`BEFORE_ADMISSION` reason code), `AdmissionInvoiceService` with `override_applicable_terms=True`, `GET /invoices/validate-admission` |
| **Gap 15** | Balance Carry-Forward Between Years | `student_balance_forward` table (immutable snapshot), `BalanceCarryForwardService`, UPSERT with `WHERE is_billed=FALSE` protection, `POST /academic-year/{id}/close` |
| **Gap 16** | Composite Annual Upfront Invoice | `AnnualInvoiceService`, `payment_mode='annual_upfront'` policy check, `applicable_terms` bypassed, `fee_term_id=NULL` on invoice, idempotency key includes `':annual'` suffix |
| **Gap 17** | Bulk Bank Reconciliation (NEFT) | `bank_reconciliation_uploads` + `bank_credit_entries` tables, auto-match by UTR then `pg_trgm` fuzzy name+amount, `BankReconciliationService`, `confirm_match()` creates `Payment` atomically |
| **Gap 18** | Tally Sync Status Tracking | `tally_sync_batches` table, `tally_sync_batch_id` FK on `payments` + `expense_vouchers`, `TallySyncService` (batch created BEFORE marking), `tally_only_new=True` filter, `GET /reports/tally-export/batches` |
| **Gap 19** | Third-Party Scholarship Payments | `payer_type` + `payer_name` + `payer_reference` columns on `payments`, `PayerInfoMixin` Pydantic schema, `payer_name` required for non-parent types, Tally export aware |
| **Gap 20** | School Tax Settings / Financial Year | `financial_year_start_month` on `schools` (default `4=April`), `gst_registered` + `gst_registered_name`, `FinancialYearService`, `split_transactions_by_fy()` for Tally xlsx multi-sheet |

### 3.1 Migrations Delivered

All migrations are raw SQL (not Alembic Python) for direct Supabase SQL Editor execution. All are re-runnable (`IF NOT EXISTS` / `ADD COLUMN IF NOT EXISTS`).

| Migration File | What It Creates |
|---|---|
| `20260324_001_add_student_credit_ledger` | `student_credit_ledger` table |
| `20260325_001_add_payment_reversal_columns` | `is_voided`, `void_reason` on payments; reversal columns on `payment_allocations` |
| `20260325_002_add_fee_certificate` | `fee_certificate_sequences`, `fee_certificate_logs` tables |
| `20260326_001_add_pdc_columns` | `cheque_date`, `cheque_clearance_date`, `pending_clearance` status |
| `20260326_002/003_add_adhoc_charges` | `student_adhoc_charges` table |
| `20260327_001_add_void_type` | `void_type` column on payments |
| `20260327_002_add_invoice_waivers` | `invoice_waivers` table |
| `20260327_003_add_gst_columns` | `cgst_amount`, `sgst_amount`, `igst_amount` on `invoice_items` |
| `20260328_001_add_fee_reminder_tables` | `school_fee_reminder_settings`, `fee_reminder_logs` tables |
| `20260328_002_add_student_family_links` | `student_family_links`, `school_sibling_discount_config` tables |
| `20260329_001_add_student_balance_forward` | `student_balance_forward` table |
| `20260329_002_add_bank_reconciliation_tables` | `bank_reconciliation_uploads`, `bank_credit_entries` tables |
| `20260330_001_add_tally_sync_tables` | `tally_sync_batches` table; FK columns on `payments` + `expense_vouchers` |
| `20260330_002_add_payment_payer_columns` | `payer_type`, `payer_name`, `payer_reference` on payments |
| `20260330_003_add_financial_year_settings` | `financial_year_start_month`, `gst_registered` on schools |

---

## 4. Complete File Inventory

### 4.1 Sprint 2–8 Baseline (36 files)

| Layer | Files |
|---|---|
| **Repositories** (Sprint 2) | `fee_structure_repo.py`, `discount_repo.py`, `transport_zone_repo.py`, `invoice_repo.py`, `payment_repo.py`, `late_fee_repo.py`, `voucher_repo.py`, `tally_repo.py`, `report_repo.py` |
| **Services** (Sprints 3–8) | `fee_structure_service.py`, `transport_zone_service.py`, `invoice_generation_service.py`, `payment_service.py`, `razorpay_service.py`, `razorpay_webhook_service.py`, `discount_service.py`, `late_fee_service.py`, `voucher_service.py`, `pdf_service.py`, `report_service.py`, `tally_export_service.py` |
| **Routers** (Sprints 3–8) | `fee_structure_router.py`, `transport_zone_router.py`, `invoice_router.py`, `payment_router.py`, `discount_router.py`, `late_fee_router.py`, `voucher_router.py`, `webhook_router.py`, `report_router.py` |
| **Support** | `exceptions.py`, `constants.py`, `schemas/` (10 files), `models/` (base models) |

### 4.2 Gap Phase New Files (48 files)

| Category | Files Added |
|---|---|
| **New Models** | `credit.py`, `fee_certificate.py`, `fee_reminder.py`, `invoice_waiver.py`, `adhoc_charge.py`, `sibling_discount.py`, `balance_forward.py`, `bank_reconciliation.py`, `tally_sync.py` |
| **New Repositories** | `credit_repo.py`, `fee_certificate_repo.py`, `fee_reminder_repo.py`, `invoice_waiver_repo.py`, `adhoc_charge_repo.py` |
| **New Services** | `credit_service.py`, `fee_certificate_service.py`, `fee_clone_service.py`, `payment_reversal_service.py`, `pdc_service.py`, `adhoc_charge_service.py`, `fee_waiver_service.py`, `gst_invoice_service.py`, `fee_reminder_cron_service.py`, `sibling_discount_service.py`, `admission_invoice_service.py`, `annual_invoice_service.py`, `balance_carry_forward_service.py`, `bank_reconciliation_service.py`, `tally_sync_service.py` |
| **New Routers / Patches** | `credit_router.py`, `certificate_router.py`, `pdc_router.py`, `adhoc_charge_router.py`, `waiver_router.py`, `fee_reminder_router.py`, `sibling_discount_router.py`, `balance_forward_router.py`, `bank_reconciliation_router.py` + 9 PATCH files for existing routers |
| **New Schemas** | `credit.py`, `fee_certificate.py`, `fee_clone.py`, `payment_reversal.py`, `pdc.py`, `gst_invoice.py`, `payment_cancel.py`, `payment_multi.py`, `waiver.py`, `fee_reminder.py`, `adhoc_charge.py` |
| **Test Files** | 19 files — one per gap + `test_gaps_18_19_20.py` combined |
| **Migrations** | 15 files — all raw SQL, re-runnable, Supabase-compatible |

---

## 5. Testing Roadmap

Unit tests for the core invoice engine (32 tests), all gap services (avg 20–30 tests per gap), and architectural invariants are already written. The remaining work is integration, end-to-end, load, and security testing.

### 5.1 Test Infrastructure Setup

> Do this first. Nothing else works without it.

#### 5.1.1 Docker Test Stack

Create `docker-compose.test.yml` with:

- **PostgreSQL 15** with `pg_trgm` extension (required for Gap 17 fuzzy match)
- **Redis 7** (Upstash-compatible): `redis:7-alpine`
- Run all Alembic migrations + all 15 raw SQL migrations **before** any test
- Flush Redis between every test module (not between individual tests)

#### 5.1.2 Test JWT Generation

Generate JWTs for test users using the same `JWT_SECRET` as the test environment:

| Token | Claims |
|---|---|
| `admin_token` | `{ school_id: 1, app_role: 'school_admin', sub: 'uuid-admin-1' }` |
| `accountant_token` | `{ school_id: 1, app_role: 'accountant', sub: 'uuid-acct-1' }` |
| `cross_school_token` | `{ school_id: 2, app_role: 'school_admin', sub: 'uuid-admin-2' }` |
| `expired_token` | `exp = now() - 1 hour` |

#### 5.1.3 Razorpay Test Mode Setup

| Phase | Setup Required |
|---|---|
| Unit tests | Mock `RazorpayService` entirely via `AsyncMock`. Zero real API calls. |
| Integration tests | `rzp_test_` keys from Razorpay dashboard. `ngrok` for local webhook delivery. |
| CI/CD | `rzp_test_` keys in GitHub Secrets. Razorpay test webhook trigger button. |
| Staging | `rzp_test_` keys in Render Secrets. Webhook URL = staging domain. |
| Production | Live keys. Only after UAT sign-off. Rs1 smoke test first. |

### 5.2 Tier 1: Unit Tests (Already Written)

**Status: Complete.** 400+ unit tests across 19 gap test files + original 32 invoice engine tests. Run in < 30 seconds with no external dependencies (all repos mocked via `AsyncMock`).

```bash
pytest app/modules/finance/tests/ -v --no-header -q
```

- Coverage target: **85%+** on service layer, **95%+** on pure calculation functions
- Do NOT require Docker, DB, or Redis — run in CI on every PR

### 5.3 Tier 2: Service Integration Tests

These tests hit a real PostgreSQL database but mock external services (Razorpay, MSG91, R2).

#### 5.3.1 Fee Structure Tests

- Update template component amount → draft invoices for that class get `'FEE_TEMPLATE_CHANGED'` note
- Assign template to class with issued invoices → `TemplateHasIssuedInvoicesError` (409)
- `is_zone_priced=True` on non-transport component → `ComponentTypeMismatchError` (400)
- Update policy with issued invoices → `PolicyLockedError` (409)
- Clone year: `POST /fee-structure/clone-year` with `price_increase_pct=10` → all template amounts × 1.10

#### 5.3.2 Invoice Generation Tests

- **Happy path:** school with policy + template + class assignment + student → invoice created, `invoice_number` set, `balance_due = total_amount`
- **Idempotency:** generate twice for same student+term → second call returns `already_existed=True`
- **Concurrent idempotency (race):** simulate `IntegrityError` on `idempotency_key` UNIQUE → returns existing
- **Annual upfront:** `policy.payment_mode='annual_upfront'` → `AnnualInvoiceService`, `fee_term_id=NULL` on invoice
- **Admission:** term starts before `student.admission_date` in bulk → `BEFORE_ADMISSION` skip, not error
- **Ad-hoc charge:** student has adhoc charge for this term → appears as line item (`component_id=NULL`)
- **Credit auto-apply:** student has credit balance → Step 5.5 creates payment allocation, `balance_due` reduced

#### 5.3.3 Payment Tests

- Full offline cash payment → `invoice.status=paid`, `balance_due=0`, `receipt_number` set
- Partial payment → `invoice.status=partial`, `balance_due` correct
- Payment > balance → `PaymentAmountMismatchError` (422)
- Terminal invoice payment → `InvoiceTerminalError` (409)
- Multi-invoice: Rs15000 across 3 invoices in one payment → 3 allocations, all invoices updated
- PDC: `record_pdc()` → invoice NOT updated. `clear_pdc()` → invoice updated, status recomputed
- Reversal: `reverse_payment()` → all allocations reversed, invoices go back to `issued/partial`, PDF cache cleared
- Scholarship payer: `payer_type='scholarship'`, `payer_name='PM Vidyalakshmi'` → stored on `Payment`, visible in reports

#### 5.3.4 Gap-Specific Integration Tests

| Gap | Critical Integration Test |
|---|---|
| Gap 1 (Credit) | Parent pays Rs70k advance for Rs60k annual fee → Rs10k credit created. Next invoice generation auto-applies Rs10k → `balance_due` reduced |
| Gap 3 (Fee Certificate) | Student has 4 paid invoices with tuition components → certificate shows correct `tuition_amount_billed` |
| Gap 7 (Ad-hoc) | Admin adds Rs500 lab damage charge for Term 2 → appears in Term 2 invoice, `is_billed=True` after, not in Term 3 |
| Gap 10 (Waiver) | Principal waives Rs3000 on issued invoice → `total_amount` decreases, `balance_due` refreshed, PDF cache cleared |
| Gap 11 (GST) | Transport component with `gst_type='cgst_sgst'`, `rate=18%` → `cgst=9%`, `sgst=9%` on `invoice_item`. IGST for inter-state. |
| Gap 12 (Reminders) | Run cron twice same day → second run sends zero reminders (UNIQUE index on `invoice+trigger+date`) |
| Gap 13 (Siblings) | Link 3 siblings → rank 1,2,3. Rank 2 gets 10% discount, rank 3 gets 20%. Unlink rank 2 → rank 3 becomes rank 2. |
| Gap 15 (Carry-forward) | Run year-end closing → students with balance get carry-forward records. Re-run same closing → UPSERT updates amounts (does not duplicate) |
| Gap 17 (Bank recon) | Upload 10 NEFT entries: 3 exact UTR matches (ignored), 4 fuzzy name+amount matches (auto_matched), 3 no match (pending) |
| Gap 18 (Tally sync) | Export Tally with `tally_only_new=True` → batch created, payments marked. Second export → zero new rows (all already synced) |

### 5.4 Tier 3: API Integration Tests

Use `pytest` + `httpx TestClient` with real JWTs. Require running test DB + Redis.

#### 5.4.1 Authentication & Authorization (Must Pass 100%)

- Missing JWT → HTTP 401 on every protected endpoint
- Expired JWT → HTTP 401
- Wrong role (teacher on finance endpoint) → HTTP 403
- Finance module not subscribed for school → HTTP 403
- POST body contains `school_id=99` for `school_id=1` user → record created with `school_id=1` (JWT wins)
- School 1 user reads invoice belonging to school 2 → HTTP 404 (**not** 403 — must not reveal existence)

#### 5.4.2 Webhook Endpoint (Special: No JWT)

- Missing `X-Razorpay-Signature` header → HTTP 400
- Valid signature, `payment.captured` event → HTTP 200, payment recorded async
- Duplicate `event_id` (Razorpay retry) → HTTP 200 on both, no duplicate payment
- Amount mismatch in event → HTTP 200, `status='amount_mismatch'`, invoice NOT updated
- Unknown `account_id` → HTTP 200 (Razorpay stops retrying), logged as ignored
- **CRITICAL:** POST JSON then read `body()` → HMAC fails. Verify `raw_body` is read FIRST in `webhook_router.py`

#### 5.4.3 Report Endpoints

- `GET /reports/fee-collection?export_format=xlsx` → `Content-Disposition: attachment`
- `GET /reports/outstanding?export_format=csv` → first 3 bytes are `0xEF 0xBB 0xBF` (UTF-8 BOM)
- `GET /reports/tally-export?tally_only_new=true` → `X-Tally-Batch-Id` header present
- `GET /reports/balance-carry-forward?to_year_id=6` → only unbilled records returned

### 5.5 Tier 4: End-to-End Tests

Run against fully deployed staging environment. Simulate complete real-world journeys.

#### E2E Journey 1: Full Academic Year (Term-Based School)

1. `POST /fee-structure/fee-payment-policies` (`payment_mode='term_based'`)
2. Create `FeeComponents` (Tuition Rs15000, Transport Rs2000 zone-priced, Uniform Rs1000)
3. Create 4 `FeeTerms` (Q1–Q4 with `due_dates`)
4. Create `FeeTemplate` with all 3 components; `applicable_terms=[1]` for Tuition (annual)
5. Assign template to Grade5A for both boys and girls segments
6. `POST /invoices/bulk-generate` for Grade5A, Term 1 → all students get invoices with Tuition+Transport+Uniform
7. `POST /invoices/bulk-generate` for Term 2 → students get Transport+Uniform ONLY (Tuition not in Term 2)
8. `POST /payments/offline` for 3 students (full cash payment)
9. `GET /reports/fee-collection` → confirms payments appear
10. `GET /reports/outstanding` → confirms remaining students
11. `GET /invoices/{id}/pdf` → PDF URL returned, re-request serves from R2 cache

#### E2E Journey 2: Razorpay Online Payment

1. `POST /invoices/generate` for one student → `invoice.status=issued`
2. `POST /payments/razorpay/create-order {invoice_id}` → `razorpay_order_id` returned
3. Simulate Razorpay checkout (test mode) with card `4111 1111 1111 1111`
4. `POST /payments/razorpay/confirm` with correct HMAC → `status=pending_webhook`
5. Simulate webhook POST with `payment.captured` payload (valid HMAC)
6. Wait 2s. `GET /invoices/{id}` → `status=paid`, `balance_due=0`
7. `GET /reports/tally-export` → payment appears as Receipt Voucher row

#### E2E Journey 3: Cheque Bounce Recovery

1. Record cheque payment for Rs15000 → `invoice.status=paid`
2. Bank returns cheque as bounced 3 days later
3. `POST /payments/{id}/reverse {reason: 'Cheque no. 001234 returned - insufficient funds'}` → HTTP 200
4. `GET /invoices/{id}` → status reverts to `issued`, `balance_due=15000`, PDF cache cleared
5. Parent re-pays via NEFT → record new payment, `status=paid` again
6. Receipt book report shows original cheque as VOIDED + new NEFT entry

#### E2E Journey 4: Mid-Year Admission

1. School already has Term 1 invoices generated for all students
2. New student admitted November 1 (Term 2 start)
3. `GET /invoices/validate-admission?student_id=X&fee_term_id=T1` → `is_mid_year=true`
4. `POST /invoices/bulk-generate` for Term 1 → new student SKIPPED (`BEFORE_ADMISSION` reason)
5. `POST /invoices/generate-admission {student_id, fee_term_id: T2}` → invoice includes ALL components (Tuition + annual charges)
6. `POST /invoices/bulk-generate` for Term 3 → new student included normally

#### E2E Journey 5: Year-End Closing with Carry-Forward

1. 5 students have outstanding balances at year end (2024-25)
2. `POST /academic-year/5/close {to_year_id: 6}` → 5 carry-forward records created
3. `GET /reports/balance-carry-forward?to_year_id=6` → 5 records, total outstanding
4. Re-run `POST /academic-year/5/close` → same 5 records UPSERTED, not duplicated
5. `GET /reports/outstanding?to_year_id=6&include_carry_forward=true` → current + prior-year outstanding

### 5.6 Load & Performance Tests

Use k6 or Locust. Run against staging. Targets based on a school with 1000 students.

| Test Scenario | Target / Tool |
|---|---|
| Bulk generate 500 students | < 60 seconds total. k6 single request with large class. |
| Concurrent bulk generate (3 classes simultaneously) | No deadlocks. All savepoints handled. k6 parallel workers. |
| Fee collection report (10,000 rows) | < 2 seconds. Verify indexed queries in `report_repo.py`. |
| Outstanding report (2000 students, 60% outstanding) | < 3 seconds. |
| Module check Redis warm | < 1ms. Verify Redis TTL is 300s (5 min). |
| Module check Redis cold (after flush) | < 20ms. DB query + cache write. |
| Tally export 5000 rows xlsx | < 10 seconds. File < 5MB. |
| PDF bulk 100 invoices ZIP | < 30 seconds. |
| 100 concurrent payment confirmations | Zero duplicate invoices. Idempotency key UNIQUE constraint tested under load. |
| Webhook burst (50 events in 5 seconds) | All events stored. `BackgroundTasks` process without dropping. |

> Recommended tools: **k6** for HTTP load, **pytest-asyncio** for concurrency unit tests, **Postman collections** for API smoke tests, **locust** for sustained load simulation.

---

## 6. Production Readiness

### 6.1 Pre-Launch Checklist

#### Infrastructure

- [ ] `weasyprint>=60.0` added to `requirements.txt` (`libpango`, `cairo` system deps in `Dockerfile`)
- [ ] `openpyxl>=3.1.0` added to `requirements.txt`
- [ ] `pg_trgm` extension enabled on Supabase PostgreSQL (for Gap 17 fuzzy match)
- [ ] All 15 raw SQL migrations run in order on production DB
- [ ] All Alembic migrations run (`alembic upgrade head`)
- [ ] PgBouncer port `6543` in `DATABASE_URL` (not port `5432`)
- [ ] Supabase RLS policies verified with cross-school test query

#### Razorpay

- [ ] At least ONE school configured with Razorpay test credentials
- [ ] `razorpay_account_id` set on school record (webhook routing depends on this)
- [ ] Webhook URL configured in Razorpay dashboard: `https://api.acadionai.in/api/v1/finance/webhooks/razorpay`
- [ ] Webhook secret encrypted via `EncryptionService` and stored in school record
- [ ] Webhook router registered **WITHOUT** JWT dependency
- [ ] `PUT /schools/payment-config` self-serve endpoint built (**currently missing**)
- [ ] Amount mismatch scenario tested: crafted webhook with wrong paise → `status='amount_mismatch'`, NO payment created
- [ ] Duplicate webhook idempotency tested: same `event_id` twice → second is no-op

#### Secrets & Security

- [ ] `ENCRYPTION_KEY` in Render Secret Manager (32-byte Fernet key, never in code or git)
- [ ] `JWT_SECRET` in Render Secret Manager
- [ ] All Razorpay credentials stored encrypted (`EncryptionService`), never in plaintext
- [ ] `schools.school_code` set for EVERY school before first invoice generation
- [ ] Key rotation job (`workers/key_rotation.py`) scheduled every 90 days

#### Observability

- [ ] Sentry DSN configured in Render environment (production only)
- [ ] Structured logging enabled (JSON logs with `request_id`, `school_id`, `user_id`)
- [ ] Sentry alert: `payment.captured` `CRITICAL` log → PagerDuty/Slack
- [ ] Sentry alert: HTTP 500 rate > 1% over 5 minutes → immediate alert
- [ ] PostHog finance module events tracked (fee structure setup, invoice generation, payment completion)

### 6.2 Stubs That Need Real Implementation

> These are production blockers if the features are customer-facing at launch.

| Stub / TODO | Sprint / Priority |
|---|---|
| FCM push notifications (`pdf_service.py`, `voucher_service.py` TODOs) | Sprint 12 / MEDIUM — not a launch blocker if parents use web only |
| MSG91/WhatsApp fee reminders (`FeeReminderCronService._send_message` stub) | Sprint 12 / MEDIUM — not a launch blocker |
| `PUT /schools/payment-config` endpoint (self-serve Razorpay setup) | Sprint 9 / **HIGH — launch blocker** for multi-school rollout |
| Tally Phase 2 XML push to Tally Prime | Future sprint / LOW — xlsx export sufficient for Year 1 |
| Refund initiation from AcadionAI (currently must use Razorpay dashboard) | Sprint 9 / **HIGH — launch blocker** for schools doing refunds |
| Payment link generation (Razorpay payment links API) | Sprint 10 / MEDIUM |

### 6.3 Top 10 Risks Before Go-Live

| # | Risk | Mitigation |
|---|---|---|
| 1 | WeasyPrint not in Docker — all PDF endpoints will fail with `RuntimeError` | Add to `requirements.txt` + `Dockerfile` before deployment. Test in Docker, not locally. |
| 2 | `schools.school_code` NULL — invoice number generation will fail for any school without it | Add `NoSchoolCodeError` check (already built). Add validation to school onboarding flow. |
| 3 | Webhook router registered WITH JWT — all Razorpay webhooks silently fail | Verify `webhook_router.py` registered separately in `app/main.py` without JWT dependency. |
| 4 | `DATABASE_URL` using port `5432` instead of `6543` — connection pool exhaustion at scale | Confirm PgBouncer port in all environment configs. |
| 5 | Amount mismatch not alerting — fraudulent payments silently stored without `CRITICAL` log | Verify `CRITICAL` log and `status='amount_mismatch'` path in `razorpay_webhook_service.py`. |
| 6 | No `PUT /schools/payment-config` — schools cannot self-configure Razorpay | Build this endpoint in Sprint 9 before multi-school launch. |
| 7 | `pg_trgm` not enabled — Gap 17 fuzzy bank match silently falls back, logs warning | Run `CREATE EXTENSION IF NOT EXISTS pg_trgm` on Supabase. Verify in staging. |
| 8 | `ENCRYPTION_KEY` rotation not scheduled — 90-day key rotation is a compliance requirement | Schedule `workers/key_rotation.py` as Render Cron job. |
| 9 | RLS policies not tested with live data — cross-school data leak possible | Write automated RLS test: `school_2_direct_db_connection.execute('SELECT * FROM invoices WHERE school_id=1')` must return 0 rows. |
| 10 | Bulk PDF returns metadata dict, not ZIP bytes — `POST /invoices/bulk-pdf` not usable | Known open item. Fix to return `StreamingResponse` with ZIP bytes. |

---

## 7. Next Steps Roadmap

### 7.1 Phase 1: Integration Testing Sprint (2 weeks)

**Goal:** Every service integration test passes against a real Supabase test instance. Zero regressions. Razorpay test-mode end-to-end confirmed.

- Set up `docker-compose.test.yml` with PostgreSQL 15 + Redis 7 + `pg_trgm` extension
- Run all 15 raw SQL migrations + Alembic migrations in CI
- Write `conftest.py` with school, academic_year, policy, template, class, student fixtures
- Run Tier 2 service integration tests (target: 95% pass)
- Run Tier 3 API integration tests (target: 90% pass)
- Razorpay test-mode: complete Journey 2 (online payment) end-to-end with ngrok
- Verify WeasyPrint in Docker: `GET /invoices/{id}/pdf` returns valid PDF URL
- Add bulk-pdf `StreamingResponse` fix (known open item)
- Build `PUT /schools/payment-config` endpoint (Risk #6)

### 7.2 Phase 2: Staging UAT with Pilot School (1 week)

**Goal:** One real school admin uses the finance module end-to-end. All 5 E2E journeys completed. Zero data integrity issues found.

- Deploy to Render staging with `rzp_test_` keys
- Onboard one pilot school: create FeeComponents, FeeTerms, FeeTemplate, ClassFeeAssignment
- Generate bulk invoices for the pilot school (100+ students)
- Process 10+ test payments (mix of cash, NEFT, Razorpay)
- Download invoice PDFs, receipt PDFs, Tally export
- Run year-end closing for the previous year (Gap 15)
- Test all report endpoints with real data
- Get sign-off from the pilot school admin

### 7.3 Phase 3: Other Modules (Parallel Track)

> The finance module is complete enough to hand off to QA. Development should advance to other modules in parallel. Do not wait for full finance QA before starting the next module.

| Module | Finance Dependencies |
|---|---|
| Academic Module | No hard dependency on finance. Can be built in parallel. |
| Timetable Module | No hard dependency on finance. Can be built in parallel. |
| Transport Module | `transport_zone_service.py` in finance already handles zone pricing. Transport module needs class_stop assignments. |
| Communication Module | `FeeReminderCronService` stub calls MSG91/WhatsApp. Communication module can own this infrastructure. |
| LMS Module | No dependency on finance. |
| HR Module | Expense vouchers may share logic with HR payroll. Keep modules separate. |

### 7.4 Phase 4: Sprint 9–12 Gap Follow-Ups

| Sprint | Pending Work |
|---|---|
| **Sprint 9** | `PUT /schools/payment-config` (self-serve Razorpay), `POST /payments/{id}/refund` (initiate refund from AcadionAI), payment_reversal confirmation flow for accountants |
| **Sprint 10** | MSG91/WhatsApp reminder gateway integration (`FeeReminderCronService._send_message`), Payment link generation (Razorpay Links API), GST-compliant invoice PDF template updates |
| **Sprint 11** | Sibling discount automation trigger on student admission (auto-detect and link), Tally sync UI (show export history in admin dashboard) |
| **Sprint 12** | Balance carry-forward Mode B (add as invoice line item), Composite annual upfront bulk generation, Bulk bank reconciliation CSV template download, Razorpay X (virtual accounts for NEFT) |

### 7.5 Phase 5: Production Launch

1. Switch one school from test Razorpay keys to live keys
2. Rs1 smoke test with live keys: create order → pay → webhook fires → invoice marked paid
3. Monitor Sentry for 48 hours post-launch
4. Gradual rollout: 5 schools first, then 20, then full
5. Post-launch monitoring: payment conversion rate, webhook failure rate, PDF generation time, report query time

---

## 8. Final Recommendation

### 8.1 Is the Module Production-Ready?

**Not yet, but it is UAT-ready.** The base implementation is architecturally sound, covers the real-world feature set of commercial Indian school ERP products, and enforces all critical financial invariants. What it needs before production:

- Integration testing against real infrastructure
- WeasyPrint in Docker
- The `PUT /schools/payment-config` endpoint
- Razorpay test-mode UAT sign-off

### 8.2 Biggest Weak Points Right Now

1. **WeasyPrint not in Dockerfile** — ALL PDF generation will fail in production until this is fixed.
2. **No self-serve Razorpay configuration** — Schools cannot onboard themselves. Every school requires a super-admin DB operation.
3. **No refund initiation** — Schools must log into Razorpay dashboard to initiate refunds. This breaks the accountant workflow.
4. **MSG91/WhatsApp stubs** — Fee reminder communication (Gap 12) will log `'STUB'` instead of sending. Parents won't get reminders.
5. **Tally Phase 2** — XML push to Tally Prime is not built. Schools doing live Tally sync need manual xlsx import.

### 8.3 What Would Fail First Under Real Users

1. **WeasyPrint missing** — first parent trying to download their invoice PDF gets a 500 error.
2. **`school_code` NULL on a school** — first bulk invoice generation attempt crashes silently.
3. **Webhook router behind JWT** — every Razorpay payment silently stays at `'pending_webhook'` forever.
4. **Amount mismatch not handled** — a Rs1 payment for a Rs5000 invoice would mark the invoice as paid if the check is bypassed.

### 8.4 Fastest Path to Stable Launch

> **2 weeks of focused integration testing + Docker fix + Razorpay UAT = production-ready for the first 10 schools.**

- **Week 1:** Fix Docker (WeasyPrint), fix bulk-pdf `StreamingResponse`, build `PUT /schools/payment-config`, run all integration tests.
- **Week 2:** Razorpay test-mode full E2E, UAT with one pilot school admin, Sentry configured, staging sign-off.
- **Week 3:** Limited production rollout (5 schools), live-key smoke test, 48-hour monitoring window.

Advance to other modules (Academic, Timetable, LMS) in parallel during testing. The finance module is feature-complete and should not block the rest of the platform.

---

*AcadionAI Finance Module Reference v2.0 · April 2026 · Confidential · Internal Use Only*