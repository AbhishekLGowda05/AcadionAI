# AcadionAI Frontend RBAC + API Access Audit

Updated: 2026-04-11
Audience: Frontend developers integrating role-based UI against the current backend codebase
Scope: Code-backed audit of auth, RBAC, tenant scoping, module gates, route registration, and critical request/response contracts

## 1. Canonical Roles

Source of truth:
- `backend/app/core/constants.py`
- `backend/app/dependencies/auth.py`
- `backend/app/core/security.py`

| Role | Scope | Description | Typical persona |
|---|---|---|---|
| `super_admin` | System | Platform-wide operator; may operate across schools | Acadion AI internal ops |
| `admin` | School | Full school administrator | Principal, school head |
| `accountant` | School | Finance operator | Accountant, bursar |
| `teacher` | School | Teaching staff | Subject teacher, class teacher |
| `staff` | School | Non-teaching operational staff | Front office, support staff |
| `student` | School | End-user student access | Student portal user |

Product labels that are not canonical backend roles:
- `parent` is not present in `ALLOWED_ROLES`. Parent/guardian UX exists conceptually, but there is no canonical `parent` JWT role today.
- `support staff` should map to `staff`.
- `school_admin` appears in some finance routers, but it is not in the canonical role registry and is therefore inconsistent with auth middleware.

## 2. Tenant and Auth Model

Rules enforced by backend:
- Every protected route expects `Authorization: Bearer <JWT>`.
- `school_id` is derived from `JWT.app_metadata.school_id`, never from request body, query, or headers.
- `role` is derived from `app_metadata.app_role`, then `app_metadata.role`, then top-level `role`.
- Non-`super_admin` users must have a `school_id`.
- Auth middleware rejects roles not in `ALLOWED_ROLES`.
- Redis may override role or deactivate a user:
  - `user:{user_id}:role_override`
  - `user:{user_id}:is_active`

Required headers:

```http
Authorization: Bearer <access_token>
Content-Type: application/json
```

Optional:

```http
X-Request-ID: <uuid>
```

JWT shape expected by backend:

```json
{
  "sub": "user-uuid",
  "email": "user@example.com",
  "app_metadata": {
    "app_role": "admin",
    "school_id": 2,
    "is_active": true
  },
  "exp": 1744382400
}
```

## 3. Frontend Access Matrix

Legend:
- `FULL` = show and enable standard module UI
- `READ` = show read-only views
- `COND` = show scoped/limited UI only
- `NONE` = hide module entry point

| Module | super_admin | admin | accountant | teacher | staff | student |
|---|---|---|---|---|---|---|
| Auth | FULL | FULL | FULL | FULL | FULL | FULL |
| Core / Settings | FULL | FULL | READ | READ | READ | COND |
| Academic | FULL | FULL | NONE | FULL | COND | COND |
| Student Management | FULL | FULL | READ | FULL | FULL | COND |
| Communication | FULL | FULL | COND | FULL | FULL | COND |
| Finance | FULL | FULL | FULL | NONE | NONE | NONE |
| HR | FULL | FULL | READ | COND | COND | NONE |
| AI Quota / Usage | FULL | FULL | NONE | COND | COND | COND |

Frontend cautions:
- Academic routes are largely `authenticated + module-enabled`, not role-gated at router level. UI must hide staff/admin actions explicitly.
- Student Management routes are also broadly `authenticated + module-enabled`, except bulk routes which are staff-only.
- Communication has clear role helpers and is the cleanest module for frontend RBAC.
- Finance has a mix of mounted and unmounted routers. Only mounted routers should be integrated.

## 4. Module Gate Rules

Source of truth:
- `backend/app/dependencies/module_guard.py`

Modules enforced in code:
- `academic`
- `student_management`
- `communication`
- `finance`
- `hr`

Behavior:
- If module is disabled for the school, backend returns `403`.
- If school is inactive or suspended, backend returns `403`.

Frontend rule:
- Do not show module navigation only from role.
- Show module navigation only if both role and module subscription allow it.

## 5. Auth Endpoints

Base path: `/api/v1/auth`

| Method | Path | Access | Frontend notes |
|---|---|---|---|
| `POST` | `/auth/login` | Public | Returns token pair and user context |
| `POST` | `/auth/refresh` | Public | Use for silent refresh |
| `POST` | `/auth/forgot-password` | Public | OTP reset flow |
| `POST` | `/auth/verify-otp` | Public | Returns reset token |
| `POST` | `/auth/reset-password` | Public | Consumes reset token |
| `POST` | `/auth/logout` | Any authenticated user | Clear session |
| `GET` | `/auth/me` | Any authenticated user | Primary frontend bootstrap endpoint |
| `POST` | `/auth/change-password` | Any authenticated user | Self-service |
| `POST` | `/auth/admin/reset-password` | `admin` | School admin only |
| `POST` | `/auth/admin/users` | `admin` | School admin only |
| `POST` | `/auth/admin/users/bulk-import` | `admin` | School admin only |
| `GET` | `/auth/admin/users/bulk-import/{job_id}` | `admin` | School admin only |

Critical contract: login

```json
{
  "username": "admin@school.example",
  "password": "StrongP@ss123"
}
```

Frontend should expect:
- access token
- refresh token
- user/profile info for bootstrapping role-aware UI

Common auth errors:
- `401` invalid or expired token
- `401` deactivated account
- `429` auth rate limit

## 6. Core / Admin / Settings Endpoints

Base path: `/api/v1/core`

Access groups:
- `super_admin` only
  - `POST /schools`
  - `GET /schools`
  - `POST /schools/{school_id}/suspend`
  - `POST /schools/{school_id}/activate`
  - `GET /audit/login-attempts`
- `admin` only
  - `GET /schools/me/config`
  - `GET /schools/me/dashboard`
  - `GET /schools/me/onboarding`
  - `GET /schools/me/activity-feed`
  - `PATCH /schools/{school_id}`
  - `PATCH /schools/{school_id}/payment-config`
  - `GET /schools/{school_id}/payment-config-status`
  - `POST /schools/{school_id}/logo`
  - `POST /schools/{school_id}/academic-years`
  - `PATCH /academic-years/{year_id}`
  - `POST /academic-years/{year_id}/activate`
  - `GET /profiles`
  - `GET /profiles/search`
  - `GET /profiles/{user_id}`
  - `POST /profiles`
  - `POST /profiles/bulk`
  - `POST /profiles/staff`
  - `POST /profiles/{user_id}/deactivate`
  - `POST /profiles/{user_id}/activate`
  - `POST /profiles/{user_id}/deactivate-and-revoke`
  - `POST /roles/assign`
  - `POST /roles/revoke`
  - `POST /roles/bulk-assign`
  - `GET /roles/{role_name}/users`
  - `GET /modules/school`
  - `POST /modules/enable`
  - `POST /modules/disable`
  - `PATCH /modules/plan`
  - `GET /modules/{module_id}/status`
  - `GET /ai/quota`
  - `GET /ai/usage`
  - `GET /ai/usage/summary`
  - `GET /audit/logs`
  - `GET /audit/logs/count`
  - `GET /audit/records/{table_name}/{record_id}`
  - `GET /audit/users/{user_id}/activity`
  - `POST /api-keys`
  - `GET /api-keys`
  - `POST /api-keys/{key_id}/rotate`
  - `POST /api-keys/{key_id}/deactivate`
  - `GET /settings`
  - `GET /settings/{setting_key}`
  - `PUT /settings`
  - `PUT /settings/bulk`
  - `DELETE /settings/{setting_key}`
  - `GET /config-cache`
  - `POST /config-cache/refresh`
- `admin` or `teacher`
  - `GET /profiles/filtered`
- Any authenticated user
  - `GET /schools/me/with-active-year`
  - `GET /schools/{school_id}`
  - `GET /schools/{school_id}/academic-years`
  - `GET /profiles/me`
  - `PATCH /profiles/{user_id}`
  - `PATCH /profiles/{user_id}/aadhaar`
  - `POST /profiles/{user_id}/photo`
  - `GET /roles`
  - `GET /roles/me`
  - `GET /roles/me/permissions`
  - `GET /modules`
  - `GET /ai/remaining-credits`
  - `GET /preferences`
  - `PATCH /preferences`

Frontend restrictions:
- `PATCH /profiles/{user_id}` is not router-restricted, but the handler allows self-update for non-admins and updating others only for admin/super_admin.
- Do not show school management or role management to non-admins.
- Do not show cross-school surfaces to `admin`; only `super_admin` gets them.

## 7. Communication Endpoints

Mounted base path: `/api/v1/communication`

Role helpers:
- `get_comm_user` = any authenticated user with communication module enabled
- `get_comm_staff_user` = `admin`, `super_admin`, `teacher`, `staff`
- `get_comm_admin_user` = `admin`, `super_admin`

### 7.1 Announcements

| Method | Path | Access |
|---|---|---|
| `POST` | `/communication/announcements` | staff |
| `GET` | `/communication/announcements` | any authenticated |
| `GET` | `/communication/announcements/{announcement_id}` | any authenticated |
| `PATCH` | `/communication/announcements/{announcement_id}` | staff |
| `DELETE` | `/communication/announcements/{announcement_id}` | admin |
| `POST` | `/communication/announcements/{announcement_id}/publish` | admin |
| `POST` | `/communication/announcements/{announcement_id}/approve` | admin |

Announcement request contract:

```json
{
  "title": "School reopens Monday",
  "content": "All students must report by 8:30 AM.",
  "attachment_urls": [],
  "target_audience": "students",
  "priority": "high",
  "class_id": 6,
  "subject_id": null,
  "academic_year_id": 1
}
```

Announcement enums:
- `target_audience`: `all`, `students`, `parents`, `teachers`, `staff`
- `priority`: `low`, `normal`, `high`, `urgent`

### 7.2 Announcement reactions

| Method | Path | Access |
|---|---|---|
| `POST` | `/communication/announcements/{announcement_id}/reactions` | any authenticated |
| `DELETE` | `/communication/announcements/{announcement_id}/reactions` | any authenticated |
| `GET` | `/communication/announcements/{announcement_id}/reactions` | any authenticated |

Reaction contract:

```json
{
  "message_id": 101,
  "reaction": "👍"
}
```

Allowed reactions:
- `👍`
- `❤️`
- `😮`
- `😢`
- `🎉`

### 7.3 Tickets

| Method | Path | Access |
|---|---|---|
| `POST` | `/communication/tickets` | any authenticated |
| `GET` | `/communication/tickets` | any authenticated |
| `GET` | `/communication/tickets/{ticket_id}` | any authenticated |
| `PATCH` | `/communication/tickets/{ticket_id}` | staff |
| `POST` | `/communication/tickets/{ticket_id}/assign` | staff |
| `POST` | `/communication/tickets/{ticket_id}/status` | staff |

Ticket create contract:

```json
{
  "title": "Fee clarification",
  "description": "Invoice total does not match receipt",
  "student_id": 42,
  "priority": "medium",
  "category": "fees"
}
```

Ticket enums from code:
- `status`: `open`, `in_progress`, `waiting_on_parent`, `waiting_on_school`, `resolved`, `closed`
- `priority`: `low`, `medium`, `high`, `urgent`
- `category`: `academic`, `fees`, `attendance`, `transport`, `behaviour`, `health`, `general`

### 7.4 Ticket messages

| Method | Path | Access |
|---|---|---|
| `POST` | `/communication/tickets/{ticket_id}/messages` | any authenticated |
| `GET` | `/communication/tickets/{ticket_id}/messages` | any authenticated |

Ticket message contract:

```json
{
  "ticket_id": 55,
  "message": "I have raised this to the accounts team.",
  "attachment_urls": []
}
```

Frontend behavior:
- `is_internal` is determined by backend role logic.
- Internal notes should render only for staff-capable users.
- Messages are append-only; there is no edit route.

### 7.5 Ticket participants

| Method | Path | Access |
|---|---|---|
| `POST` | `/communication/tickets/{ticket_id}/participants` | staff |
| `GET` | `/communication/tickets/{ticket_id}/participants` | any authenticated |
| `DELETE` | `/communication/tickets/{ticket_id}/participants/{user_id}` | staff |

UI guidance:
- Student can view announcements, react, create tickets, read own ticket threads.
- Student cannot approve/publish/delete announcements or manage ticket assignments/status.
- Accountant can create tickets and participate in threads, but cannot use communication staff/admin routes.

## 8. Student Management Endpoints

Mounted base path: `/api/v1/students`
Module gate: `student_management`

Important backend reality:
- Standard student routes are not role-gated at router level.
- Bulk routes are role-gated.
- Frontend must hide create/edit/mutation tools for `student`.

### 8.1 Standard routes

All of these are currently `authenticated + module enabled`:

| Method | Path |
|---|---|
| `POST` | `/students` |
| `GET` | `/students` |
| `GET` | `/students/{student_id}` |
| `GET` | `/students/{student_id}/dashboard` |
| `PATCH` | `/students/{student_id}` |
| `PATCH` | `/students/{student_id}/status` |
| `POST` | `/students/{student_id}/deactivate` |
| `POST` | `/students/{student_id}/reactivate` |
| `PATCH` | `/students/{student_id}/correct-admission` |
| `POST` | `/students/{student_id}/class-history` |
| `POST` | `/students/{student_id}/transfer-section` |
| `POST` | `/students/{student_id}/graduate` |
| `GET` | `/students/{student_id}/class-history` |
| `GET` | `/students/{student_id}/current-class` |
| `POST` | `/students/{student_id}/guardians` |
| `GET` | `/students/{student_id}/guardians` |
| `PATCH` | `/students/{student_id}/guardians/{contact_id}` |
| `DELETE` | `/students/{student_id}/guardians/{contact_id}` |
| `POST` | `/students/{student_id}/guardians/{contact_id}/set-primary` |
| `POST` | `/students/{student_id}/guardians/{contact_id}/link-portal` |
| `POST` | `/students/{student_id}/guardians/{contact_id}/unlink-portal` |
| `GET` | `/students/{student_id}/guardians/emergency` |
| `GET` | `/students/{student_id}/guardians/{contact_id}/pickup-authorization` |
| `GET` | `/students/parent/{parent_profile_id}/children` |
| `POST` | `/students/{student_id}/documents` |
| `GET` | `/students/{student_id}/documents` |
| `GET` | `/students/{student_id}/documents/compliance` |
| `GET` | `/students/{student_id}/documents/{document_id}` |
| `PATCH` | `/students/{student_id}/documents/{document_id}/verify` |
| `PUT` | `/students/{student_id}/measurements` |
| `GET` | `/students/{student_id}/measurements` |
| `GET` | `/students/reports/class-strength` |
| `GET` | `/students/reports/gender-ratio` |
| `GET` | `/students/reports/document-compliance` |
| `GET` | `/students/reports/medical-alerts` |
| `GET` | `/students/reports/academic-status-distribution` |
| `GET` | `/students/reports/admission-trends` |
| `GET` | `/students/reports/dashboard-kpis` |
| `GET` | `/students/reports/pending-verification` |
| `GET` | `/students/reports/size-distribution` |
| `GET` | `/students/{student_id}/achievements` |
| `POST` | `/students/{student_id}/achievements` |
| `PATCH` | `/students/{student_id}/achievements/{achievement_id}/verify` |

### 8.2 Bulk router

Bulk routes are restricted to:
- `admin`
- `teacher`
- `staff`
- `super_admin`

Current mounted bulk path prefix: `/students/bulk`

Frontend rule:
- Hide all bulk actions from `accountant` and `student`.
- Treat all student mutations as staff-only in UI, even if backend router is broader today.

Critical contract: enroll student

```json
{
  "user_id": "550e8400-e29b-41d4-a716-446655440010",
  "first_name": "Arjun",
  "last_name": "Sharma",
  "date_of_birth": "2012-05-15",
  "gender": "male",
  "admission_number": "ADM-2026-001",
  "enrollment_date": "2026-04-01",
  "academic_status": "active",
  "blood_group": "O+",
  "medical_notes": null,
  "admission_class": 6
}
```

## 9. Academic Endpoints

Mounted base path: `/api/v1/academic`
Module gate: `academic`

Important backend reality:
- Academic routes are module-gated but not role-gated at router level.
- Every academic route currently accepts any authenticated role if the module is enabled.
- Frontend must enforce stricter UX than the backend currently does.

Academic resources currently exposed:
- Streams
- Subjects
- Stream-subject links
- Classes
- Class-subject links
- Periods
- Curriculum structures
- Teaching plan templates
- Teaching plans
- Syllabus coverage
- Exam types
- Exams
- Exam-class mappings
- Marks and bulk marks
- Grading scales
- Grade definitions
- Question bank
- Objective exams
- Objective exam questions
- Student objective answers
- Objective exam results
- Baseline assessments
- Baseline assessment scores
- Co-scholastic areas
- Co-scholastic grades
- Report card templates
- Student report cards
- Multiple analytics and bulk endpoints under the same resource families

Frontend-safe role guidance:
- `admin`, `super_admin`: full academic management UI
- `teacher`: teaching, marks, class, and read-heavy academic UI
- `staff`: limited read-only academic lookup UI
- `student`: own academic views only, no structural admin UI
- `accountant`: no academic UI

## 10. Finance Endpoints

Mounted base path: `/api/v1/finance`

### 10.1 Finance routes actually mounted

Confirmed mounted in `backend/app/modules/finance/api/__init__.py`:
- fee structure
- transport zones
- invoices
- payments
- discounts
- late fees
- vouchers / PDFs
- reports
- fee certificates

Finance routers present on disk but not mounted in the main finance router:
- ad-hoc charges
- balance carry-forward
- bank reconciliation
- credit ledger
- fee reminders
- PDC
- sibling discount

Frontend rule:
- Do not integrate unmounted finance routers until registration is added.

### 10.2 Fee structure

Base path: `/api/v1/finance/fee-structure`

Read for `admin` or `accountant`:
- `GET /fee-components`
- `GET /fee-components/{component_id}`
- `GET /fee-terms`
- `GET /fee-terms/{term_id}`
- `GET /fee-templates`
- `GET /fee-templates/{template_id}`
- `GET /class-fee-assignments`
- `GET /class-fee-assignments/{assignment_id}`
- `GET /fee-payment-policies`
- `GET /fee-payment-policies/year/{academic_year_id}`

Write for `admin`:
- `POST /fee-components`
- `PATCH /fee-components/{component_id}`
- `DELETE /fee-components/{component_id}`
- `POST /fee-terms`
- `PATCH /fee-terms/{term_id}`
- `POST /fee-templates`
- `PATCH /fee-templates/{template_id}`
- `DELETE /fee-templates/{template_id}`
- `POST /fee-templates/{template_id}/components`
- `PATCH /fee-templates/{template_id}/components/{line_id}`
- `DELETE /fee-templates/{template_id}/components/{line_id}`
- `POST /fee-templates/{template_id}/components/reorder`
- `POST /class-fee-assignments`
- `PATCH /class-fee-assignments/{assignment_id}`
- `DELETE /class-fee-assignments/{assignment_id}`
- `POST /fee-payment-policies`
- `PATCH /fee-payment-policies/{policy_id}`

Critical contract: create fee component

```json
{
  "name": "Tuition Fee",
  "component_type": "tuition",
  "frequency": "monthly",
  "amount": 5000.0,
  "is_optional": false,
  "description": "Monthly tuition charges"
}
```

### 10.3 Invoices

Base path: `/api/v1/finance/invoices`

`admin` or `accountant`:
- `POST /generate`
- `POST /bulk-generate`
- `GET /`
- `GET /outstanding`
- `GET /by-number/{invoice_number}`
- `GET /{invoice_id}`

`admin` only:
- `POST /{invoice_id}/cancel`

### 10.4 Payments

Base path: `/api/v1/finance/payments`

Current mounted access: `admin` or `accountant`

Routes:
- `POST /offline`
- `POST /razorpay/create-order`
- `POST /razorpay/confirm`
- `POST /allocate`
- `GET /{payment_id}`
- `GET /student/{student_id}`
- `GET /`

### 10.5 Discounts and overrides

Current mounted access:
- read and most assignment actions: `admin` or `accountant`
- discount definition create/update/delete and fee override create/update/delete: `admin`

Routes:
- `GET /discounts`
- `POST /discounts`
- `GET /discounts/{discount_id}`
- `PATCH /discounts/{discount_id}`
- `DELETE /discounts/{discount_id}`
- `GET /students/{student_id}/discounts`
- `POST /students/{student_id}/discounts`
- `PATCH /students/{student_id}/discounts/{assignment_id}`
- `DELETE /students/{student_id}/discounts/{assignment_id}`
- `GET /students/{student_id}/fee-overrides`
- `POST /students/{student_id}/fee-overrides`
- `PATCH /students/{student_id}/fee-overrides/{override_id}`
- `DELETE /students/{student_id}/fee-overrides/{override_id}`

### 10.6 Late fees

Current mounted access:
- `admin` or `accountant`: read and apply
- `admin`: waive

Routes:
- `GET /late-fees`
- `GET /late-fees/{log_id}`
- `POST /late-fees/{log_id}/apply`
- `POST /late-fees/{log_id}/waive`
- `GET /students/{student_id}/late-fees`

### 10.7 Transport zones

Current mounted access:
- `admin` or `accountant`: reads
- `admin`: writes

Routes:
- `GET /transport-zones`
- `POST /transport-zones`
- `GET /transport-zones/{zone_id}`
- `PATCH /transport-zones/{zone_id}`
- `DELETE /transport-zones/{zone_id}`
- `POST /transport-stops/{stop_id}/zone`
- `GET /students/{student_id}/transport-zone-history`

### 10.8 Vouchers and PDFs

Current mounted access:
- `admin` or `accountant`: most reads and voucher creation
- `admin`: category mutations and approve/reject

Routes:
- `GET /expense-categories`
- `POST /expense-categories`
- `PATCH /expense-categories/{category_id}`
- `DELETE /expense-categories/{category_id}`
- `GET /expense-vouchers`
- `GET /expense-vouchers/pending-approval`
- `POST /expense-vouchers`
- `GET /expense-vouchers/{voucher_id}`
- `POST /expense-vouchers/{voucher_id}/approve`
- `POST /expense-vouchers/{voucher_id}/reject`
- `GET /expense-vouchers/{voucher_id}/pdf`
- `GET /invoices/{invoice_id}/pdf`
- `GET /payments/{payment_id}/receipt-pdf`
- `POST /invoices/bulk-pdf`

### 10.9 Reports

Current mounted access: `admin` or `accountant`

Routes:
- `GET /reports/fee-collection`
- `GET /reports/outstanding`
- `GET /reports/student-fee-summary/{student_id}`
- `GET /reports/receipt-book`
- `GET /reports/demand`
- `GET /reports/demand-summary`
- `GET /reports/concessions`
- `GET /reports/refunds`
- `GET /reports/ledger/student`
- `GET /reports/ledger/balance`
- `GET /reports/cash-book`
- `GET /reports/bank`
- `GET /reports/upi`
- `GET /reports/day-book`
- `GET /reports/income-expenditure`
- `GET /reports/expense-vouchers`
- `GET /reports/late-fees`
- `GET /reports/fee-details/{student_id}`
- `GET /reports/tally-export`

### 10.10 Fee certificates

Current mounted router uses `school_admin` / `accountant` in code.
This is an RBAC inconsistency because auth middleware only recognizes `admin`, not `school_admin`.

Routes on disk and mounted:
- `GET /invoices/fee-certificate/{student_id}`
- `GET /invoices/fee-certificates`

Frontend recommendation:
- Treat fee certificate UI as `accountant` only until backend role alignment is fixed.

### 10.11 Webhook

There is a standalone router for:
- `POST /webhooks/razorpay`

But current app-level router does not include `webhook_router`.
Frontend should treat it as not publicly available until mounting is verified.

## 11. Critical Request / Response Contracts

### 11.1 `GET /api/v1/auth/me`

Expected frontend use:
- bootstrap current user
- derive role
- derive tenant
- choose dashboard shell

Typical response shape:

```json
{
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "email": "admin@school.example",
  "school_id": 2,
  "role": "admin",
  "is_active": true
}
```

### 11.2 `POST /api/v1/communication/tickets`

Request:

```json
{
  "title": "Fee clarification",
  "description": "Invoice total does not match receipt",
  "student_id": 42,
  "priority": "medium",
  "category": "fees"
}
```

Response fields frontend should expect:
- `id`
- `ticket_number`
- `status`
- `priority`
- `category`
- `created_at`
- `assigned_to`

### 11.3 `POST /api/v1/communication/tickets/{ticket_id}/status`

Request:

```json
{
  "status": "resolved"
}
```

Errors:
- `403` if caller is not staff-capable
- `404` if ticket is outside tenant scope
- `422` if transition is invalid

### 11.4 `POST /api/v1/finance/payments/offline`

Frontend must supply the finance schema body defined in the payment router schema.
Treat this as `admin`/`accountant` only.

Expected backend outcomes:
- payment created
- receipt / allocation data returned
- `409` if allocation or payment state conflicts
- `422` on validation or business-rule issues

## 12. Test Credentials and Provisioning Status

Important truth from repo audit:
- The repo does not provision ready-to-use Supabase auth users for every role.
- `supabase/seed.sql` seeds schools, modules, and config data, but explicitly tells developers to create auth users manually afterward.
- Therefore, there is no code-backed guarantee that any listed email/password already exists in your current Supabase project.

### 12.1 What the repo does seed

Seeded school context:
- `school_id = 1` reserved for internal/platform accounts
- `school_id = 2` seeded as `Springfield Academy`

### 12.2 What the repo tells developers to create manually

From `supabase/seed.sql` next steps:
- `superadmin@test.acadion`
- `Admin@test.acadion`
- `Teacher@test.acadion`
- `Accountant@test.acadion`
- `FrontOffice@test.acadion`
- `Parent@test.acadion`

These are instructions, not guaranteed live accounts.

### 12.3 Local/unit-test synthetic identities

These exist only in tests and can be used for local mocked frontend work:

| Label | Email | Password | Role | school_id | Notes |
|---|---|---|---|---|---|
| Unit auth fixture | `principal.john.42@acadion.internal` | `StrongP@ss123` | `admin` | `42` | Local test helper only |
| Core fixture admin | `admin@school.test` | not provisioned | `admin` | `1` | Mock current_user only |
| Core fixture teacher | generated | not provisioned | `teacher` | `1` | Mock current_user only |
| Student fixture admin | `admin@testschool.com` | not provisioned | `admin` | `1` | Mock current_user only |
| HR fixture teacher | `teacher@school.com` | not provisioned | `teacher` | `42` | Mock current_user only |

### 12.4 Recommended real QA matrix

If you need actual frontend test accounts, provision these in Supabase Auth with proper `app_metadata`:

| Email | Suggested password | Role | school_id |
|---|---|---|---|
| `superadmin@test.acadion` | `Test@SuperAdmin1` | `super_admin` | `null` |
| `admin@springfield.test` | `Test@Admin1234` | `admin` | `2` |
| `teacher@springfield.test` | `Test@Teacher123` | `teacher` | `2` |
| `staff@springfield.test` | `Test@Staff1234` | `staff` | `2` |
| `accountant@springfield.test` | `Test@Accountant1` | `accountant` | `2` |
| `student@springfield.test` | `Test@Student12` | `student` | `2` |
| `crossschool-admin@test.acadion` | `Test@Admin9999` | `admin` | `999` | negative security test |
| `inactive-teacher@springfield.test` | `Test@Inactive1` | `teacher` | `2` | set inactive in cache/ops |

## 13. Frontend UI Guidance

### `super_admin`
- Show platform-level school management, audit, and global admin UI.
- Do not assume school-scoped dashboards are the default landing view.

### `admin`
- Show full school dashboard.
- Show school settings, user provisioning, academic admin, finance admin, communication admin.
- Hide platform-wide school suspend/activate and super-admin audit surfaces.

### `accountant`
- Show finance navigation and operational screens.
- Show read-only student lookup where needed for payments and invoices.
- Hide academic management, user provisioning, communication announcement moderation.

### `teacher`
- Show academic and class-related screens.
- Show communication staff tools like draft announcements and ticket updates.
- Hide finance and platform settings.

### `staff`
- Show operational student workflows and communication staff tools.
- Hide finance admin and platform admin surfaces.

### `student`
- Show own profile, own academic views, announcements, and ticket participation.
- Hide all admin, finance, user management, and staff mutation UI.

Hide vs disable:
- Hide routes the role will never use.
- Disable only when visibility helps explain missing permission.

## 14. Security Rules

Must never do on frontend:
- Never send `school_id` to choose tenant context.
- Never derive authorization from UI state alone; always combine role + module subscription + backend response.
- Never assume `parent` exists as a first-class JWT role.
- Never integrate finance endpoints that are present on disk but not mounted.

Common backend-enforced restrictions:
- `401` invalid token / expired token / deactivated user
- `403` insufficient role
- `403` module disabled or school suspended
- `404` cross-school resource access
- `422` validation or business rule violation

Known backend gaps you should design around:
- Academic and standard Student Management routers are broader than intended from an RBAC perspective.
- Finance fee certificate router still references `school_admin`.
- Finance webhook router is not mounted at app level.

## 15. Frontend Build Checklist

- Bootstrap from `/api/v1/auth/me`
- Read role from JWT-backed backend response, not from local assumptions
- Maintain module subscription state separately from role
- Treat `student` as read-only across Academic and Student Management even where router-level RBAC is broad
- Limit Finance to mounted routers only
- Use Communication role helpers as the strongest reference implementation for frontend RBAC

