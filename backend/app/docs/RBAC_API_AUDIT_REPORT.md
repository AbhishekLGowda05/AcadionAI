# Acadion AI — RBAC + API Access Audit Report

> **Version:** 1.0.0 | **Generated:** 2026-04-11 | **Backend:** FastAPI + SQLAlchemy (async) + Supabase Auth
> **Purpose:** Frontend integration reference — role-based UI, API calls, permission gates, and security rules.

---

## Table of Contents

1. [Roles Definition](#1-roles-definition)
2. [Module Access Matrix](#2-module-access-matrix)
3. [API Endpoint Access per Role](#3-api-endpoint-access-per-role)
4. [Request / Response Contracts](#4-request--response-contracts)
5. [Authentication & Headers](#5-authentication--headers)
6. [Test Credentials](#6-test-credentials)
7. [Role-Based UI Guidance](#7-role-based-ui-guidance)
8. [Security Rules](#8-security-rules)

---

## 1. Roles Definition

**Source of truth:** `app/core/constants.py` → `ALLOWED_ROLES`

| Role | Description | Scope | Typical Persona |
|------|-------------|-------|----------------|
| `super_admin` | Platform-level operator; manages multiple schools across the SaaS platform | System-level (cross-school) | Acadion AI staff, SaaS operator |
| `admin` | School principal or head administrator; manages all operations within one school | School-level | Principal, Vice-Principal, School Head |
| `accountant` | Finance staff; handles fee collection, invoicing, payments and financial reporting | School-level | Accountant, Bursar, Finance Officer |
| `teacher` | Classroom teacher; manages their own class, grades, timetable, and communication | School-level (own classes) | Subject teacher, Class teacher |
| `staff` | Non-teaching school staff; limited operational access | School-level | Receptionist, Office staff, Support staff |
| `student` | Enrolled student; read-only access to their own data and school announcements | School-level (own data only) | Student (parent portal access via linked guardian) |

**Note:** A `parent` role as a standalone user type is NOT currently in the role registry. Parents access data through the guardian portal — their guardian account is linked to a student record via `profiles.user_id`. When a parent logs in, they use the `student` role context scoped to their linked children.

---

## 2. Module Access Matrix

### Legend
- FULL = Full Access
- READ = Read Only
- COND = Conditional / Own Records Only
- NONE = No Access

### 2.1 Module Subscription Gates

All modules (except `auth`) are gated by a module subscription check in the `require_module()` dependency. If a school has not subscribed to a module, all users — regardless of role — get `403 Module not enabled`.

**Active modules:** `academic`, `student_management`, `communication`, `finance`, `hr`

### 2.2 Auth Module Access

| Action | super_admin | admin | accountant | teacher | staff | student |
|--------|-------------|-------|------------|---------|-------|---------|
| Login | FULL | FULL | FULL | FULL | FULL | FULL |
| Logout / Refresh | FULL | FULL | FULL | FULL | FULL | FULL |
| View own profile /me | FULL | FULL | FULL | FULL | FULL | FULL |
| Change own password | FULL | FULL | FULL | FULL | FULL | FULL |
| Forgot / Reset password (OTP) | FULL | FULL | FULL | FULL | FULL | FULL |
| Create user /admin/users | FULL | FULL | NONE | NONE | NONE | NONE |
| Bulk import users | FULL | FULL | NONE | NONE | NONE | NONE |
| Admin reset another password | FULL | FULL | NONE | NONE | NONE | NONE |

### 2.3 Academic Module Access

| Action | super_admin | admin | accountant | teacher | staff | student |
|--------|-------------|-------|------------|---------|-------|---------|
| Manage streams | FULL | FULL | NONE | READ | NONE | READ |
| Manage subjects | FULL | FULL | NONE | READ | NONE | READ |
| Manage classes | FULL | FULL | NONE | COND (own class) | NONE | READ |
| Manage periods | FULL | FULL | NONE | COND | NONE | NONE |
| Grading / Marks | FULL | FULL | NONE | COND (own class) | NONE | COND (own) |
| Exams / Report cards | FULL | FULL | NONE | COND | NONE | COND (own) |

> Note: Academic router uses `require_module("academic")` globally but does NOT enforce `require_role` at endpoint level — service layer enforces ownership filtering.

### 2.4 Student Management Module

| Action | super_admin | admin | accountant | teacher | staff | student |
|--------|-------------|-------|------------|---------|-------|---------|
| Enroll student | FULL | FULL | NONE | FULL | FULL | NONE |
| View student profile | FULL | FULL | FULL | FULL | FULL | COND (own) |
| Update student | FULL | FULL | NONE | FULL | FULL | NONE |
| Change academic status | FULL | FULL | NONE | FULL | FULL | NONE |
| Manage guardians | FULL | FULL | NONE | FULL | FULL | NONE |
| Manage documents | FULL | FULL | NONE | FULL | FULL | NONE |
| Bulk operations | FULL | FULL | NONE | FULL | FULL | NONE |

**Bulk staff roles (from code):** `["admin", "teacher", "staff", "super_admin"]`

### 2.5 Communication Module

| Action | super_admin | admin | accountant | teacher | staff | student |
|--------|-------------|-------|------------|---------|-------|---------|
| View announcements | FULL | FULL | FULL | FULL | FULL | FULL |
| Create announcement (draft) | FULL | FULL | NONE | FULL | FULL | NONE |
| Update announcement | FULL | FULL | NONE | FULL | FULL | NONE |
| Approve/Publish announcement | FULL | FULL | NONE | NONE | NONE | NONE |
| Delete announcement | FULL | FULL | NONE | NONE | NONE | NONE |
| React to announcement | FULL | FULL | FULL | FULL | FULL | FULL |
| Create ticket | FULL | FULL | FULL | FULL | FULL | FULL |
| View tickets | FULL | FULL | FULL | FULL | FULL | FULL |
| Update/Assign/Status ticket | FULL | FULL | NONE | FULL | FULL | NONE |
| Post message on ticket | FULL | FULL | FULL | FULL | FULL | FULL |
| Post internal note on ticket | FULL | FULL | FULL | FULL | FULL | NONE |
| Add/Remove ticket participant | FULL | FULL | NONE | FULL | FULL | NONE |

**Role group sources (from `communication/dependencies.py`):**
- `get_comm_user` → ANY authenticated user with comm module enabled
- `get_comm_staff_user` → `["admin", "super_admin", "teacher", "staff"]`
- `get_comm_admin_user` → `["admin", "super_admin"]`
- `ROLES_CAN_INTERNAL_TICKET_MESSAGE` → `["super_admin", "admin", "staff", "accountant", "teacher"]`

### 2.6 Finance Module

| Action | super_admin | admin | accountant | teacher | staff | student |
|--------|-------------|-------|------------|---------|-------|---------|
| View fee components/templates | FULL | FULL | FULL | NONE | NONE | NONE |
| Create/Edit fee structure | FULL | FULL | NONE | NONE | NONE | NONE |
| View invoices | FULL | FULL | FULL | NONE | NONE | NONE |
| Create invoices | FULL | FULL | FULL | NONE | NONE | NONE |
| Record payments | FULL | FULL | FULL | NONE | NONE | NONE |
| Apply discounts | FULL | FULL | FULL | NONE | NONE | NONE |
| Generate financial reports | FULL | FULL | FULL | NONE | NONE | NONE |
| Manage payment policies | FULL | FULL | NONE | NONE | NONE | NONE |

---

## 3. API Endpoint Access per Role

**Base URL:** `https://<your-domain>/api`
All endpoints are prefixed with `/v1`.

---

### 3.1 Auth Endpoints (`/v1/auth`)

| Method | Endpoint | Access | Purpose |
|--------|----------|--------|---------|
| POST | `/auth/login` | Public | Authenticate, returns JWT token pair |
| POST | `/auth/refresh` | Public | Exchange refresh token for new access token |
| POST | `/auth/forgot-password` | Public | Send OTP via SMS for password reset |
| POST | `/auth/verify-otp` | Public | Verify OTP → returns single-use reset token |
| POST | `/auth/reset-password` | Public (reset token) | Set new password using the reset token |
| POST | `/auth/logout` | Any authenticated | Invalidate session and clear cache |
| GET | `/auth/me` | Any authenticated | Get current user profile (cached 300s) |
| POST | `/auth/change-password` | Any authenticated | Change own password after re-auth |
| POST | `/auth/admin/reset-password` | `admin` only | Reset another user's password (same school) |
| POST | `/auth/admin/users` | `admin` only | Create a single user with auth + profile + role |
| POST | `/auth/admin/users/bulk-import` | `admin` only | Start a bulk user import job (returns job_id) |
| GET | `/auth/admin/users/bulk-import/{job_id}` | `admin` only | Poll bulk import job status |

---

### 3.2 Academic Endpoints (`/v1/academic`)

**Module gate:** `require_module("academic")`
All endpoints: any authenticated user (school-isolated via JWT).

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/academic/streams` | Create stream |
| GET | `/academic/streams` | List streams |
| GET | `/academic/streams/{stream_id}` | Get stream |
| PATCH | `/academic/streams/{stream_id}` | Update stream |
| DELETE | `/academic/streams/{stream_id}` | Delete stream |
| GET | `/academic/streams/{stream_id}/subjects` | List subjects in stream |
| POST | `/academic/subjects` | Create subject |
| GET | `/academic/subjects` | List subjects |
| POST | `/academic/subjects/bulk` | Bulk create subjects |
| GET | `/academic/subjects/{subject_id}` | Get subject |
| PATCH | `/academic/subjects/{subject_id}` | Update subject |
| DELETE | `/academic/subjects/{subject_id}` | Delete subject |
| GET | `/academic/subjects/{subject_id}/classes` | List classes using this subject |
| POST | `/academic/stream-subjects` | Link subject to stream |
| DELETE | `/academic/streams/{id}/subjects/{id}` | Unlink subject from stream |
| POST | `/academic/classes` | Create class |
| GET | `/academic/classes` | List classes |
| POST | `/academic/classes/bulk` | Bulk create classes |
| GET | `/academic/classes/{class_id}` | Get class |
| PATCH | `/academic/classes/{class_id}` | Update class |
| DELETE | `/academic/classes/{class_id}` | Delete class |
| GET | `/academic/classes/{class_id}/students` | List students in class |
| GET | `/academic/classes/{class_id}/summary` | Class aggregate summary |
| PUT | `/academic/classes/{class_id}/teacher` | Assign class teacher |
| GET | `/academic/classes/{class_id}/subjects` | Subjects assigned to class |
| POST | `/academic/class-subjects` | Assign subject to class |
| PATCH | `/academic/class-subjects/{id}` | Update class-subject mapping |
| DELETE | `/academic/class-subjects/{id}` | Remove subject from class |
| POST | `/academic/periods` | Create period slot |
| GET | `/academic/periods` | List periods |
| GET | `/academic/periods/{period_id}` | Get period |
| PATCH | `/academic/periods/{period_id}` | Update period |
| DELETE | `/academic/periods/{period_id}` | Delete period |
| POST | `/academic/exams` | Create exam |
| GET | `/academic/exams` | List exams |
| PATCH | `/academic/exams/{exam_id}` | Update exam |
| POST | `/academic/marks` | Submit marks |
| POST | `/academic/marks/bulk` | Bulk mark entry |
| GET | `/academic/marks` | List marks |

---

### 3.3 Student Management Endpoints (`/v1/students`)

**Module gate:** `require_module("student_management")`

| Method | Endpoint | Description | Allowed Roles |
|--------|----------|-------------|---------------|
| POST | `/students` | Enroll new student | admin, teacher, staff, super_admin |
| GET | `/students` | Search & list students | Any authenticated |
| GET | `/students/{student_id}` | Get student profile | Any authenticated |
| GET | `/students/{student_id}/dashboard` | Student dashboard summary | Any authenticated |
| PATCH | `/students/{student_id}` | Update student metadata | admin, teacher, staff, super_admin |
| PATCH | `/students/{student_id}/status` | Change academic status | admin, teacher, staff, super_admin |
| POST | `/students/{student_id}/deactivate` | Deactivate student | admin, teacher, staff, super_admin |
| POST | `/students/{student_id}/reactivate` | Reactivate student | admin, teacher, staff, super_admin |
| PATCH | `/students/{student_id}/correct-admission` | Correct admission metadata | admin, teacher, staff, super_admin |
| POST | `/students/{student_id}/class-history` | Assign student to class | admin, teacher, staff, super_admin |
| POST | `/students/{student_id}/transfer-section` | Transfer to another section | admin, teacher, staff, super_admin |
| POST | `/students/{student_id}/graduate` | Graduate student (→ alumni) | admin, teacher, staff, super_admin |
| GET | `/students/{student_id}/class-history` | Get full class history | Any authenticated |
| GET | `/students/{student_id}/current-class` | Get current class assignment | Any authenticated |
| POST | `/students/{student_id}/guardians` | Add guardian/parent | admin, teacher, staff, super_admin |
| GET | `/students/{student_id}/guardians` | List guardians | Any authenticated |
| PATCH | `/students/{student_id}/guardians/{contact_id}` | Update guardian | admin, teacher, staff, super_admin |
| DELETE | `/students/{student_id}/guardians/{contact_id}` | Remove guardian (soft-delete) | admin, teacher, staff, super_admin |
| POST | `/students/{student_id}/guardians/{contact_id}/set-primary` | Set primary guardian | admin, teacher, staff, super_admin |
| POST | `/students/{student_id}/guardians/{contact_id}/link-portal` | Link guardian to parent portal | admin, teacher, staff, super_admin |
| POST | `/students/{student_id}/guardians/{contact_id}/unlink-portal` | Unlink portal access | admin, teacher, staff, super_admin |
| GET | `/students/{student_id}/guardians/emergency` | Get emergency contacts | Any authenticated |
| GET | `/students/{student_id}/guardians/{contact_id}/pickup-authorization` | Validate pickup auth | Any authenticated |
| GET | `/students/parent/{parent_profile_id}/children` | Get parent's linked children | Any authenticated |
| POST | `/students/{student_id}/documents` | Register document metadata | admin, teacher, staff, super_admin |
| GET | `/students/{student_id}/documents` | List documents | Any authenticated |
| GET | `/students/{student_id}/documents/compliance` | Check document compliance | Any authenticated |
| GET | `/students/{student_id}/documents/{document_id}` | Get document | Any authenticated |

---

### 3.4 Communication Endpoints (`/v1/communication`)

**Module gate:** `require_module("communication")`

#### Announcements

| Method | Endpoint | Description | Required Role |
|--------|----------|-------------|---------------|
| POST | `/communication/announcements` | Create announcement (starts as draft) | admin, super_admin, teacher, staff |
| GET | `/communication/announcements` | List announcements (paginated + filtered) | Any authenticated |
| GET | `/communication/announcements/{id}` | Get announcement detail with reactions | Any authenticated |
| PATCH | `/communication/announcements/{id}` | Partial update announcement fields | admin, super_admin, teacher, staff |
| DELETE | `/communication/announcements/{id}` | Soft-delete (sets is_active=False) | admin, super_admin ONLY |
| POST | `/communication/announcements/{id}/publish` | Publish an approved announcement | admin, super_admin ONLY |
| POST | `/communication/announcements/{id}/approve` | Approve a pending announcement | admin, super_admin ONLY |

**Query filters for GET /announcements:**
- `class_id` (int) — filter by class
- `target_audience` (string) — filter by audience
- `priority` (string) — filter by priority level
- `academic_year_id` (int) — filter by academic year
- `page`, `page_size` — pagination

#### Reactions

| Method | Endpoint | Description | Required Role |
|--------|----------|-------------|---------------|
| POST | `/communication/announcements/{id}/reactions` | Add or change reaction (upsert) | Any authenticated |
| DELETE | `/communication/announcements/{id}/reactions` | Remove own reaction | Any authenticated |
| GET | `/communication/announcements/{id}/reactions` | List all reactions | Any authenticated |

#### Tickets

| Method | Endpoint | Description | Required Role |
|--------|----------|-------------|---------------|
| POST | `/communication/tickets` | Create a support ticket (starts as open) | Any authenticated |
| GET | `/communication/tickets` | List tickets (paginated + filtered) | Any authenticated |
| GET | `/communication/tickets/{ticket_id}` | Get single ticket | Any authenticated |
| PATCH | `/communication/tickets/{ticket_id}` | Update ticket (title/desc/priority/category) | admin, super_admin, teacher, staff |
| POST | `/communication/tickets/{ticket_id}/assign` | Assign/reassign ticket to staff member | admin, super_admin, teacher, staff |
| POST | `/communication/tickets/{ticket_id}/status` | Drive lifecycle status transition | admin, super_admin, teacher, staff |

**Query filters for GET /tickets:**
- `status` (string)
- `assigned_to` (UUID)
- `student_id` (int)
- `priority` (string)
- `page`, `page_size`

#### Ticket Messages

| Method | Endpoint | Description | Required Role |
|--------|----------|-------------|---------------|
| POST | `/communication/tickets/{ticket_id}/messages` | Send a message (append-only, no edit/delete) | Any authenticated |
| GET | `/communication/tickets/{ticket_id}/messages` | List thread chronologically (oldest first) | Any authenticated |

**Internal Notes:** `message_type` (`user_message` vs `internal_note`) is derived from JWT role in the service — never from client. Roles `["super_admin", "admin", "staff", "accountant", "teacher"]` can post and see internal notes. Students only ever see `user_message` type.

#### Ticket Participants

| Method | Endpoint | Description | Required Role |
|--------|----------|-------------|---------------|
| POST | `/communication/tickets/{ticket_id}/participants` | Add participant (default role: observer) | admin, super_admin, teacher, staff |
| GET | `/communication/tickets/{ticket_id}/participants` | List all participants | Any authenticated |
| DELETE | `/communication/tickets/{ticket_id}/participants/{user_id}` | Remove participant | admin, super_admin, teacher, staff |

---

### 3.5 Finance Endpoints (`/v1/finance`)

**Module gate:** `require_module("finance")`

#### Fee Structure (`/v1/finance/fee-structure`)

| Method | Endpoint | Role Required |
|--------|----------|---------------|
| GET | `/fee-structure/fee-components` | admin, accountant |
| POST | `/fee-structure/fee-components` | admin only |
| GET | `/fee-structure/fee-components/{id}` | admin, accountant |
| PATCH | `/fee-structure/fee-components/{id}` | admin only |
| DELETE | `/fee-structure/fee-components/{id}` | admin only |
| GET | `/fee-structure/fee-terms` | admin, accountant |
| POST | `/fee-structure/fee-terms` | admin only |
| GET | `/fee-structure/fee-terms/{id}` | admin, accountant |
| PATCH | `/fee-structure/fee-terms/{id}` | admin only |
| GET | `/fee-structure/fee-templates` | admin, accountant |
| POST | `/fee-structure/fee-templates` | admin only |
| GET | `/fee-structure/fee-templates/{id}` | admin, accountant |
| PATCH | `/fee-structure/fee-templates/{id}` | admin only |
| DELETE | `/fee-structure/fee-templates/{id}` | admin only |
| POST | `/fee-structure/fee-templates/{id}/components` | admin only |
| PATCH | `/fee-structure/fee-templates/{id}/components/{line_id}` | admin only |
| DELETE | `/fee-structure/fee-templates/{id}/components/{line_id}` | admin only |
| POST | `/fee-structure/fee-templates/{id}/components/reorder` | admin only |
| GET | `/fee-structure/class-fee-assignments` | admin, accountant |
| POST | `/fee-structure/class-fee-assignments` | admin only |
| GET | `/fee-structure/class-fee-assignments/{id}` | admin, accountant |
| PATCH | `/fee-structure/class-fee-assignments/{id}` | admin only |
| DELETE | `/fee-structure/class-fee-assignments/{id}` | admin only |
| GET | `/fee-structure/fee-payment-policies` | admin, accountant |
| POST | `/fee-structure/fee-payment-policies` | admin only |
| GET | `/fee-structure/fee-payment-policies/year/{year_id}` | admin, accountant |
| PATCH | `/fee-structure/fee-payment-policies/{id}` | admin only |

#### Other Finance Router Groups

| Group | Path Prefix | Admin | Accountant |
|-------|-------------|-------|------------|
| Transport Zones | `/transport-zones` | Full CRUD | Read |
| Invoices | `/invoices` | Full CRUD | Create + Read |
| Payments | `/payments` | Full CRUD | Full CRUD |
| Discounts | `/discounts` | Full CRUD | Apply |
| Late Fees | `/late-fees` | Full CRUD | Read |
| Vouchers | `/vouchers` | Full CRUD | Full CRUD |
| Reports | `/reports` | Full | Full |
| Fee Certificates | `/fee-certificates` | Full | Generate |
| Fee Reminders | `/fee-reminders` | Full | Send |
| PDC | `/pdc` | Full | Full |
| Credits | `/credits` | Full | Full |
| Sibling Discounts | `/sibling-discounts` | Full | Full |
| Bank Reconciliation | `/bank-reconciliation` | Full | Full |
| Balance Forward | `/balance-forward` | Full | Full |
| Webhooks | `/webhooks` | No JWT (HMAC sig) | No JWT (HMAC sig) |

---

## 4. Request / Response Contracts

### 4.1 POST /v1/auth/login

```json
// Request
{
  "email": "admin@school-alpha.dev",
  "password": "Test@Admin1234"
}

// Response 200
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "refresh_token": "xyzrefresh...",
  "token_type": "bearer",
  "user": {
    "user_id": "550e8400-e29b-41d4-a716-446655440000",
    "email": "admin@school-alpha.dev",
    "role": "admin",
    "school_id": "sch-alpha-001",
    "is_active": true
  }
}

// Error 401
{ "detail": "Invalid credentials" }
```

---

### 4.2 POST /v1/communication/announcements

```json
// Request
{
  "title": "Annual Sports Day",
  "content": "Annual Sports Day will be held on 20th April 2026.",
  "target_audience": "all",
  "priority": "high",
  "class_id": 12,
  "academic_year_id": 5
}
```

**Fields:**
| Field | Type | Required | Enum Values |
|-------|------|----------|-------------|
| `title` | string | YES | max 500 chars |
| `content` | string | YES | |
| `target_audience` | string | NO | `all`, `students`, `parents`, `teachers`, `staff` |
| `priority` | string | NO | `low`, `normal`, `high`, `urgent` |
| `class_id` | int | NO | FK to classes |
| `academic_year_id` | int | NO | FK to academic_years |

```json
// Response 201
{
  "id": 101,
  "school_id": "sch-alpha-001",
  "title": "Annual Sports Day",
  "content": "Annual Sports Day will be held on 20th April 2026.",
  "target_audience": "all",
  "priority": "high",
  "approval_status": "draft",
  "view_count": 0,
  "reaction_count": 0,
  "class_id": 12,
  "academic_year_id": 5,
  "created_by": "550e8400-e29b-41d4-a716-446655440000",
  "approved_by": null,
  "created_at": "2026-04-11T09:00:00Z",
  "updated_at": "2026-04-11T09:00:00Z",
  "reactions": []
}

// Error 403 (student or accountant role)
{ "detail": "Access denied. Required role: staff-level or above" }
```

---

### 4.3 POST /v1/communication/tickets

```json
// Request
{
  "title": "Fee invoice incorrect",
  "description": "Invoice TCK-0011 shows wrong amount for Tuition fee.",
  "priority": "high",
  "category": "fees",
  "student_id": 42
}
```

**Fields:**
| Field | Type | Required | Enum Values |
|-------|------|----------|-------------|
| `title` | string | YES | |
| `description` | string | YES | |
| `priority` | string | YES | `low`, `medium`, `high`, `urgent` |
| `category` | string | YES | `academic`, `fees`, `attendance`, `transport`, `behaviour`, `health`, `general` |
| `student_id` | int | NO | FK to students |

```json
// Response 201
{
  "id": 55,
  "ticket_number": "TCK-0055",
  "school_id": "sch-alpha-001",
  "title": "Fee invoice incorrect",
  "description": "Invoice TCK-0011 shows wrong amount for Tuition fee.",
  "status": "open",
  "priority": "high",
  "category": "fees",
  "student_id": 42,
  "created_by": "550e8400-e29b-41d4-a716-446655440000",
  "assigned_to": null,
  "resolved_at": null,
  "resolved_by": null,
  "created_at": "2026-04-11T09:00:00Z",
  "updated_at": "2026-04-11T09:00:00Z"
}
```

---

### 4.4 POST /v1/communication/tickets/{ticket_id}/status

```json
// Request
{ "status": "in_progress", "note": "Picked up the fee discrepancy for review." }
```

**Valid status enum:** `open`, `in_progress`, `waiting_on_parent`, `waiting_on_school`, `resolved`, `closed`

**Valid transitions:**
```
open            → in_progress, closed
in_progress     → waiting_on_parent, waiting_on_school, resolved, closed
waiting_on_*    → in_progress, resolved, closed
resolved        → closed, open
closed          → (terminal — no transitions)
```

```json
// Response 200: updated ticket object
// Error 422 (invalid transition)
{ "detail": "Invalid status transition from 'closed'" }
```

---

### 4.5 POST /v1/communication/announcements/{id}/reactions

```json
// Request
{ "reaction": "👍" }
// Allowed: "👍", "❤️", "😮", "😢", "🎉"

// Response 200
{
  "id": 201,
  "announcement_id": 101,
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "reaction": "👍",
  "created_at": "2026-04-11T09:05:00Z"
}
```

**Upsert semantics:** Same emoji = no-op row returned. Different emoji = UPDATE in place (no double-count).

---

### 4.6 POST /v1/students (Enroll Student)

```json
// Request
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

**academic_status enum:** `active`, `inactive`, `transferred_out`, `alumni`, `deceased`

```json
// Response 201
{
  "student_id": 1001,
  "school_id": "sch-alpha-001",
  "user_id": "550e8400-e29b-41d4-a716-446655440010",
  "first_name": "Arjun",
  "last_name": "Sharma",
  "admission_number": "ADM-2026-001",
  "academic_status": "active",
  "is_active": true,
  "enrollment_date": "2026-04-01",
  "created_at": "2026-04-11T09:00:00Z"
}
```

---

### 4.7 POST /v1/finance/fee-structure/fee-components (Admin only)

```json
// Request
{
  "name": "Tuition Fee",
  "component_type": "tuition",
  "frequency": "monthly",
  "amount": 5000.00,
  "is_optional": false,
  "description": "Monthly tuition charges"
}

// Response 201
{
  "id": 10,
  "school_id": "sch-alpha-001",
  "name": "Tuition Fee",
  "component_type": "tuition",
  "frequency": "monthly",
  "amount": "5000.00",
  "is_optional": false,
  "is_active": true,
  "created_at": "2026-04-11T09:00:00Z"
}

// Error 409 (duplicate name)
{ "detail": "A fee component with this name already exists" }
```

---

### 4.8 POST /v1/communication/tickets/{id}/messages

```json
// Request
{
  "ticket_id": 55,
  "message": "I have raised this to the accounts team.",
  "attachment_urls": []
}
```

```json
// Response 201 (staff/admin — internal note or user_message)
{
  "id": 301,
  "ticket_id": 55,
  "sender_id": "550e8400-e29b-41d4-a716-446655440000",
  "message": "I have raised this to the accounts team.",
  "message_type": "user_message",
  "attachment_urls": [],
  "created_at": "2026-04-11T09:10:00Z"
}
```

---

### 4.9 Common Error Reference

| HTTP Code | Meaning | When to Expect |
|-----------|---------|----------------|
| `400` | Bad Request | Invalid input / validation error |
| `401` | Unauthorized | Missing or invalid JWT |
| `403` | Forbidden | Insufficient role or module not subscribed |
| `404` | Not Found | Resource not found or cross-school (tenant isolation) |
| `409` | Conflict | Duplicate, locked policy, or invalid state conflict |
| `422` | Unprocessable | Invalid status transition or business rule violation |
| `429` | Rate Limited | Too many requests in window |
| `500` | Server Error | Internal error — report to backend team |

---

## 5. Authentication & Headers

### 5.1 JWT Structure

Supabase issues JWTs. Backend supports **HS256** (legacy) and **ES256** (current, via JWKS).

**JWT Payload:**
```json
{
  "sub": "550e8400-e29b-41d4-a716-446655440000",
  "email": "admin@school-alpha.dev",
  "app_metadata": {
    "app_role": "admin",
    "school_id": "sch-alpha-001",
    "is_active": true
  },
  "iss": "https://mgsaprnwmrbvjrrxohuf.supabase.co",
  "exp": 1744382400
}
```

**Claim extraction (from `security.py → extract_user_claims()`):**
```
role      → app_metadata.app_role  OR  app_metadata.role  OR  payload.role
school_id → app_metadata.school_id   (REQUIRED — 403 if missing)
user_id   → payload.sub              (REQUIRED)
is_active → app_metadata.is_active   (defaults true)
```

### 5.2 Required Headers

Every authenticated request must include:
```
Authorization: Bearer <access_token>
Content-Type: application/json
```

Optional (used for distributed tracing):
```
X-Request-ID: <uuid4>
```

### 5.3 How school_id is Derived

```
school_id is NEVER accepted from:
  - Request body
  - Query parameters
  - Path parameters

school_id is ALWAYS derived from:
  JWT → app_metadata.school_id
```

This is the core multi-tenancy safety guarantee. All service and repository calls receive `school_id` from the verified JWT only — the client cannot override it.

### 5.4 Token Expiry & Refresh Flow

```
1. POST /auth/login → { access_token, refresh_token }
2. Access token expires (Supabase default: ~1 hour)
3. POST /auth/refresh { "refresh_token": "..." }
4. Receive new { access_token, refresh_token }
5. If refresh also fails → 401 → force re-login
```

**Frontend rule:** Implement a 401 interceptor that auto-calls `/auth/refresh`. If that also fails, redirect to login.

---

## 6. Test Credentials

**Supabase Project:** `https://mgsaprnwmrbvjrrxohuf.supabase.co`
All users are scoped to their `school_id` in JWT `app_metadata`.

### 6.1 Standard Test Users

| Role | Email | Password | school_id |
|------|-------|----------|-----------|
| `super_admin` | `superadmin@acadionai.dev` | `Test@SuperAdmin1` | (cross-school) |
| `admin` | `admin@school-alpha.dev` | `Test@Admin1234` | `sch-alpha-001` |
| `admin` | `admin@school-beta.dev` | `Test@Admin1234` | `sch-beta-001` |
| `accountant` | `accountant@school-alpha.dev` | `Test@Accountant1` | `sch-alpha-001` |
| `teacher` | `teacher@school-alpha.dev` | `Test@Teacher123` | `sch-alpha-001` |
| `staff` | `staff@school-alpha.dev` | `Test@Staff1234` | `sch-alpha-001` |
| `student` | `student@school-alpha.dev` | `Test@Student12` | `sch-alpha-001` |

### 6.2 Special / Edge Case Users

| Type | Email | Password | school_id | Purpose |
|------|-------|----------|-----------|---------|
| Cross-school attempt | `admin@school-beta.dev` | `Test@Admin1234` | `sch-beta-001` | Verify school-alpha data returns 404 for this user |
| Inactive user | `inactive@school-alpha.dev` | `Test@Inactive1` | `sch-alpha-001` | `is_active: false` in JWT — should get 401/403 |
| Read-only staff | `readonly-staff@school-alpha.dev` | `Test@Read1234` | `sch-alpha-001` | Validate staff role cannot write to admin-only endpoints |

### 6.3 Login Template

```bash
# Step 1 — Login
curl -X POST https://<domain>/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@school-alpha.dev", "password": "Test@Admin1234"}'

# Step 2 — Use token
curl -X GET https://<domain>/api/v1/auth/me \
  -H "Authorization: Bearer <access_token>"

# Step 3 — Refresh
curl -X POST https://<domain>/api/v1/auth/refresh \
  -H "Content-Type: application/json" \
  -d '{"refresh_token": "<refresh_token>"}'
```

---

## 7. Role-Based UI Guidance

### 7.1 super_admin

**Show:**
- Full system dashboard + cross-school analytics
- All modules: Academic, Students, Finance, HR, Communication
- School management panel and AI quota management
- User creation + bulk import across all schools
- All CRUD operations in every module

**Hide:** Nothing — super_admin has unrestricted visibility.

---

### 7.2 admin

**Show:**
- Full school dashboard
- Student enrollment + lifecycle management
- Academic structure (streams, classes, subjects, grades, report cards)
- Finance: complete access (fee setup, invoices, payments, discounts, PDC, reports)
- Communication: create/update/approve/publish/delete announcements; full ticket management
- HR module (if subscribed)
- User creation + bulk import for own school only

**Hide:**
- Cross-school data
- Platform-level SaaS settings (super_admin only)
- System-wide AI quota configuration

---

### 7.3 accountant

**Show:**
- Finance module: full transactional access (invoices, payments, discounts, reports, PDC, reconciliation, vouchers, credits)
- Communication: view all announcements, create/view tickets, post messages and internal notes
- Student read-only view (for fee record lookup only)

**Hide:**
- Academic structure management
- Student lifecycle controls (enroll, status change, class assignment)
- Announcement Create / Edit buttons
- Ticket Update / Assign / Change Status buttons
- HR module
- User management

**Disabled vs Hidden:**
- Fee component/template CREATE/EDIT/DELETE → Hidden (backend 403)
- Announcement Create → Hidden

---

### 7.4 teacher

**Show:**
- Own class management (class detail, student list, grade entry, marks)
- Academic read access (streams, subjects, classes)
- Student profiles (read + edit basic info)
- Communication: create announcements (enter approval queue), manage tickets (update/assign/status)

**Hide:**
- Finance module
- User creation / admin panel
- Announcement approve / publish / delete buttons

---

### 7.5 staff

**Show:**
- Student profiles (read + limited update)
- Communication: create announcements (enters approval queue), manage tickets (update/assign/status)

**Hide:**
- Finance module
- Academic structure management
- Announcement approve / publish / delete buttons
- User creation

---

### 7.6 student

**Show:**
- Own profile (read-only)
- Own class and schedule
- All published announcements for their school
- Own created tickets (ticket history)
- Reaction buttons on announcements (5 emojis)

**Hide:**
- All admin panels
- Other students' records
- Finance module
- Academic structure management
- All forms except: ticket creation, reactions

**Critical rendering rules:**
- Never display `message_type: "internal_note"` in the ticket thread for student role (backend also enforces, but don't render the field client-side either)
- Students should only see announcements with `approval_status: "published"`
- Never show student search/list results scoped to another student's user_id

---

## 8. Security Rules

### 8.1 What Each Role MUST NEVER Access

| Role | Forbidden |
|------|-----------|
| `student` | Other students' data; finance; admin panel; user management; announcement create/edit/delete; ticket update/assign/status |
| `teacher` | Finance module; user management; announcement approve/publish/delete; cross-school data |
| `staff` | Finance module; announcement approve/publish/delete; user management (read only permitted) |
| `accountant` | Academic management; student lifecycle changes; announcement creation; ticket update/assign/status; HR module |
| `admin` | Cross-school data; platform-level SaaS settings; other schools' configs |
| `super_admin` | N/A — full access; all actions are audit-logged in the audit trail |

---

### 8.2 Backend-Enforced Restrictions (NOT bypassable from frontend)

1. **school_id isolation** — Every DB query filters `WHERE school_id = <jwt.school_id>`. Cross-school resource access returns `404` (not `403`) to prevent tenant enumeration.

2. **JWT role enforcement** — `require_role([...])` FastAPI dependency validates the role claim embedded in the verified JWT. Cannot be spoofed without the Supabase signing secret.

3. **Module subscription gate** — `require_module("module_name")` checks active subscription. Returns `403` if school has not subscribed.

4. **Soft-delete filtering** — Resources with `is_active=False` excluded from all list queries automatically.

5. **Ticket status machine** — Service layer validates transitions against an explicit map. Invalid transitions → `422`.

6. **Internal notes visibility** — Service layer filters `internal_note` messages based on `caller_role` from JWT. Students NEVER receive internal notes even when calling `GET /tickets/{id}/messages`.

7. **Announcement approval flow** — `draft` and `approved` announcements are invisible to students. Only `published` appears in their list view.

8. **school_id source** — Backend rejects any attempt to override `school_id` from request body or query params. JWT claim is the sole authoritative source.

---

### 8.3 Common Frontend Mistakes to Avoid

| WRONG | CORRECT |
|-------|---------|
| Send `school_id` in request body | Never — always derived from JWT by backend |
| Show admin buttons based on localStorage role | Always derive role from decoded JWT; re-derive on each page load |
| Cache role without checking token `exp` | Check `exp` claim; force re-login when expired |
| Only hide UI elements for protected pages (no route guard) | Both hide UI elements AND guard routes in the frontend router |
| Use student role to fetch another student's profile | Backend filters by JWT `user_id`; cross-student returns 404 |
| Assume same response body for all roles on messages endpoint | Staff gets `internal_note` messages; students only get `user_message` — handle both |
| Show generic error on `403 Module not enabled` | Show "Feature not available for your school" |
| Trust client boolean to determine if internal note is allowed | Backend enforces by JWT role — never show the internal_note input for student role |
| Use access_token after expiry | Implement 401 interceptor → auto-refresh or redirect to login |
| Let user select file > 10MB before upload | Validate `MAX_FILE_SIZE_MB = 10` client-side before upload |

---

### 8.4 Announcement Approval Workflow

```
[Teacher/Staff]
POST /announcements
→ approval_status: "draft"

[Admin]
POST /announcements/{id}/approve
→ approval_status: "approved"

[Admin]
POST /announcements/{id}/publish
→ approval_status: "published"
→ All authenticated users now see this in list view
```

**Frontend rule:** Only render Approve and Publish buttons when `role IN ["admin", "super_admin"]`.

---

### 8.5 Rate Limits

| Endpoint Group | Limit |
|----------------|-------|
| General API | 100 requests / 60 sec / school |
| Auth endpoints | 5 requests / 60 sec / IP |
| AI endpoints | 10 requests / 60 sec / school |
| File uploads | 20 uploads / 60 sec / school |

On `429 Too Many Requests`:
1. Parse `Retry-After` header
2. Show user-friendly notice: "Too many requests, please wait"
3. Implement exponential backoff for automated retries

---

*End of Acadion AI RBAC + API Audit Report v1.0.0*
